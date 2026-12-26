"""Exercise the registered providers without a live login or browser."""

from threading import Event
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error, TimeoutError

from agent_state_mapper.enums import AUTHSTATUS as Status
from agent_state_mapper.enums import INTRAVERSION as Version
from agent_state_mapper.models.auth import IntraLogin
from agent_state_mapper.services.browser.ports import BrowserPort


@pytest.fixture
def auth_app(offline):
    app = offline.app
    try:
        yield app
    finally:
        app.shutdown()


def login_context(app, version):
    creds = IntraLogin("user", "dummy", "demo", version)
    manager = app._browser_session_factory.create_session(version, creds.tenant)
    manager.context = Mock()
    return creds, Mock(spec=BrowserPort), manager


def test_v10_login_uses_profile_timeout_and_page_confirmation(auth_app):
    app = auth_app
    creds, port, manager = login_context(app, Version.V10)
    app._app_config.parse_app_config({"app": {"login_timeout": 45}}, "test.toml")
    selectors = app._profile_registry.get_profile(Version.V10).selectors.login
    port.click_and_accept_alert_if_appears.return_value = True
    port.is_visible.side_effect = [False, False, True]
    auth = app._browser_auth_service
    assert auth.can_attempt_login(Version.V10, "demo")
    result = auth.ensure_auth(creds, port, manager)
    assert result.status == Status.SUCCESS
    port.wait_for_page_ready.assert_called_with(timeout=45000)
    port.fill.assert_any_call(selectors.user_name_input, creds.user_name)
    port.fill.assert_any_call(selectors.password_input, creds.password)
    port.is_visible.assert_called_with(selectors.main_page_container, 5000)
    manager.context.cookies.assert_not_called()
    assert not app._token_service.is_running("demo")
    assert not auth.can_attempt_login(Version.V10, "demo")
    assert auth.can_attempt_login(Version.V10, "other")
    assert auth.ensure_auth(creds, port, manager, False).status == Status.COOLDOWN
    port.goto.assert_called_once()


@pytest.mark.parametrize(
    "visible, expected",
    [
        ([True, False], Status.INVALID_CREDENTIALS),
        ([False, True], Status.DUPLICATE_SESSION),
        ([False, False, False], Status.BROWSER_ERROR),
    ],
)
def test_v10_login_requires_main_page(auth_app, visible, expected):
    creds, port, manager = login_context(auth_app, Version.V10)
    port.click_and_accept_alert_if_appears.return_value = False
    port.is_visible.side_effect = visible
    assert (
        auth_app._browser_auth_service.ensure_auth(creds, port, manager).status
        == expected
    )


@pytest.mark.parametrize("version", [Version.V10, Version.V11])
@pytest.mark.parametrize(
    "error, expected",
    [
        (TimeoutError, Status.BROWSER_ERROR),
        (Error, Status.BROWSER_ERROR),
        (RuntimeError, Status.UNKNOWN_ERROR),
    ],
)
def test_failed_navigation_does_not_sync_or_start_worker(
    auth_app, version, error, expected
):
    creds, port, manager = login_context(auth_app, version)
    port.goto.side_effect = error("failed")
    port.is_visible.return_value = False
    result = auth_app._browser_auth_service.ensure_auth(creds, port, manager)
    assert not result.success and result.status == expected
    manager.context.cookies.assert_not_called()
    assert not auth_app._token_service.is_running(creds.tenant)


@pytest.mark.parametrize("wrong_tenant", [True, False])
def test_session_mismatch_rejected_before_navigation(auth_app, wrong_tenant):
    creds, port, _ = login_context(auth_app, Version.V11)
    manager = auth_app._browser_session_factory.create_session(
        Version.V11 if wrong_tenant else Version.V10,
        "other" if wrong_tenant else "demo",
    )
    with pytest.raises(ValueError, match="does not match"):
        auth_app._browser_auth_service.ensure_auth(creds, port, manager)
    port.goto.assert_not_called()


