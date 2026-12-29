from dataclasses import replace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Locator

from agent_state_mapper.enums import INTRAVERSION
from agent_state_mapper.models.provider_capture import TriggerCapture
from agent_state_mapper.services.browser.ports import InteractionPort
from agent_state_mapper.services.intra.v10.provider_trigger_extractor import (
    ProviderTriggerExtractor,
)
from agent_state_mapper.services.profiles import ProfileRegistry


@pytest.fixture
def registry(cli):
    return ProfileRegistry(cli)


@pytest.fixture
def extractor(cli, registry):
    return ProviderTriggerExtractor(cli, registry)


@pytest.fixture
def selectors(registry):
    return registry.get_profile(INTRAVERSION.V10).selectors.provider_instance


@pytest.fixture
def frame():
    return Mock(spec=InteractionPort)


def make_row(selectors, name, checked=True, *, name_count=1, checkbox_count=1):
    row = Mock(spec=Locator)
    row.is_visible.return_value = True
    label = Mock(spec=Locator)
    label.count.return_value = name_count
    label.inner_text.return_value = name
    checkbox = Mock(spec=Locator)
    checkbox.count.return_value = checkbox_count
    checkbox.is_checked.return_value = checked
    row.locator.side_effect = {
        selectors.trigger_name: label,
        selectors.trigger_checkbox: checkbox,
    }.__getitem__
    return row, checkbox


def test_extract_preserves_order_and_distinguishes_disabled_from_unknown(
    extractor, frame, selectors
):
    enabled, _ = make_row(selectors, "  Advanced\n")
    unknown, _ = make_row(selectors, "Schedule", checkbox_count=2)
    disabled, _ = make_row(selectors, "Break", checked=False)
    hidden = Mock(spec=Locator)
    hidden.is_visible.return_value = False
    frame.locator.return_value.all.return_value = [enabled, hidden, unknown, disabled]

    assert extractor.extract(frame) == [
        TriggerCapture("Advanced", True),
        TriggerCapture("Schedule", None),
        TriggerCapture("Break", False),
    ]
    hidden.locator.assert_not_called()


@pytest.mark.parametrize("count", [0, 2], ids=["missing", "multiple"])
def test_unknown_state_keeps_name_without_reading_checkbox(
    extractor, frame, selectors, count
):
    row, checkbox = make_row(selectors, "Advanced", checkbox_count=count)
    frame.locator.return_value.all.return_value = [row]

    assert extractor.extract(frame) == [TriggerCapture("Advanced", None)]
    checkbox.is_checked.assert_not_called()


@pytest.mark.parametrize(
    ("name", "count"),
    [("Missing", 0), ("Ambiguous", 2), (" \t\n", 1)],
    ids=["missing", "multiple", "blank"],
)
def test_unusable_name_skips_only_that_row(extractor, frame, selectors, name, count):
    invalid, checkbox = make_row(selectors, name, name_count=count)
    valid, _ = make_row(selectors, "Advanced")
    frame.locator.return_value.all.return_value = [invalid, valid]

    assert extractor.extract(frame) == [TriggerCapture("Advanced", True)]
    checkbox.is_checked.assert_not_called()


def test_empty_trigger_list(extractor, frame):
    frame.locator.return_value.all.return_value = []
    assert extractor.extract(frame) == []


def test_extract_uses_updated_v10_selectors(extractor, registry, selectors, frame):
    profile = registry.get_profile(INTRAVERSION.V10)
    custom = replace(
        selectors,
        trigger_items=".custom-row",
        trigger_name=".custom-label",
        trigger_checkbox=".custom-checkbox",
    )
    registry.set_profile(
        replace(profile, selectors=replace(profile.selectors, provider_instance=custom))
    )
    row, _ = make_row(custom, "Advanced", checked=False)
    frame.locator.return_value.all.return_value = [row]

    assert extractor.extract(frame) == [TriggerCapture("Advanced", False)]
    frame.locator.assert_called_once_with(custom.trigger_items)
