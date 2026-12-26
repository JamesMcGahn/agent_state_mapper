from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...services.browser.ports import BrowserPort

from dataclasses import dataclass
from playwright.sync_api import Page, BrowserContext


@dataclass
class PlaywrightSession:
    browser_adapter: BrowserPort
    page: Page
    context: BrowserContext
