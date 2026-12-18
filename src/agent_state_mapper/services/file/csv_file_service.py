from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent_state_mapper.cli import CLI


from pathlib import Path
import csv

from .base_file import BaseFile
from ...models.file import CSVRow, CSVFile
from ...errors.file import InvalidCSVFormatError


class CSVFileService(BaseFile):

    def __init__(self, cli: CLI):
        super().__init__(cli)

    def read(self, csv_path: Path) -> CSVFile:
        if not csv_path.is_file():
            msg = f"CSV file does NOT exist. {csv_path}"
            self._cli.print_error(msg)
            raise OSError(msg)

        self._validate_file_signature(csv_path)

        with open(csv_path, mode="r", newline="", encoding="utf-8") as file:
            self._cli.print_status(f"Reading CSV file : {csv_path}")
            header = file.readline().rstrip("\r\n")
            has_bom = header.startswith("\ufeff")
            header = header.removeprefix("\ufeff")
            rows = []
            for line_num, raw_line in enumerate(file, start=2):
                parsed_row = self._parse_row(line_num, raw_line)
                rows.append(parsed_row)

        return CSVFile(headers=header, rows=rows, has_bom=has_bom)

    def _parse_row(self, line_num: int, raw_line: str) -> CSVRow:
        try:
            reader = csv.reader([raw_line], strict=True)
            row = next(reader)
            return CSVRow(
                line_num=line_num, row=row, raw_line=raw_line, parse_error=None
            )
        except csv.Error as e:
            return CSVRow(
                line_num=line_num, row=None, raw_line=raw_line, parse_error=str(e)
            )

    def _validate_file_signature(self, csv_path: Path) -> None:
        with csv_path.open("rb") as file:
            signature = file.read(8)

            if signature.startswith(
                (
                    b"PK\x03\x04",
                    b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",
                )
            ):
                raise InvalidCSVFormatError(
                    "This file appears to be an Excel workbook or another binary "
                    "container renamed to CSV. Use Save As to export it as "
                    "CSV (Comma delimited). Changing the file extension alone "
                    "does not convert the file."
                )
