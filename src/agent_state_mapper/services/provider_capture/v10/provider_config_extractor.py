from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ....cli import CLI
    from ...profiles import ProfileRegistry
    from ....models.profile import ProviderInstanceSelectors
    from ...browser.ports import InteractionPort
    from playwright.sync_api import Locator

from ....enums import INTRAVERSION
from ....models.provider_capture import ConfigurationField


class ProviderConfigExtractor:

    def __init__(self, cli: CLI, profile_registry: ProfileRegistry):
        self._cli = cli
        self._profile_registry = profile_registry

    def extract(self, frame_port: InteractionPort) -> list[ConfigurationField]:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        provider_instance_selectors = profile.selectors.provider_instance
        config_fields = []

        configuration_items = frame_port.locator(
            provider_instance_selectors.configuration_items
        )
        for row in configuration_items.all():
            if not row.is_visible():
                continue

            extracted = self._extract_field(row, provider_instance_selectors)
            if extracted is not None:
                config_fields.append(extracted)
        return config_fields

    def _extract_field(
        self, row: Locator, selectors: ProviderInstanceSelectors
    ) -> ConfigurationField | None:
        config_header = row.locator(selectors.configuration_header)
        if config_header.count() == 0:
            return None

        config_header_text = config_header.inner_text().strip()

        if not config_header_text:
            return None

        config_value_container = row.locator(selectors.configuration_value_container)
        value = self._extract_value(config_value_container, selectors)

        return ConfigurationField(config_header_text, value)

    def _extract_value(
        self, container: Locator, selectors: ProviderInstanceSelectors
    ) -> str | bool | list[str] | None:
        check_box = container.locator(selectors.configuration_checkbox)
        if check_box.count() == 1:
            return check_box.is_checked()

        drop_down = container.locator(selectors.configuration_dropdown)
        if drop_down.count() == 1:
            return drop_down.input_value()

        text_field = container.locator(selectors.configuration_text_input)
        if text_field.count() == 1:
            return text_field.input_value()

        password_field = container.locator(selectors.configuration_password)
        if password_field.count() == 1:
            return password_field.input_value()

        return None
