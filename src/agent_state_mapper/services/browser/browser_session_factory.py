from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..auth.session.session_registry import SessionRegistry
    from ...cli import CLI
    from ...enums import INTRAVERSION
from ...models.browser import PlaywrightConfig
from .play_wright_session_manager import PlaywrightSessionManager


class BrowserSessionFactory:

    def __init__(self, cli: CLI, session_registry: SessionRegistry):
        self.session_registry = session_registry
        self._cli = cli
        self.config = PlaywrightConfig()

    def create_session(
        self,
        provider: INTRAVERSION,
        tenant: str,
        config: PlaywrightConfig | None = None,
    ) -> PlaywrightSessionManager:
        if config is None:
            config = self.config

        return PlaywrightSessionManager(
            provider_session=self.session_registry.for_provider(provider, tenant),
            cli=self._cli,
            config=config,
        )
