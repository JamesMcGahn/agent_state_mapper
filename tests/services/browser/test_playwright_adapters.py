from contextlib import nullcontext
from inspect import signature
from unittest.mock import Mock, call, create_autospec

import pytest
from playwright.sync_api import Locator, Page, TimeoutError

from agent_state_mapper.models.browser import ScrollMetrics
from agent_state_mapper.services.browser.adapters import (
    PlaywrightBrowserAdapter,
    PlaywrightInteractionAdapter,
)
from agent_state_mapper.services.browser.ports import BrowserPort, InteractionPort


@pytest.fixture
def page():
    return Mock(spec=Page)


def test_navigation_and_screenshot(page):
    browser = PlaywrightBrowserAdapter(page)
    page.url = "https://example.invalid/Providers"
    browser.goto(page.url)
    page.goto.assert_called_once_with(page.url)
    assert browser.is_current_url("providers")
    assert not browser.is_current_url("providers", case_sensitive=True)
    assert not browser.is_current_url("Providers", exact=True)
    browser.reload_page()
    browser.wait_for_page_ready(500)
    browser.screenshot("config.png")
    page.reload.assert_called_once()
    page.wait_for_load_state.assert_called_once_with("domcontentloaded", timeout=500)
    page.screenshot.assert_called_once_with(path="config.png")


def test_is_closed_matches_browser_port_signature():
    assert signature(PlaywrightBrowserAdapter.is_closed) == signature(BrowserPort.is_closed)


def test_is_closed_tracks_page_closure(page):
    page.is_closed.side_effect = [False, True]
    browser = PlaywrightBrowserAdapter(page)

    assert browser.is_closed() is False
    assert browser.is_closed() is True
    assert page.is_closed.call_args_list == [call(), call()]


def test_capture_registers_filter_before_submit(page):
    browser = PlaywrightBrowserAdapter(page)
    info = Mock()
    info.value.json.return_value = {"ok": True}
    page.expect_response.return_value = nullcontext(info)

    def submit():
        predicate = page.expect_response.call_args.args[0]
        candidate = Mock(url="https://example.invalid/token", status=200)
        candidate.request.method = "GET"
        assert not predicate(candidate)
        candidate.request.method = "POST"
        assert predicate(candidate)
        candidate.status = 400
        assert not predicate(candidate)
        browser.fill("#user", "demo")
        browser.click("#submit")

    assert browser.capture_response_json("/token", submit, "post", 200, 500) == {
        "ok": True
    }
    page.locator.return_value.fill.assert_called_once_with("demo", timeout=30000)
    page.locator.return_value.click.assert_called_once()
    page.wait_for_load_state.assert_called_once_with("networkidle", timeout=500)
    with pytest.raises(ValueError, match="not supported"):
        browser.capture_response_json("/token", submit, "INVALID")
    page.expect_response.assert_called_once()


@pytest.mark.parametrize("target", ["page", "frame", "list"])
@pytest.mark.parametrize("message", ["confirm login", "unrelated", None])
def test_dialog_is_scoped_to_one_action(page, target, message):
    browser = PlaywrightBrowserAdapter(page)
    frame = create_autospec(InteractionPort, instance=True, spec_set=True)
    dialog = Mock(message=message)

    def emit(*args, **kwargs):
        if message:
            page.on.call_args.args[1](dialog)

    if target == "page":
        page.locator.return_value.click.side_effect = emit
        accepted = browser.click_and_accept_alert_if_appears("#submit", "login")
    elif target == "frame":
        frame.click.side_effect = emit
        accepted = browser.frame_click_and_accept_alert_if_appears(
            frame, "#submit", "login"
        )
        frame.click.assert_called_once_with("#submit")
    else:
        frame.select_exact_item_from_list.side_effect = emit
        accepted = browser.frame_select_from_list_and_accept_alert_if_appears(
            frame, "li", "North", "login"
        )
        frame.select_exact_item_from_list.assert_called_once_with("li", "North")
    assert accepted == (message == "confirm login")
    assert dialog.accept.called == accepted
    assert dialog.dismiss.called == (message == "unrelated")
    page.remove_listener.assert_called_once_with("dialog", page.on.call_args.args[1])


def test_missing_frame_item_removes_dialog_handler(page):
    browser = PlaywrightBrowserAdapter(page)
    frame = create_autospec(InteractionPort, instance=True, spec_set=True)
    frame.select_exact_item_from_list.side_effect = ValueError("missing instance")
    with pytest.raises(ValueError, match="missing instance"):
        browser.frame_select_from_list_and_accept_alert_if_appears(frame, "li", "North")
    page.remove_listener.assert_called_once_with("dialog", page.on.call_args.args[1])


def test_click_failure_still_removes_dialog_handler(page):
    page.locator.return_value.click.side_effect = TimeoutError("no button")
    with pytest.raises(TimeoutError):
        PlaywrightBrowserAdapter(page).click_and_accept_alert_if_appears("button")
    page.remove_listener.assert_called_once_with("dialog", page.on.call_args.args[1])


def test_exact_match_in_nested_frame_skips_partial_match(page):
    popup = PlaywrightBrowserAdapter(page).frame_locator("main").frame_locator("popup")
    items = popup.locator("li")
    rows = [Mock(), Mock()]
    rows[0].inner_text.return_value = "ACD 10"
    rows[1].inner_text.return_value = " ACD 1 "
    items.count.return_value = len(rows)
    items.nth.side_effect = rows.__getitem__
    popup.select_exact_item_from_list("li", "ACD 1")
    rows[0].click.assert_not_called()
    rows[1].click.assert_called_once()
    with pytest.raises(ValueError, match="WFM"):
        popup.select_exact_item_from_list("li", "WFM")
    popup.click_all_items_in_list("li", 900)
    for row in rows:
        row.click.assert_called_with(timeout=900)
    page.locator.assert_not_called()


