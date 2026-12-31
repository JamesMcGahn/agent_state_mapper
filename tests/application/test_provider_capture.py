"""Exercise the capture services constructed by App without starting a browser."""

from io import BytesIO
from unittest.mock import Mock

from PIL import Image

from agent_state_mapper.enums import INTRAVERSION, PROVIDER_CATEGORY
from agent_state_mapper.models.browser import ScrollMetrics
from agent_state_mapper.models.provider import Provider
from agent_state_mapper.models.provider_capture import (
    ConfigurationField,
    TriggerCapture,
)
from agent_state_mapper.services.browser.ports import BrowserPort, InteractionPort


def test_capture_uses_shared_application_dependencies(offline):
    app = offline.app
    capture = app._v10_provider_capture_service
    assert capture._cli is app.cli
    assert capture._provider_navigator is app._v10_provider_navigator
    assert capture._config_extractor is app._v10_provider_config_extractor
    assert capture._trigger_extractor is app._v10_provider_trigger_extractor
    assert capture._screenshot_service is app._v10_provider_screenshot_service
    assert capture._binary_file_service is app._binary_file_service
    assert (
        capture._screenshot_service._image_stitching_service
        is app._image_stitching_service
    )

    for service in (
        capture._provider_navigator,
        capture._config_extractor,
        capture._trigger_extractor,
        capture._screenshot_service,
    ):
        assert service._profile_registry is app._profile_registry
        assert service._cli is app.cli


def png(color):
    with Image.new("RGB", (2, 2), color) as image, BytesIO() as output:
        image.save(output, format="PNG")
        return output.getvalue()


def test_app_captures_both_tabs_and_saves_stitched_images(offline, tmp_path):
    app = offline.app
    provider = Provider("Production", "guid", "guid", PROVIDER_CATEGORY.ACD, "Avaya")
    modal = app._profile_registry.get_profile(
        INTRAVERSION.V10
    ).selectors.provider_instance
    browser = Mock(spec=BrowserPort)
    browser.is_closed.return_value = False
    browser.is_visible.return_value = True
    frame = Mock(spec=InteractionPort)
    browser.frame_locator.return_value = frame

    config, triggers = Mock(), Mock()
    config_row, trigger_row = Mock(), Mock()
    config.all.return_value = [config_row]
    triggers.all.return_value = [trigger_row]
    label, value = Mock(), Mock()
    label.count.return_value = 1
    label.inner_text.return_value = "Enabled"
    value.locator.return_value.count.return_value = 1
    value.locator.return_value.is_checked.return_value = True
    config_row.locator.side_effect = {
        modal.configuration_header: label,
        modal.configuration_value_container: value,
    }.__getitem__
    name, checkbox = Mock(), Mock()
    name.count.return_value = checkbox.count.return_value = 1
    name.inner_text.return_value = "Break"
    checkbox.is_checked.return_value = False
    trigger_row.locator.side_effect = {
        modal.trigger_name: name,
        modal.trigger_checkbox: checkbox,
    }.__getitem__

    config_panel, trigger_panel = Mock(), Mock()
    frame.locator.side_effect = {
        modal.configuration_items: config,
        modal.trigger_items: triggers,
        modal.configuration_scroll_container: config_panel,
        modal.triggers_scroll_container: trigger_panel,
    }.__getitem__
    frame.get_scroll_metrics.side_effect = {
        config_panel: ScrollMetrics(2, 3, 0),
        trigger_panel: ScrollMetrics(2, 2, 0),
    }.__getitem__
    frame.scroll_to.side_effect = [0, 1, 0, 0, 0]
    frame.screenshot_element.side_effect = [png("red"), png("blue"), png("white")]
    directory = tmp_path / "screenshots" / provider.name

    result = app._v10_provider_capture_service.capture(browser, provider, directory)

    assert not result.browser_closed
    assert not result.browser_recovery_required
    assert result.capture.errors == []
    assert result.capture.configuration == [ConfigurationField("Enabled", True)]
    assert result.capture.triggers == [TriggerCapture("Break", False)]
    assert result.capture.screenshots == [
        directory / "configuration.png",
        directory / "triggers.png",
    ]
    with Image.open(result.capture.screenshots[0]) as image:
        assert image.size == (2, 3)
        assert image.getpixel((0, 0)) == (255, 0, 0, 255)
        assert image.getpixel((0, 2)) == (0, 0, 255, 255)
    with Image.open(result.capture.screenshots[1]) as image:
        assert image.size == (2, 2)
        assert image.getpixel((0, 0)) == (255, 255, 255, 255)
    browser.wait_hidden.assert_called_once_with(modal.provider_modal_frame)
    offline.http.assert_not_called()
    offline.sql.assert_not_called()
    offline.maria.assert_not_called()
