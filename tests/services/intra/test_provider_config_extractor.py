from dataclasses import replace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Locator

from agent_state_mapper.enums import INTRAVERSION
from agent_state_mapper.models.provider_capture import ConfigurationField
from agent_state_mapper.services.browser.ports import InteractionPort
from agent_state_mapper.services.intra.v10.provider_config_extractor import (
    ProviderConfigExtractor,
)
from agent_state_mapper.services.profiles import ProfileRegistry


@pytest.fixture
def registry(cli):
    return ProfileRegistry(cli)


@pytest.fixture
def extractor(cli, registry):
    return ProviderConfigExtractor(cli, registry)


@pytest.fixture
def selectors(registry):
    return registry.get_profile(INTRAVERSION.V10).selectors.provider_instance


@pytest.fixture
def frame():
    return Mock(spec=InteractionPort)


def make_row(selectors, label, control=None, value=None, *, count=1):
    row = Mock(spec=Locator)
    row.is_visible.return_value = True
    header = Mock(spec=Locator)
    header.count.return_value = int(label is not None)
    header.inner_text.return_value = label
    container = Mock(spec=Locator)
    row.locator.side_effect = {
        selectors.configuration_header: header,
        selectors.configuration_value_container: container,
    }.__getitem__

    missing = Mock(spec=Locator)
    missing.count.return_value = 0
    match = Mock(spec=Locator)
    match.count.return_value = count
    if isinstance(value, bool):
        match.is_checked.return_value = value
    else:
        match.input_value.return_value = value
    container.locator.side_effect = lambda selector: (
        match if selector == control else missing
    )
    return row


@pytest.mark.parametrize(
    ("control", "value"),
    [
        ("configuration_checkbox", True),
        ("configuration_checkbox", False),
        ("configuration_dropdown", "Selected option"),
        ("configuration_text_input", "  keep spaces  "),
        ("configuration_text_input", ""),
        ("configuration_text_input", "0030"),
        ("configuration_password", "synthetic-test-value"),
    ],
)
def test_extract_trims_label_and_preserves_value(
    extractor, frame, selectors, control, value
):
    row = make_row(selectors, "  Setting\n", getattr(selectors, control), value)
    frame.locator.return_value.all.return_value = [row]

    assert extractor.extract(frame) == [ConfigurationField("Setting", value)]


def test_extract_skips_hidden_rows_headings_and_blank_labels_in_place(
    extractor, frame, selectors
):
    hidden = Mock(spec=Locator)
    hidden.is_visible.return_value = False
    frame.locator.return_value.all.return_value = [
        make_row(selectors, None),
        make_row(selectors, "Port", selectors.configuration_text_input, "443"),
        hidden,
        make_row(selectors, " \t ", selectors.configuration_checkbox, True),
        make_row(selectors, "Enabled", selectors.configuration_checkbox, False),
    ]

    assert extractor.extract(frame) == [
        ConfigurationField("Port", "443"),
        ConfigurationField("Enabled", False),
    ]
    hidden.locator.assert_not_called()


def test_extract_keeps_named_fields_without_a_single_supported_value(
    extractor, frame, selectors
):
    frame.locator.return_value.all.return_value = [
        make_row(
            selectors, "Mapping", selectors.configuration_field_button, "Configure"
        ),
        make_row(selectors, "Unknown"),
        make_row(selectors, "Options", selectors.configuration_checkbox, True, count=2),
    ]

    assert extractor.extract(frame) == [
        ConfigurationField("Mapping", None),
        ConfigurationField("Unknown", None),
        ConfigurationField("Options", None),
    ]


def test_extract_empty_configuration(extractor, frame):
    frame.locator.return_value.all.return_value = []
    assert extractor.extract(frame) == []


def test_extract_uses_updated_v10_profile(extractor, frame, registry, selectors):
    profile = registry.get_profile(INTRAVERSION.V10)
    custom = replace(
        selectors,
        configuration_items=".custom-row",
        configuration_header=".custom-label",
        configuration_value_container=".custom-value",
        configuration_text_input=".custom-input",
    )
    registry.set_profile(
        replace(profile, selectors=replace(profile.selectors, provider_instance=custom))
    )
    frame.locator.return_value.all.return_value = [
        make_row(custom, "Port", custom.configuration_text_input, "80")
    ]

    assert extractor.extract(frame) == [ConfigurationField("Port", "80")]
    frame.locator.assert_called_once_with(".custom-row")
