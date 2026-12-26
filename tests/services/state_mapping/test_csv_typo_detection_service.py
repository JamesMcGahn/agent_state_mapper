"""Exercise the full CSV typo service using temporary files and synthetic V10 data."""

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from unittest.mock import Mock, patch

import pytest

from agent_state_mapper.enums import STATE_MAPPING_COLUMN as Column
from agent_state_mapper.enums import VALIDATION_CHECK as Check
from agent_state_mapper.enums import VALIDATION_SEVERITY as Severity
from agent_state_mapper.enums import VALIDATION_STATUS as Status
from agent_state_mapper.models.config import StateSettings
from agent_state_mapper.models.intra import State, StateResult
from agent_state_mapper.models.states import CommonStates, ProviderStates
from agent_state_mapper.services.file import CSVFileService
from agent_state_mapper.services.provider import ProviderResolver
from agent_state_mapper.services.state_mapping import (
    CSVTypoDetectionService,
    CSVValidationService,
    RuleStateCoverageService,
    TypoMatcher,
    TypoReferenceBuilder,
)

TYPO = Check.POTENTIAL_TYPO


@pytest.fixture
def matcher():
    return TypoMatcher()


@pytest.fixture
def detector(cli, matcher):
    config = ProviderStates(
        name="Demo",
        aliases=["test"],
        base_states=["AgentReady", "AgentBusy"],
        on_call_states=[],
        states={},
        state_aux_mappings={},
    )
    settings = StateSettings(CommonStates({}, {}, {}), [config])
    prompts = Mock()
    resolver = ProviderResolver(cli, prompts, lambda: settings)
    yield CSVTypoDetectionService(cli, TypoReferenceBuilder(resolver), matcher)
    prompts.prompt_user_for_provider_resolution.assert_not_called()


def test_reviewed_csv_to_grouped_warnings(cli, detector, providers, header, write_csv):
    path = write_csv(
        f"""{header}
East,Hoold,AgentRaedy,,false
West,Hoold,AgentBusy,,false
East,Ready,AgentBusy,Lunnch,false
Eaast,Ready,AgentReady,,false
East,Hoold,AgentRaedy,01,true"""
    )
    contents = path.read_bytes()
    result = CSVValidationService(cli).validate(CSVFileService(cli).read(path))
    rules = [StateResult(providers[0], [State("AgentBusy", "Lunch")])]
    RuleStateCoverageService(cli).validate(rules, result)
    previous = deepcopy(result)
    assert previous.total_missing_states == 1

    detector.validate(result, providers)

    assert path.read_bytes() == contents
    assert result.mapping_lookup == previous.mapping_lookup
    assert result.rule_coverage == previous.rule_coverage
    assert result.issues[: len(previous.issues)] == previous.issues
    assert result.checks_run == previous.checks_run | {TYPO}
    assert result.status == Status.FAILED
    assert result.get_check_status(TYPO) == Status.PASSED_WITH_WARNINGS
    warnings = result.get_check_issues(TYPO)
    assert len(warnings) == 4
    expected = {
        "IntradiemState": ("Hoold", "Hold", "Known V11 State", (2, 3, 6)),
        "ProviderState": (
            "AgentRaedy", "AgentReady", "Local Provider State Config File", (2, 6)
        ),
        "AuxCode": ("Lunnch", "Lunch", "V10 Rule State", (4,)),
        "ProviderInstanceName": ("Eaast", "East", "V10 Provider", (5,)),
    }
    assert {issue.field_name for issue in warnings} == set(expected)
    for issue in warnings:
        original, suggestion, source, lines = expected[issue.field_name]
        assert issue.severity == Severity.WARNING
        assert issue.affected_lines == lines
        assert issue.line_num == lines[0]
        assert f"Value: {original!r}" in issue.message
        assert f"Possible Match: {suggestion!r}" in issue.message
        assert f"Reference: {source}" in issue.message
        assert "%" not in issue.message
        if issue.field_name in {"ProviderState", "AuxCode"}:
            assert "Provider: East" in issue.message
        if issue.field_name == "AuxCode":
            assert "Provider State: AgentBusy" in issue.message


def test_clean_custom_state_and_empty_aux_are_allowed(detector, providers, validate):
    result = validate("East,Research Desk,AgentReady,,true")
    detector.validate(result, providers)
    assert result.get_check_status(TYPO) == Status.PASSED
    assert result.status == Status.PASSED
    assert result.issues == []


