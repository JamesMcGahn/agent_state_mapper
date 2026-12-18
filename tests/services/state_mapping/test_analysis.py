from datetime import datetime
from unittest.mock import Mock

import pytest

from agent_state_mapper.enums import (
    MAPPING_SOURCE,
    PROVIDER_MATCH_BY,
    STATE_SOURCE,
    V11_STATE,
)
from agent_state_mapper.errors import UnresolvedProviderError
from agent_state_mapper.models.config import StateSettings
from agent_state_mapper.models.elk import StatesResult
from agent_state_mapper.models.intra import State, StateResult
from agent_state_mapper.models.states import (
    CommonStates,
    ProviderAnalysis,
    ProviderStates,
)
from agent_state_mapper.services.provider import ProviderResolver
from agent_state_mapper.services.state_mapping import StateMappingAnalyzer


def observed(*states):
    return StatesResult(datetime(2025, 1, 1), datetime(2025, 1, 2), list(states))


@pytest.mark.parametrize(
    "matched, runner_up, expected",
    [
        (17, 0, PROVIDER_MATCH_BY.STATES),  # 85 percent qualifies
        (16, 0, PROVIDER_MATCH_BY.MANUAL),
        (20, 18, PROVIDER_MATCH_BY.MANUAL),  # ten points apart
        (20, 17, PROVIDER_MATCH_BY.STATES),
        (20, 20, PROVIDER_MATCH_BY.MANUAL),
    ],
)
def test_resolution_uses_distinct_state_names_and_margin(
    cli, providers, matched, runner_up, expected
):
    names = [f"State{i}" for i in range(20)]
    states = observed(*(State(name, "") for name in names), State("State0", "01"))
    configs = [
        ProviderStates("Other", [], names[:runner_up], [], {}, {}),
        ProviderStates("Best", [], names[:matched], [], {}, {}),
    ]
    prompts = Mock()
    prompts.prompt_user_for_provider_resolution.return_value = "Other"
    resolver = ProviderResolver(
        cli, prompts, lambda: StateSettings(CommonStates({}, {}, {}), configs)
    )
    result = resolver.resolve(providers[0], states)
    assert result.matched_by == expected
    if expected == PROVIDER_MATCH_BY.MANUAL:
        assert result.config.name == "Other"
        prompts.prompt_user_for_provider_resolution.assert_called_once()
    else:
        prompts.prompt_user_for_provider_resolution.assert_not_called()
        assert result.config.name == "Best"
        assert result.match_percentage == matched * 5
        assert result.unexpected_states == set(names[matched:])


def test_no_observations_or_manual_match(cli, providers):
    prompts = Mock()
    prompts.prompt_user_for_provider_resolution.return_value = None
    settings = StateSettings(CommonStates({}, {}, {}))
    with pytest.raises(UnresolvedProviderError):
        ProviderResolver(cli, prompts, lambda: settings).resolve(
            providers[0], observed()
        )


@pytest.fixture
def analysis(cli, providers):
    provider = providers[0]
    config = ProviderStates(
        "Sample",
        ["test"],
        ["Idle", "Busy"],
        ["Busy"],
        {"Idle": "Ready", "Busy": "Talk"},
        {("Idle", "01"): "Lunch", ("Idle", "02"): "Meeting", ("Idle", "03"): "Break"},
    )
    common = CommonStates(
        {"legacy": "Training"},
        {"01": "Break", "02": "Break", "04": "Lunch"},
        {"lunch": "Lunch", "break": "Break", "bad": "unknown", " ": "Talk"},
    )
    settings = StateSettings(common, [config])
    states = observed(State("Idle", "01"), State("Idle", "02"), State("Idle", "04"))
    resolution = ProviderResolver(cli, Mock(), lambda: settings).resolve(
        provider, states
    )
    assert resolution.matched_by == PROVIDER_MATCH_BY.ALIAS
    data = ProviderAnalysis(
        provider=provider,
        intra_call_provider=StateResult(
            providers[1],
            [
                State("Idle", "01", "legacy"),
                State("Absent", "00", "legacy"),
            ],
        ),
        observed_states=states,
        resolution=resolution,
        rule_states=StateResult(provider, [State("Idle", "02"), State("Idle", "04")]),
        db_states=["Idle", "Busy", "Unrecognized"],
    )
    return StateMappingAnalyzer(cli, lambda: settings), data


