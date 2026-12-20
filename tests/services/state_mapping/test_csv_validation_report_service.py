import re

import pytest

from agent_state_mapper.cli import CLI
from agent_state_mapper.enums import VALIDATION_CHECK as Check, VALIDATION_SEVERITY as Severity
from agent_state_mapper.models.intra import State
from agent_state_mapper.models.mapping import CSVValidationIssue, CSVValidationResult, ProviderRuleCoverage
from agent_state_mapper.services.state_mapping import CSVValidationReportService


@pytest.fixture
def render(monkeypatch):
    # Keep the real CLI alignment and capture text before terminal styling.
    output = []

    def capture(message, *, end="\n", **kwargs):
        output.append(str(message) + end)

    monkeypatch.setattr("questionary.print", capture)

    def display(result):
        output.clear()
        CSVValidationReportService(CLI()).display(result)
        return "".join(output)

    return display


def test_clean_report_omits_empty_issue_sections(render, validate):
    name = "Northeast Customer Service Production 2"
    text = render(validate(f"{name},A,B,,true"))
    assert "ERRORS (" not in text and "WARNINGS (" not in text
    assert re.search(rf"{name} +1\n", text)
    assert re.search(r"Overall Validation +PASSED\n", text)


def test_report_orders_issues_with_context_and_separate_counts(render):
    result = CSVValidationResult(issues=[
        CSVValidationIssue(Check.RULE_STATE_COVERAGE, Severity.ERROR, "Missing pair"),
        CSVValidationIssue(Check.DUPLICATE_MAPPING, Severity.ERROR, "Repeated", 8, None, 2),
        CSVValidationIssue(Check.ON_CALL_STATE, Severity.ERROR, "Bad flag", 4, "IsOnCallState"),
        CSVValidationIssue(Check.CASE_DIFFERENCE, Severity.WARNING, "Case", 7, "ProviderState", 3),
    ])
    text = render(result)
    assert text.index("ERRORS (3)") < text.index("Bad flag") < text.index("Repeated")
    assert text.index("Repeated") < text.index("Missing pair") < text.index("WARNINGS (1)")
    assert "Line 4 | IsOnCallState" in text
    assert "Line 8 | Related line 2" in text
    assert "Line 7 | ProviderState | Related line 3" in text
    assert "Potential typos are suggestions only" not in text
    assert "Line None" not in text
    assert re.search(r"Overall Validation +FAILED", text)


def test_grouped_typo_report_shows_guidance_once_and_counts_groups(render):
    result = CSVValidationResult(
        checks_run={Check.POTENTIAL_TYPO, Check.CASE_DIFFERENCE},
        issues=[
            CSVValidationIssue(
                Check.POTENTIAL_TYPO, Severity.WARNING, "Single typo",
                line_num=7, field_name="ProviderState", affected_lines=(7,),
            ),
            CSVValidationIssue(Check.CASE_DIFFERENCE, Severity.WARNING, "Case", 4),
            CSVValidationIssue(
                Check.POTENTIAL_TYPO, Severity.WARNING,
                "Value: 'Hoold'\nPossible Match: 'Hold'\nReference: Known V11 State",
                line_num=2, field_name="IntradiemState", affected_lines=(2, 5, 8),
            ),
        ],
    )
    text = render(result)
    guidance = "Potential typos are suggestions only"
    assert text.count(guidance) == 1
    assert text.index("WARNINGS (3)") < text.index(guidance) < text.index("[Potential Typos]")
    assert text.count("[Potential Typos]") == 2
    assert "Lines 2, 5, 8 | IntradiemState\nValue: 'Hoold'" in text
    assert "Possible Match: 'Hold'\nReference: Known V11 State" in text
    assert "Line 7 | ProviderState" in text
    assert re.search(r"Potential Typos\s+PASSED WITH WARNINGS", text)
    assert re.search(r"Overall Validation\s+PASSED WITH WARNINGS", text)


def test_mixed_provider_table_keeps_successful_counts(render):
    ready = State("Ready", "")
    result = CSVValidationResult(
        excluded_providers={"Legacy"}, failed_providers={"Chat"},
        rule_coverage={
            "West": ProviderRuleCoverage("West", set(), set()),
            "East": ProviderRuleCoverage("East", {ready}, {ready}),
        },
    )
    text = render(result)
    for pattern in [
        r"Chat +- +- +- +INCOMPLETE", r"Legacy +- +- +- +EXCLUDED",
        r"West +0 +0 +0 +PASSED", r"East +1 +1 +0 +PASSED",
        r"Queried Provider Totals +1 +1 +0", r"Overall Validation +INCOMPLETE",
    ]:
        assert re.search(pattern, text)
    assert text.count("Queried Provider Totals") == 1
    assert re.search(r"Excluded Providers +1\n", text)
    assert re.search(r"Failed Providers +1\n", text)


def test_unknown_coverage_is_not_reported_as_zero(render):
    text = render(CSVValidationResult(failed_providers={"East"}))
    assert "Queried Provider Totals" not in text
    assert re.search(r"East +- +- +- +INCOMPLETE", text)


def test_bom_warning_has_its_own_heading_and_summary(render, validate, header):
    result = validate("East,A,Ready,,true", first_line="\ufeff" + header)
    text = render(result)
    assert "ERRORS (" not in text
    assert text.count("WARNINGS (1)") == 1
    assert (
        text.index("WARNINGS (1)")
        < text.index("[File Format]")
        < text.index("VALIDATION RESULT")
    )
    assert re.search(r"Errors +0\n", text)
    assert re.search(r"Warnings +1\n", text)
    assert re.search(r"Overall Validation +PASSED WITH WARNINGS\n", text)


def test_incomplete_coverage_without_provider_results(render):
    text = render(CSVValidationResult(coverage_incomplete=True))
    assert "Unable to complete rule state coverage" in text
    assert "Queried Provider Totals" not in text
    assert re.search(r"Overall Validation +INCOMPLETE\n", text)
