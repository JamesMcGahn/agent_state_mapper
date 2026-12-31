from __future__ import annotations

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from ..ports import InteractionPort

from playwright.sync_api import Dialog, Page

from .playwright_interaction_adapter import PlaywrightInteractionAdapter


class PlaywrightBrowserAdapter(PlaywrightInteractionAdapter):

    def __init__(self, page: Page):
        super().__init__(page)
        self._page = page

    def goto(self, url: str) -> None:
        self._page.goto(url)

    def reload_page(self) -> None:
        self._page.reload()

    def is_closed(self) -> bool:
        return self._page.is_closed()

    def is_current_url(
        self, url_part: str, exact: bool = False, case_sensitive: bool = False
    ) -> bool:

        current_url = self._page.url
        if not case_sensitive:
            current_url = current_url.lower()
            url_part = url_part.lower()

        if exact:
            return current_url == url_part

        return url_part in current_url

    def screenshot(self, path: str) -> None:
        self._page.screenshot(path=path)

    def _handle_dialog(
        self, dialog: Dialog, check_alert_text: str | None, result: dict[str, bool]
    ):
        message = dialog.message
        if check_alert_text and check_alert_text not in message:
            dialog.dismiss()
            result["result"] = False
            return

        dialog.accept()
        result["result"] = True

    def click_and_accept_alert_if_appears(
        self,
        selector: str,
        check_alert_text: str | None = None,
        timeout: int = 3000,
        click_timeout: int = 60000,
    ) -> bool:
        result = {"result": False}

        def handler(dialog: Dialog) -> None:
            self._handle_dialog(dialog, check_alert_text, result)

        self._page.on("dialog", handler)

        try:
            self._page.locator(selector).click(timeout=click_timeout)
            self._page.wait_for_timeout(timeout)
            return result["result"]
        finally:
            self._page.remove_listener("dialog", handler)

    def frame_select_from_list_and_accept_alert_if_appears(
        self,
        frame_port: InteractionPort,
        list_selector: str,
        text_to_select: str,
        check_alert_text: str | None = None,
        timeout: int = 3000,
    ) -> bool:
        result = {
            "appeared": False,
            "accepted": False,
            "message": None,
        }

        def handle_dialog(dialog: Dialog) -> None:
            result["appeared"] = True
            result["message"] = dialog.message

            if check_alert_text and check_alert_text not in dialog.message:
                dialog.dismiss()
                return

            dialog.accept()
            result["accepted"] = True

        self._page.on("dialog", handle_dialog)

        try:
            frame_port.select_exact_item_from_list(
                list_selector,
                text_to_select,
            )

            if not result["appeared"] and timeout > 0:
                self._page.wait_for_timeout(timeout)

            return result["accepted"]

        finally:
            self._page.remove_listener("dialog", handle_dialog)

    def frame_click_and_accept_alert_if_appears(
        self,
        frame_port: InteractionPort,
        click_selector: str,
        check_alert_text: str | None = None,
        timeout: int = 3000,
    ) -> bool:
        result = {"result": False}

        def handler(dialog: Dialog) -> None:
            self._handle_dialog(dialog, check_alert_text, result)

        self._page.on("dialog", handler)

        try:
            frame_port.click(click_selector)
            self._page.wait_for_timeout(timeout)
            return result["result"]
        finally:
            self._page.remove_listener("dialog", handler)

    def wait_for_page_ready(self, timeout: int = 30000) -> None:
        self._page.wait_for_load_state("domcontentloaded", timeout=timeout)

    def capture_response_json(
        self,
        url_contains: str,
        action: Callable[[], None],
        method: str = "POST",
        status: int | None = None,
        timeout: int = 30_000,
    ) -> dict:

        method = method.upper()
        if method not in (
            "POST",
            "PATCH",
            "GET",
            "DELETE",
        ):
            raise ValueError(
                f"Method type {method} passed to capture_response_json is not supported."
            )

        with self._page.expect_response(
            lambda r: url_contains in r.url
            and r.request.method == method
            and (status is None or r.status == status),
            timeout=timeout,
        ) as response_info:
            action()
            self._page.wait_for_load_state("networkidle", timeout=timeout)
        payload = response_info.value.json()
        return payload
