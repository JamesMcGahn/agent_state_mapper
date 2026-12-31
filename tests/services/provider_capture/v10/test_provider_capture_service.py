from unittest.mock import Mock, call

import pytest
from playwright.sync_api import TimeoutError

from agent_state_mapper.enums import PROVIDER_CATEGORY
from agent_state_mapper.enums import PROVIDERCAPTURESTEP as Step
from agent_state_mapper.models.provider import Provider
from agent_state_mapper.models.provider_capture import (
    ConfigurationField,
    ProviderCapture,
    ProviderCaptureResult,
    ProviderCaptureState,
    TriggerCapture,
)
from agent_state_mapper.services.browser.ports import BrowserPort
from agent_state_mapper.services.file import BinaryFileService
from agent_state_mapper.services.navigation.v10 import ProviderNavigator
from agent_state_mapper.services.provider_capture.v10 import ProviderCaptureService


def open_browser():
    browser = Mock(spec=BrowserPort)
    browser.is_closed.return_value = False
    return browser


@pytest.fixture
def provider():
    return Provider("Production", "guid", "guid", PROVIDER_CATEGORY.ACD, "Avaya")


@pytest.fixture
def navigator():
    nav = Mock(spec=ProviderNavigator)
    nav.is_provider_modal_open.return_value = True
    return nav


@pytest.fixture
def extractor():
    return Mock()


@pytest.fixture
def screenshots():
    return Mock()


@pytest.fixture
def trigger_extractor():
    return Mock()


@pytest.fixture
def capture_service(cli, navigator, extractor, trigger_extractor, screenshots):
    return ProviderCaptureService(
        cli,
        navigator,
        extractor,
        trigger_extractor,
        screenshots,
        BinaryFileService(cli),
    )


@pytest.fixture
def service(capture_service):
    capture_service._capture_configuration = Mock()
    capture_service._capture_triggers = Mock()
    return capture_service


def test_capture_verifies_before_both_tabs_and_closes_afterward(
    service, navigator, provider, tmp_path
):
    browser = open_browser()
    frame = navigator.ensure_provider_context.return_value
    events = Mock()
    events.attach_mock(navigator, "nav")
    events.attach_mock(service._capture_configuration, "configuration")
    events.attach_mock(service._capture_triggers, "triggers")

    result = service.capture(browser, provider, tmp_path)

    assert isinstance(result, ProviderCaptureResult)
    assert result.browser_recovery_required is False
    assert isinstance(result.capture, ProviderCapture)
    assert result.capture.provider is provider
    state = service._capture_configuration.call_args.args[2]
    assert isinstance(state, ProviderCaptureState)
    assert service._capture_triggers.call_args.args[2] is state
    assert events.mock_calls == [
        call.nav.ensure_provider_context(browser, provider),
        call.configuration(frame, result.capture, state, tmp_path),
        call.nav.ensure_provider_context(browser, provider),
        call.triggers(frame, result.capture, state, tmp_path),
        call.nav.is_provider_modal_open(browser),
        call.nav.close_provider_form(browser),
    ]


@pytest.mark.parametrize(
    "error, attempts",
    [
        (AssertionError("wrong instance"), 4),
        (TimeoutError("lost frame"), 4),
        (ValueError("missing instance"), 2),
    ],
)
def test_context_failure_skips_capture_and_records_one_error(
    service, navigator, provider, tmp_path, cli, error, attempts
):
    navigator.ensure_provider_context.side_effect = error
    navigator.is_provider_modal_open.return_value = False

    result = service.capture(open_browser(), provider, tmp_path)

    assert navigator.ensure_provider_context.call_count == attempts
    service._capture_configuration.assert_not_called()
    service._capture_triggers.assert_not_called()
    navigator.close_provider_form.assert_not_called()
    assert not result.browser_recovery_required
    assert len(result.capture.errors) == 1
    assert type(error).__name__ in result.capture.errors[0]
    cli.print_error.assert_called_once_with(result.capture.errors[0])
    assert cli.print_warn.call_count == attempts - 2


@pytest.fixture
def both_tabs(extractor, trigger_extractor, screenshots):
    extractor.extract.return_value = [ConfigurationField("Enabled", False)]
    trigger_extractor.extract.return_value = [
        TriggerCapture("Advanced", True),
        TriggerCapture("Break", False),
        TriggerCapture("Schedule", None),
    ]
    screenshots.capture_configuration.return_value = b"configuration bytes"
    screenshots.capture_triggers.return_value = b"trigger bytes"


