from __future__ import annotations


from .base_provider_session import BaseProviderSession
from ...intra.v10.intra_provider_session import IntraProviderSession as IntraV10
from ...intra.v11.intra_provider_session import IntraProviderSession as IntraV11
from ....enums import INTRAVERSION

from threading import RLock


class SessionRegistry:

    def __init__(self):

        self._sessions: dict[
            tuple[INTRAVERSION, str],
            BaseProviderSession,
        ] = {}
        self._current_session: BaseProviderSession | None = None
        self.providers: dict[INTRAVERSION, type[BaseProviderSession]] = {
            INTRAVERSION.V10: IntraV10,
            INTRAVERSION.V11: IntraV11,
        }
        self._registry_lock = RLock()

    def for_provider(self, provider: INTRAVERSION, tenant: str) -> BaseProviderSession:
        key = (provider, tenant)
        with self._registry_lock:
            if key not in self._sessions:
                provider_session = self.providers.get(provider, None)
                if provider_session is None:
                    raise ValueError(f"Unsupported provider: {provider}")
                session = provider_session()
                self._sessions[key] = session
            return self._sessions[key]

    def set_current_session(self, provider: INTRAVERSION, tenant: str) -> None:
        self._current_session = self.for_provider(provider, tenant)

    def clear_session(self, provider: INTRAVERSION, tenant: str) -> None:
        with self._registry_lock:
            session = self._sessions.pop((provider, tenant), None)
            if session is self._current_session:
                self._current_session = None

    def clear_all(self) -> None:
        with self._registry_lock:
            self._sessions.clear()
            self._current_session = None

    def current_session(self) -> BaseProviderSession:
        return self._current_session
