from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Locator
    from ....cli import CLI
    from ...profiles import ProfileRegistry
    from ...image import ImageStitchingService
    from ...browser.ports import InteractionPort
    from ....models.browser import ScrollMetrics

from ....enums import INTRAVERSION
from ....models.image import ImageSegment


class ProviderScreenshotService:

    def __init__(
        self,
        cli: CLI,
        profile_registry: ProfileRegistry,
        image_stitching_service: ImageStitchingService,
    ):
        self._cli = cli
        self._profile_registry = profile_registry
        self._image_stitching_service = image_stitching_service

    def capture_configuration(self, frame_port: InteractionPort) -> bytes:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        scroll_container = (
            profile.selectors.provider_instance.configuration_scroll_container
        )
        return self._capture_scrollable_container(frame_port, scroll_container)

    def capture_triggers(self, frame_port: InteractionPort) -> bytes:
        profile = self._profile_registry.get_profile(INTRAVERSION.V10)
        scroll_container = profile.selectors.provider_instance.triggers_scroll_container
        return self._capture_scrollable_container(frame_port, scroll_container)

    def _capture_scrollable_container(
        self, frame_port: InteractionPort, selector: str
    ) -> bytes:
        scroll_cont = frame_port.locator(selector)
        frame_port.wait_for_locator_visible(scroll_cont)
        scroll_metrics = frame_port.get_scroll_metrics(scroll_cont)

        if (
            scroll_metrics.client_height <= 0
            or scroll_metrics.scroll_height < scroll_metrics.client_height
        ):
            raise ValueError(
                f"Invalid scroll metrics: client_height={scroll_metrics.client_height}, scroll_height={scroll_metrics.scroll_height}"
            )

        try:
            images = self._capture_segments(frame_port, scroll_cont, scroll_metrics)
        finally:
            frame_port.scroll_to(scroll_cont, scroll_metrics.scroll_top)

        return self._image_stitching_service.stitch_vertical(images)

    def _capture_segments(
        self, frame_port: InteractionPort, locator: Locator, metrics: ScrollMetrics
    ) -> list[ImageSegment]:
        segments: list[ImageSegment] = []
        position = 0
        previous_offset = -1

        while True:
            actual_scroll_pos = frame_port.scroll_to(locator, position)
            rounded_actual_pos = round(actual_scroll_pos)
            if rounded_actual_pos <= previous_offset:
                raise RuntimeError("Scroll position failed to advance.")

            image_bytes = frame_port.screenshot_element(locator)
            segments.append(ImageSegment(image_bytes, rounded_actual_pos))
            if rounded_actual_pos + metrics.client_height >= metrics.scroll_height:
                break
            previous_offset = rounded_actual_pos
            position = actual_scroll_pos + metrics.client_height

        return segments
