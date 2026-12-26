from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ...auth.session import BaseProviderSession, SessionRegistry
    from .intra_token_api import IntraTokenApi

from ....models.auth import TokenData, AuthResult

import time
from ....enums import AUTHSTATUS, INTRAVERSION
from ....errors.network import (
    NetworkResponseException,
    RetryableNetworkException,
    NotAuthenticatedException,
)


class IntraTokenManager:
    REFRESH_BUFFER_SECONDS = 30

    def __init__(self, session_registry: SessionRegistry, token_api: IntraTokenApi):
        self._session_registry = session_registry
        self._token_api = token_api

    def get_session(self, tenant: str) -> BaseProviderSession:
        return self._session_registry.for_provider(INTRAVERSION.V11, tenant)

    def token_time_left(self, token_data: TokenData) -> float:
        if token_data.access_expires_at is None:
            return 0.0

        return max(
            0.0,
            token_data.access_expires_at - time.monotonic(),
        )

    def refresh_token_time_left(self, token_data: TokenData) -> float | None:
        if token_data.refresh_expires_at is None:
            return None

        return max(
            0.0,
            token_data.refresh_expires_at - time.monotonic(),
        )

    def is_token_usable(self, token_data: TokenData | None) -> bool:
        if token_data is None or not token_data.access_token:
            return False

        return self.token_time_left(token_data) > self.REFRESH_BUFFER_SECONDS

    def is_refresh_usable(self, token_data: TokenData | None) -> bool:
        if token_data is None or not token_data.refresh_token:
            return False
        remaining = self.refresh_token_time_left(token_data)
        return remaining is not None and remaining > 0

    def build_token_data(self, tenant: str, payload: dict[str, Any]) -> TokenData:

        if not isinstance(payload, dict):
            raise ValueError("No Token payload is not a dict")

        access_token = payload.get("access_token")
        refresh_token = payload.get("refresh_token")
        access_token_expires_in = payload.get("expires_in")
        refresh_token_expires_in = payload.get("refresh_expires_in")

        if not access_token or not refresh_token:
            raise ValueError("Missing access or refresh token.")

        now_time = time.monotonic()
        if not isinstance(access_token_expires_in, int) or access_token_expires_in <= 0:
            raise ValueError("Invalid access token expiration.")

        if (
            not isinstance(refresh_token_expires_in, int)
            or refresh_token_expires_in <= 0
        ):
            raise ValueError("Invalid refresh token expiration.")

        access_token_expires_in += now_time
        refresh_token_expires_in += now_time
        return TokenData(
            tenant,
            refresh_token,
            access_token,
            access_token_expires_in,
            refresh_token_expires_in,
        )

    def refresh_token(self, tenant: str) -> AuthResult:
        session = self.get_session(tenant)
        token_data = session.get_tokens()

        if token_data is None:
            return AuthResult(success=False, status=AUTHSTATUS.REAUTH_REQUIRED)

        if not self.is_refresh_usable(token_data):
            return AuthResult(success=False, status=AUTHSTATUS.REAUTH_REQUIRED)

        try:
            response = self._token_api.refresh_token(token_data)

            if not response.ok:
                return AuthResult(success=False, status=AUTHSTATUS.REAUTH_REQUIRED)
            new_token = self.build_token_data(tenant, response.data)
            updated = session.update_tokens_if_current(token_data, new_token)
            if not updated:
                return self._reassess_session(session)
            return AuthResult(success=True, status=AUTHSTATUS.SUCCESS)
        except RetryableNetworkException:
            return AuthResult(success=False, status=AUTHSTATUS.TOKEN_REFRESH_FAILED)
        except NetworkResponseException as e:
            if isinstance(e.data, dict) and e.data.get("error") == "invalid_grant":
                updated = session.update_tokens_if_current(token_data, None)
                if not updated:
                    return self._reassess_session(session)
                return AuthResult(
                    success=False,
                    status=AUTHSTATUS.REAUTH_REQUIRED,
                    message="Authentication session has expired.",
                )

            return AuthResult(
                success=False,
                status=AUTHSTATUS.TOKEN_REFRESH_FAILED,
                message="Token refresh failed.",
            )
        except NotAuthenticatedException as e:
            if e.status == 400:
                return AuthResult(
                    success=False,
                    status=AUTHSTATUS.TOKEN_REFRESH_FAILED,
                    message=str(e),
                )

            updated = session.update_tokens_if_current(token_data, None)
            if not updated:
                return self._reassess_session(session)

            return AuthResult(
                success=False,
                status=AUTHSTATUS.REAUTH_REQUIRED,
                message=str(e),
            )
        except ValueError:
            return AuthResult(success=False, status=AUTHSTATUS.TOKEN_REFRESH_FAILED)

    def _reassess_session(self, session: BaseProviderSession) -> AuthResult:
        token_data = session.get_tokens()

        if token_data and self.is_token_usable(token_data):
            return AuthResult(
                success=True,
                status=AUTHSTATUS.SUCCESS,
            )

        return AuthResult(
            success=False,
            status=AUTHSTATUS.REAUTH_REQUIRED,
        )
