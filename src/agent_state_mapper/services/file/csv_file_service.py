from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent_state_mapper.cli import CLI


from pathlib import Path
import csv

from .base_file import BaseFile
from ...models.file import CSVRow, CSVFile


class CSVFileService(BaseFile):

    def __init__(self, cli: CLI):
        super().__init__(cli)

    def read(self, csv_path: Path) -> CSVFile:
        if not csv_path.is_file():
            msg = f"CSV file does NOT exist. {csv_path}"
            self._cli.print_error(msg)
            raise OSError(msg)

        with open(csv_path, mode="r", newline="", encoding="utf-8") as file:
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
