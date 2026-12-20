from dataclasses import dataclass
from .csv_row import CSVRow


@dataclass
class CSVFile:
    headers: str
    rows: list[CSVRow]
    has_bom: bool
