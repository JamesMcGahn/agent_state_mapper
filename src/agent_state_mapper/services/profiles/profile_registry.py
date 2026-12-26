from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...cli import CLI
    from ...models.profile import BrowserProfile


from ...enums import INTRAVERSION
from .defaults.profile_v_10 import v_10
from .defaults.profile_v_11 import v_11


class ProfileRegistry:

    def __init__(self, cli: CLI):
        self._cli = cli
        self._default_profiles = {INTRAVERSION.V10: v_10, INTRAVERSION.V11: v_11}
        self._registry: dict[INTRAVERSION, BrowserProfile] = (
            self._default_profiles.copy()
        )

    def get_profile(self, version: INTRAVERSION) -> BrowserProfile:
        profile = self._registry.get(version, None)
        if profile is None:
            raise NotImplementedError(f"version {version} has not been implemented")
        return profile

    def set_profile_to_default(self, version: INTRAVERSION):
        if not isinstance(version, INTRAVERSION):
            raise TypeError(
                f"Type must be of INTRAVERSION. Type passed: {type(version)}"
            )
        self._registry[version] = self._default_profiles.get(version)
        self._cli.print_status(
            f"Successfully set Browser Profile - {version} to default."
        )

    def set_profile(self, profile: BrowserProfile):
        self._registry[profile.version] = profile
        self._cli.print_status(f"Successfully set Browser Profile - {profile.version}.")
