from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:

    from ...cli import CLI


from ...models.mapping import CSVValidationResult, CSVValidationIssue
from ...enums import VALIDATION_CHECK, VALIDATION_SEVERITY, VALIDATION_STATUS


class CSVValidationReportService:

    def __init__(self, cli: CLI):
        self._cli = cli

    def display(self, result: CSVValidationResult) -> None:

        self._display_header()
        self._display_file_summary(result)
        self._cli.print_section_header("VALIDATION CHECKS")
        self._display_validation_checks(result)
        self._cli.print_section_header("PROVIDER INSTANCES")
        self._display_provider_instances(result)
        self._cli.print_section_header("RULE STATE COVERAGE")
        self._display_rule_coverage(result)

        self._display_issues(result.errors, VALIDATION_SEVERITY.ERROR)
        self._display_issues(result.warnings, VALIDATION_SEVERITY.WARNING)

        self._cli.print_section_header("VALIDATION RESULT")
        self._display_validation_result(result)

    def _display_header(self) -> None:
        self._cli.print_color(
            "====================================================", "green"
        )
        self._cli.print_color(
            "            STATE MAPPING CSV VALIDATION            ", "green"
        )
        self._cli.print_color(
            "====================================================", "green"
        )
        self._cli.print_info("")

    def _display_file_summary(self, result: CSVValidationResult) -> None:
        self._cli.print_key_value("Total Rows", result.total_rows)
        self._cli.print_key_value("Provider Instances", result.total_instances)
        self._cli.print_key_value("Attributed Rows", result.total_instances_rows)
        self._cli.print_key_value("Unattributed Rows", result.unattributed_rows)

    def _display_validation_checks(self, result: CSVValidationResult) -> None:
        for check in VALIDATION_CHECK:
            status = result.get_check_status(check)
            self._display_validation_status(check.value, status)

    def _display_provider_instances(self, result: CSVValidationResult) -> None:
        for provider_name, count in result.instance_counts.items():
            self._cli.print_key_value(provider_name, count)

    def _display_validation_result(self, result: CSVValidationResult) -> None:
        self._cli.print_key_value("Errors", len(result.errors))
        self._cli.print_key_value("Warnings", len(result.warnings))
        self._cli.print_key_value("Excluded Providers", len(result.excluded_providers))
        self._cli.print_key_value("Failed Providers", len(result.failed_providers))
        self._cli.print_info("")
        self._display_validation_status("Overall Validation", result.status)

    def _display_validation_status(self, label: str, status: VALIDATION_STATUS) -> None:

        styles = {
            VALIDATION_STATUS.PASSED: "green",
            VALIDATION_STATUS.PASSED_WITH_WARNINGS: "yellow",
            VALIDATION_STATUS.FAILED: "red",
            VALIDATION_STATUS.SKIPPED: "gray",
            VALIDATION_STATUS.INCOMPLETE: "orange",
            VALIDATION_STATUS.EXCLUDED: "gray",
        }

        style = styles.get(status, "green")
        self._cli.print_key_value_colored(label, status.value, style)

    def _display_rule_coverage(self, result: CSVValidationResult) -> None:
        provider_names = (
            set(result.rule_coverage)
            | result.excluded_providers
            | result.failed_providers
        )
        if not provider_names:
            if result.has_incomplete_coverage:
                self._cli.print_warn(
                    "Unable to complete rule state coverage. Incomplete Coverage"
                )
            else:
                self._cli.print_warn("Rule state coverage was not performed.")
            return
        provider_width = max(
            28,
            max((len(name) for name in provider_names), default=0) + 2,
        )
        header = (
            f"{'Provider':<{provider_width}}"
            f"{'Required':>10}"
            f"{'Covered':>9}"
            f"{'Missing':>9}"
            f"  Status"
        )
        self._cli.print_info(header)
        for provider_name in sorted(provider_names, key=str.casefold):
            if provider_name in result.failed_providers:
                status = VALIDATION_STATUS.INCOMPLETE
                required = covered = missing = "-"

            elif provider_name in result.excluded_providers:
                status = VALIDATION_STATUS.EXCLUDED
                required = covered = missing = "-"

            else:
                coverage = result.rule_coverage[provider_name]

                required = coverage.required_count
                covered = coverage.covered_count
                missing = coverage.missing_count

                status = (
                    VALIDATION_STATUS.PASSED
                    if coverage.is_complete
                    else VALIDATION_STATUS.FAILED
                )

            label = f"{provider_name:<{provider_width}}{required:>10}{covered:>9}{missing:>9}"
            self._display_validation_status(label, status)
        if result.rule_coverage:
            totals = f"{'Queried Provider Totals':<{provider_width}}{result.total_required_states:>10}{result.total_covered_states:>9}{result.total_missing_states:>9}"
            self._cli.print_info(totals)

    def _display_issues(
        self, issues: list[CSVValidationIssue], severity: VALIDATION_SEVERITY
    ) -> None:
        if not issues:
            return

        if severity == VALIDATION_SEVERITY.ERROR:
            title = "ERRORS"
            color = "red"
        else:
            title = "WARNINGS"
            color = "yellow"

        self._cli.print_section_header(f"{title} ({len(issues)})", color)
        if any(issue.check == VALIDATION_CHECK.POTENTIAL_TYPO for issue in issues):
            self._cli.print_warn(
                "Potential typos are suggestions only. Review the highlighted values for spelling, formatting, or copy & paste errors. Custom values may be intentional."
            )
        sorted_issues = sorted(
            issues,
            key=lambda issue: (issue.line_num is None, issue.line_num),
        )

        for issue in sorted_issues:
            self._display_issue(issue)

    def _display_issue(self, issue: CSVValidationIssue) -> None:
        details = []

        line_ref = self._format_issue_lines(issue)
        if line_ref is not None:
            details.append(line_ref)

        if issue.field_name is not None:
            details.append(issue.field_name)

        if issue.related_line_num is not None:
            details.append(f"Related line {issue.related_line_num}")

        self._cli.print_info(f"[{issue.check}]")
        if details:
            self._cli.print_info(" | ".join(details))
        self._cli.print_info(issue.message)
        self._cli.print_info("")

    def _format_issue_lines(self, issue: CSVValidationIssue) -> str | None:
        if len(issue.affected_lines) > 1:
            return "Lines " + ", ".join(str(line) for line in issue.affected_lines)
        elif issue.affected_lines:
            return f"Line {issue.affected_lines[0]}"
        elif issue.line_num is not None:
            return f"Line {issue.line_num}"
        else:
            return None
