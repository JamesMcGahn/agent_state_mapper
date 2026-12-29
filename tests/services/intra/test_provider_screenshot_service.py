from io import BytesIO
from unittest.mock import Mock, call

import pytest
from PIL import Image
from playwright.sync_api import Locator, TimeoutError

from agent_state_mapper.enums import INTRAVERSION
from agent_state_mapper.models.browser import ScrollMetrics
from agent_state_mapper.models.image import ImageSegment
from agent_state_mapper.services.browser.ports import InteractionPort
from agent_state_mapper.services.image import ImageStitchingService
from agent_state_mapper.services.intra.v10.provider_screenshot_service import (
    ProviderScreenshotService,
)
from agent_state_mapper.services.profiles import ProfileRegistry


@pytest.fixture
def frame():
    port = Mock(spec=InteractionPort)
    port.locator.return_value = Mock(spec=Locator)
    return port


@pytest.fixture
def stitcher():
    return Mock(spec=ImageStitchingService)


@pytest.fixture
def service(cli, stitcher):
    return ProviderScreenshotService(cli, ProfileRegistry(cli), stitcher)


@pytest.mark.parametrize(
    ("tab", "height", "total", "start", "requests"),
    [
        ("configuration", 520, 1881, 123.5, [0, 520, 1040, 1560]),
        ("triggers", 525, 667, 70, [0, 525]),
        ("configuration", 520, 520, 0, [0]),
        ("triggers", 100, 200, 0, [0, 100]),
    ],
    ids=["configuration", "triggers", "single-screen", "exact-fit"],
)
def test_capture_stitches_visible_regions_and_restores_position(
    cli, frame, tab, height, total, start, requests
):
    registry = ProfileRegistry(cli)
    service = ProviderScreenshotService(cli, registry, ImageStitchingService())
    selectors = registry.get_profile(INTRAVERSION.V10).selectors.provider_instance
    selector = getattr(selectors, f"{tab}_scroll_container")
    locator = frame.locator.return_value
    frame.get_scroll_metrics.return_value = ScrollMetrics(height, total, start)
    top = start

    def scroll(target, position):
        nonlocal top
        assert target is locator
        top = min(position, total - height)
        return top

    # Encode each row number in its color so gaps and misplaced overlaps are visible.
    with Image.new("RGBA", (2, total)) as content:
        content.putdata(
            [(y // 256, y % 256, x, 255) for y in range(total) for x in range(2)]
        )

        def screenshot(target):
            assert target is locator
            with content.crop((0, top, 2, top + height)) as crop, BytesIO() as buffer:
                crop.save(buffer, format="PNG")
                return buffer.getvalue()

        frame.scroll_to.side_effect = scroll
        frame.screenshot_element.side_effect = screenshot
        result = getattr(service, f"capture_{tab}")(frame)

        with Image.open(BytesIO(result)) as stitched:
            assert stitched.format == "PNG"
            assert stitched.size == content.size
            assert stitched.tobytes() == content.tobytes()

    frame.locator.assert_called_once_with(selector)
    frame.wait_for_locator_visible.assert_called_once_with(locator)
    frame.get_scroll_metrics.assert_called_once_with(locator)
    assert frame.scroll_to.call_args_list == [
        call(locator, y) for y in [*requests, start]
    ]
    assert frame.screenshot_element.call_count == len(requests)
    assert top == start


def test_partial_scroll_preserves_precision_and_rounds_only_pixel_offsets(
    service, frame, stitcher
):
    locator = frame.locator.return_value
    frame.get_scroll_metrics.return_value = ScrollMetrics(520, 1881, 25.5)
    frame.scroll_to.side_effect = [0, 500.25, 1020.25, 1360.8, 25.5]
    frame.screenshot_element.side_effect = [b"a", b"b", b"c", b"d"]

    service.capture_configuration(frame)

    assert frame.scroll_to.call_args_list == [
        call(locator, y) for y in (0, 520, 1020.25, 1540.25, 25.5)
    ]
    stitcher.stitch_vertical.assert_called_once_with(
        [
            ImageSegment(b"a", 0),
            ImageSegment(b"b", 500),
            ImageSegment(b"c", 1020),
            ImageSegment(b"d", 1361),
        ]
    )


@pytest.mark.parametrize("height,total", [(0, 100), (-1, 100), (100, 99)])
def test_invalid_metrics_fail_before_scrolling(service, frame, stitcher, height, total):
    frame.get_scroll_metrics.return_value = ScrollMetrics(height, total, 0)
    with pytest.raises(ValueError, match="Invalid scroll metrics"):
        service.capture_configuration(frame)
    frame.scroll_to.assert_not_called()
    frame.screenshot_element.assert_not_called()
    stitcher.stitch_vertical.assert_not_called()


@pytest.mark.parametrize(
    "next_top", [520, 519, 520.25], ids=["stalled", "backward", "same-pixel"]
)
def test_no_progress_aborts_before_duplicate_capture(
    service, frame, stitcher, next_top
):
    frame.get_scroll_metrics.return_value = ScrollMetrics(520, 1881, 12.5)
    frame.scroll_to.side_effect = [0, 520, next_top, 12.5]
    with pytest.raises(RuntimeError):
        service.capture_configuration(frame)
    assert frame.screenshot_element.call_count == 2
    assert frame.scroll_to.call_args == call(frame.locator.return_value, 12.5)
    stitcher.stitch_vertical.assert_not_called()


def test_screenshot_failure_restores_scroll_and_skips_stitching(
    service, frame, stitcher
):
    frame.get_scroll_metrics.return_value = ScrollMetrics(525, 667, 42)
    frame.scroll_to.side_effect = [0, 142, 42]
    frame.screenshot_element.side_effect = [b"first", TimeoutError("capture failed")]
    with pytest.raises(TimeoutError, match="capture failed"):
        service.capture_triggers(frame)
    assert frame.scroll_to.call_args == call(frame.locator.return_value, 42)
    stitcher.stitch_vertical.assert_not_called()


def test_scroll_is_restored_before_stitch_failure(service, frame, stitcher):
    frame.get_scroll_metrics.return_value = ScrollMetrics(525, 667, 18)
    frame.scroll_to.side_effect = [0, 142, 18]

    def fail(segments):
        assert frame.scroll_to.call_args == call(frame.locator.return_value, 18)
        raise ValueError("invalid PNG")

    stitcher.stitch_vertical.side_effect = fail
    with pytest.raises(ValueError, match="invalid PNG"):
        service.capture_triggers(frame)