def test_unsupported_provider(auth_app):
    with pytest.raises(ValueError, match="UNKNOWN"):
        auth_app._browser_auth_service.validate(Version.UNKNOWN, "demo")


def test_v11_login_syncs_cookies_and_reuses_active_session(auth_app):
    app = auth_app
    creds, port, manager = login_context(app, Version.V11)
    manager.context.cookies.return_value = [
        {"name": name, "value": "example", "domain": ".intradiem.com", "expires": -1}
        for name in ("KEYCLOAK_SESSION", "KEYCLOAK_SESSION_LEGACY")
    ]

    def capture(url_contains, action, method, timeout):
        assert (url_contains, method, timeout) == (
            "openid-connect/token",
            "POST",
            180000,
        )
        action()
        return {
            "access_token": "a",
            "refresh_token": "r",
            "expires_in": 300,
            "refresh_expires_in": 900,
        }

    port.capture_response_json.side_effect = capture
    auth = app._browser_auth_service
    assert auth.ensure_auth(creds, port, manager).status == Status.SUCCESS
    port.click.assert_called_once()
    validation = auth.validate(Version.V11, creds.tenant)
    assert validation.cookies_valid and validation.token_valid
    assert app._token_service.is_running(creds.tenant)
    assert (
        auth.ensure_auth(creds, port, manager, False).status
        == Status.ALREADY_AUTHENTICATED
    )
    manager.context.cookies.assert_called_once_with()
    port.goto.assert_called_once()


@pytest.mark.parametrize(
    "failure, expected",
    [
        ("timeout", Status.INVALID_CREDENTIALS),
        ("malformed", Status.UNKNOWN_ERROR),
        ("short", Status.UNKNOWN_ERROR),
        ("closed", Status.BROWSER_ERROR),
    ],
)
def test_v11_failed_login_preserves_previous_session(auth_app, failure, expected):
    app = auth_app
    creds, port, manager = login_context(app, Version.V11)
    payload = {
        "access_token": "a",
        "refresh_token": "r",
        "expires_in": 300,
        "refresh_expires_in": 900,
    }
    old = app._token_manager.build_token_data("demo", payload)
    manager.provider_session.update_tokens(old)
    port.capture_response_json.return_value = payload
    if failure == "timeout":
        port.capture_response_json.side_effect = TimeoutError("login")
        port.is_visible.return_value = True
    elif failure == "malformed":
        port.capture_response_json.return_value = {}
    elif failure == "short":
        payload["expires_in"] = 10
    else:
        port.wait_for_page_ready.side_effect = [None, Error("closed")]

    auth = app._browser_auth_service
    assert auth.ensure_auth(creds, port, manager).status == expected
    assert manager.provider_session.get_tokens() is old
    assert auth.ensure_auth(creds, port, manager, False).status == Status.COOLDOWN
    manager.context.cookies.assert_not_called()
    assert not app._token_service.is_running("demo")


def test_shutdown_joins_all_workers_before_http_close(offline, monkeypatch):
    app = offline.app
    service = app._token_service
    entered = {name: Event() for name in ("north", "south")}
    finished = []

    def worker(tenant, stop):
        entered[tenant].set()
        if stop.wait(5):
            finished.append(tenant)

    monkeypatch.setattr(service, "_refresh_loop", worker)
    close = app._http_session.close
    snapshots = []

    def record_close():
        snapshots.append(sorted(finished))
        close()

    monkeypatch.setattr(app._http_session, "close", record_close)
    try:
        for tenant, started in entered.items():
            service.start_service(tenant)
            assert started.wait(2)
            service.start_service(tenant)
    finally:
        app.shutdown()
    assert snapshots == [["north", "south"]]
    assert all(not service.is_running(name) for name in entered)
    service.stop_service("north")
    assert service.get_result() is None