@pytest.mark.usefixtures("both_tabs")
@pytest.mark.parametrize("close_fails", [False, True], ids=["closed", "needs-recovery"])
def test_capture_preserves_both_tabs_even_if_close_fails(
    capture_service,
    cli,
    provider,
    navigator,
    extractor,
    trigger_extractor,
    screenshots,
    tmp_path,
    close_fails,
):
    frame = navigator.ensure_provider_context.return_value
    if close_fails:
        navigator.close_provider_form.side_effect = TimeoutError("private details")
    directory = tmp_path / "Production"
    browser = open_browser()

    result = capture_service.capture(browser, provider, directory)

    assert result.browser_closed is False
    assert result.browser_recovery_required is close_fails
    capture = result.capture
    navigator.switch_to_configuration.assert_called_once_with(frame)
    navigator.switch_to_triggers.assert_called_once_with(frame)
    navigator.close_provider_form.assert_called_once_with(browser)
    extractor.extract.assert_called_once_with(frame)
    trigger_extractor.extract.assert_called_once_with(frame)
    screenshots.capture_configuration.assert_called_once_with(frame)
    screenshots.capture_triggers.assert_called_once_with(frame)
    assert capture.configuration == extractor.extract.return_value
    assert capture.triggers == trigger_extractor.extract.return_value
    assert capture.screenshots == [
        directory / "configuration.png",
        directory / "triggers.png",
    ]
    assert [path.read_bytes() for path in capture.screenshots] == [
        b"configuration bytes",
        b"trigger bytes",
    ]
    if close_fails:
        assert len(capture.errors) == 1
        warning = capture.errors[0]
        assert "close provider form" in warning
        assert "TimeoutError" in warning
        assert "private details" not in warning
        cli.print_error.assert_called_once_with(warning)
    else:
        assert capture.errors == []
        cli.print_warn.assert_not_called()


@pytest.mark.usefixtures("both_tabs")
@pytest.mark.parametrize("tab", ["configuration", "triggers"])
@pytest.mark.parametrize("failure", ["navigation", "extraction", "screenshot", "write"])
def test_tab_failure_keeps_partial_results_and_other_tab(
    capture_service,
    cli,
    provider,
    navigator,
    extractor,
    trigger_extractor,
    screenshots,
    tmp_path,
    tab,
    failure,
):
    target = extractor if tab == "configuration" else trigger_extractor
    screenshot = getattr(screenshots, f"capture_{tab}")
    if failure == "navigation":
        getattr(navigator, f"switch_to_{tab}").side_effect = TimeoutError(
            "private details"
        )
    elif failure == "extraction":
        target.extract.side_effect = ValueError("private details")
    elif failure == "screenshot":
        screenshot.side_effect = RuntimeError("private details")
    else:
        # Block only this file, leaving the other tab writable.
        (tmp_path / f"{tab}.png").mkdir()

    browser = open_browser()
    result = capture_service.capture(browser, provider, tmp_path)

    assert result.browser_recovery_required is False
    capture = result.capture
    assert screenshot.called == (failure != "navigation")
    assert target.extract.called == (failure != "navigation")
    for name, source in [("configuration", extractor), ("triggers", trigger_extractor)]:
        missing = name == tab and failure in ("navigation", "extraction")
        assert getattr(capture, name) == (
            [] if missing else source.extract.return_value
        )
    assert capture.screenshots == [
        tmp_path / f"{name}.png"
        for name in ("configuration", "triggers")
        if name != tab or failure == "extraction"
    ]
    for path in capture.screenshots:
        assert (
            path.read_bytes()
            == getattr(screenshots, f"capture_{path.stem}").return_value
        )
    assert len(capture.errors) == 1
    warning = capture.errors[0]
    assert warning.count(provider.name) == 1
    assert "private details" not in warning
    if failure == "extraction":
        cli.print_warn.assert_called_once_with(warning)
        cli.print_error.assert_not_called()
    else:
        cli.print_error.assert_called_once_with(warning)
        assert cli.print_warn.call_count == int(failure == "navigation")
    assert navigator.ensure_provider_context.call_count == (
        3 if failure == "navigation" else 2
    )
    navigator.close_provider_form.assert_called_once_with(browser)


def test_close_timeout_does_not_mask_verification_failure(
    service, navigator, provider, tmp_path, cli
):
    navigator.ensure_provider_context.side_effect = AssertionError("wrong instance")
    navigator.close_provider_form.side_effect = TimeoutError("close timeout")

    result = service.capture(open_browser(), provider, tmp_path)

    assert result.browser_recovery_required
    assert len(result.capture.errors) == 2
    assert "AssertionError" in result.capture.errors[0]
    assert "TimeoutError" in result.capture.errors[1]
    assert cli.print_error.call_count == 2
    service._capture_configuration.assert_not_called()
    service._capture_triggers.assert_not_called()


