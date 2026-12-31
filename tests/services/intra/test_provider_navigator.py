from dataclasses import replace
from unittest.mock import Mock, call

import pytest
from playwright.sync_api import Page, TimeoutError

from agent_state_mapper.enums import INTRAVERSION, PROVIDER_CATEGORY
from agent_state_mapper.models.provider import Provider
from agent_state_mapper.services.browser.adapters import PlaywrightBrowserAdapter
from agent_state_mapper.services.browser.ports import BrowserPort
from agent_state_mapper.services.intra.v10.provider_navigator import ProviderNavigator
from agent_state_mapper.services.profiles import ProfileRegistry


@pytest.fixture
def registry(cli):
    return ProfileRegistry(cli)


@pytest.fixture
def navigator(cli, registry):
    return ProviderNavigator(cli, registry)


@pytest.fixture
def selectors(registry):
    return registry.get_profile(INTRAVERSION.V10).selectors


@pytest.fixture
def provider():
    return Provider("Production", "guid", "guid", PROVIDER_CATEGORY.ACD, "Avaya")


@pytest.mark.parametrize("already_there", [True, False])
def test_navigation_always_waits_for_providers(navigator, already_there):
    browser = Mock(spec=BrowserPort)
    browser.is_current_url.return_value = already_there
    url = "https://tenant.intradiem.com/ManagerConsole/Delivery/Providers.aspx"

    navigator.navigate_to_providers("tenant", browser)

    expected = [call.is_current_url(url_part=url, exact=True)]
    if not already_there:
        expected.append(call.goto(url))
    assert browser.mock_calls == [*expected, call.wait_for_page_ready()]


@pytest.mark.parametrize(
    ("category", "title"),
    [
        (PROVIDER_CATEGORY.ACD, "ACD"),
        (PROVIDER_CATEGORY.CHAT, "Chat&Messaging"),
        (PROVIDER_CATEGORY.WFM, "WFM"),
    ],
)
def test_open_scopes_provider_type_to_category(
    navigator, selectors, provider, category, title
):
    browser = Mock(spec=BrowserPort)
    group = browser.find_by_has_text.return_value
    card = browser.find_child_by_has_text.return_value
    listing = selectors.providers
    modal = selectors.provider_instance

    frame = navigator.open_provider_form(
        browser, replace(provider, provider_category=category)
    )

    browser.find_by_has_text.assert_called_once_with(
        listing.category_items, listing.category_header, title, True
    )
    browser.find_child_by_has_text.assert_called_once_with(
        group,
        listing.provider_cards,
        listing.provider_name,
        provider.provider_type,
        True,
    )
    card.wait_for.assert_called_once_with(state="visible", timeout=5000)
    browser.click_inside_parent.assert_called_once_with(
        card, listing.provider_edit_button, no_wait_after=True
    )
    browser.frame_locator.assert_called_once_with(modal.provider_modal_frame)
    assert frame is browser.frame_locator.return_value
    frame.wait_visible.assert_called_once_with(modal.instances_button)


def test_unsupported_category_does_not_open_a_card(navigator, provider):
    browser = Mock(spec=BrowserPort)
    with pytest.raises(ValueError, match="INTRA"):
        navigator.open_provider_form(
            browser, replace(provider, provider_category=PROVIDER_CATEGORY.INTRA)
        )
    browser.find_by_has_text.assert_not_called()


def test_missing_card_stops_before_edit(navigator, provider):
    browser = Mock(spec=BrowserPort)
    browser.find_child_by_has_text.return_value.wait_for.side_effect = TimeoutError(
        "missing card"
    )
    with pytest.raises(TimeoutError, match="missing card"):
        navigator.open_provider_form(browser, provider)
    browser.click_inside_parent.assert_not_called()
    browser.frame_locator.assert_not_called()


