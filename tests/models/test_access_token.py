from types import SimpleNamespace

import pytest

from agent_state_mapper.models.network import AccessToken, access_token


@pytest.fixture
def token(monkeypatch, now):
    # Replace only this module's clock so pytest and other libraries keep real time.
    clock = SimpleNamespace(monotonic=lambda: now)
    monkeypatch.setattr(access_token, "time", clock)
    return AccessToken("test-token", expires_at=1060)


@pytest.mark.parametrize(
    "now, expired",
    [(999.9, False), (1000, True), (1000.1, True), (1061, True)],
)
def test_default_expiration_buffer(token, expired):
    assert token.is_expired() is expired


@pytest.mark.parametrize(
    "buffer_seconds, now, expired",
    [(0, 1059.9, False), (0, 1060, True), (15.5, 1044, False), (15.5, 1044.5, True)],
)
def test_custom_expiration_buffer(token, buffer_seconds, expired):
    assert token.is_expired(buffer_seconds=buffer_seconds) is expired