@pytest.mark.usefixtures("both_tabs")
@pytest.mark.parametrize("tab", ["configuration", "triggers"])
@pytest.mark.parametrize("outcome", ["completed", "empty", "recovered", "repeated"])
def test_screenshot_retry_preserves_results_and_finalizes_only_unresolved_errors(
    capture_service,
    navigator,
    provider,
    cli,
    extractor,
    trigger_extractor,
    screenshots,
    tmp_path,
    tab,
    outcome,
):
    target = extractor if tab == "configuration" else trigger_extractor
    other = trigger_extractor if tab == "configuration" else extractor
    screenshot = getattr(screenshots, f"capture_{tab}")
    screenshot.side_effect = [TimeoutError("private details"), screenshot.return_value]
    if outcome == "empty":
        target.extract.return_value = []
    elif outcome == "recovered":
        target.extract.side_effect = [
            ValueError("private details"),
            target.extract.return_value,
        ]
    elif outcome == "repeated":
        target.extract.side_effect = ValueError("private details")

    frames = [Mock(), Mock(), Mock()]
    navigator.ensure_provider_context.side_effect = frames
    first, retry = frames[:2] if tab == "configuration" else frames[1:]
    result = capture_service.capture(open_browser(), provider, tmp_path)

    assert screenshot.call_args_list == [call(first), call(retry)]
    assert getattr(navigator, f"switch_to_{tab}").call_args_list == [
        call(first),
        call(retry),
    ]
    other.extract.assert_called_once()
    assert target.extract.call_count == (
        2 if outcome in ("recovered", "repeated") else 1
    )
    capture = result.capture
    assert getattr(capture, tab) == (
        [] if outcome == "repeated" else target.extract.return_value
    )
    assert capture.screenshots == [
        tmp_path / "configuration.png",
        tmp_path / "triggers.png",
    ]
    warnings = [entry.args[0] for entry in cli.print_warn.call_args_list]
    assert sum("(2/2)" in message for message in warnings) == 1
    assert "private details" not in "".join(warnings)
    pending = [message for message in warnings if "ValueError" in message]
    assert len(pending) == int(outcome in ("recovered", "repeated"))
    assert capture.errors == (pending if outcome == "repeated" else [])
    cli.print_error.assert_not_called()


@pytest.mark.usefixtures("both_tabs")
@pytest.mark.parametrize("tab", ["configuration", "triggers"])
def test_extraction_timeout_retries_before_saving_once(
    capture_service, provider, extractor, trigger_extractor, screenshots, tmp_path, tab
):
    target = extractor if tab == "configuration" else trigger_extractor
    target.extract.side_effect = [TimeoutError("detached"), target.extract.return_value]

    result = capture_service.capture(open_browser(), provider, tmp_path)

    assert target.extract.call_count == 2
    assert getattr(result.capture, tab) == target.extract.return_value
    getattr(screenshots, f"capture_{tab}").assert_called_once()
    assert result.capture.errors == []


@pytest.mark.usefixtures("both_tabs")
def test_pending_errors_survive_other_tab_recovery_and_close_failure(
    capture_service,
    provider,
    navigator,
    extractor,
    trigger_extractor,
    screenshots,
    tmp_path,
):
    extractor.extract.side_effect = ValueError("invalid")
    trigger_extractor.extract.side_effect = [ValueError("invalid"), []]
    screenshots.capture_triggers.side_effect = [TimeoutError("stale"), b"retry"]
    navigator.close_provider_form.side_effect = TimeoutError("close")

    result = capture_service.capture(open_browser(), provider, tmp_path)

    assert result.browser_recovery_required
    assert len(result.capture.errors) == 2
    assert any("close provider form" in error for error in result.capture.errors)
    assert any("extract Configuration" in error for error in result.capture.errors)


@pytest.mark.usefixtures("both_tabs")
def test_completed_screenshots_are_not_saved_again(
    capture_service, provider, screenshots, tmp_path
):
    state = ProviderCaptureState()
    state.mark_completed(Step.CONFIGURATION_SCREENSHOT)
    state.mark_completed(Step.TRIGGER_SCREENSHOT)
    capture = ProviderCapture(provider)
    capture_service._capture_configuration(Mock(), capture, state, tmp_path)
    capture_service._capture_triggers(Mock(), capture, state, tmp_path)
    screenshots.capture_configuration.assert_not_called()
    screenshots.capture_triggers.assert_not_called()
    assert capture.screenshots == []


def test_invalid_retry_limit_fails_before_navigation(
    capture_service, provider, navigator, tmp_path
):
    with pytest.raises(ValueError):
        capture_service._capture_with_retry(
            Mock(),
            ProviderCapture(provider),
            ProviderCaptureState(),
            tmp_path,
            capture_service._capture_configuration,
            "Configuration",
            max_attempts=0,
        )
    navigator.ensure_provider_context.assert_not_called()


