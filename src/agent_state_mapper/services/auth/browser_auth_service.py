from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from . import BaseAuthService
    from ...models.auth import IntraLogin
    from ..browser.ports import BrowserPort
    from ..browser import PlaywrightSessionManager
from ...models.auth import AuthResult, AuthValidationResponse


from ...enums import AUTHSTATUS, INTRAVERSION


class BrowserAuthService:

    def __init__(
        self,
        providers: dict[INTRAVERSION, BaseAuthService],
    ):
        self._providers = providers

    def _get_provider_auth(self, provider: INTRAVERSION) -> BaseAuthService:
        provider_auth = self._providers.get(provider)
        if provider_auth is None:
            raise ValueError(f"Cant find AuthService for {provider}")
        return provider_auth

    def validate(self, provider: INTRAVERSION, tenant: str) -> AuthValidationResponse:
        auth_service = self._get_provider_auth(provider)
        return auth_service.validate(tenant)

    def can_attempt_login(self, provider: INTRAVERSION, tenant: str) -> bool:
        auth_service = self._get_provider_auth(provider)
        return auth_service.can_attempt_login(tenant)

    def ensure_auth(
        self,
        creds: IntraLogin,
        browser_port: BrowserPort,
        session_manager: PlaywrightSessionManager,
        force_login: bool = True,
    ) -> AuthResult:
        auth_service = self._get_provider_auth(creds.platform_version)
        provider_session = auth_service.get_session(creds.tenant)
        if session_manager.provider_session is not provider_session:
            raise ValueError(
                "Browser session does not match the authentication session."
            )
        result = auth_service.ensure_auth(creds, browser_port, force_login)
        if result.status == AUTHSTATUS.SUCCESS and provider_session.has_auth_cookies:
            session_manager.save_cookies()

        return result
