from dataclasses import dataclass


@dataclass
class CSVRow:
    line_num: int
    row: list[str] | None
    raw_line: str
    parse_error: str | None
