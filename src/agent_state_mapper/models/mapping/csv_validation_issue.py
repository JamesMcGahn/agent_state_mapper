from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...enums import VALIDATION_SEVERITY, VALIDATION_CHECK
from dataclasses import dataclass


@dataclass
class CSVValidationIssue:
    check: VALIDATION_CHECK
    severity: VALIDATION_SEVERITY
    message: str
    line_num: int | None = None
    field_name: str | None = None
    related_line_num: int | None = None
    affected_lines: tuple[int, ...] = ()
