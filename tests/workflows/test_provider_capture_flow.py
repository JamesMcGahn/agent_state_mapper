from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call

import pytest
from playwright.sync_api import Error as PlaywrightError

from agent_state_mapper.enums import INTRAVERSION, PROVIDER_CATEGORY
from agent_state_mapper.models.provider import Provider
from agent_state_mapper.models.provider_capture import (
    ProviderCapture,
    ProviderCaptureResult,
)
from agent_state_mapper.models.tenant import Tenant
from agent_state_mapper.services.file import BinaryFileService, FileUtil
from agent_state_mapper.services.provider_capture.v10 import ProviderCaptureService
from agent_state_mapper.workflows.v10.provider_capture_flow import ProviderCaptureFlow


@pytest.mark.parametrize(
    ("failed_index", "recovery_fails"),
    [(None, False), (0, False), (0, True), (1, False)],
    ids=["both-providers", "recovered", "recovery-failed", "last-close-error"],
)
def test_capture_selected_providers_in_one_session(
    cli, tmp_path, monkeypatch, failed_index, recovery_fails
):
    monkeypatch.setattr(FileUtil, "get_app_directory", lambda: tmp_path)
    tenant = Tenant(1, "North/West")
    acd = Provider("East:01", "", "", PROVIDER_CATEGORY.ACD, "Phone")
    wfm = Provider("NUL.txt", "", "", PROVIDER_CATEGORY.WFM, "Workforce")
    prompts = Mock()
    prompts.prompt_for_provider_selection.return_value = [acd, wfm]
    credentials = prompts.prompt_user_username_password.return_value
    credentials.tenant = tenant.name
    credentials.platform_version = INTRAVERSION.V10
    environment = Mock()
    environment.is_local_session.return_value = True
    factory = MagicMock()
    manager = factory.create_session.return_value
    browser = manager.__enter__.return_value.browser_adapter
    browser.is_closed.return_value = False
    auth = Mock()
    auth.ensure_auth.return_value.success = True
    navigator = Mock()
    navigator.is_provider_modal_open.return_value = True
    close_results = [None, None]
    if failed_index is not None:
        close_results[failed_index] = PlaywrightError("close failed")
    navigator.close_provider_form.side_effect = close_results
    if recovery_fails:
        navigator.recover_provider_page.side_effect = PlaywrightError("reload failed")

    files = BinaryFileService(cli)
    images = Mock()
    images.capture_configuration.side_effect = [b"first config", b"second config"]
    images.capture_triggers.side_effect = [b"first triggers", b"second triggers"]
    config, triggers = Mock(), Mock()
    config.extract.side_effect = [[], []]
    triggers.extract.side_effect = [[], []]
    service = ProviderCaptureService(cli, navigator, config, triggers, images, files)
    flow = ProviderCaptureFlow(
        cli, prompts, environment, factory, auth, navigator, service, files
    )

    captured_at = datetime(2026, 1, 2, 3, 4, 5, 123456)
    result = flow.execute(tenant, [wfm, acd], captured_at=captured_at)

    prompts.prompt_user_username_password.assert_called_once_with(
        tenant, INTRAVERSION.V10
    )
    factory.create_session.assert_called_once_with(
        provider=INTRAVERSION.V10, tenant=tenant.name
    )
    auth.ensure_auth.assert_called_once_with(
        creds=credentials, browser_port=browser, session_manager=manager
    )
    navigator.navigate_to_providers.assert_called_once_with("North/West", browser)
    manager.__exit__.assert_called_once()
    if failed_index == 0:
        navigator.recover_provider_page.assert_called_once_with("North/West", browser)
    else:
        navigator.recover_provider_page.assert_not_called()
    expected = [acd] if recovery_fails else [acd, wfm]
    assert [capture.provider for capture in result] == expected
    assert [acd.name, wfm.name] == ["East:01", "NUL.txt"]
    assert navigator.ensure_provider_context.call_args_list == [
        call(browser, provider) for provider in expected for _ in range(2)
    ]
    assert navigator.close_provider_form.call_args_list == [call(browser)] * len(
        expected
    )
    root = (
        tmp_path
        / "reports"
        / "North_West"
        / "provider_capture_20260102-030405-123456"
        / "screenshots"
    )
    folders = [root / "ACD" / "East_01", root / "WFM" / "_NUL.txt"]
    assert len(list(tmp_path.rglob("*.png"))) == 2 * len(expected)
    for index, capture in enumerate(result):
        folder = folders[index]
        assert capture.screenshots == [
            folder / "configuration.png",
            folder / "triggers.png",
        ]
        label = b"first" if index == 0 else b"second"
        assert [path.read_bytes() for path in capture.screenshots] == [
            label + b" config",
            label + b" triggers",
        ]
        assert len(capture.errors) == int(index == failed_index)


