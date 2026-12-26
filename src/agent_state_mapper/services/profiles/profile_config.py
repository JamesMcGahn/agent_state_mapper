from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ...cli import CLI


from pathlib import Path
from ..config.base_config import BaseConfig
from ...enums import INTRAVERSION
from ...errors import ConfigError
from ...constants import PROFILE_SCHEMA_VERSION


class ProfileConfig(BaseConfig):
    def __init__(self, cli: CLI):
        super().__init__(cli)

        self._version_file_names: dict[INTRAVERSION, str] = {
            INTRAVERSION.V10: "v10_profile.json",
            INTRAVERSION.V11: "v11_profile.json",
        }

    def get_profile_path(self, version: INTRAVERSION) -> Path:
        file_name = self._version_file_names.get(version, None)
        if file_name is None:
            raise ValueError("Unrecogized profile type. Must be V10 or V11.")

        return self.get_external_config_path(folder="browser", file_name=file_name)

    def validate_raw_profile_version(
        self, version: INTRAVERSION, raw_profile: dict[str, Any]
    ) -> None:
        self._check_raise_missing_keys(
            raw_profile,
            ["schema_version", "version", "selectors"],
            self._version_file_names[version],
        )
        selectors = raw_profile["selectors"]
        self._check_key_passed_dict(raw_profile, "selectors")

        for section, values in selectors.items():
            self._check_key_passed_dict(selectors, section)

            for key, val in values.items():
                if not isinstance(val, str):
                    raise ConfigError(f"Selector '{section}.{key}' must be a string.")

        if raw_profile["version"] != version.value:
            raise ConfigError(
                f"Expected {version.value}, received {raw_profile['version']}."
            )
        if raw_profile["schema_version"] != PROFILE_SCHEMA_VERSION:
            raise ConfigError("Unsupported profile schema version.")

        self._check_key_passed_dict(raw_profile, "selectors")
