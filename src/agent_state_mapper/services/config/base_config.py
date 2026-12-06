from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ...cli import CLI


from pathlib import Path
import sys
from ...models.base import DataclassInstance
from ...errors import ConfigError
from dataclasses import fields


class BaseConfig:
    def __init__(self, cli: CLI):
        self._cli = cli

    def get_default_config(self, folder: str, file_name: str) -> Path:
        package_root = Path(__file__).resolve().parents[2]
        return package_root / "default_configs" / folder / file_name

    def get_external_config_path(
        self, folder: str, file_name: str, external_dir: Path | None = None
    ) -> Path:
        if external_dir is None:
            if getattr(sys, "frozen", False):
                external_dir = Path(sys.executable).resolve().parent
            else:
                external_dir = Path(__file__).resolve().parents[4]

        return external_dir / "config" / folder / file_name

    def get_config_path(
        self,
        folder: str,
        file_name: str,
        default_config: Path,
        external_dir: Path | None = None,
    ) -> Path:

        path = None
        external_config = self.get_external_config_path(folder, file_name, external_dir)
        if external_config.exists():
            path = external_config
            self._cli.print_status(
                f"Loading {file_name} config from external file: {path}"
            )

        else:
            self._cli.print_status(f"Loading {file_name} config from default config.")
            path = default_config

        return path

    def parse_config(self, config: dict[str, Any]):
        raise NotImplementedError(
            f"{__class__.__name__}: parse_config has not been implemented"
        )

    def apply_config(self, config: dict[str, Any]):
        raise NotImplementedError(
            f"{__class__.__name__}: apply_config has not been implemented"
        )

    def _check_raise_missing_keys(
        self,
        config: dict[str, Any],
        fields_source: DataclassInstance | list[str],
        file_name: str,
        error_cli_msg: bool = True,
    ) -> None:
        if not isinstance(config, dict):
            raise ConfigError(f"Config passed as {type(config)} for {file_name}")

        if isinstance(fields_source, list):
            missing = [
                config_key for config_key in fields_source if config_key not in config
            ]
        else:
            missing = [
                config_key.name
                for config_key in fields(fields_source)
                if config_key.name not in config
            ]

        if missing:
            msg = f"{",".join(missing)} missing from states {file_name}."
            if error_cli_msg:
                self._cli.print_error(msg)
            raise ConfigError(msg)

    def _check_key_passed_list(self, config: dict[str, Any], key: str) -> None:
        field = config.get(key)

        if not isinstance(field, list):
            msg = f"{key} passed as type {type(field)} and needs to be a list."
            self._cli.print_error(msg)
            raise ConfigError(msg)

    def _check_key_passed_dict(self, config: dict[str, Any], key: str) -> None:
        field = config.get(key)

        if not isinstance(field, dict):
            msg = f"{key} passed as type {type(field)} and needs to be a dict."
            self._cli.print_error(msg)
            raise ConfigError(msg)
