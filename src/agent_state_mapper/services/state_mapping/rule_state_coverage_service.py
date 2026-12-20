from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...cli import CLI

from ...models.mapping import (
    CSVValidationResult,
    CSVValidationIssue,
    ProviderRuleCoverage,
)
from ...models.intra import StateResult
from ...enums import (
    VALIDATION_SEVERITY,
    VALIDATION_CHECK,
)


class RuleStateCoverageService:

    def __init__(self, cli: CLI):
        self._cli = cli

    def validate(
        self,
        rule_states: list[StateResult],
        result: CSVValidationResult,
    ) -> None:
        result.checks_run.add(VALIDATION_CHECK.RULE_STATE_COVERAGE)
        self._cli.print_status("Starting Validation of Rule State Coverage")
        for rule_state in rule_states:

            provider_name = rule_state.provider.name
            self._cli.print_status(f"Checking for coverage of {provider_name}.")
            required_states = set(rule_state.states)
            mapped_states = set(result.mapping_lookup.get(provider_name, {}))
            coverage = ProviderRuleCoverage(
                provider_name=provider_name,
                required_states=required_states,
                mapped_states=mapped_states,
            )
            result.rule_coverage[provider_name] = coverage
            if not coverage.is_complete:
                self._report_missing_states(coverage, result)
        self._cli.print_status("Completed Validation of Rule State Coverage")

    def _report_missing_states(
        self, coverage: ProviderRuleCoverage, result: CSVValidationResult
    ) -> None:
        pass
        for state in sorted(
            coverage.missing_states,
            key=lambda state: (state.state, state.aux),
        ):
            result.issues.append(
                CSVValidationIssue(
                    check=VALIDATION_CHECK.RULE_STATE_COVERAGE,
                    severity=VALIDATION_SEVERITY.ERROR,
                    message=(
                        f"{coverage.provider_name} is missing a required mapping "
                        f"for ProviderState={state.state!r}, AuxCode={state.aux!r}."
                    ),
                )
            )
