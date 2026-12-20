"""Exercise the CSV menu branch without interactive input or live tenant access."""

import re
from unittest.mock import Mock, call

import pytest

from agent_state_mapper.app import App
from agent_state_mapper.enums import VALIDATION_CHECK as Check
from agent_state_mapper.enums import VALIDATION_STATUS as Status
from agent_state_mapper.enums.menus import MAIN_RUN_MENU, V10_RUN_MENU
from agent_state_mapper.errors import ConfigError, TenantSelectionError
from agent_state_mapper.errors.db import DBConnectionError, DBQueryError
from agent_state_mapper.models.config import StateSettings
from agent_state_mapper.models.intra import State, StateResult
from agent_state_mapper.models.provider import ProviderResult
from agent_state_mapper.models.states import CommonStates

ROW = "East,Available,Ready,01,true"


@pytest.fixture
def app(providers, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    application = App()
    # App constructs the workflow and binds its dependencies before the menu runs.
    application._config_service.load_v10_settings = Mock()
    application._config_service.load_state_configs = Mock()
    application._state_config.state_settings = StateSettings(CommonStates({}, {}, {}))
    application.prompts.welcome_v10_menu = Mock(
        side_effect=[
            V10_RUN_MENU.VALIDATE_STATE_MAPPING_CSV,
            V10_RUN_MENU.RETURN_TO_MAIN,
        ]
    )
    application._v10_tenant_selection_flow = Mock()
    application._v10_tenant_selection_flow.run.return_value.tenant.name = "North"
    service = application._provider_service
    service.fetch_state_providers = Mock()
    service.fetch_state_rule_usage = Mock()
    service.fetch_state_providers.return_value = ProviderResult(
        providers[:2], providers[2:], None
    )
    service.fetch_state_rule_usage.side_effect = lambda tenant, provider: StateResult(
        provider, []
    )
    monkeypatch.setattr(
        application.cli,
        "checkbox",
        Mock(
            side_effect=lambda prompt, choices: [c.value for c in choices if c.checked]
        ),
    )
    monkeypatch.setattr(application.cli, "select", Mock(return_value=False))
    monkeypatch.setattr(application.cli, "path_input", Mock())
    monkeypatch.setattr("questionary.print", Mock())
    report = application._csv_validation_report_service
    report.display = Mock(wraps=report.display)
    typo = application._csv_typo_detection_service
    typo.validate = Mock(wraps=typo.validate)
    application.cli.print_warn = Mock(wraps=application.cli.print_warn)
    try:
        yield application
    finally:
        application._http_session.close()


@pytest.fixture
def run(app, write_csv, header):
    def execute(contents=None):
        path = write_csv(contents if contents is not None else header + "\n" + ROW)
        original = path.read_bytes()
        app.cli.path_input.return_value = f'"{path}"'
        app.run_choice(MAIN_RUN_MENU.BEFORE_MIGRATION)
        app._config_service.load_v10_settings.assert_called_once_with()
        app._config_service.load_state_configs.assert_called_once_with()
        display = app._csv_validation_report_service.display
        display.assert_called_once()
        assert path.read_bytes() == original
        return display.call_args.args[0]

    return execute


def test_prompt_retries_bad_paths_and_expands_home(
    app, tmp_path, monkeypatch, write_csv
):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    wrong = tmp_path / "review.xlsx"
    wrong.touch()
    path = write_csv("test")
    app.cli.path_input.side_effect = [
        "",
        "missing.csv",
        str(wrong),
        f'  "~/{path.name}"  ',
    ]
    assert app.prompts.prompt_user_for_csv_file() == path
    assert app.cli.path_input.call_count == 4


def test_csv_path_cancellation_stops_before_provider_queries(app):
    app.cli.path_input.return_value = None
    with pytest.raises(KeyboardInterrupt):
        app.run_choice(MAIN_RUN_MENU.BEFORE_MIGRATION)
    app._provider_service.fetch_state_providers.assert_not_called()
    app._csv_typo_detection_service.validate.assert_not_called()


@pytest.mark.parametrize(
    "contents",
    [
        b"",
        b"bad header\nEast,A,B,,true",
        b"\xff\xfe",
        b"PK\x03\x04binary",
        bytes.fromhex("d0cf11e0a1b11ae1"),
    ],
)
def test_invalid_files_skip_both_checks_and_report_failure(app, run, contents):
    result = run(contents)
    assert result.status == Status.FAILED
    assert result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.SKIPPED
    app._provider_service.fetch_state_providers.assert_not_called()
    app._csv_typo_detection_service.validate.assert_not_called()
    assert result.get_check_status(Check.POTENTIAL_TYPO) == Status.SKIPPED
    if contents.startswith((b"PK", b"\xd0")):
        assert "workbook" in result.errors[0].message.lower()


def test_header_only_file_skips_coverage(app, header, run):
    result = run(header + "\n")
    assert result.get_check_status(Check.FILE_FORMAT) == Status.FAILED
    app._provider_service.fetch_state_providers.assert_not_called()
    app._csv_typo_detection_service.validate.assert_not_called()


@pytest.mark.parametrize(
    "error, message",
    [
        (PermissionError(), "Permission denied"),
        (FileNotFoundError(), "Cannot find CSV"),
        (OSError("read error"), "read error"),
    ],
)
def test_read_failures_still_generate_summary(app, run, error, message):
    app._csv_file_service.read = Mock(side_effect=error)
    result = run()
    assert [issue.check for issue in result.errors] == [Check.FILE_FORMAT]
    assert message in result.errors[0].message
    app._provider_service.fetch_state_providers.assert_not_called()
    app._csv_typo_detection_service.validate.assert_not_called()


def test_default_selection_includes_acd_and_chat(app, providers, run):
    result = run()
    app._v10_tenant_selection_flow.run.assert_called_once_with()
    tenant = app._v10_tenant_selection_flow.run.return_value
    app._provider_service.fetch_state_providers.assert_called_once_with(
        tenant_selection=tenant
    )
    assert result.get_check_status(Check.POTENTIAL_TYPO) == Status.PASSED
    assert app._provider_service.fetch_state_rule_usage.call_args_list == [
        call(tenant, provider) for provider in providers
    ]
    assert result.status == Status.PASSED
    assert set(result.rule_coverage) == {"East", "West", "Chat"}
    assert not result.excluded_providers


@pytest.mark.parametrize("rows", ["East,A,B,,Yes", "East,X", ROW + "\n" + ROW])
def test_local_errors_do_not_hide_missing_rules(app, run, header, rows):
    app._provider_service.fetch_state_rule_usage.side_effect = lambda tenant, p: (
        StateResult(p, [State("Missing", "02")] if p.name == "West" else [])
    )
    result = run(header + "\n" + rows)
    assert result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.FAILED
    assert result.total_missing_states == 1
    assert any(issue.check != Check.RULE_STATE_COVERAGE for issue in result.errors)


@pytest.mark.parametrize("cancel", [True, False])
def test_cancel_vs_explicitly_exclude_everyone(app, run, cancel):
    app.cli.checkbox.side_effect = None
    app.cli.checkbox.return_value = None if cancel else []
    result = run()
    assert result.status == Status.INCOMPLETE and not result.is_valid
    assert result.get_check_status(Check.POTENTIAL_TYPO) == Status.PASSED
    assert result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.SKIPPED
    assert result.excluded_providers == (set() if cancel else {"East", "West", "Chat"})
    app._provider_service.fetch_state_rule_usage.assert_not_called()


def test_only_selected_providers_queried(app, providers, run):
    app.cli.checkbox.side_effect = lambda prompt, choices: [choices[0].value]
    result = run()
    app._provider_service.fetch_state_rule_usage.assert_called_once_with(
        app._v10_tenant_selection_flow.run.return_value, providers[0]
    )
    assert result.excluded_providers == {"West", "Chat"}
    assert result.status == Status.PASSED


@pytest.mark.parametrize("loader", ["load_v10_settings", "load_state_configs"])
def test_configuration_error_stops_before_csv_menu(app, loader):
    getattr(app._config_service, loader).side_effect = ConfigError("bad config")
    app.run_choice(MAIN_RUN_MENU.BEFORE_MIGRATION)
    app._v10_tenant_selection_flow.run.assert_not_called()
    app.cli.path_input.assert_not_called()
    app._provider_service.fetch_state_providers.assert_not_called()
    app._csv_validation_report_service.display.assert_not_called()


@pytest.mark.parametrize(
    "error", [None, DBQueryError("query"), DBConnectionError("offline")]
)
def test_unavailable_providers_keep_local_typo_detection(app, run, header, error):
    fetch = app._provider_service.fetch_state_providers
    fetch.return_value = ProviderResult([], [], None)
    fetch.side_effect = error
    result = run(header + "\nEast,Hoold,Idle,,true")
    assert result.coverage_incomplete
    assert result.status == Status.INCOMPLETE
    assert result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.SKIPPED
    (issue,) = result.get_check_issues(Check.POTENTIAL_TYPO)
    assert "Possible Match: 'Hold'" in issue.message
    app.cli.checkbox.assert_not_called()
    app._provider_service.fetch_state_rule_usage.assert_not_called()
    warnings = [c.args[0].lower() for c in app.cli.print_warn.call_args_list]
    assert any("provider" in message for message in warnings)
    assert not any("header" in message for message in warnings)


@pytest.mark.parametrize(
    "error",
    [DBConnectionError(), DBQueryError("query"), TenantSelectionError("cancel")],
)
def test_retry_tenant_selection(app, run, error):
    tenant = Mock()
    tenant.tenant.name = "North"
    app._v10_tenant_selection_flow.run.side_effect = [error, tenant]
    assert run().status == Status.PASSED
    assert app._v10_tenant_selection_flow.run.call_count == 2
    app._provider_service.fetch_state_providers.assert_called_once_with(
        tenant_selection=tenant
    )


@pytest.mark.parametrize("missing", [False, True])
def test_partial_failure_keeps_previous_and_later_results(app, run, header, missing):
    def fetch(tenant, provider):
        if provider.name == "West":
            raise DBQueryError("West unavailable")
        required = [State("Break", "02")] if missing and provider.name == "Chat" else []
        return StateResult(provider, required)

    app._provider_service.fetch_state_rule_usage.side_effect = fetch
    result = run("\ufeff" + header + "\n" + ROW)
    assert set(result.rule_coverage) == {"East", "Chat"}
    assert result.failed_providers == {"West"}
    assert result.get_check_status(Check.FILE_FORMAT) == Status.PASSED_WITH_WARNINGS
    assert result.get_check_status(Check.HEADER) == Status.PASSED
    expected = Status.FAILED if missing else Status.INCOMPLETE
    assert (
        result.status == result.get_check_status(Check.RULE_STATE_COVERAGE) == expected
    )
    assert not result.is_valid


def test_all_rule_queries_fail(app, run):
    app._provider_service.fetch_state_rule_usage.side_effect = DBConnectionError()
    result = run()
    assert result.failed_providers == {"East", "West", "Chat"}
    assert not result.rule_coverage
    assert (
        result.status
        == result.get_check_status(Check.RULE_STATE_COVERAGE)
        == Status.INCOMPLETE
    )


def test_query_failure_does_not_mask_local_errors_or_count_excluded_providers(
    app, run, header
):
    app.cli.checkbox.side_effect = lambda prompt, choices: [choices[1].value]
    app._provider_service.fetch_state_rule_usage.side_effect = DBQueryError("offline")
    result = run(header + "\nEast,A,Ready,,Yes")
    assert result.status == Status.FAILED
    assert result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.INCOMPLETE
    assert [issue.check for issue in result.errors] == [Check.ON_CALL_STATE]
    assert result.excluded_providers == {"East", "Chat"}
    assert result.failed_providers == {"West"}
    assert not result.rule_coverage


def test_invalid_utf8_after_valid_rows_does_not_produce_partial_coverage(
    app, run, header
):
    result = run((header + "\n" + (ROW + "\n") * 400).encode() + b"\xff")
    assert result.status == Status.FAILED
    (issue,) = result.errors
    assert issue.check == Check.FILE_FORMAT
    assert "UTF-8" in issue.message
    assert not result.mapping_lookup
    app._provider_service.fetch_state_providers.assert_not_called()


def test_rule_data_reaches_typo_detection_before_single_report(app, run, header):
    app.cli.checkbox.side_effect = lambda prompt, choices: [choices[0].value]
    app._provider_service.fetch_state_rule_usage.side_effect = lambda tenant, provider: (
        StateResult(provider, [State("Idle", "Lunch")])
    )
    result = run(header + "\nEast,Hoold,Idle,Lunnch,Yes\nWeest,Hoold,Busy,,false")
    assert result.status == Status.FAILED
    assert result.total_missing_states == 1
    assert result.get_check_status(Check.ON_CALL_STATE) == Status.FAILED
    assert result.excluded_providers == {"West", "Chat"}
    app._csv_typo_detection_service.validate.assert_called_once()
    app._provider_service.fetch_state_providers.assert_called_once()
    issues = result.get_check_issues(Check.POTENTIAL_TYPO)
    assert len(issues) == 3
    by_field = {issue.field_name: issue for issue in issues}
    assert by_field["IntradiemState"].affected_lines == (2, 3)
    assert "Possible Match: 'Lunch'" in by_field["AuxCode"].message
    assert "Possible Match: 'West'" in by_field["ProviderInstanceName"].message
    assert "V10 Rule State" in by_field["AuxCode"].message


def test_tenant_change_reuses_configuration_and_isolates_reports(
    app, write_csv, header, tmp_path
):
    first, second = Mock(), Mock()
    first.tenant.name, second.tenant.name = "North", "South"
    app._v10_tenant_selection_flow.run.side_effect = [first, second]
    app.prompts.welcome_v10_menu.side_effect = [
        V10_RUN_MENU.VALIDATE_STATE_MAPPING_CSV,
        V10_RUN_MENU.CHANGE_TENANT,
        V10_RUN_MENU.VALIDATE_STATE_MAPPING_CSV,
        V10_RUN_MENU.RETURN_TO_MAIN,
    ]
    app.cli.path_input.return_value = str(write_csv(header + "\nEast,Hoold,Idle,,true"))
    app.run_choice(MAIN_RUN_MENU.BEFORE_MIGRATION)
    app._config_service.load_state_configs.assert_called_once()
    assert app._provider_service.fetch_state_providers.call_args_list == [
        call(tenant_selection=first),
        call(tenant_selection=second),
    ]
    assert app._csv_typo_detection_service.validate.call_count == 2
    reports = app._csv_validation_report_service.display.call_args_list
    assert len(reports) == 2
    paths = sorted((tmp_path / "reports").rglob("*.txt"))
    assert [path.parent.name for path in paths] == ["North", "South"]
    for path in paths:
        assert path.read_text(encoding="utf-8").count("STATE MAPPING CSV VALIDATION") == 1
    assert reports[0].args[0] is not reports[1].args[0]
    assert all(
        len(c.args[0].get_check_issues(Check.POTENTIAL_TYPO)) == 1 for c in reports
    )


@pytest.fixture
def report_output(app, monkeypatch):
    output = []
    monkeypatch.setattr(
        "questionary.print", lambda message, **kwargs: output.append(str(message))
    )
    return output


def test_provider_outage_keeps_csv_frequency_and_v11_warnings_in_report(
    app, run, header, report_output
):
    app._provider_service.fetch_state_providers.side_effect = DBConnectionError()
    result = run("\r\n".join([
        header,
        'East,"Customer, Reserch",Idle,01,false',
        "East,Hoold,Idle,02,false",
        "West,Hoold,Busy,01,true",
        *(f'West,"Customer, Research",Busy,{n},true' for n in range(3)),
    ]))
    assert result.status == Status.INCOMPLETE
    app._provider_service.fetch_state_rule_usage.assert_not_called()
    app.cli.checkbox.assert_not_called()
    text = "\n".join(report_output)
    assert "WARNINGS (6)" in text
    assert text.count("[Row Structure]") == 4
    assert text.count("[Potential Typos]") == 2
    assert text.count("Potential typos are suggestions only") == 1
    assert "Line 2 | IntradiemState" in text
    assert "Value: 'Customer, Reserch'" in text
    assert "Possible Match: 'Customer, Research'\nReference: CSV (3 occurrences)" in text
    assert "Lines 3, 4 | IntradiemState" in text
    assert "Possible Match: 'Hold'\nReference: Known V11 State" in text
    assert "%" not in text.split("WARNINGS (6)", 1)[1]


def test_partial_query_failure_preserves_scoped_suggestions_in_failed_report(
    app, run, header, report_output
):

    def fetch(tenant, provider):
        if provider.name == "West":
            raise DBQueryError("West unavailable")
        return StateResult(provider, [State("Idle", "Lunch")])

    app._provider_service.fetch_state_rule_usage.side_effect = fetch
    result = run(
        header + "\nEast,Hold,Idle,Lunnch,Yes\nWest,Hold,Idle,Lunnch,false"
        "\nChat,Hold,Idle,Lunnch,false"
    )
    assert result.status == Status.FAILED
    assert result.failed_providers == {"West"}
    assert result.total_missing_states == 2
    assert app._provider_service.fetch_state_rule_usage.call_count == 3
    issues = result.get_check_issues(Check.POTENTIAL_TYPO)
    assert sorted(i.affected_lines for i in issues) == [(2,), (4,)]
    text = "\n".join(report_output)
    assert text.index("ERRORS (") < text.index("WARNINGS (2)")
    assert "Line 2 | IsOnCallState" in text
    assert "Line 2 | AuxCode\nProvider: East" in text
    assert "Line 4 | AuxCode\nProvider: Chat" in text
    assert text.count("Possible Match: 'Lunch'") == 2
    assert text.count("Potential typos are suggestions only") == 1


@pytest.mark.parametrize(
    "scenario, expected",
    [
        ("clean", Status.PASSED),
        ("typos", Status.PASSED_WITH_WARNINGS),
        ("bad header", Status.FAILED),
        ("workbook", Status.FAILED),
        ("unavailable", Status.INCOMPLETE),
    ],
)
def test_saved_txt_matches_displayed_report(
    app, run, header, tmp_path, monkeypatch, scenario, expected
):
    terminal = []

    def render(message, *, end="\n", **kwargs):
        terminal.append(message + end)

    monkeypatch.setattr("questionary.print", render)
    contents = None
    if scenario == "typos":
        contents = header + "\nEast,Hoold,Café,01,false\nEast,Hoold,Café,02,false"
    elif scenario == "bad header":
        contents = "bad header\n" + ROW
    elif scenario == "workbook":
        contents = b"PK\x03\x04binary"
    elif scenario == "unavailable":
        app._provider_service.fetch_state_providers.side_effect = DBConnectionError()

    result = run(contents)
    assert result.status == expected
    (path,) = (tmp_path / "reports").rglob("*.txt")
    assert path.parent == tmp_path / "reports" / "North"
    assert re.fullmatch(r"report_North_CSV_validation_\d{8}-\d{6}-\d{6}\.txt", path.name)
    text = path.read_text(encoding="utf-8")
    assert "STATE MAPPING CSV VALIDATION" in text
    assert "Overall Validation" in text
    assert text.rstrip().endswith(expected.value)
    assert "\x1b" not in text
    assert str(path) not in text
    screen = "".join(terminal)
    assert screen.count(text) == 1
    assert str(path) in screen.split(text, 1)[1]
    if scenario == "typos":
        assert "Lines 2, 3 | IntradiemState" in text
        assert "Possible Match: 'Hold'" in text
    if result.errors:
        assert result.errors[0].message in text


@pytest.mark.parametrize("failure", ["path", "write"])
def test_export_failure_keeps_validation_and_terminal_report(
    app, run, report_output, tmp_path, failure
):
    if failure == "path":
        app._text_file_service.get_output_path = Mock(side_effect=PermissionError("denied"))
    else:
        # A file in place of a directory fails reliably even for privileged users.
        (tmp_path / "reports").write_bytes(b"blocked")

    assert run().status == Status.PASSED
    screen = "\n".join(report_output)
    assert "Overall Validation" in screen
    assert "ERROR:" in screen.split("Overall Validation", 1)[1]
    assert "File Successfully saved" not in screen
    assert not list(tmp_path.rglob("*.txt"))


def test_empty_display_does_not_create_report(app, run, tmp_path):
    app._csv_validation_report_service.display = Mock()
    assert run().status == Status.PASSED
    assert not (tmp_path / "reports").exists()
