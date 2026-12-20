import pytest

from agent_state_mapper.enums import (
    VALIDATION_CHECK as Check,
    VALIDATION_SEVERITY as Severity,
    VALIDATION_STATUS as Status,
)
from agent_state_mapper.models.intra import State
from agent_state_mapper.models.mapping import (
    CSVValidationIssue,
    CSVValidationResult,
    ProviderRuleCoverage,
)


@pytest.mark.parametrize(
    "severity,incomplete,expected",
    [
        (None, False, Status.PASSED),
        (Severity.WARNING, False, Status.PASSED_WITH_WARNINGS),
        (Severity.ERROR, False, Status.FAILED),
        (None, True, Status.INCOMPLETE),
        (Severity.WARNING, True, Status.INCOMPLETE),
        (Severity.ERROR, True, Status.FAILED),
    ],
)
def test_status_priority_and_check_isolation(severity, incomplete, expected):
    check = Check.RULE_STATE_COVERAGE
    result = CSVValidationResult(coverage_incomplete=incomplete)
    result.checks_run.update({check, Check.HEADER})
    if severity:
        result.issues.append(CSVValidationIssue(check, severity, "test"))
    assert result.status == result.get_check_status(check) == expected
    assert result.is_valid is (expected in {Status.PASSED, Status.PASSED_WITH_WARNINGS})
    assert result.get_check_status(Check.HEADER) == Status.PASSED
    assert result.get_check_status(Check.ROW_STRUCTURE) == Status.SKIPPED


def test_results_do_not_share_mutable_state():
    first, second = CSVValidationResult(), CSVValidationResult()
    first.failed_providers.add("East")
    first.excluded_providers.add("West")
    first.instance_counts["East"] = 2
    first.mapping_lookup["East"] = {}
    first.rule_coverage["East"] = ProviderRuleCoverage("East", set(), set())
    first.checks_run.add(Check.HEADER)
    first.issues.append(CSVValidationIssue(Check.HEADER, Severity.WARNING, "test"))
    assert first.status == Status.INCOMPLETE
    assert not first.is_valid
    assert not second.failed_providers and not second.excluded_providers
    assert not second.mapping_lookup and not second.rule_coverage
    assert not second.issues and not second.checks_run and not second.instance_counts


def test_coverage_counts_pairs_per_provider_and_ignores_extra_states():
    ready = State("Ready", "")
    lunch = State("Break", "01")
    other = State("Break", "1")
    east = ProviderRuleCoverage("East", {ready, lunch}, {ready, other})
    west = ProviderRuleCoverage("West", {ready}, {ready, lunch})
    assert east.missing_states == {lunch}
    assert east.covered_states == {ready}
    assert not east.is_complete and west.is_complete
    result = CSVValidationResult(rule_coverage={"East": east, "West": west})
    assert result.total_required_states == 3
    assert result.total_covered_states == 2
    assert result.total_missing_states == 1
