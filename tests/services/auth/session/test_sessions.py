from time import time

import pytest
from requests import Response

from agent_state_mapper.enums import INTRAVERSION as Version
from agent_state_mapper.services.auth.session import SessionRegistry


def test_registry_scopes_sessions_by_version_and_tenant():
    registry = SessionRegistry()
    first = registry.for_provider(Version.V10, "one")
    assert first.provider_name == Version.V10
    assert first.has_cookies and not first.has_token
    second = registry.for_provider(Version.V11, "one")
    assert second is not first and second.has_token
    registry.set_current_session(Version.V10, "one")
    registry.clear_session(Version.V10, "two")
    assert registry.current_session() is first
    registry.clear_session(Version.V10, "one")
    assert registry.current_session() is None
    assert registry.for_provider(Version.V10, "one") is not first
    assert registry.for_provider(Version.V11, "one") is second
    registry.clear_all()
    assert registry.for_provider(Version.V11, "one") is not second
    with pytest.raises(ValueError):
        registry.for_provider(Version.UNKNOWN, "one")


def test_cookie_round_trip_filters_foreign_and_expired_entries():
    session = SessionRegistry().for_provider(Version.V11, "demo")
    expiry = int(time()) + 3600
    allowed = {
        "name": "KEYCLOAK_SESSION",
        "value": "test",
        "path": "/",
        "secure": True,
        "domain": ".intradiem.com",
        "httpOnly": True,
        "sameSite": "Lax",
        "expires": expiry,
    }
    legacy = dict(allowed, name="KEYCLOAK_SESSION_LEGACY", expires=-1)
    session.update_cookies_from_list(
        [
            allowed,
            legacy,
            dict(allowed, name="old", expires=1),
            dict(allowed, domain="notintradiem.com"),
            dict(allowed, domain=""),
        ]
    )
    assert session.has_valid_auth_cookies()
    assert session.convert_jar_to_cookie_list() == [
        allowed,
        {k: v for k, v in legacy.items() if k != "expires"},
    ]
    with session.build_session() as http:
        http.cookies.clear()
        assert session.has_valid_auth_cookies()
    session.update_cookies_from_list([allowed])
    assert not session.has_valid_auth_cookies()
    session.update_cookies_from_list([allowed, dict(legacy, expires=1)])
    assert not session.has_valid_auth_cookies()


def test_http_cookie_updates_preserve_unrelated_browser_cookies():
    session = SessionRegistry().for_provider(Version.V11, "demo")
    session.update_cookies_from_list(
        [
            {"name": "existing", "value": "old", "domain": "demo.intradiem.com"},
            {"name": "other", "value": "kept", "domain": "demo.intradiem.com"},
        ]
    )
    response = Response()
    response.cookies.set("existing", "new", domain="demo.intradiem.com")
    response.cookies.set("added", "ok", domain="demo.intradiem.com")
    response.cookies.set("ignored", "foreign", domain="outside.invalid")
    session.update_cookies_from_res(response)
    assert session.cookie_jar.get_dict() == {
        "existing": "new",
        "other": "kept",
        "added": "ok",
    }
