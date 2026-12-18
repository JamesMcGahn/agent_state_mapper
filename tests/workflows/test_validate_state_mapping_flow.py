"""Exercise the CSV menu branch without interactive input or live tenant access."""

from unittest.mock import Mock, call

import pytest

from agent_state_mapper.app import App
from agent_state_mapper.enums import VALIDATION_CHECK as Check, VALIDATION_STATUS as Status
from agent_state_mapper.enums.menus import MAIN_RUN_MENU
from agent_state_mapper.errors import ConfigError, TenantSelectionError
from agent_state_mapper.errors.db import DBConnectionError, DBQueryError
from agent_state_mapper.models.intra import State, StateResult
from agent_state_mapper.models.provider import ProviderResult
from agent_state_mapper.services.state_mapping import CSVValidationReportService

ROW = "East,Available,Ready,01,true"


@pytest.fixture
def app(providers, monkeypatch):
    application = App()
    application._config_service = Mock()
    application._v10_tenant_selection_flow = Mock()
    service = application._provider_service = Mock()
    service.fetch_state_providers.return_value = ProviderResult(providers[:2], providers[2:], None)
    service.fetch_state_rule_usage.side_effect = lambda tenant, provider: StateResult(provider, [])
    monkeypatch.setattr(application.cli, "checkbox", Mock(
        side_effect=lambda prompt, choices: [c.value for c in choices if c.checked]
    ))
    monkeypatch.setattr(application.cli, "select", Mock(return_value=False))
    monkeypatch.setattr(application.cli, "path_input", Mock())
    monkeypatch.setattr("questionary.print", Mock())
    application._csv_validation_report_service = Mock(
        spec=CSVValidationReportService, wraps=application._csv_validation_report_service
    )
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
        app.run_choice(MAIN_RUN_MENU.VALIDATE_STATE_MAPPING_CSV)
        display = app._csv_validation_report_service.display
        display.assert_called_once()
        assert path.read_bytes() == original
        return display.call_args.args[0]

    return execute


def test_prompt_retries_bad_paths_and_expands_home(app, tmp_path, monkeypatch, write_csv):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    wrong = tmp_path / "review.xlsx"
    wrong.touch()
    path = write_csv("test")
    app.cli.path_input.side_effect = ["", "missing.csv", str(wrong), f'  "~/{path.name}"  ']
    assert app.prompts.prompt_user_for_csv_file() == path
    assert app.cli.path_input.call_count == 4


def test_csv_prompt_cancellation_stops_before_loading(app):
    app.cli.path_input.return_value = None
    with pytest.raises(KeyboardInterrupt):
        app.run_choice(MAIN_RUN_MENU.VALIDATE_STATE_MAPPING_CSV)
    app._config_service.load_v10_settings.assert_not_called()


@pytest.mark.parametrize("contents", [
    b"", b"bad header\nEast,A,B,,true", b"\xff\xfe",
    b"PK\x03\x04binary", bytes.fromhex("d0cf11e0a1b11ae1"),
])
def test_invalid_files_bypass_tenant_and_report_failure(app, run, contents):
    result = run(contents)
    assert result.status == Status.FAILED
    assert result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.SKIPPED
    app._config_service.load_v10_settings.assert_not_called()
    app._v10_tenant_selection_flow.run.assert_not_called()
    if contents.startswith((b"PK", b"\xd0")):
        assert "workbook" in result.errors[0].message.lower()


def test_header_only_file_skips_coverage(app, header, run):
    result = run(header + "\n")
    assert result.get_check_status(Check.FILE_FORMAT) == Status.FAILED
    app._config_service.load_v10_settings.assert_not_called()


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
    app._config_service.load_v10_settings.assert_not_called()


def test_default_selection_includes_acd_and_chat(app, providers, run):
    result = run()
    tenant = app._v10_tenant_selection_flow.run.return_value
    assert app._provider_service.fetch_state_rule_usage.call_args_list == [
        call(tenant, provider) for provider in providers
    ]
    assert result.status == Status.PASSED
    assert set(result.rule_coverage) == {"East", "West", "Chat"}
    assert not result.excluded_providers