def test_select_instance_and_visit_tabs_then_close_on_parent(
    navigator, selectors, provider
):
    page = Mock(spec=Page)
    browser = PlaywrightBrowserAdapter(page)
    modal = selectors.provider_instance
    frame = navigator.open_provider_form(browser, provider)
    content = page.frame_locator.return_value
    content.reset_mock()
    items = content.locator.return_value
    items.count.return_value = 2
    similar, exact = Mock(), Mock()
    similar.inner_text.return_value = "Production Backup"
    exact.inner_text.return_value = provider.name
    items.nth.side_effect = [similar, exact]
    dialog = Mock(message=selectors.providers.switch_instance_alert_text)
    exact.click.side_effect = lambda **kwargs: page.on.call_args.args[1](dialog)

    navigator.select_provider_instance(browser, frame, provider)

    assert content.mock_calls[:5] == [
        call.locator(modal.instances_button),
        call.locator().click(timeout=30000),
        call.locator(modal.provider_instance_dropdown_arrow),
        call.locator().click(timeout=30000),
        call.locator(modal.provider_instance_dropdown_items),
    ]
    similar.click.assert_not_called()
    exact.click.assert_called_once()
    dialog.accept.assert_called_once()

    content.reset_mock()
    navigator.switch_to_configuration(frame)
    navigator.switch_to_triggers(frame)
    assert content.mock_calls == [
        call.locator(modal.configuration_button),
        call.locator().click(timeout=30000),
        call.locator(modal.configuration_container),
        call.locator().wait_for(state="visible", timeout=30000),
        call.locator(modal.triggers_button),
        call.locator().click(timeout=30000),
        call.locator(modal.triggers_container),
        call.locator().wait_for(state="visible", timeout=30000),
    ]

    page.reset_mock()
    navigator.close_provider_form(browser)
    assert page.mock_calls == [
        call.locator(modal.provider_modal_close_button),
        call.locator().click(timeout=30000),
        call.locator(modal.provider_modal_frame),
        call.locator().wait_for(state="hidden", timeout=30000),
    ]


def test_missing_instance_propagates_error_and_removes_listener(
    navigator, selectors, provider
):
    page = Mock(spec=Page)
    browser = PlaywrightBrowserAdapter(page)
    frame = browser.frame_locator(selectors.provider_instance.provider_modal_frame)
    items = page.frame_locator.return_value.locator.return_value
    items.count.return_value = 1
    items.nth.return_value.inner_text.return_value = "Production Backup"

    with pytest.raises(ValueError, match="Production"):
        navigator.select_provider_instance(browser, frame, provider)

    items.nth.return_value.click.assert_not_called()
    page.remove_listener.assert_called_once_with("dialog", page.on.call_args.args[1])


def test_close_uses_updated_profile_and_propagates_timeout(navigator, registry):
    profile = registry.get_profile(INTRAVERSION.V10)
    modal = replace(
        profile.selectors.provider_instance,
        provider_modal_close_button="#close",
        provider_modal_frame="#editor",
    )
    registry.set_profile(
        replace(profile, selectors=replace(profile.selectors, provider_instance=modal))
    )
    browser = Mock(spec=BrowserPort)
    browser.wait_hidden.side_effect = TimeoutError("still open")

    with pytest.raises(TimeoutError, match="still open"):
        navigator.close_provider_form(browser)
    assert browser.mock_calls == [call.click("#close"), call.wait_hidden("#editor")]


def test_verify_selected_instance_uses_profile_title_and_full_instance_name(
    navigator, registry, provider
):
    profile = registry.get_profile(INTRAVERSION.V10)
    modal = replace(
        profile.selectors.provider_instance, provider_modal_title="#editor-title"
    )
    registry.set_profile(
        replace(profile, selectors=replace(profile.selectors, provider_instance=modal))
    )
    browser = Mock(spec=BrowserPort)
    instance = replace(provider, name="Production - West (2)")

    navigator.verify_selected_instance(browser, instance)

    browser.wait_for_text.assert_called_once_with(
        "#editor-title", "Edit Provider Instance - Production - West (2)", 30_000
    )


def test_verify_selected_instance_propagates_stale_title(navigator, provider):
    browser = Mock(spec=BrowserPort)
    browser.wait_for_text.side_effect = AssertionError(
        "still showing Production Backup"
    )

    with pytest.raises(AssertionError, match="Production Backup"):
        navigator.verify_selected_instance(browser, provider)


def test_verify_selected_instance_forwards_custom_timeout(
    navigator, provider, selectors
):
    browser = Mock(spec=BrowserPort)
    navigator.verify_selected_instance(browser, provider, timeout=750)
    browser.wait_for_text.assert_called_once_with(
        selectors.provider_instance.provider_modal_title,
        "Edit Provider Instance - Production",
        750,
    )


def test_context_reuses_matching_modal_without_reselecting(
    navigator, provider, selectors
):
    browser = Mock(spec=BrowserPort)
    browser.is_visible.return_value = True
    modal = selectors.provider_instance

    frame = navigator.ensure_provider_context(browser, provider)

    browser.is_visible.assert_called_once_with(
        modal.provider_modal_frame, timeout=3_000
    )
    browser.frame_locator.assert_called_once_with(modal.provider_modal_frame)
    assert frame is browser.frame_locator.return_value
    browser.wait_for_text.assert_called_once_with(
        modal.provider_modal_title, "Edit Provider Instance - Production", 2_000
    )
    browser.click_inside_parent.assert_not_called()
    browser.frame_select_from_list_and_accept_alert_if_appears.assert_not_called()


