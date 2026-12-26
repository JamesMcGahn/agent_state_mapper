"""OAuth refresh tests with a fixed monotonic clock and simulated HTTP responses."""

from dataclasses import replace
from unittest.mock import Mock, call

import pytest
import requests

from agent_state_mapper.enums import AUTHSTATUS as Status
from agent_state_mapper.models.auth import TokenData
from agent_state_mapper.services.auth.session import SessionRegistry
from agent_state_mapper.services.intra.v11 import intra_token_manager
from agent_state_mapper.services.intra.v11.intra_token_api import IntraTokenApi
from agent_state_mapper.services.intra.v11.intra_token_service import IntraTokenService
from agent_state_mapper.services.network import NetworkClient

OLD = TokenData("demo", "old-refresh", "old-access", 1000, 1900)
PAYLOAD = {
    "access_token": "access",
    "refresh_token": "refresh",
    "expires_in": 300,
    "refresh_expires_in": 900,
}


def response(status=200, data=PAYLOAD):
    result = Mock(status_code=status, headers={"Content-Type": "application/json"})
    result.json.return_value = data
    return result


@pytest.fixture
def http():
    return Mock(spec=requests.Session)


@pytest.fixture
def manager(monkeypatch, http):
    clock = Mock()
    clock.monotonic.return_value = 1000
    monkeypatch.setattr(intra_token_manager, "time", clock)
    api = IntraTokenApi(NetworkClient(http), Mock())
    manager = intra_token_manager.IntraTokenManager(SessionRegistry(), api)
    manager.get_session("demo").update_tokens(OLD)
    return manager


def test_refresh_rotates_both_tokens_and_sets_monotonic_deadlines(manager, http):
    http.request.return_value = response()
    assert manager.refresh_token("demo").status == Status.SUCCESS
    request = http.request.call_args.kwargs
    assert request["method"] == "POST"
    assert request["url"] == (
        "https://demoauth.intradiem.com/auth/realms/demo/protocol/openid-connect/token"
    )
    assert request["data"] == {
        "grant_type": "refresh_token",
        "refresh_token": OLD.refresh_token,
        "client_id": "intradiem_frontend",
    }
    session = manager.get_session("demo")
    assert session.get_tokens() == TokenData("demo", "refresh", "access", 1300, 1900)
    assert (session.access_token, session.refresh_token) == ("access", "refresh")


@pytest.mark.parametrize(
    "deadline,usable", [(None, False), (990, False), (1030, False), (1031, True)]
)
def test_access_buffer(manager, deadline, usable):
    assert manager.is_token_usable(replace(OLD, access_expires_at=deadline)) is usable


@pytest.mark.parametrize(
    "tokens",
    [
        None,
        replace(OLD, refresh_token=""),
        replace(OLD, refresh_expires_at=None),
        replace(OLD, refresh_expires_at=1000),
    ],
)
def test_unusable_refresh_never_sends_request(manager, http, tokens):
    manager.get_session("demo").update_tokens(tokens)
    assert manager.refresh_token("demo").status == Status.REAUTH_REQUIRED
    http.request.assert_not_called()


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        dict(PAYLOAD, refresh_token=""),
        dict(PAYLOAD, expires_in="300"),
        dict(PAYLOAD, refresh_expires_in=-1),
    ],
)
def test_malformed_response_preserves_credentials(manager, http, data):
    http.request.return_value = response(200, data)
    assert manager.refresh_token("demo").status == Status.TOKEN_REFRESH_FAILED
    assert manager.get_session("demo").get_tokens() is OLD


@pytest.mark.parametrize(
    "status,error,expired",
    [
        (401, "unauthorized", True),
        (400, "invalid_grant", True),
        (400, "invalid_client", False),
        (400, "other", False),
        (429, "busy", False),
        (503, "offline", False),
    ],
)
def test_refresh_failure_only_clears_expired_credentials(
    manager, http, status, error, expired
):
    http.request.return_value = response(status, {"error": error})
    result = manager.refresh_token("demo")
    assert not result.success
    assert result.status == (
        Status.REAUTH_REQUIRED if expired else Status.TOKEN_REFRESH_FAILED
    )
    assert manager.get_session("demo").get_tokens() is (None if expired else OLD)


@pytest.mark.parametrize("status", [200, 400, 401])
@pytest.mark.parametrize("logged_in", [True, False])
def test_late_response_cannot_replace_login_or_undo_logout(
    manager, http, status, logged_in
):
    session = manager.get_session("demo")
    replacement = replace(OLD, access_expires_at=1300) if logged_in else None

    def during_refresh(**kwargs):
        session.update_tokens(replacement)
        return response(
            status, PAYLOAD if status == 200 else {"error": "invalid_grant"}
        )

    http.request.side_effect = during_refresh
    result = manager.refresh_token("demo")
    assert result.status == (Status.SUCCESS if logged_in else Status.REAUTH_REQUIRED)
    assert session.get_tokens() is replacement


@pytest.fixture
def stop():
    # A bounded wait sequence in each test prevents accidental infinite retries.
    event = Mock()
    event.is_set.return_value = False
    return event


def test_retry_schedule_publishes_one_terminal_failure(manager, http, stop):
    service = IntraTokenService(manager)
    http.request.side_effect = requests.Timeout("offline")
    stop.wait.side_effect = [False] * 5
    service._refresh_loop("demo", stop)
    assert stop.wait.call_args_list == [call(0), call(30), call(0), call(60), call(0)]
    assert http.request.call_count == 3
    tenant, result = service.get_result()
    assert (tenant, result.status) == ("demo", Status.TOKEN_REFRESH_FAILED)
    assert service.get_result() is None


def test_success_after_retry_reschedules_without_notification(manager, http, stop):
    service = IntraTokenService(manager)
    http.request.side_effect = [requests.Timeout(), response()]
    stop.wait.side_effect = [False, False, False, True]
    service._refresh_loop("demo", stop)
    assert stop.wait.call_args_list == [call(0), call(30), call(0), call(270)]
    assert service.get_result() is None


def test_login_while_waiting_recalculates_deadline(manager, http, stop):
    service = IntraTokenService(manager)

    def wait(delay):
        if stop.wait.call_count == 1:
            manager.get_session("demo").update_tokens(
                replace(OLD, access_expires_at=1300)
            )
            return False
        return True

    stop.wait.side_effect = wait
    service._refresh_loop("demo", stop)
    assert stop.wait.call_args_list == [call(0), call(270)]
    http.request.assert_not_called()


@pytest.mark.parametrize("phase", ["during_request", "backoff"])
def test_shutdown_does_not_publish_errors(manager, http, stop, phase):
    service = IntraTokenService(manager)
    stop.wait.side_effect = [False, True]
    if phase == "during_request":
        stop.is_set.side_effect = [False, True]
    http.request.side_effect = requests.Timeout()
    service._refresh_loop("demo", stop)
    http.request.assert_called_once()
    assert service.get_result() is None


def test_expiration_is_reported_once_per_tenant_in_order(manager, http, stop):
    service = IntraTokenService(manager)
    http.request.return_value = response(401, {})
    stop.wait.side_effect = [False]
    for tenant in ("demo", "missing"):
        service._refresh_loop(tenant, stop)
    http.request.assert_called_once()
    for tenant in ("demo", "missing"):
        name, result = service.get_result()
        assert (name, result.status) == (tenant, Status.REAUTH_REQUIRED)
    assert service.get_result() is None
