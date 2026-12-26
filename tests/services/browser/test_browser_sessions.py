from unittest.mock import Mock

import pytest
from playwright.sync_api import Error

from agent_state_mapper.enums import INTRAVERSION as Version
from agent_state_mapper.models.browser import PlaywrightConfig
from agent_state_mapper.services.auth.session import SessionRegistry
from agent_state_mapper.services.browser import (
    BrowserSessionFactory,
    play_wright_session_manager,
)


@pytest.fixture
def driver(monkeypatch, tmp_path):
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))
    monkeypatch.setattr(
        play_wright_session_manager.FileUtil,
        "create_folder_in_app_data",
        lambda _: tmp_path,
    )
    driver = Mock()
    monkeypatch.setattr(
        play_wright_session_manager,
        "sync_playwright",
        Mock(return_value=Mock(start=lambda: driver)),
    )
    return driver


@pytest.mark.parametrize("load", [True, False])
def test_browser_context_does_not_replace_saved_session_on_exit(driver, cli, load):
    registry = SessionRegistry()
    config = PlaywrightConfig(load_cookies=load, headless=True, slow_mo=0)
    manager = BrowserSessionFactory(cli, registry).create_session(
        Version.V11, "north", config
    )
    session = registry.for_provider(Version.V11, "north")
    session.update_cookies_from_list(
        [{"name": "saved", "value": "before", "domain": ".intradiem.com"}]
    )
    browser = driver.chromium.launch.return_value
    context = browser.new_context.return_value
    with pytest.raises(RuntimeError, match="cancelled"), manager as active:
        driver.chromium.launch.assert_called_once_with(headless=True, slow_mo=0)
        assert active.context is context
        assert active.page is context.new_page.return_value
        if load:
            context.add_cookies.assert_called_once_with(
                session.convert_jar_to_cookie_list()
            )
        else:
            context.add_cookies.assert_not_called()
        raise RuntimeError("cancelled")
    context.cookies.assert_not_called()
    assert session.cookie_jar["saved"] == "before"
    context.close.assert_called_once()
    browser.close.assert_called_once()
    driver.stop.assert_called_once()
    assert (
        manager.page is manager.context is manager.browser is manager.playwright is None
    )


def test_close_can_explicitly_save_cookies(driver, cli):
    manager = BrowserSessionFactory(cli, SessionRegistry()).create_session(
        Version.V11, "north"
    )
    active = manager.start()
    active.context.cookies.return_value = [
        {"name": "fresh", "value": "example", "domain": ".intradiem.com"}
    ]
    manager.close(save_cookies=True)
    manager.close(save_cookies=True)
    active.context.cookies.assert_called_once()
    assert manager.provider_session.cookie_jar["fresh"] == "example"
    driver.stop.assert_called_once()


def test_launch_failure_stops_driver_without_saving_cookies(driver, cli):
    manager = BrowserSessionFactory(cli, SessionRegistry()).create_session(
        Version.V10, "north"
    )
    driver.chromium.launch.side_effect = Error("no browser")
    with pytest.raises(Error, match="no browser"):
        manager.start()
    driver.stop.assert_called_once()
    assert manager.context is None
