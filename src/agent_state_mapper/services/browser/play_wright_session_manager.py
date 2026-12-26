from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..auth.session.base_provider_session import BaseProviderSession

    from ...models.browser import PlaywrightConfig
    from ...cli import CLI

import os

from playwright.sync_api import sync_playwright
from ...models.browser import PlaywrightSession
from .adapters import PlaywrightBrowserAdapter
from ..file.util import FileUtil


class PlaywrightSessionManager:

    def __init__(
        self,
        provider_session: BaseProviderSession,
        cli: CLI,
        config: PlaywrightConfig,
    ):
        self.provider_session = provider_session
        self._cli = cli
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.config = config

    def __enter__(self) -> PlaywrightSession:
        return self.start()

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def start(self) -> PlaywrightSession:
        try:
            app_data_playwright_path = FileUtil.create_folder_in_app_data("playwright")
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(app_data_playwright_path)
            self.playwright = sync_playwright().start()
            self.browser = self.playwright.chromium.launch(
                headless=self.config.headless, slow_mo=self.config.slow_mo
            )
            self.context = self.browser.new_context()

            cookies = self.provider_session.convert_jar_to_cookie_list()
            if self.config.load_cookies and cookies:
                self.context.add_cookies(cookies)

            self.page = self.context.new_page()

            return PlaywrightSession(
                browser_adapter=PlaywrightBrowserAdapter(self.page),
                page=self.page,
                context=self.context,
            )
        except Exception:
            self.close(save_cookies=False)
            raise

    def save_cookies(self) -> None:
        if not self.context:
            return

        cookies = self.context.cookies()
        self.provider_session.update_cookies_from_list(cookies)

    def close(self, save_cookies: bool = False) -> None:
        if save_cookies:
            self.save_cookies()

        if self.context:
            self.context.close()

        if self.browser:
            self.browser.close()

        if self.playwright:
            self.playwright.stop()

        self.page = None
        self.context = None
        self.browser = None
        self.playwright = None
