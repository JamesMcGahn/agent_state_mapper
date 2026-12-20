from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from agent_state_mapper.enums import (
    VALIDATION_CHECK as Check,
    VALIDATION_STATUS as Status,
)
from agent_state_mapper.models.intra import State
from agent_state_mapper.services.state_mapping import StateMappingSheetService

ROW = "East,Available,Ready,01,true"


def test_export_column_order(cli, header, tmp_path):
    tenant = SimpleNamespace(tenant=SimpleNamespace(name="Example"))
    path = tmp_path / "review.xlsx"
    StateMappingSheetService(cli).write_analyze(tenant, [], path)
    book = load_workbook(path)
    assert list(next(book.active.values)) == header.split(",") + [
        "State Source",
        "Mapping Source",
        "Needs Review",
        "Reason",
    ]
    book.close()


@pytest.mark.parametrize(
    "bad", ["", "  ", "title", "extra", "case", "order", "space", "missing"]
)
def test_exact_header(validate, header, bad):
    first = {
        "extra": header + ",Reason",
        "case": header.lower(),
        "order": header.replace("ProviderState,AuxCode", "AuxCode,ProviderState"),
        "space": header + " ",
        "missing": header.rsplit(",", 1)[0],
    }.get(bad, bad)
    result = validate(ROW, first_line=first)
    issues = result.get_check_issues(Check.HEADER)
    assert len(issues) == 1 and issues[0].line_num == 1
    assert result.status == Status.FAILED


def test_bom_preserves_valid_header(validate, header):
    result = validate(ROW, first_line="\ufeff" + header)
    assert result.get_check_status(Check.HEADER) == Status.PASSED
    assert result.status == Status.PASSED_WITH_WARNINGS
    assert [i.check for i in result.warnings] == [Check.FILE_FORMAT]


def test_header_only_skips_row_checks(validate):
    result = validate()
    assert result.get_check_status(Check.FILE_FORMAT) == Status.FAILED
    assert result.get_check_status(Check.ROW_STRUCTURE) == Status.SKIPPED
    assert result.total_rows == 0


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "  ",
        "East,A,B,true",
        ROW + ",extra",
        'East,A,B"d,,true',
        'East,A,B""d,,true',
        'East,A,"B"x,,true',
        'East,A, "B",,true',
        '"unfinished',
    ],
)
def test_bad_last_line_preserves_previous_rows(validate, bad):
    result = validate(ROW, bad)
    assert [(i.check, i.line_num) for i in result.errors] == [(Check.ROW_STRUCTURE, 3)]
    assert result.instance_counts == {"East": 1}
    assert State("Ready", "01") in result.mapping_lookup["East"]


def test_multiline_field_does_not_swallow_next_record(validate):
    result = validate('East,A,"one', 'two",,true', ROW)
    assert [i.line_num for i in result.errors] == [2, 3]
    assert result.mapping_lookup["East"][State("Ready", "01")][0].line_num == 4


def test_quoted_comma_warns_and_escaped_quotes_parse(validate):
    result = validate('East,A,"Ready, ""now""",,true')
    assert result.is_valid
    assert [i.check for i in result.warnings] == [Check.ROW_STRUCTURE]
    assert State('Ready, "now"', "") in result.mapping_lookup["East"]


@pytest.mark.parametrize("flag", ["true", "FALSE", "TrUe", "fAlSe"])
def test_boolean_and_freeform_target(validate, flag):
    assert validate(f"East,Custom target,Busy,,{flag}").status == Status.PASSED


@pytest.mark.parametrize("flag", ["1", "0", "Yes", "Y", " true "])
def test_bad_boolean_does_not_hide_mapping(validate, flag):
    result = validate(f"East,A,Busy,,{flag}")
    assert [i.check for i in result.errors] == [Check.ON_CALL_STATE]
    assert State("Busy", "") in result.mapping_lookup["East"]


def test_independent_field_errors(validate):
    result = validate("O'Neil,,Busy,,Yes")
    assert [(i.line_num, i.field_name) for i in result.errors] == [
        (2, "ProviderInstanceName"),
        (2, "IntradiemState"),
        (2, "IsOnCallState"),
    ]
    assert not result.mapping_lookup


def test_apostrophe_is_specific_to_instance_name(validate):
    result = validate("O'Neil,Agent's choice,Can't talk,,true")
    assert [(i.check, i.field_name) for i in result.errors] == [
        (Check.PROVIDER_INSTANCE_NAME, "ProviderInstanceName")
    ]
    # A complete key remains available for rule coverage despite the local error.
    assert State("Can't talk", "") in result.mapping_lookup["O'Neil"]


@pytest.mark.parametrize(
    "row, field",
    [
        (",A,Ready,,true", "ProviderInstanceName"),
        ("East,  ,Ready,,true", "IntradiemState"),
        ('East,A,"",,true', "ProviderState"),
    ],
)
def test_incomplete_mapping_is_excluded(validate, row, field):
    result = validate(row)
    assert [(i.check, i.field_name) for i in result.errors] == [
        (Check.REQUIRED_FIELDS, field)
    ]
    assert not result.mapping_lookup
    assert result.unattributed_rows == int(field == "ProviderInstanceName")


def test_blank_fields_skip_secondary_checks(validate):
    result = validate(" ,,,,")
    assert sorted(i.field_name for i in result.errors) == [
        "IntradiemState", "IsOnCallState", "ProviderInstanceName", "ProviderState"
    ]
    assert all(i.check == Check.REQUIRED_FIELDS for i in result.errors)
    for check in (
        Check.ON_CALL_STATE,
        Check.PROVIDER_INSTANCE_NAME,
        Check.DUPLICATE_MAPPING,
    ):
        assert result.get_check_status(check) == Status.SKIPPED


