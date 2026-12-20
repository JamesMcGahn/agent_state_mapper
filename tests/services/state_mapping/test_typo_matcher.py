"""Matching policy through the same public API used by the CSV validator."""

from collections import Counter

import pytest

from agent_state_mapper.enums import STATE_MAPPING_COLUMN as Column
from agent_state_mapper.enums import TYPO_REFERENCE as Source
from agent_state_mapper.services.state_mapping import TypoMatcher


@pytest.fixture
def matcher():
    return TypoMatcher()


@pytest.mark.parametrize(
    "original, candidate, expected",
    [
        ("Hoold", "Hold", True),
        ("Hlod", "Hold", True),
        (" Hlod ", "Hold", True),
        ("Held", "Hold", False),
        ("Hld", "Hold", False),
        ("AgentRaedy", "AgentReady", True),
        ("AgentReedy", "AgentReady", True),
        ("AgentRedy", "AgentReady", True),
        ("ABCD", "DBCA", False),
        ("ABCD", "BADC", False),
        ("ABCD", "AXYD", False),
        ("NotReady", "Not Ready", True),
        ("Not Ready", "Not_Ready", True),
        ("Hold-", "Hold_", True),
        (" HOLD ", "Hold", False),
        ("   ", "Hold", False),
        ("Hold", "", False),
        ("---", "___", False),
        ("Special Projects", "Hold", False),
    ],
)
def test_spelling_and_formatting_rules(matcher, original, candidate, expected):
    match = matcher.find_prioritized_match(
        original, Column.INTRADIEM_STATE, [(Source.V11_STATE, {candidate})], Counter()
    )
    assert (match is not None) is expected
    if match:
        assert match.original_value == original
        assert match.suggested_value == candidate
        assert match.source == Source.V11_STATE
        assert match.occurrences is None
        assert 0 <= match.similarity <= 1


@pytest.mark.parametrize(
    "column, source",
    [
        (Column.PROVIDER_INSTANCE_NAME, Source.V10_PROVIDER),
        (Column.INTRADIEM_STATE, Source.V11_STATE),
        (Column.AUX_CODE, Source.V10_RULE_STATE),
    ],
)
@pytest.mark.parametrize(
    "original, candidate, expected",
    [
        ("Trainning01", "Training01", True),
        ("Braek01", "Break01", True),
        ("Hold-01", "Hold_01", True),
        ("01Training", "Training01", True),
        ("Training1", "Training01", False),
        ("Training01", "Training02", False),
        ("Training", "Training01", False),
        ("Site1 Node2", "Site2 Node1", False),
        ("East01 East01", "East01 East", False),
        ("A---01", "A___01", False),
        ("01", "02", False),
    ],
)
def test_numeric_identifier_rules(
    matcher, column, source, original, candidate, expected
):
    match = matcher.find_prioritized_match(
        original, column, [(source, {candidate})], Counter()
    )
    assert (match is not None) is expected


@pytest.mark.parametrize(
    "rule_states, config_states, expected",
    [
        ({"Team East"}, {"Team West"}, Source.V10_RULE_STATE),
        ({"Busy"}, {"Team East"}, Source.PROVIDER_CONFIG),
        ({"Busy"}, {"Idle"}, Source.CSV),
        ({"Team East"}, {" TEAM TEST "}, None),
        ({"Team East", "Team West"}, {"Team East"}, None),
        (set(), {"Team East", "Team West"}, None),
    ],
)
def test_source_priority_and_ambiguity(matcher, rule_states, config_states, expected):
    result = matcher.find_prioritized_match(
        "Team Test",
        Column.PROVIDER_STATE,
        [(Source.V10_RULE_STATE, rule_states), (Source.PROVIDER_CONFIG, config_states)],
        Counter({"Team Test": 1, "Team West": 10}),
    )
    if expected is None:
        assert result is None
    else:
        assert result.source == expected
        assert result.suggested_value == (
            "Team West" if expected == Source.CSV else "Team East"
        )


def test_case_variants_do_not_create_a_false_tie(matcher):
    match = matcher.find_prioritized_match(
        "Hoold",
        Column.INTRADIEM_STATE,
        [(Source.V11_STATE, {"Hold", "HOLD"})],
        Counter(),
    )
    assert match.suggested_value.casefold() == "hold"


@pytest.mark.parametrize(
    "candidates, expected",
    [
        ({"Training", "Traininggg"}, None),  # scores differ by less than five points
        ({"Trainin", "Training"}, "Training"),
    ],
)
def test_runner_up_must_be_sufficiently_far_behind(matcher, candidates, expected):
    result = matcher.find_prioritized_match(
        "Trainingg",
        Column.PROVIDER_STATE,
        [(Source.PROVIDER_CONFIG, candidates)],
        Counter(),
    )
    assert (result.suggested_value if result else None) == expected


def test_default_state_protected_from_frequent_csv_typo(matcher):
    result = matcher.find_prioritized_match(
        " hold ",
        Column.INTRADIEM_STATE,
        [(Source.V11_STATE, {"Hold"})],
        Counter({" hold ": 1, "Hoold": 20}),
    )
    assert result is None


@pytest.mark.parametrize(
    "original_count, candidate_count, expected",
    [
        (1, 2, False),
        (1, 3, True),
        (2, 5, False),
        (2, 6, True),
        (4, 4, False),
    ],
)
def test_csv_fallback_without_authoritative_sources(
    matcher, original_count, candidate_count, expected
):
    counter = Counter({"Avyaa": original_count, "Avaya": candidate_count})
    match = matcher.find_prioritized_match(
        "Avyaa", Column.PROVIDER_INSTANCE_NAME, [], counter
    )
    assert (match is not None) is expected
    if match:
        assert match.source == Source.CSV
        assert match.occurrences == candidate_count


def test_ambiguous_csv_suggestions_are_suppressed(matcher):
    counts = Counter({"Team Test": 1, "Team East": 20, "Team West": 4})
    assert (
        matcher.find_prioritized_match("Team Test", Column.PROVIDER_STATE, [], counts)
        is None
    )


def test_three_equally_similar_rule_states_suppress_csv_fallback(matcher):
    result = matcher.find_prioritized_match(
        "Team Test",
        Column.PROVIDER_STATE,
        [(Source.V10_RULE_STATE, {"Team Best", "Team Rest", "Team West"})],
        Counter({"Team Test": 1, "Team West": 10}),
    )
    assert result is None


def test_on_call_values_are_left_to_boolean_validation(matcher):
    assert (
        matcher.find_prioritized_match(
            "Ture", Column.IS_ON_CALL_STATE, [], Counter({"Ture": 1, "True": 8})
        )
        is None
    )


@pytest.mark.parametrize("original, candidate", [(" HOLD ", "Hold"), ("---", "___")])
def test_separator_exception_requires_distinct_values_with_content(
    matcher, original, candidate
):
    assert not matcher._is_separator_difference(original, candidate)


def test_normalized_exact_match_is_never_a_typo_or_ambiguous(matcher):
    assert not matcher._is_eligible_candidate(" HOLD ", "Hold", Column.INTRADIEM_STATE)
    result = matcher._find_best_match(
        " HOLD ", {"Hold", "Holds"}, Column.INTRADIEM_STATE, Source.V11_STATE
    )
    assert result.match is None
    assert not result.is_ambiguous


def test_non_string_input_is_rejected_before_scoring(matcher):
    with pytest.raises(TypeError):
        matcher._normalize_value(None)