def assert_closed_once(result, cli):
    assert result.browser_closed is True
    assert result.browser_recovery_required is False
    (error,) = result.capture.errors
    assert "BrowserClosedError" in error
    cli.print_error.assert_called_once_with(error)
    cli.print_warn.assert_not_called()


def test_already_closed_browser_skips_navigation_and_cleanup(
    capture_service, provider, navigator, tmp_path, cli
):
    browser = open_browser()
    browser.is_closed.return_value = True

    result = capture_service.capture(browser, provider, tmp_path)

    assert_closed_once(result, cli)
    assert navigator.mock_calls == []
    assert result.capture.screenshots == []


@pytest.mark.usefixtures("both_tabs")
@pytest.mark.parametrize("tab", ["configuration", "triggers"])
def test_closure_during_screenshot_stops_retries_and_keeps_extracted_data(
    capture_service,
    provider,
    navigator,
    extractor,
    trigger_extractor,
    screenshots,
    tmp_path,
    cli,
    tab,
):
    browser = open_browser()

    def close_page(frame):
        browser.is_closed.return_value = True
        raise TimeoutError("page closed")

    screenshot = getattr(screenshots, f"capture_{tab}")
    screenshot.side_effect = close_page

    result = capture_service.capture(browser, provider, tmp_path)

    assert_closed_once(result, cli)
    screenshot.assert_called_once()
    navigator.is_provider_modal_open.assert_not_called()
    navigator.close_provider_form.assert_not_called()
    assert result.capture.configuration == extractor.extract.return_value
    if tab == "configuration":
        navigator.switch_to_triggers.assert_not_called()
        trigger_extractor.extract.assert_not_called()
        assert result.capture.screenshots == []
    else:
        assert result.capture.triggers == trigger_extractor.extract.return_value
        assert result.capture.screenshots == [tmp_path / "configuration.png"]
        assert result.capture.screenshots[0].read_bytes() == b"configuration bytes"


@pytest.mark.usefixtures("both_tabs")
@pytest.mark.parametrize("tab", ["configuration", "triggers"])
def test_closure_after_screenshot_skips_next_browser_action(
    capture_service, provider, navigator, screenshots, tmp_path, cli, tab
):
    browser = open_browser()

    def finish_screenshot(frame):
        browser.is_closed.return_value = True
        return b"completed screenshot"

    getattr(screenshots, f"capture_{tab}").side_effect = finish_screenshot

    result = capture_service.capture(browser, provider, tmp_path)

    assert_closed_once(result, cli)
    if tab == "configuration":
        navigator.switch_to_triggers.assert_not_called()
        navigator.ensure_provider_context.assert_called_once()
    navigator.is_provider_modal_open.assert_not_called()
    navigator.close_provider_form.assert_not_called()
    assert result.capture.screenshots[-1] == tmp_path / f"{tab}.png"
    assert result.capture.screenshots[-1].read_bytes() == b"completed screenshot"


@pytest.mark.usefixtures("both_tabs")
@pytest.mark.parametrize("operation", ["is_provider_modal_open", "close_provider_form"])
def test_closure_during_cleanup_keeps_both_tabs_without_requesting_recovery(
    capture_service,
    provider,
    navigator,
    extractor,
    trigger_extractor,
    tmp_path,
    cli,
    operation,
):
    browser = open_browser()

    def close_page(port):
        port.is_closed.return_value = True
        raise TimeoutError("page closed")

    getattr(navigator, operation).side_effect = close_page

    result = capture_service.capture(browser, provider, tmp_path)

    assert_closed_once(result, cli)
    getattr(navigator, operation).assert_called_once_with(browser)
    if operation == "is_provider_modal_open":
        navigator.close_provider_form.assert_not_called()
    assert result.capture.configuration == extractor.extract.return_value
    assert result.capture.triggers == trigger_extractor.extract.return_value
    assert [p.read_bytes() for p in result.capture.screenshots] == [
        b"configuration bytes",
        b"trigger bytes",
    ]


@pytest.mark.usefixtures("both_tabs")
def test_browser_closure_preserves_pending_extraction_error(
    capture_service, provider, navigator, extractor, screenshots, tmp_path, cli
):
    browser = open_browser()
    extractor.extract.side_effect = ValueError("invalid field")

    def close_page(frame):
        browser.is_closed.return_value = True
        raise TimeoutError("page closed")

    screenshots.capture_triggers.side_effect = close_page

    result = capture_service.capture(browser, provider, tmp_path)

    assert result.browser_closed is True
    assert result.browser_recovery_required is False
    assert result.capture.screenshots == [tmp_path / "configuration.png"]
    assert len(result.capture.errors) == 2
    assert any("extract Configuration" in error for error in result.capture.errors)
    assert any("BrowserClosedError" in error for error in result.capture.errors)
    cli.print_error.assert_called_once()
    navigator.is_provider_modal_open.assert_not_called()
