from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .session.session_registry import SessionRegistry
    from ...enums import INTRAVERSION
    from ...cli import CLI
    from ...models.auth import AuthResult
    from ..browser.ports import BrowserPort
    from ..profiles import ProfileRegistry
    from .session.base_provider_session import BaseProviderSession
    from ...models.auth import IntraLogin

import time
from abc import ABC, abstractmethod

from ...models.auth import AuthValidationResponse


class BaseAuthService(ABC):

    def __init__(
        self,
        cli: CLI,
        session_registry: SessionRegistry,
        profile_registry: ProfileRegistry,
        provider: INTRAVERSION,
    ):
        self._cli = cli
        self._profile_registry = profile_registry
        self._session_registry = session_registry
        self._provider = provider

    def get_session(self, tenant: str) -> BaseProviderSession:
        return self._session_registry.for_provider(self._provider, tenant)

    @abstractmethod
    def validate(self, tenant: str) -> AuthValidationResponse:
        pass

    @abstractmethod
    def ensure_auth(
        self,
        creds: IntraLogin,
        browser_port: BrowserPort,
        force_login: bool = True,
    ) -> AuthResult:
        pass

    def can_attempt_login(self, tenant: str) -> bool:
        session = self.get_session(tenant)
        if not session.last_login_attempt:
            return True

        elapsed = time.time() - session.last_login_attempt
        return elapsed >= session.login_cool_down
