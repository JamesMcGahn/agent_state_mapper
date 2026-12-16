from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...cli import CLI
    from ...models.file import CSVFile, CSVRow

from ...models.mapping import CSVValidationResult, CSVValidationIssue
from ...enums import (
    STATE_MAPPING_COLUMN,
    VALIDATION_SEVERITY,
    CSV_QUOTE_STATE,
    VALIDATION_CHECK,
)


class CSVValidationService:

    def __init__(self, cli: CLI):
        self._cli = cli

    def validate(self, csv_file: CSVFile) -> CSVValidationResult:

        validation_result = CSVValidationResult(total_rows=len(csv_file.rows))
        self._validate_file_format(csv_file, validation_result)
        self._validate_header(csv_file, validation_result)
        self._validate_rows(csv_file, validation_result)

        return validation_result

    def _validate_file_format(
        self,
        csv_file: CSVFile,
        result: CSVValidationResult,
    ) -> None:
        result.checks_run.add(VALIDATION_CHECK.FILE_FORMAT)
        if csv_file.has_bom:
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.FILE_FORMAT,
                    severity=VALIDATION_SEVERITY.WARNING,
                    message="File has BOM detected",
                    line_num=1,
                )
            )

        if not csv_file.rows:
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.FILE_FORMAT,
                    severity=VALIDATION_SEVERITY.ERROR,
                    message="File doesn't have any rows",
                )
            )

    def _validate_header(
        self,
        csv_file: CSVFile,
        result: CSVValidationResult,
    ) -> None:
        result.checks_run.add(VALIDATION_CHECK.HEADER)

        expected_header = ",".join(STATE_MAPPING_COLUMN)
        if not csv_file.headers.strip():
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.HEADER,
                    severity=VALIDATION_SEVERITY.ERROR,
                    message="File has no header",
                    line_num=1,
                )
            )

        elif csv_file.headers != expected_header:
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.HEADER,
                    severity=VALIDATION_SEVERITY.ERROR,
                    message=f"File header doesnt match {expected_header}",
                    line_num=1,
                )
            )

    def _validate_rows(
        self,
        csv_file: CSVFile,
        result: CSVValidationResult,
    ) -> None:

        for row in csv_file.rows:
            if not self._validate_row_structure(row, result):
                continue
            self._validate_fields(row, result)

    def _validate_row_structure(
        self, csv_row: CSVRow, result: CSVValidationResult
    ) -> bool:
        result.checks_run.add(VALIDATION_CHECK.ROW_STRUCTURE)
        expected_columns = len(STATE_MAPPING_COLUMN)
        if csv_row.parse_error is not None:
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.ROW_STRUCTURE,
                    severity=VALIDATION_SEVERITY.ERROR,
                    message=f"Parse Error: {csv_row.parse_error}",
                    line_num=csv_row.line_num,
                )
            )
            return False

        if not csv_row.raw_line.strip():
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.ROW_STRUCTURE,
                    severity=VALIDATION_SEVERITY.ERROR,
                    message="Row contains white space or is blank",
                    line_num=csv_row.line_num,
                )
            )
            return False

        if csv_row.row is None:
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.ROW_STRUCTURE,
                    severity=VALIDATION_SEVERITY.ERROR,
                    message="Row failed to parse",
                    line_num=csv_row.line_num,
                )
            )
            return False

        if len(csv_row.row) != expected_columns:
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.ROW_STRUCTURE,
                    severity=VALIDATION_SEVERITY.ERROR,
                    message=f"Expected {expected_columns} columns, found {len(csv_row.row)}",
                    line_num=csv_row.line_num,
                )
            )
            return False

        if self._has_malformed_quotes(csv_row.raw_line):
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.ROW_STRUCTURE,
                    severity=VALIDATION_SEVERITY.ERROR,
                    message="Row has malformed quotation marks",
                    line_num=csv_row.line_num,
                )
            )
            return False

        if any("," in value for value in csv_row.row):
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.ROW_STRUCTURE,
                    severity=VALIDATION_SEVERITY.WARNING,
                    message="Row has quoted field containing commas",
                    line_num=csv_row.line_num,
                )
            )
            return True

        return True

    def _has_malformed_quotes(self, raw_line: str) -> bool:
        line = raw_line.rstrip("\r\n")
        state = CSV_QUOTE_STATE.FIELD_START
        for ch in line:
            state = self._next_quote_state(state, ch)
            if state == CSV_QUOTE_STATE.MALFORMED:
                return True
        return state == CSV_QUOTE_STATE.QUOTED

    def _next_quote_state(
        self, current_state: CSV_QUOTE_STATE, character: str
    ) -> CSV_QUOTE_STATE:
        match current_state:
            case CSV_QUOTE_STATE.FIELD_START:
                if character == '"':
                    return CSV_QUOTE_STATE.QUOTED
                elif character == ",":
                    return CSV_QUOTE_STATE.FIELD_START
                else:
                    return CSV_QUOTE_STATE.UNQUOTED

            case CSV_QUOTE_STATE.UNQUOTED:
                if character == '"':
                    return CSV_QUOTE_STATE.MALFORMED
                elif character == ",":
                    return CSV_QUOTE_STATE.FIELD_START
                else:
                    return CSV_QUOTE_STATE.UNQUOTED
            case CSV_QUOTE_STATE.QUOTED:
                if character == '"':
                    return CSV_QUOTE_STATE.AFTER_QUOTE
                else:
                    return CSV_QUOTE_STATE.QUOTED

            case CSV_QUOTE_STATE.AFTER_QUOTE:
                if character == '"':
                    return CSV_QUOTE_STATE.QUOTED
                elif character == ",":
                    return CSV_QUOTE_STATE.FIELD_START
                else:
                    return CSV_QUOTE_STATE.MALFORMED
            case _:
                raise ValueError(f"Unexpected CSV quote state: {current_state}")

    def _validate_fields(
        self,
        csv_row: CSVRow,
        result: CSVValidationResult,
    ) -> None:
        result.checks_run.update(
            {
                VALIDATION_CHECK.REQUIRED_FIELDS,
                VALIDATION_CHECK.FIELD_WHITESPACE,
            }
        )

        for column, value in zip(STATE_MAPPING_COLUMN, csv_row.row, strict=True):

            is_field_blank = self._field_check_blank_field(value)
            if (
                column
                in (
                    STATE_MAPPING_COLUMN.PROVIDER_INSTANCE_NAME,
                    STATE_MAPPING_COLUMN.INTRADIEM_STATE,
                    STATE_MAPPING_COLUMN.PROVIDER_STATE,
                    STATE_MAPPING_COLUMN.IS_ON_CALL_STATE,
                )
                and is_field_blank
            ):

                result.issues.append(
                    CSVValidationIssue(
                        check=VALIDATION_CHECK.REQUIRED_FIELDS,
                        severity=VALIDATION_SEVERITY.ERROR,
                        message=f"{column} is blank",
                        line_num=csv_row.line_num,
                        field_name=column,
                    )
                )
                continue

            if not is_field_blank and self._field_check_left_white_space(value):
                result.issues.append(
                    CSVValidationIssue(
                        check=VALIDATION_CHECK.FIELD_WHITESPACE,
                        severity=VALIDATION_SEVERITY.WARNING,
                        message=f"{column} contains a leading white space",
                        line_num=csv_row.line_num,
                        field_name=column,
                    )
                )
            if not is_field_blank and self._field_check_right_white_space(value):
                result.issues.append(
                    CSVValidationIssue(
                        check=VALIDATION_CHECK.FIELD_WHITESPACE,
                        severity=VALIDATION_SEVERITY.WARNING,
                        message=f"{column} contains a trailing white space",
                        line_num=csv_row.line_num,
                        field_name=column,
                    )
                )

            match column:
                case STATE_MAPPING_COLUMN.PROVIDER_INSTANCE_NAME:
                    result.checks_run.add(VALIDATION_CHECK.PROVIDER_INSTANCE_NAME)
                    if "'" in value:
                        result.issues.append(
                            CSVValidationIssue(
                                check=VALIDATION_CHECK.PROVIDER_INSTANCE_NAME,
                                severity=VALIDATION_SEVERITY.ERROR,
                                message=f"{column} contains an Apostrophe",
                                line_num=csv_row.line_num,
                                field_name=column,
                            )
                        )

                case STATE_MAPPING_COLUMN.AUX_CODE:
                    if self._field_check_only_white_space(value):
                        result.issues.append(
                            CSVValidationIssue(
                                check=VALIDATION_CHECK.FIELD_WHITESPACE,
                                severity=VALIDATION_SEVERITY.ERROR,
                                message=f"{column} contains only whitespace. Leave the field empty if no auxiliary code is required.",
                                line_num=csv_row.line_num,
                                field_name=column,
                            )
                        )

                case STATE_MAPPING_COLUMN.IS_ON_CALL_STATE:
                    result.checks_run.add(VALIDATION_CHECK.ON_CALL_STATE)
                    is_valid = value.lower() in {"true", "false"}
                    if not is_valid:
                        result.issues.append(
                            CSVValidationIssue(
                                check=VALIDATION_CHECK.ON_CALL_STATE,
                                severity=VALIDATION_SEVERITY.ERROR,
                                message=f"{column} must be true or false. Received {value!r}.",
                                line_num=csv_row.line_num,
                                field_name=STATE_MAPPING_COLUMN.IS_ON_CALL_STATE,
                            )
                        )

    def _field_check_left_white_space(self, value: str) -> bool:
        return value.lstrip() != value

    def _field_check_right_white_space(self, value: str) -> bool:
        return value.rstrip() != value

    def _field_check_only_white_space(self, value: str) -> bool:
        return value.isspace()

    def _field_check_blank_field(self, value: str) -> bool:
        return not value.strip()