def test_mapping_precedence_and_source_attribution(analysis):
    analyzer, data = analysis
    mappings = analyzer.analyze(data).mappings
    rows = {row.state: row for row in mappings}
    assert len(rows) == len(mappings)
    assert State("Absent", "00") not in rows
    assert rows[State("Idle", "01")].target == "Training"
    assert rows[State("Idle", "01")].source == STATE_SOURCE.INTRA_CALL
    assert rows[State("Idle", "02")].target == "Meeting"
    assert rows[State("Idle", "02")].source == STATE_SOURCE.ELK
    assert rows[State("Idle", "03")].source == STATE_SOURCE.CONFIG_FILE
    assert rows[State("Idle", "04")].target == "Lunch"
    assert rows[State("Busy", "")].is_on_call
    assert rows[State("Unrecognized", "")].needs_review


@pytest.mark.parametrize(
    "aux, target, review",
    [
        ("Team LUNCH!", "Lunch", False),
        ("lunchtime", "Ready", True),
        ("Lunch / Break", "Ready", True),
        ("bad", "Ready", True),
    ],
)
def test_keyword_boundaries_conflicts_and_fallback(analysis, aux, target, review):
    analyzer, data = analysis
    state = State("Idle", aux)
    data.observed_states = observed(state)
    (row,) = [row for row in analyzer.analyze(data).mappings if row.state == state]
    assert row.target == target
    assert row.needs_review is review
    if not review:
        assert row.mapping_source == MAPPING_SOURCE.COMMON_KEYWORD_MATCH


def test_analysis_clears_previous_results(analysis):
    analyzer, data = analysis
    analyzer.analyze(data)
    data.intra_call_provider = None
    data.observed_states = observed(State("Unknown", "09"))
    data.db_states = []
    rows = {row.state: row for row in analyzer.analyze(data).mappings}
    assert State("Busy", "") not in rows
    assert rows[State("Idle", "01")].target == "Lunch"
    assert rows[State("Unknown", "09")].target == V11_STATE.NOT_MAPPED
    assert rows[State("Unknown", "09")].needs_review


def test_unresolved_provider_cannot_be_analyzed(analysis):
    analyzer, data = analysis
    data.resolution = None
    with pytest.raises(UnresolvedProviderError):
        analyzer.analyze(data)


def test_manual_resolution_uses_selected_provider_and_reports_unexpected_states(cli, providers):
    from agent_state_mapper.prompts import Prompts

    configs = [
        ProviderStates(name, [], ["Ready"], [], {}, {}) for name in ("First", "Second")
    ]
    cli.select.return_value = "Second"
    settings = StateSettings(CommonStates({}, {}, {}), configs)
    resolver = ProviderResolver(cli, Prompts(cli), lambda: settings)
    result = resolver.resolve(providers[0], observed(State("Unknown", "")))
    assert result.matched_by == PROVIDER_MATCH_BY.MANUAL
    assert result.config is configs[1]
    assert result.unexpected_states == {"Unknown"}
    assert [c.title for c in cli.select.call_args.args[1]] == [
        "First", "Second", "None of the above"
    ]


def test_cancel_manual_resolution_stops_analysis(cli, providers):
    from agent_state_mapper.prompts import Prompts

    cli.select.return_value = None
    settings = StateSettings(CommonStates({}, {}, {}))
    resolver = ProviderResolver(cli, Prompts(cli), lambda: settings)
    with pytest.raises(KeyboardInterrupt):
        resolver.resolve(providers[0], observed())


@pytest.mark.parametrize("intra", [True, False])
def test_missing_state_settings_cannot_produce_partial_mapping(cli, analysis, intra):
    _, data = analysis
    if not intra:
        data.intra_call_provider = None
    with pytest.raises(RuntimeError, match="State Settings"):
        StateMappingAnalyzer(cli, lambda: None).analyze(data)


def test_repeated_intra_call_pair_keeps_first_mapping(analysis):
    analyzer, data = analysis
    data.intra_call_provider.states.append(State("Idle", "01", "unknown"))
    mappings = analyzer.analyze(data).mappings
    (match,) = [row for row in mappings if row.state == State("Idle", "01")]
    assert match.target == "Training"
    assert match.source == STATE_SOURCE.INTRA_CALL


def test_ambiguous_matches_without_manual_choice_remain_unresolved(cli, providers):
    configs = [ProviderStates(name, [], ["Ready"], [], {}, {}) for name in ("A", "B")]
    settings = StateSettings(CommonStates({}, {}, {}), configs)
    prompts = Mock()
    prompts.prompt_user_for_provider_resolution.return_value = None
    resolver = ProviderResolver(cli, prompts, lambda: settings)
    with pytest.raises(UnresolvedProviderError):
        resolver.resolve(providers[0], observed(State("Ready", "")))
    prompts.prompt_user_for_provider_resolution.assert_called_once_with(configs)
