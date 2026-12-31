from __future__ import annotations

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from ....cli import CLI
    from ....models.provider import Provider
    from ...browser.ports import BrowserPort, InteractionPort
    from ...file import BinaryFileService
    from .provider_config_extractor import ProviderConfigExtractor
    from ...navigation.v10 import ProviderNavigator
    from .provider_screenshot_service import ProviderScreenshotService
    from .provider_trigger_extractor import ProviderTriggerExtractor

from pathlib import Path

from playwright.sync_api import Error as PlaywrightError

from ....enums import PROVIDERCAPTURESTEP
from ....errors.provider_capture import ProviderCaptureError
from ....errors.browser import BrowserClosedError
from ....models.provider_capture import (
    ProviderCapture,
    ProviderCaptureResult,
    ProviderCaptureState,
)


class ProviderCaptureService:

    def __init__(
        self,
        cli: CLI,
        provider_navigator: ProviderNavigator,
        config_extractor: ProviderConfigExtractor,
        trigger_extractor: ProviderTriggerExtractor,
        screenshot_service: ProviderScreenshotService,
        binary_file_service: BinaryFileService,
    ):
        self._cli = cli
        self._provider_navigator = provider_navigator
        self._config_extractor = config_extractor
        self._trigger_extractor = trigger_extractor
        self._screenshot_service = screenshot_service
        self._binary_file_service = binary_file_service

    def capture(
        self, browser_port: BrowserPort, provider: Provider, output_dir: Path
    ) -> ProviderCaptureResult:
        provider_capture = ProviderCapture(provider)
        capture_state = ProviderCaptureState()
        browser_closed = False
        browser_recovery_required = False
        try:
            self._capture_with_retry(
                browser_port,
                provider_capture,
                capture_state,
                output_dir,
                self._capture_configuration,
                "Configuration",
            )

            self._capture_with_retry(
                browser_port,
                provider_capture,
                capture_state,
                output_dir,
                self._capture_triggers,
                "Triggers",
            )
        except BrowserClosedError as e:
            browser_closed = True
            self._record_error(provider_capture, str(e), e)
        finally:
            if not browser_closed:
                try:
                    self._ensure_browser_open(browser_port)
                    browser_recovery_required = self._close_provider_form(
                        browser_port, provider_capture
                    )
                except BrowserClosedError as e:
                    browser_closed = True
                    self._record_error(provider_capture, str(e), e)
        provider_capture.errors.extend(
            error
            for error in capture_state.pending_errors.values()
            if error not in provider_capture.errors
        )
        return ProviderCaptureResult(
            capture=provider_capture,
            browser_recovery_required=browser_recovery_required,
            browser_closed=browser_closed,
        )

    def _capture_with_retry(
        self,
        browser_port: BrowserPort,
        capture: ProviderCapture,
        state: ProviderCaptureState,
        output_dir: Path,
        capture_step: Callable[
            [InteractionPort, ProviderCapture, ProviderCaptureState, Path], None
        ],
        step_name: str,
        max_attempts: int = 2,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("Max attempts are less than 1.")

        for attempt in range(1, max_attempts + 1):
            self._ensure_browser_open(browser_port)
            try:
                frame_port = self._ensure_provider_context(
                    browser_port, capture.provider
                )
                capture_step(frame_port, capture, state, output_dir)

                return
            except ProviderCaptureError as e:
                self._ensure_browser_open(browser_port)
                if e.retryable and attempt < max_attempts:

                    message = f"{capture.provider.name} - Retrying {step_name} - Attempt ({attempt + 1}/{max_attempts}) - {e}"

                    self._cli.print_warn(message)
                    continue

                self._record_error(capture, str(e), e)
                return

    def _close_provider_form(
        self, browser_port: BrowserPort, provider_capture: ProviderCapture
    ) -> bool:
        try:
            if self._provider_navigator.is_provider_modal_open(browser_port):
                self._provider_navigator.close_provider_form(browser_port)
            return False
        except PlaywrightError as e:
            self._ensure_browser_open(browser_port)
            self._record_error(
                provider_capture,
                "Failed to close provider form",
                e,
            )
            return True

    def _ensure_provider_context(
        self,
        browser_port: BrowserPort,
        provider: Provider,
    ) -> InteractionPort:
        try:
            return self._provider_navigator.ensure_provider_context(
                browser_port, provider
            )
        except ValueError as e:
            raise ProviderCaptureError(
                "Unable to select instance", retryable=False
            ) from e
        except AssertionError as e:
            raise ProviderCaptureError(
                "Provider modal doesnt match provider name"
            ) from e
        except PlaywrightError as e:
            raise ProviderCaptureError(
                "Failed to Verify the Provider Modal is Open."
            ) from e

    def _capture_configuration(
        self,
        frame_port: InteractionPort,
        capture: ProviderCapture,
        state: ProviderCaptureState,
        output_dir: Path,
    ) -> None:
        try:
            self._provider_navigator.switch_to_configuration(frame_port)
        except PlaywrightError as e:
            raise ProviderCaptureError(
                "Failed to switch to the Configuration tab"
            ) from e
        extraction_step = PROVIDERCAPTURESTEP.CONFIGURATION_EXTRACTION
        if not state.is_completed(extraction_step):
            try:
                capture.configuration = self._config_extractor.extract(frame_port)
                state.mark_completed(extraction_step)
            except PlaywrightError as e:
                raise ProviderCaptureError(
                    "Failed to capture Configuration settings"
                ) from e
            except ValueError as e:
                self._record_pending_error(
                    provider=capture.provider,
                    state=state,
                    step=extraction_step,
                    message="Failed to extract Configuration settings",
                    exception=e,
                )

        screenshot_step = PROVIDERCAPTURESTEP.CONFIGURATION_SCREENSHOT
        if not state.is_completed(screenshot_step):
            try:
                image_bytes = self._screenshot_service.capture_configuration(frame_port)
                path = self._binary_file_service.write(
                    image_bytes, output_dir / "configuration.png", print_error=False
                )
                capture.screenshots.append(path)
                state.mark_completed(screenshot_step)
            except PlaywrightError as e:
                raise ProviderCaptureError(
                    "Failed to capture screenshot of Configuration"
                ) from e
            except (ValueError, RuntimeError, OSError) as e:
                raise ProviderCaptureError(
                    "Failed to capture screenshot of Configuration",
                    retryable=False,
                ) from e

    def _capture_triggers(
        self,
        frame_port: InteractionPort,
        capture: ProviderCapture,
        state: ProviderCaptureState,
        output_dir: Path,
    ) -> None:
        try:
            self._provider_navigator.switch_to_triggers(frame_port)
        except PlaywrightError as e:
            raise ProviderCaptureError("Failed to switch to the Triggers tab") from e

        extraction_step = PROVIDERCAPTURESTEP.TRIGGER_EXTRACTION
        if not state.is_completed(extraction_step):
            try:
                capture.triggers = self._trigger_extractor.extract(frame_port)
                state.mark_completed(extraction_step)
            except PlaywrightError as e:
                raise ProviderCaptureError("Failed to capture Trigger settings") from e
            except ValueError as e:
                self._record_pending_error(
                    provider=capture.provider,
                    state=state,
                    step=extraction_step,
                    message="Failed to extract Trigger settings",
                    exception=e,
                )

        screenshot_step = PROVIDERCAPTURESTEP.TRIGGER_SCREENSHOT
        if not state.is_completed(screenshot_step):
            try:
                image_bytes = self._screenshot_service.capture_triggers(frame_port)
                path = self._binary_file_service.write(
                    image_bytes, output_dir / "triggers.png", print_error=False
                )
                capture.screenshots.append(path)
                state.mark_completed(screenshot_step)
            except PlaywrightError as e:
                raise ProviderCaptureError(
                    "Failed to capture screenshot of Triggers"
                ) from e
            except (ValueError, RuntimeError, OSError) as e:
                raise ProviderCaptureError(
                    "Failed to capture screenshot of Triggers",
                    retryable=False,
                ) from e

    def _format_error(
        self, provider: Provider, message: str, exception: Exception
    ) -> str:
        original_error = exception.__cause__ or exception
        return f"{provider.name} - {message} - {type(original_error).__name__}"

    def _record_error(
        self, capture: ProviderCapture, message: str, exception: Exception
    ) -> None:
        error_msg = self._format_error(capture.provider, message, exception)
        if error_msg not in capture.errors:
            self._cli.print_error(error_msg)
            capture.errors.append(error_msg)

    def _record_pending_error(
        self,
        provider: Provider,
        state: ProviderCaptureState,
        step: PROVIDERCAPTURESTEP,
        message: str,
        exception: Exception,
    ) -> None:
        error_msg = self._format_error(provider, message, exception)
        if state.pending_errors.get(step) != error_msg:
            self._cli.print_warn(error_msg)

        state.mark_failed(step, error_msg)

    def _ensure_browser_open(self, browser_port: BrowserPort) -> None:
        if browser_port.is_closed():
            raise BrowserClosedError("Browser closed during provider capture.")
