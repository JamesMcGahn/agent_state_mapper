from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ....cli import CLI
    from ...profiles import ProfileRegistry
    from ....models.profile import ProviderInstanceSelectors
    from ...browser.ports import InteractionPort
    from playwright.sync_api import Locator

from ....enums import INTRAVERSION
from ....models.provider_capture import TriggerCapture


class ProviderTriggerExtractor:

    def __init__(self, cli: CLI, profile_registry: ProfileRegistry):
        self._cli = cli
        self._profile_registry = profile_registry

    def extract(self, frame_port: InteractionPort) -> list[TriggerCapture]:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        provider_instance_selectors = profile.selectors.provider_instance
        captured_triggers = []

        trigger_items = frame_port.locator(provider_instance_selectors.trigger_items)
        for row in trigger_items.all():
            if not row.is_visible():
                continue

            extracted = self._extract_trigger(row, provider_instance_selectors)
            if extracted is not None:
                captured_triggers.append(extracted)
        return captured_triggers

    def _extract_trigger(
        self, row: Locator, selectors: ProviderInstanceSelectors
    ) -> TriggerCapture | None:
        trigger_name_loc = row.locator(selectors.trigger_name)
        if trigger_name_loc.count() != 1:
            return None

        trigger_name = trigger_name_loc.inner_text().strip()
        if not trigger_name:
            return None

        trigger_checkbox_loc = row.locator(selectors.trigger_checkbox)
        is_checked = None
        if trigger_checkbox_loc.count() == 1:
            is_checked = trigger_checkbox_loc.is_checked()

        return TriggerCapture(trigger_name, is_checked)