@pytest.mark.parametrize("aux", [" ", "   ", "\t"])
def test_whitespace_only_aux_is_invalid(validate, aux):
    result = validate(f"East,A,Busy,{aux},true")
    assert [i.field_name for i in result.errors] == ["AuxCode"]
    assert not result.mapping_lookup


def test_whitespace_warnings_preserve_original_values(validate):
    result = validate("East,A, Busy,01 ,true")
    assert [i.field_name for i in result.warnings] == ["ProviderState", "AuxCode"]
    assert State(" Busy", "01 ") in result.mapping_lookup["East"]


def test_integrity_uses_first_occurrences_independently(validate):
    other = "East,Away,Ready,01,false"
    result = validate(ROW, ROW.replace("true", "false"), other, other)
    assert [(i.check, i.line_num, i.related_line_num) for i in result.errors] == [
        (Check.DUPLICATE_MAPPING, 3, 2),
        (Check.CONFLICTING_MAPPING, 4, 2),
        (Check.DUPLICATE_MAPPING, 5, 4),
        (Check.CONFLICTING_MAPPING, 5, 2),
    ]
    assert not result.warnings


def test_distinct_mapping_keys(validate):
    result = validate(
        ROW, "West,X,Ready,01,true", "East,A,Ready,1,true", "East,A,Ready,,true"
    )
    assert result.status == Status.PASSED


def test_case_warnings_use_independent_original_lines(validate):
    result = validate(
        "East,A,Ready,AB,true", "East,B,Ready,AB,true", "EAST,b,READY,ab,true"
    )
    assert [
        (i.field_name, i.line_num, i.related_line_num) for i in result.warnings
    ] == [
        ("ProviderInstanceName", 4, 2),
        ("ProviderState", 4, 2),
        ("AuxCode", 4, 2),
        ("IntradiemState", 4, 3),
    ]
    assert [i.check for i in result.errors] == [Check.CONFLICTING_MAPPING]


def test_interleaved_providers_preserve_earliest_reference(validate):
    result = validate(ROW, "east,A,Break,,true", "East,A,BREAK,,true")
    assert result.status == Status.PASSED_WITH_WARNINGS
    assert [(i.line_num, i.related_line_num) for i in result.warnings] == [
        (4, 3),
        (4, 3),
    ]


def test_instance_counts_and_run_isolation(validate):
    result = validate(
        ROW, ROW, "East,,Break,02,false", "West,A,Ready,,Yes", ",A,B,,true", "West,X"
    )
    assert result.instance_counts == {"East": 3, "West": 1}
    assert (
        result.total_rows,
        result.total_instances,
        result.total_instances_rows,
        result.unattributed_rows,
    ) == (6, 2, 4, 2)
    assert validate().mapping_lookup == {}
    clean = validate(ROW)
    assert clean.status == Status.PASSED
    assert clean.instance_counts == {"East": 1}
    assert len(clean.mapping_lookup["East"][State("Ready", "01")]) == 1
    assert result.total_rows == 6 and result.errors


def test_target_case_only_is_warning_and_preserves_original_spelling(validate):
    result = validate(ROW, "East,AVAILABLE,Ready,01,true")
    assert result.status == Status.PASSED_WITH_WARNINGS
    (warning,) = result.warnings
    assert warning.check == Check.CASE_DIFFERENCE
    assert warning.field_name == "IntradiemState"
    assert (warning.line_num, warning.related_line_num) == (3, 2)
    rows = result.mapping_lookup["East"][State("Ready", "01")]
    assert [r.intradiem_state for r in rows] == ["Available", "AVAILABLE"]


def test_large_file_preserves_counts_and_distant_duplicate_reference(validate):
    # Use pytest --durations to track runtime without a machine-specific deadline.
    rows = [f"Site{i % 10},A,Ready,{i:05d},false" for i in range(10_000)]
    result = validate(*rows, "malformed", rows[0])
    assert result.total_rows == 10_002
    assert result.unattributed_rows == 1
    assert result.instance_counts == {f"Site{i}": 1000 + (i == 0) for i in range(10)}
    assert [(i.check, i.line_num, i.related_line_num) for i in result.errors] == [
        (Check.ROW_STRUCTURE, 10_002, None),
        (Check.DUPLICATE_MAPPING, 10_003, 2),
    ]
    assert State("Ready", "09999") in result.mapping_lookup["Site9"]


def test_missing_parsed_row_is_reported_even_without_parser_message(cli, header):
    from agent_state_mapper.models.file import CSVFile, CSVRow
    from agent_state_mapper.services.state_mapping import CSVValidationService

    data = CSVFile(header, [CSVRow(2, None, ROW, None)], has_bom=False)
    result = CSVValidationService(cli).validate(data)
    assert [(issue.check, issue.line_num) for issue in result.errors] == [
        (Check.ROW_STRUCTURE, 2)
    ]
    assert result.unattributed_rows == 1
    assert not result.mapping_lookup


def test_quote_checker_rejects_trailing_text_and_invalid_state(cli):
    from agent_state_mapper.enums import CSV_QUOTE_STATE
    from agent_state_mapper.services.state_mapping import CSVValidationService

    # The strict reader normally rejects trailing text before the quote checker runs.
    validator = CSVValidationService(cli)
    assert validator._has_malformed_quotes('East,A,"Ready"x,,true')
    with pytest.raises(ValueError, match="Unexpected CSV quote state"):
        validator._next_quote_state(CSV_QUOTE_STATE.MALFORMED, ",")
