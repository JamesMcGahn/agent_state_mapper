from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .mapping_lookup import MappingLookup
    from .csv_validation_issue import CSVValidationIssue
    from .provider_rule_coverage import ProviderRuleCoverage
from dataclasses import dataclass, field
from ...enums import VALIDATION_STATUS, VALIDATION_SEVERITY, VALIDATION_CHECK


@dataclass
class CSVValidationResult:
    issues: list[CSVValidationIssue] = field(default_factory=list)
    instance_counts: dict[str, int] = field(default_factory=dict)
    total_rows: int = 0
    checks_run: set[VALIDATION_CHECK] = field(default_factory=set)
    mapping_lookup: MappingLookup = field(default_factory=dict)
    rule_coverage: dict[str, ProviderRuleCoverage] = field(default_factory=dict)
    excluded_providers: set[str] = field(default_factory=set)
    failed_providers: set[str] = field(default_factory=set)
    coverage_incomplete: bool = False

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
    def has_incomplete_coverage(self) -> bool:
        return self.coverage_incomplete or bool(self.failed_providers)

    @property
    def is_valid(self) -> bool:
        return self.status in {
            VALIDATION_STATUS.PASSED,
            VALIDATION_STATUS.PASSED_WITH_WARNINGS,
        }

    @property
    def status(self) -> VALIDATION_STATUS:
        if self.has_errors:
            return VALIDATION_STATUS.FAILED

        if self.has_incomplete_coverage:
            return VALIDATION_STATUS.INCOMPLETE

        if self.has_warnings:
            return VALIDATION_STATUS.PASSED_WITH_WARNINGS

        return VALIDATION_STATUS.PASSED

    def get_check_issues(
        self,
        check: VALIDATION_CHECK,
    ) -> list[CSVValidationIssue]:
        return [issue for issue in self.issues if issue.check == check]

    def get_check_status(
        self,
        check: VALIDATION_CHECK,
    ) -> VALIDATION_STATUS:
        if check not in self.checks_run:
            return VALIDATION_STATUS.SKIPPED

        check_issues = self.get_check_issues(check)

        if any(issue.severity == VALIDATION_SEVERITY.ERROR for issue in check_issues):
            return VALIDATION_STATUS.FAILED

        if (
            check == VALIDATION_CHECK.RULE_STATE_COVERAGE
            and self.has_incomplete_coverage
        ):
            return VALIDATION_STATUS.INCOMPLETE

        if any(issue.severity == VALIDATION_SEVERITY.WARNING for issue in check_issues):
            return VALIDATION_STATUS.PASSED_WITH_WARNINGS

        return VALIDATION_STATUS.PASSED

    @property
    def total_instances(self) -> int:
        return len(self.instance_counts)

    @property
    def total_instances_rows(self) -> int:
        return sum(self.instance_counts.values())

    @property
    def unattributed_rows(self) -> int:
        return self.total_rows - self.total_instances_rows

    @property
    def total_required_states(self) -> int:
        return sum(coverage.required_count for coverage in self.rule_coverage.values())

    @property
    def total_covered_states(self) -> int:
        return sum(coverage.covered_count for coverage in self.rule_coverage.values())

    @property
    def total_missing_states(self) -> int:
        return sum(coverage.missing_count for coverage in self.rule_coverage.values())
