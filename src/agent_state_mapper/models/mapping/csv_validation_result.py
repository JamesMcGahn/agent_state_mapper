from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:

    from .csv_validation_issue import CSVValidationIssue
from dataclasses import dataclass, field
from ...enums import VALIDATION_STATUS, VALIDATION_SEVERITY


@dataclass
class CSVValidationResult:
    issues: list[CSVValidationIssue] = field(default_factory=list)
    instance_counts: dict[str, int] = field(default_factory=dict)
    total_rows: int = 0

    @property
    def errors(self) -> list[CSVValidationIssue]:
        return [
            issue
            for issue in self.issues
            if issue.severity == VALIDATION_SEVERITY.ERROR
        ]

    @property
    def warnings(self) -> list[CSVValidationIssue]:
        return [
            issue
            for issue in self.issues
            if issue.severity == VALIDATION_SEVERITY.WARNING
        ]

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)

    @property
    def has_warnings(self) -> bool:
        return bool(self.warnings)

    @property
    def is_valid(self) -> bool:
        return not self.has_errors

    @property
    def status(self) -> VALIDATION_STATUS:
        if self.has_errors:
            return VALIDATION_STATUS.FAILED

        if self.has_warnings:
            return VALIDATION_STATUS.PASSED_WITH_WARNINGS

        return VALIDATION_STATUS.PASSED