def test_grouping_runs_one_search_per_unique_lookup(detector, matcher, validate):
    result = validate(*["East,Hoold,Idle,,false"] * 1000)
    with patch.object(
        matcher, "find_prioritized_match", wraps=matcher.find_prioritized_match
    ) as search:
        detector.validate(result, [])
    assert search.call_count == 3
    assert {c.args[1] for c in search.call_args_list} == {
        Column.PROVIDER_INSTANCE_NAME,
        Column.INTRADIEM_STATE,
        Column.PROVIDER_STATE,
    }
    (warning,) = result.get_check_issues(TYPO)
    assert warning.affected_lines == tuple(range(2, 1002))
    assert result.get_check_issues(Check.DUPLICATE_MAPPING)


def test_scope_rule_states_and_aux_by_provider_and_state(
    cli, detector, providers, validate
):
    result = validate(
        "East,Ready,Idle,Lunnch,false",
        "West,Ready,Idle,Lunnch,false",
        "East,Ready,Busy,Lunnch,false",
        "East,Ready,Waitting,,false",
        "West,Ready,Waitting,,false",
    )
    rules = [StateResult(providers[0], [State("Idle", "Lunch"), State("Waiting", "")])]
    RuleStateCoverageService(cli).validate(rules, result)
    detector.validate(result, providers)
    assert {
        (i.field_name, i.affected_lines) for i in result.get_check_issues(TYPO)
    } == {("AuxCode", (2,)), ("ProviderState", (5,))}


def test_unknown_alias_keeps_name_without_borrowing_base_states(
    detector, providers, validate
):
    unknown = replace(providers[1], provider_type="unknown")
    result = validate(
        "East,Hold,AgentRaedy,,false",
        "West,Hold,AgentRaedy,,false",
        "Weest,Hold,Idle,,false",
    )
    detector.validate(result, [providers[0], unknown])
    assert {(i.field_name, i.line_num) for i in result.get_check_issues(TYPO)} == {
        ("ProviderState", 2),
        ("ProviderInstanceName", 4),
    }


@pytest.mark.parametrize("count, warn", [(5, False), (6, True)])
def test_custom_state_frequency_across_providers_without_v10(
    detector, validate, count, warn
):
    result = validate(
        "East,Customer Reserch,Idle,,false",
        "West,Customer Reserch,Idle,,false",
        *(f"West,Customer Research,Busy,{n},false" for n in range(count)),
    )
    detector.validate(result, [])
    issues = result.get_check_issues(TYPO)
    if warn:
        (issue,) = issues
        assert issue.affected_lines == (2, 3)
        assert "Possible Match: 'Customer Research'" in issue.message
        assert "Reference: CSV (6 occurrences)" in issue.message
        assert result.status == Status.PASSED_WITH_WARNINGS
    else:
        assert issues == []


def test_field_errors_do_not_hide_typos_or_include_unusable_rows(detector, validate):
    result = validate("East,Hoold,Idle,,Yes", "East,Hoold", "East,Hoold,,,false")
    errors = result.errors.copy()
    detector.validate(result, [])
    assert result.errors == errors
    (issue,) = result.get_check_issues(TYPO)
    assert issue.affected_lines == (2,)
    assert issue.field_name == "IntradiemState"


def test_reusing_service_does_not_share_provider_references(
    detector, validate, providers
):
    first = validate("Eaast,Hold,Idle,,false")
    second = validate("Eaast,Hold,Idle,,false")
    detector.validate(first, providers)
    detector.validate(second, [])
    assert first.get_check_status(TYPO) == Status.PASSED_WITH_WARNINGS
    assert second.get_check_status(TYPO) == Status.PASSED


@pytest.mark.parametrize(
    "column, provider",
    [
        (Column.PROVIDER_STATE, None),
        (Column.AUX_CODE, None),
        (Column.AUX_CODE, "East"),
        (Column.IS_ON_CALL_STATE, None),
    ],
)
def test_incomplete_or_unsupported_lookup_cannot_borrow_another_scope(
    detector, matcher, column, provider
):
    from agent_state_mapper.models.mapping import TypoLookupKey, TypoReferences

    key = TypoLookupKey(column, "Lunnch", provider)
    references = TypoReferences(rule_aux_codes={("East", "Idle"): {"Lunch"}})
    with patch.object(matcher, "find_prioritized_match") as search:
        assert detector._find_lookup_match(key, references) is None
        search.assert_not_called()