@pytest.mark.parametrize("rows", ["East,A,B,,Yes", "East,X", ROW + "\n" + ROW])
def test_local_errors_do_not_hide_missing_rules(app, run, header, rows):
    app._provider_service.fetch_state_rule_usage.side_effect = lambda tenant, p: StateResult(
        p, [State("Missing", "02")] if p.name == "West" else []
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


@pytest.mark.parametrize("stage", ["config", "tenant", "providers", "empty"])
def test_unavailable_coverage_cannot_pass(app, run, stage):
    if stage == "config":
        app._config_service.load_v10_settings.side_effect = ConfigError("bad config")
    elif stage == "tenant":
        app._v10_tenant_selection_flow.run.side_effect = TenantSelectionError("cancel")
    elif stage == "providers":
        app._provider_service.fetch_state_providers.side_effect = DBQueryError("failed")
    else:
        app._provider_service.fetch_state_providers.return_value = ProviderResult([], [], None)
    result = run()
    assert result.status == Status.INCOMPLETE
    assert not result.is_valid
    assert result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.SKIPPED
    app.cli.checkbox.assert_not_called()


@pytest.mark.parametrize(
    "error", [DBConnectionError(), DBQueryError("query"), TenantSelectionError("cancel")]
)
def test_retry_tenant_selection(app, run, error):
    tenant = Mock()
    app._v10_tenant_selection_flow.run.side_effect = [error, tenant]
    app.cli.select.return_value = True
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
    assert result.status == result.get_check_status(Check.RULE_STATE_COVERAGE) == expected
    assert not result.is_valid


def test_all_rule_queries_fail(app, run):
    app._provider_service.fetch_state_rule_usage.side_effect = DBConnectionError()
    result = run()
    assert result.failed_providers == {"East", "West", "Chat"}
    assert not result.rule_coverage
    assert result.status == result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.INCOMPLETE


def test_query_failure_does_not_mask_local_errors_or_count_excluded_providers(app, run, header):
    app.cli.checkbox.side_effect = lambda prompt, choices: [choices[1].value]
    app._provider_service.fetch_state_rule_usage.side_effect = DBQueryError("offline")
    result = run(header + "\nEast,A,Ready,,Yes")
    assert result.status == Status.FAILED
    assert result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.INCOMPLETE
    assert [issue.check for issue in result.errors] == [Check.ON_CALL_STATE]
    assert result.excluded_providers == {"East", "Chat"}
    assert result.failed_providers == {"West"}
    assert not result.rule_coverage


def test_invalid_utf8_after_valid_rows_does_not_produce_partial_coverage(app, run, header):
    result = run((header + "\n" + (ROW + "\n") * 400).encode() + b"\xff")
    assert result.status == Status.FAILED
    (issue,) = result.errors
    assert issue.check == Check.FILE_FORMAT
    assert "UTF-8" in issue.message
    assert not result.mapping_lookup
    app._provider_service.fetch_state_providers.assert_not_called()


@pytest.mark.parametrize("error", [DBConnectionError(), DBQueryError("offline")])
def test_declining_retry_keeps_local_warnings_and_skips_queries(app, run, header, error):
    app._v10_tenant_selection_flow.run.side_effect = error
    app.cli.select.return_value = False
    result = run("\ufeff" + header + "\n" + ROW)
    app._v10_tenant_selection_flow.run.assert_called_once()
    app.cli.select.assert_called_once()
    app._provider_service.fetch_state_providers.assert_not_called()
    assert result.status == Status.INCOMPLETE
    assert result.get_check_status(Check.RULE_STATE_COVERAGE) == Status.SKIPPED
    assert [issue.check for issue in result.warnings] == [Check.FILE_FORMAT]
    assert result.instance_counts == {"East": 1}