@pytest.mark.parametrize("modal_open", [True, False], ids=["existing", "reopened"])
def test_context_reselects_and_verifies_using_current_frame(
    navigator, provider, selectors, monkeypatch, modal_open
):
    browser = Mock(spec=BrowserPort)
    browser.is_visible.return_value = modal_open
    opened = Mock()
    monkeypatch.setattr(navigator, "open_provider_form", opened)
    browser.wait_for_text.side_effect = [AssertionError("stale title"), None]
    expected_frame = (
        browser.frame_locator.return_value if modal_open else opened.return_value
    )
    modal = selectors.provider_instance

    frame = navigator.ensure_provider_context(browser, provider)

    if modal_open:
        opened.assert_not_called()
    else:
        opened.assert_called_once_with(browser, provider)
    assert frame is expected_frame
    browser.frame_select_from_list_and_accept_alert_if_appears.assert_called_once_with(
        frame,
        modal.provider_instance_dropdown_items,
        provider.name,
        check_alert_text=selectors.providers.switch_instance_alert_text,
    )
    assert browser.wait_for_text.call_count == 2
    for check in browser.wait_for_text.call_args_list:
        assert check.args[:2] == (
            modal.provider_modal_title,
            "Edit Provider Instance - Production",
        )


def test_context_does_not_return_frame_if_reselection_fails(navigator, provider):
    browser = Mock(spec=BrowserPort)
    browser.is_visible.return_value = True
    browser.wait_for_text.side_effect = [
        AssertionError("old title"),
        AssertionError("still wrong"),
    ]

    with pytest.raises(AssertionError, match="still wrong"):
        navigator.ensure_provider_context(browser, provider)

    browser.frame_select_from_list_and_accept_alert_if_appears.assert_called_once()


def test_context_propagates_browser_failure_without_reselecting(navigator, provider):
    browser = Mock(spec=BrowserPort)
    browser.is_visible.return_value = True
    browser.wait_for_text.side_effect = TimeoutError("frame detached")

    with pytest.raises(TimeoutError, match="frame detached"):
        navigator.ensure_provider_context(browser, provider)

    browser.frame_select_from_list_and_accept_alert_if_appears.assert_not_called()


@pytest.mark.parametrize("already_there", [True, False])
def test_recovery_reloads_or_navigates_once(navigator, selectors, already_there):
    browser = Mock(spec=BrowserPort)
    browser.is_current_url.return_value = already_there
    browser.is_visible.return_value = False
    url = "https://tenant.intradiem.com/ManagerConsole/Delivery/Providers.aspx"

    navigator.recover_provider_page("tenant", browser)

    navigation = call.reload_page() if already_there else call.goto(url)
    assert browser.mock_calls[:3] == [
        call.is_current_url(url_part=url, exact=True),
        navigation,
        call.wait_for_page_ready(),
    ]
    assert browser.goto.call_count + browser.reload_page.call_count == 1
    browser.click.assert_not_called()
    browser.locator.assert_called_once_with(selectors.providers.category_items)
    browser.wait_for_locator_visible.assert_called_once_with(
        browser.locator.return_value.first
    )


def test_recovery_closes_remaining_modal(navigator, selectors):
    browser = Mock(spec=BrowserPort)
    browser.is_visible.return_value = True
    modal = selectors.provider_instance

    navigator.recover_provider_page("tenant", browser)

    browser.click.assert_called_once_with(modal.provider_modal_close_button)
    browser.wait_hidden.assert_called_once_with(modal.provider_modal_frame)
    browser.wait_for_locator_visible.assert_called_once()


@pytest.mark.parametrize(
    ("failure", "modal_open"),
    [
        ("reload_page", False),
        ("wait_for_locator_visible", False),
        ("click", True),
        ("wait_hidden", True),
    ],
)
def test_recovery_propagates_browser_failures(navigator, failure, modal_open):
    browser = Mock(spec=BrowserPort)
    browser.is_current_url.return_value = True
    browser.is_visible.return_value = modal_open
    getattr(browser, failure).side_effect = TimeoutError(failure)

    with pytest.raises(TimeoutError, match=failure):
        navigator.recover_provider_page("tenant", browser)
