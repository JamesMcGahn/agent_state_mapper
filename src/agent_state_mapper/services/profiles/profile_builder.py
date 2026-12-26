from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ...cli import CLI


from ...enums import INTRAVERSION


from ...models.profile import (
    BrowserProfile,
    ExecutorSelectors,
    LoginSelectors,
    ProviderInstanceSelectors,
    ProviderSelectors,
)


class ProfileBuilder:

    def __init__(self, cli: CLI):
        self._cli = cli

    def build_profile(self, profile: dict[str, Any]) -> BrowserProfile:
        try:
            s_data = profile["selectors"]
            return BrowserProfile(
                version=INTRAVERSION(profile["version"]),
                selectors=ExecutorSelectors(
                    login=self._build_login(s_data["login"]),
                    providers=self._build_providers(s_data["providers"]),
                    provider_instance=self._build_provider_instance(
                        s_data["provider_instance"]
                    ),
                ),
            )
        except Exception as e:
            self._cli.print_error(f"Error building profile from file: {e}")
            raise ValueError("Error building profile from file") from e

    def _build_login(self, data):
        return LoginSelectors(**data)

    def _build_providers(self, data):
        return ProviderSelectors(**data)

    def _build_provider_instance(self, data):
        return ProviderInstanceSelectors(**data)