@pytest.mark.parametrize(
    "method,state", [("exists", "attached"), ("is_visible", "visible")]
)
def test_visibility_checks_return_false_on_timeout(page, method, state):
    check = getattr(PlaywrightBrowserAdapter(page), method)
    wait = page.locator.return_value.wait_for
    assert check("#element", 25)
    wait.assert_called_once_with(state=state, timeout=25)
    wait.side_effect = TimeoutError("missing")
    assert not check("#element", 25)


def test_loading_cycle_waits_for_disappearance_only_if_seen(page):
    browser = PlaywrightBrowserAdapter(page)
    wait = page.locator.return_value.wait_for
    browser.wait_for_loading_cycle(".busy", 50, 500)
    assert wait.call_args_list == [
        call(state="visible", timeout=50),
        call(state="hidden", timeout=500),
    ]
    wait.reset_mock()
    wait.side_effect = TimeoutError("already loaded")
    browser.wait_for_loading_cycle(".busy")
    wait.assert_called_once()


def test_text_and_attribute_handling(page):
    browser = PlaywrightBrowserAdapter(page)
    item = browser.locator("item")
    item.inner_text.return_value = "  Name "
    assert browser.has_text_content("item", "Name")
    item.inner_text.side_effect = TimeoutError("missing")
    assert not browser.has_text_content("item", "Name")
    item.text_content.return_value = None
    assert browser.text_content("item") == ""
    item.locator.return_value.get_attribute.return_value = None
    assert browser.get_attribute_inside_parent(item, "a", "href") == ""
    browser.click_inside_parent(item, "button", timeout=30, no_wait_after=True)
    item.locator.return_value.click.assert_called_once_with(
        timeout=30, no_wait_after=True
    )


def test_strict_text_filter_escapes_regex_characters(page):
    browser = PlaywrightBrowserAdapter(page)
    browser.find_by_has_text("tr", "td", "a.b", strict_exact=True)
    pattern = page.locator.call_args.kwargs["has_text"]
    assert pattern.search("a.b")
    assert not pattern.search("axb")
    assert not pattern.search("prefix a.b")
    parent = Mock()
    browser.find_child_by_has_text(parent, "tr", "td", "example")
    parent.locator.assert_called_once_with("tr")
    page.locator.assert_called_with("td", has_text="example")


@pytest.fixture(params=["page", "frame"])
def interaction(page, request):
    browser = PlaywrightBrowserAdapter(page)
    if request.param == "frame":
        return browser.frame_locator("#provider")
    return browser


def test_element_screenshot_returns_png_bytes_at_css_scale(interaction):
    locator = Mock(spec=Locator)
    png = b"\x89PNG\r\n\x1a\n"
    locator.screenshot.return_value = png

    assert interaction.screenshot_element(locator=locator, timeout=750) == png
    locator.screenshot.assert_called_once_with(
        type="png", scale="css", animations="disabled", timeout=750
    )


def test_scroll_metrics_preserve_fractional_position(interaction):
    locator = Mock(spec=Locator)
    locator.evaluate.return_value = {
        "client_height": 520,
        "scroll_height": 1881,
        "scroll_top": 123.5,
    }

    assert interaction.get_scroll_metrics(locator=locator) == ScrollMetrics(
        520, 1881, 123.5
    )
    locator.evaluate.assert_called_once()
    assert locator.evaluate.call_args.kwargs["timeout"] == 30000


@pytest.mark.parametrize(
    ("requested", "actual"),
    [(1560, 1361), (123.5, 123.5), (0, 0)],
    ids=["clamped-final-scroll", "restore-fractional-position", "top"],
)
def test_scroll_to_returns_actual_position(interaction, requested, actual):
    locator = Mock(spec=Locator)
    locator.evaluate.return_value = actual

    assert (
        interaction.scroll_to(locator=locator, position=requested, timeout=500)
        == actual
    )
    locator.evaluate.assert_called_once()
    kwargs = locator.evaluate.call_args.kwargs
    assert kwargs["arg"] == requested
    assert kwargs["timeout"] == 500


@pytest.mark.parametrize(
    "method", ["screenshot_element", "get_scroll_metrics", "scroll_to"]
)
def test_capture_methods_match_interaction_port(method):
    assert signature(getattr(PlaywrightInteractionAdapter, method)) == signature(
        getattr(InteractionPort, method)
    )


def test_wait_for_text_uses_exact_playwright_expectation(interaction, monkeypatch):
    expect = Mock()
    monkeypatch.setattr(
        "agent_state_mapper.services.browser.adapters.playwright_interaction_adapter.expect",
        expect,
    )
    title = "Edit Provider Instance - Production"
    interaction.wait_for_text("#title", title, timeout=750)

    interaction.container.locator.assert_called_once_with("#title")
    expect.assert_called_once_with(interaction.container.locator.return_value)
    expect.return_value.to_have_text.assert_called_once_with(title, timeout=750)


def test_wait_for_text_propagates_mismatch(page, monkeypatch):
    expect = Mock()
    monkeypatch.setattr(
        "agent_state_mapper.services.browser.adapters.playwright_interaction_adapter.expect",
        expect,
    )
    expect.return_value.to_have_text.side_effect = AssertionError("title mismatch")
    with pytest.raises(AssertionError, match="title mismatch"):
        PlaywrightBrowserAdapter(page).wait_for_text("#title", "Production")
    expect.return_value.to_have_text.assert_called_once_with(
        "Production", timeout=30000
    )
