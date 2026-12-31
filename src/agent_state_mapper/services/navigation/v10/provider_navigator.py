from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Locator

    from ....cli import CLI
    from ....models.profile import ProviderSelectors
    from ....models.provider import Provider
    from ...browser.ports import BrowserPort, InteractionPort
    from ...profiles import ProfileRegistry

from ....enums import INTRAVERSION, PROVIDER_CATEGORY


class ProviderNavigator:

    def __init__(self, cli: CLI, profile_registry: ProfileRegistry):
        self._cli = cli
        self._profile_registry = profile_registry

    def navigate_to_providers(
        self, tenant: str, browser_port: BrowserPort, force_reload: bool = False
    ) -> None:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        path = f"https://{tenant}.intradiem.com/{profile.selectors.providers.page_path}"
        if not browser_port.is_current_url(url_part=path, exact=True):
            browser_port.goto(path)
        elif force_reload:
            browser_port.reload_page()

        browser_port.wait_for_page_ready()

    def _get_category_title(
        self, category: PROVIDER_CATEGORY, selectors: ProviderSelectors
    ) -> str:
        match category:
            case PROVIDER_CATEGORY.ACD:
                return selectors.acd_category_title
            case PROVIDER_CATEGORY.WFM:
                return selectors.wfm_category_title
            case PROVIDER_CATEGORY.CHAT:
                return selectors.chat_category_title
            case _:
                raise ValueError(f"Provider Category {category} not supported")

    def _find_provider_card(
        self,
        browser_port: BrowserPort,
        provider: Provider,
        selectors: ProviderSelectors,
    ) -> Locator:

        provider_category = browser_port.find_by_has_text(
            selectors.category_items,
            selectors.category_header,
            self._get_category_title(provider.provider_category, selectors),
            True,
        )

        provider_card = browser_port.find_child_by_has_text(
            provider_category,
            selectors.provider_cards,
            selectors.provider_name,
            provider.provider_type,
            True,
        )
        provider_card.wait_for(state="visible", timeout=5000)
        return provider_card

    def open_provider_form(
        self, browser_port: BrowserPort, provider: Provider
    ) -> InteractionPort:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        provider_selectors = profile.selectors.providers
        provider_card = self._find_provider_card(
            browser_port, provider, provider_selectors
        )

        browser_port.click_inside_parent(
            provider_card,
            profile.selectors.providers.provider_edit_button,
            no_wait_after=True,
        )

        frame_port = browser_port.frame_locator(
            profile.selectors.provider_instance.provider_modal_frame
        )

        frame_port.wait_visible(profile.selectors.provider_instance.instances_button)
        return frame_port

    def select_provider_instance(
        self, browser_port: BrowserPort, frame_port: InteractionPort, provider: Provider
    ) -> None:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        provider_instance_selectors = profile.selectors.provider_instance
        frame_port.click(provider_instance_selectors.instances_button)

        frame_port.click(provider_instance_selectors.provider_instance_dropdown_arrow)

        browser_port.frame_select_from_list_and_accept_alert_if_appears(
            frame_port,
            provider_instance_selectors.provider_instance_dropdown_items,
            provider.name,
            check_alert_text=profile.selectors.providers.switch_instance_alert_text,
        )

    def switch_to_configuration(self, frame_port: InteractionPort) -> None:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        provider_instance_selectors = profile.selectors.provider_instance
        frame_port.click(provider_instance_selectors.configuration_button)
        frame_port.wait_visible(provider_instance_selectors.configuration_container)

    def switch_to_triggers(self, frame_port: InteractionPort) -> None:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        selectors = profile.selectors.provider_instance

        frame_port.click(selectors.triggers_button)
        frame_port.wait_visible(selectors.triggers_container)

    def close_provider_form(self, browser_port: BrowserPort) -> None:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        selectors = profile.selectors.provider_instance
        browser_port.click(selectors.provider_modal_close_button)
        browser_port.wait_hidden(selectors.provider_modal_frame)

    def verify_selected_instance(
        self, browser_port: BrowserPort, provider: Provider, timeout: int = 30_000
    ) -> None:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        modal_title = profile.selectors.provider_instance.provider_modal_title
        expected_title = f"Edit Provider Instance - {provider.name}"
        browser_port.wait_for_text(modal_title, expected_title, timeout)

    def ensure_provider_context(
        self, browser_port: BrowserPort, provider: Provider
    ) -> InteractionPort:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        frame_port = browser_port.frame_locator(
            profile.selectors.provider_instance.provider_modal_frame
        )
        if not self.is_provider_modal_open(browser_port):
            frame_port = self.open_provider_form(browser_port, provider)
        try:
            self.verify_selected_instance(browser_port, provider, 2_000)
        except AssertionError:
            self.select_provider_instance(browser_port, frame_port, provider)
            self.verify_selected_instance(browser_port, provider)
        return frame_port

    def is_provider_modal_open(self, browser_port: BrowserPort) -> bool:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)

        return browser_port.is_visible(
            profile.selectors.provider_instance.provider_modal_frame,
            timeout=3_000,
        )

    def recover_provider_page(self, tenant: str, browser_port: BrowserPort) -> None:
        self.navigate_to_providers(tenant, browser_port, force_reload=True)
        if self.is_provider_modal_open(browser_port):
            self.close_provider_form(browser_port)

        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        selectors = profile.selectors.providers

        categories = browser_port.locator(selectors.category_items)
        browser_port.wait_for_locator_visible(categories.first)
