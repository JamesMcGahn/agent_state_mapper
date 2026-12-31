from __future__ import annotations

from typing import Protocol, Callable


from .interaction_port import InteractionPort


class BrowserPort(InteractionPort, Protocol):

    def goto(self, url: str) -> None: ...
    def reload_page(self) -> None: ...

    def is_current_url(
        self, url_part: str, exact: bool = False, case_sensitive: bool = False
    ) -> bool: ...

    def screenshot(self, path: str) -> None: ...

    def click_and_accept_alert_if_appears(
        self,
        selector: str,
        check_alert_text: str | None = None,
        timeout: int = 3000,
        click_timeout: int = 60000,
    ) -> bool: ...

    def frame_click_and_accept_alert_if_appears(
        self,
        frame_port: InteractionPort,
        click_selector: str,
        check_alert_text: str | None = None,
        timeout: int = 3000,
    ) -> bool: ...

    def frame_select_from_list_and_accept_alert_if_appears(
        self,
        frame_port: InteractionPort,
        list_selector: str,
        text_to_select: str,
        check_alert_text: str | None = None,
        timeout: int = 3000,
    ) -> bool: ...

    def wait_for_page_ready(self, timeout: int = 30000) -> None: ...

    def capture_response_json(
        self,
        url_contains: str,
        action: Callable[[], None],
        method: str = "POST",
        status: int | None = None,
        timeout: int = 30_000,
    ) -> dict: ...

    def is_closed(self) -> bool: ...
