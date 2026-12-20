import json
from datetime import datetime, timedelta, timezone
from unittest.mock import call

import pytest
from requests import ConnectionError, Response

from agent_state_mapper.enums.menus import MAIN_RUN_MENU as Main
from agent_state_mapper.enums.menus import V10_RUN_MENU as V10
from agent_state_mapper.services.network import NetworkClient


def response(status, data, **headers):
    result = Response()
    result.status_code = status
    result.headers.update({"Content-Type": "application/json", **headers})
    result._content = json.dumps(data).encode()
    return result


@pytest.mark.parametrize(
    "failure, attempts, message",
    [
        (ConnectionError("offline"), 1, "Cannot reach network"),
        (
            response(400, {"error": "invalid_client", "description": "expired"}),
            1,
            "API key",
        ),
        (response(400, {"message": "Bad query"}), 1, "Bad query"),
        (response(401, {}), 1, "API key"),
        (response(403, {}), 1, "Access denied"),
        (
            response(404, {"error": {"type": "index", "reason": "missing"}}),
            1,
            "index - missing",
        ),
        (response(429, {}, **{"Retry-After": "3"}), 2, "rate limiting"),
        (response(503, {}), 2, "temporarily unavailable"),
    ],
)
def test_elk_failure_returns_to_menu_without_partial_export(
    offline, failure, attempts, message, capsys
):
    offline.cursor.fetchall.side_effect = [
        [("Demo", 42)],
        [("p", "East", "p", "id_avaya")],
        [],
        [],
        [],
    ]
    offline.cursor.fetchone.return_value = None
    offline.http.side_effect = [failure] * attempts
    offline.run(Main.BEFORE_MIGRATION, "North", 42, V10.STATE_MAPPING, False, V10.QUIT)
    assert offline.http.call_count == attempts
    assert message in capsys.readouterr().out
    assert not offline.reports.exists()
    if attempts == 2:
        delay = 3 if failure.status_code == 429 else 5
        assert call(delay) in offline.sleep.call_args_list


@pytest.mark.parametrize(
    "value, seconds",
    [
        ("2.5", 2.5),
        ("-1", 0),
        ("NaN", 60),
        ("inf", 60),
        ("invalid", 60),
        ("Wed, 21 Oct 2015 07:28:00 GMT", 0),
        ("21 Oct 2015 07:28:00", 0),
    ],
)
def test_retry_after(value, seconds):
    assert NetworkClient.parse_retry_after_time(value) == seconds


@pytest.mark.parametrize(
    "value",
    [
        "Wed, 21 Oct 2015 07:28:00 GMT",
        "21 Oct 2015 07:28:00",
        "Wed, 21 Oct 2015 09:28:00 +0200",
    ],
)
def test_future_retry_after_dates_use_utc(monkeypatch, value):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2015, 10, 21, 7, 27, 45, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr("agent_state_mapper.services.network.network_client.datetime", Clock)
    assert NetworkClient.parse_retry_after_time(value) == 15


def test_hour_windows_truncate_last_interval(offline):
    start = datetime(2025, 1, 1, 23, 15)
    middle = start + timedelta(hours=1)
    end = middle + timedelta(minutes=1)
    assert list(offline.app._elk_api.hour_windows(start, end)) == [
        (start, middle),
        (middle, end),
    ]


def test_invalid_day_range_does_not_query_elk(offline, providers):
    with pytest.raises(ValueError, match="day_range"):
        offline.app._elk_api.get_acd_state(None, providers[0], 0)
    offline.http.assert_not_called()


@pytest.mark.parametrize("include", [True, False])
def test_retry_then_prompt_for_unobserved_chat_with_rule(offline, include):
    offline.cursor.fetchall.side_effect = [
        [("Demo", 42)],
        [],
        [("c", "Chat", "c", "id_avaya")],
        [],
        [("c", "RuleOnly", None, 1)],
    ]
    offline.cursor.fetchone.return_value = None
    offline.http.side_effect = [response(502, {})] + [response(200, {})] * 24
    offline.run(
        Main.BEFORE_MIGRATION, "North", 42, V10.STATE_MAPPING, False, include, V10.QUIT
    )
    assert offline.http.call_count == 25
    assert offline.http.call_args_list[0] == offline.http.call_args_list[1]
    from openpyxl import load_workbook

    (path,) = offline.reports.rglob("*.xlsx")
    _, *rows = load_workbook(path).active.values
    assert any(row[0] == "Chat" and row[2] == "RuleOnly" for row in rows) is include


@pytest.mark.parametrize("content_type", ["text/plain", "application/json"])
def test_non_json_payload_preserves_server_diagnostics(offline, content_type):
    from agent_state_mapper.enums.http_method import HTTPMETHOD
    from agent_state_mapper.models.network.network_request import NetworkRequest

    reply = Response()
    reply.status_code = 502
    reply.headers["Content-Type"] = content_type
    reply._content = b"Gateway unavailable"
    offline.http.side_effect = [reply]
    request = NetworkRequest(HTTPMETHOD.GET, "https://elk.invalid")
    result = NetworkClient(offline.app._http_session).execute(request)
    assert result.status == 502
    assert result.data == "Gateway unavailable"


def test_elk_skips_missing_state_without_dropping_numeric_aux(offline):
    from agent_state_mapper.models.intra import State

    buckets = [
        {"key": None, "by_aux": {"buckets": [{"key": "ignored"}]}},
        {"key": "Ready", "by_aux": {"buckets": [{"key": 0}, {"key": None}]}},
    ]
    payload = {"aggregations": {"by_state": {"buckets": buckets}}}
    assert offline.app._elk_api._parse_state_aggregate(payload) == [
        State("Ready", "0"), State("Ready", "")
    ]


def test_rate_limit_without_retry_header_retries_same_window_once(offline, capsys):
    offline.cursor.fetchall.side_effect = [[("Demo", 42)], [("p", "East", "p", "id_avaya")], [], [], []]
    offline.cursor.fetchone.return_value = None
    offline.http.side_effect = [response(429, {"message": "busy"})] * 2
    offline.run(Main.BEFORE_MIGRATION, "North", 42, V10.STATE_MAPPING, False, V10.QUIT)
    first, retry = offline.http.call_args_list
    assert first == retry
    assert "rate limiting" in capsys.readouterr().out
    assert not offline.reports.exists()


def test_throttle_reset_restores_initial_interval(offline, monkeypatch):
    from agent_state_mapper.services.network import NetworkThrottle

    monkeypatch.setattr("agent_state_mapper.services.network.network_throttle.monotonic", lambda: 100)
    throttle = NetworkThrottle(offline.app.cli, interval=1)
    throttle.wait()
    throttle.set_wait_interval(4)
    throttle.wait()
    throttle.reset_wait_interval()
    throttle.wait()
    assert offline.sleep.call_args_list == [call(4), call(1)]
