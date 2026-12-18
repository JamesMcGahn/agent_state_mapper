import pytest

from agent_state_mapper.enums import VALIDATION_CHECK as Check, VALIDATION_STATUS as Status
from agent_state_mapper.models.intra import State, StateResult
from agent_state_mapper.services.state_mapping import RuleStateCoverageService


@pytest.mark.parametrize(
    "row,covered",
    [
        ("East,Custom target,Ready,01,true", True),
        ("East,Custom target,Ready,01,Yes", True),
        ("East,,Ready,01,true", False),
        ("East,X,Ready,1,true", False),
        ("East,X,READY,01,true", False),
        ("East,X,Ready,,true", False),
        ("West,X,Ready,01,true", False),
        ("East,X,Ready", False),
    ],
)
def test_exact_rule_coverage_despite_local_errors(cli, providers, validate, row, covered):
    result = validate(row)
    local = result.issues.copy()
    required = State("Ready", "01")
    rules = StateResult(providers[0], [required, required])
    RuleStateCoverageService(cli).validate([rules], result)
    coverage = result.rule_coverage["East"]
    assert coverage.required_count == 1
    assert coverage.is_complete is covered
    assert result.issues[:len(local)] == local
    check = Check.RULE_STATE_COVERAGE
    assert result.get_check_status(check) == (Status.PASSED if covered else Status.FAILED)
    assert len(result.get_check_issues(check)) == int(not covered)


def test_missing_states_are_sorted_scoped_and_have_no_csv_line(cli, providers, validate):
    result = validate("East,X,Ready,,true", "West,A,Break,01,true")
    rules = [
        StateResult(providers[0], [State("Lunch", ""), State("Break", "01")]),
        StateResult(providers[1], []),
        StateResult(providers[2], [State("Ready", "")]),
    ]
    RuleStateCoverageService(cli).validate(rules, result)
    assert result.rule_coverage["West"].is_complete
    assert result.rule_coverage["West"].required_count == 0
    assert result.total_missing_states == 3
    assert all(i.line_num is None for i in result.errors)
    for issue, (name, state) in zip(
        result.errors, [("East", "Break"), ("East", "Lunch"), ("Chat", "Ready")],
        strict=True,
    ):
        assert name in issue.message and state in issue.message


def test_conflicting_and_duplicate_mappings_still_cover_required_pair(cli, providers, validate):
    result = validate("East,A,R,,true", "East,B,R,,true", "East,A,R,,false")
    rules = [StateResult(providers[0], [State("R", "")])]
    RuleStateCoverageService(cli).validate(rules, result)
    assert result.status == Status.FAILED
    assert result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.PASSED
    assert result.total_covered_states == 1


def test_missing_aux_codes_are_distinct_and_sorted(cli, providers, validate):
    result = validate("East,A,Ready,01,true")
    required = [State("Ready", aux) for aux in ("1", "01", "02", "", "02")]
    RuleStateCoverageService(cli).validate([StateResult(providers[0], required)], result)

    assert result.total_required_states == 4
    assert result.total_covered_states == 1
    assert result.total_missing_states == 3
    for issue, aux in zip(result.errors, ["", "02", "1"], strict=True):
        assert issue.check == Check.RULE_STATE_COVERAGE
        assert f"ProviderState='Ready', AuxCode={aux!r}" in issue.message