@pytest.fixture
def setup_flow(cli, providers, tmp_path):
    tenant = Tenant(42, "Demo")
    prompts, environment, auth, navigator, service, files = (Mock() for _ in range(6))
    prompts.prompt_for_provider_selection.return_value = providers
    credentials = prompts.prompt_user_username_password.return_value
    credentials.tenant = tenant.name
    credentials.platform_version = INTRAVERSION.V10
    environment.is_local_session.return_value = True
    factory = MagicMock()
    manager = factory.create_session.return_value
    browser = manager.__enter__.return_value.browser_adapter
    browser.is_closed.return_value = False
    auth.ensure_auth.return_value.success = True
    files.get_output_directory.return_value = tmp_path
    flow = ProviderCaptureFlow(
        cli, prompts, environment, factory, auth, navigator, service, files
    )
    return SimpleNamespace(
        execute=lambda: flow.execute(tenant, providers, captured_at=None),
        prompts=prompts,
        environment=environment,
        factory=factory,
        manager=manager,
        browser=browser,
        auth=auth,
        navigator=navigator,
        service=service,
        files=files,
    )


@pytest.mark.parametrize("reason", ["remote", "empty", "cancelled", "unselected"])
def test_stops_before_credentials_and_browser(setup_flow, providers, reason):
    ctx = setup_flow
    if reason == "remote":
        ctx.environment.is_local_session.return_value = False
        assert ctx.execute() is None
        ctx.prompts.prompt_for_provider_selection.assert_not_called()
    elif reason == "empty":
        providers.clear()
        with pytest.raises(ValueError):
            ctx.execute()
    elif reason == "cancelled":
        ctx.prompts.prompt_for_provider_selection.return_value = None
        with pytest.raises(KeyboardInterrupt):
            ctx.execute()
    else:
        ctx.prompts.prompt_for_provider_selection.return_value = []
        assert ctx.execute() is None
    ctx.prompts.prompt_user_username_password.assert_not_called()
    ctx.factory.create_session.assert_not_called()


@pytest.mark.parametrize(
    "phase", ["before", "auth", "navigation", "auth_error", "navigation_error"]
)
def test_closure_during_initialization_warns_once_and_exits_session(
    setup_flow, cli, phase
):
    ctx = setup_flow

    def close(*args, **kwargs):
        ctx.browser.is_closed.return_value = True
        if phase.endswith("_error"):
            raise PlaywrightError("page closed")
        return Mock(success=False, message="login interrupted")

    if phase == "before":
        ctx.browser.is_closed.return_value = True
    elif phase.startswith("auth"):
        ctx.auth.ensure_auth.side_effect = close
    else:
        ctx.navigator.navigate_to_providers.side_effect = close

    assert ctx.execute() is None
    assert ctx.auth.ensure_auth.called == (phase != "before")
    assert ctx.navigator.navigate_to_providers.called == phase.startswith("navigation")
    cli.print_warn.assert_called_once()
    cli.print_error.assert_not_called()
    ctx.files.get_output_directory.assert_not_called()
    ctx.service.capture.assert_not_called()
    ctx.manager.__exit__.assert_called_once()


@pytest.mark.parametrize("reason", ["rejected", "auth_error", "navigation_error"])
def test_initialization_failure_with_open_browser(setup_flow, cli, reason):
    ctx = setup_flow
    if reason == "rejected":
        ctx.auth.ensure_auth.return_value = Mock(
            success=False, message="login rejected"
        )
    elif reason == "auth_error":
        ctx.auth.ensure_auth.side_effect = PlaywrightError("private details")
    else:
        ctx.navigator.navigate_to_providers.side_effect = PlaywrightError(
            "private details"
        )

    assert ctx.execute() is None
    cli.print_error.assert_called_once()
    message = cli.print_error.call_args.args[0]
    assert "private details" not in message
    assert (
        "login rejected" if reason == "rejected" else "initialization failed"
    ) in message
    assert ctx.navigator.navigate_to_providers.called == (reason == "navigation_error")
    ctx.service.capture.assert_not_called()
    ctx.manager.__exit__.assert_called_once()


@pytest.mark.parametrize(
    "during", [True, False], ids=["during-provider", "between-providers"]
)
def test_closure_stops_before_next_provider_and_keeps_first(
    setup_flow, providers, cli, during
):
    ctx = setup_flow
    first = ProviderCapture(providers[0])

    def capture(browser, provider, output_dir):
        if not during:
            browser.is_closed.return_value = True
        return ProviderCaptureResult(first, browser_closed=during)

    ctx.service.capture.side_effect = capture
    result = ctx.execute()

    assert result == [first]
    ctx.service.capture.assert_called_once()
    ctx.navigator.recover_provider_page.assert_not_called()
    cli.print_warn.assert_called_once()
    ctx.manager.__exit__.assert_called_once()


def test_missing_timestamp_generates_one_for_the_run(setup_flow, providers):
    ctx = setup_flow
    ctx.service.capture.side_effect = [
        ProviderCaptureResult(ProviderCapture(provider)) for provider in providers
    ]

    result = ctx.execute()

    assert [capture.provider for capture in result] == providers
    ctx.files.get_output_directory.assert_called_once()
    assert isinstance(
        ctx.files.get_output_directory.call_args.kwargs["captured_at"], datetime
    )