def test_large_csv_groups_repeated_values_across_10000_distinct_mappings(
    detector, matcher, validate, monkeypatch
):
    # Count searches instead of imposing a machine-dependent runtime limit.
    searches = Counter()
    find_match = matcher.find_prioritized_match

    def count_search(original, column, sources, csv_occurrences):
        searches[column] += 1
        return find_match(original, column, sources, csv_occurrences)

    monkeypatch.setattr(matcher, "find_prioritized_match", count_search)
    result = validate(*(
        f"Site{site:03},Hoold,Idle,{aux:03},false"
        for site in range(100)
        for aux in range(100)
    ))
    assert result.total_rows == 10_000
    assert not result.issues
    detector.validate(result, [])

    assert searches == {
        Column.INTRADIEM_STATE: 1,
        Column.PROVIDER_INSTANCE_NAME: 100,
        Column.PROVIDER_STATE: 100,
        Column.AUX_CODE: 10_000,
    }
    (issue,) = result.warnings
    assert issue.check == TYPO
    assert issue.affected_lines == tuple(range(2, 10_002))
    assert "Possible Match: 'Hold'" in issue.message


@pytest.mark.parametrize(
    "candidate_id, expected", [("01", True), ("1", False), ("02", False)]
)
def test_custom_csv_state_preserves_numeric_identifier(
    detector, validate, candidate_id, expected
):
    result = validate(
        "East,Trainning01,Idle,,false",
        *(f"East,Training{candidate_id},Busy,{n},false" for n in range(3)),
    )
    detector.validate(result, [])
    if expected:
        (issue,) = result.warnings
        assert issue.affected_lines == (2,)
        assert "Possible Match: 'Training01'" in issue.message
        assert "Reference: CSV (3 occurrences)" in issue.message
    else:
        assert not result.issues


def test_csv_provider_state_frequency_does_not_cross_instances(detector, validate):
    result = validate(
        "East,Hold,Reserching,01,false",
        "West,Hold,Reserching,01,false",
        *(f"East,Hold,Researching,{n},false" for n in range(3)),
        *(f"West,Hold,Researching,{n},false" for n in range(2)),
    )
    detector.validate(result, [])
    (issue,) = result.warnings
    assert issue.field_name == "ProviderState"
    assert issue.affected_lines == (2,)
    assert "Provider: East" in issue.message
    assert "Reference: CSV (3 occurrences)" in issue.message


def test_same_aux_typo_keeps_distinct_rule_suggestions_by_scope(
    cli, detector, providers, validate
):
    result = validate(
        "East,Hold,Idle,Team Test,false",
        "East,Hold,Busy,Team Test,false",
        "West,Hold,Idle,Team Test,false",
    )
    RuleStateCoverageService(cli).validate(
        [
            StateResult(
                providers[0], [State("Idle", "Team West"), State("Busy", "Team Best")]
            ),
            StateResult(providers[1], [State("Idle", "Team Rest")]),
        ],
        result,
    )
    detector.validate(result, providers)
    issues = result.get_check_issues(TYPO)
    expected = {
        (2,): ("East", "Idle", "Team West"),
        (3,): ("East", "Busy", "Team Best"),
        (4,): ("West", "Idle", "Team Rest"),
    }
    assert sorted(issue.affected_lines for issue in issues) == sorted(expected)
    for issue in issues:
        provider, state, suggestion = expected[issue.affected_lines]
        assert issue.field_name == "AuxCode"
        assert f"Provider: {provider}\nProvider State: {state}" in issue.message
        assert f"Possible Match: {suggestion!r}" in issue.message


def test_short_aux_identifiers_are_not_spelling_suggestions(
    cli, detector, providers, validate
):
    result = validate(
        "East,Hold,Idle,01,false",
        "East,Hold,Idle,A02,false",
        "East,Hold,Idle,ACW1,false",
        "East,Hold,Idle,Trainning01,false",
    )
    required = [State("Idle", aux) for aux in ("1", "B02", "AWC1", "Training01")]
    RuleStateCoverageService(cli).validate([StateResult(providers[0], required)], result)
    detector.validate(result, providers)
    assert result.total_missing_states == 4
    (issue,) = result.get_check_issues(TYPO)
    assert issue.affected_lines == (5,)
    assert "Possible Match: 'Training01'" in issue.message
