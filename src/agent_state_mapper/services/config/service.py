from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Any, TypeVar

if TYPE_CHECKING:
    from ...cli import CLI
    from .app_config import AppConfig
    from ..file import TomlFileService
    from .state_config import StateConfig
    from ...models.states import ProviderStates

from .app_config import AppConfig
from ...models.config import AppSettings, StateSettings
from ...errors import ConfigError
from tomllib import TOMLDecodeError
from ...default_configs.states.provider_files import PROVIDER_FILES

T = TypeVar("T")


class ConfigService:

    def __init__(
        self,
        cli: CLI,
        toml_file_service: TomlFileService,
        app_config: AppConfig,
        state_config: StateConfig,
    ):
        self._cli = cli
        self._app_config = app_config
        self._toml_file_service = toml_file_service
        self._state_config = state_config

    def get_app_config(self) -> AppSettings:
        return self._app_config.app_settings

    def get_state_config(self) -> StateSettings:
        return self._state_config.state_settings

    def get_login_timeout(self) -> int:
        return self._app_config.app_settings.login_timeout

    def _load_app_config(self) -> dict[str, Any]:
        external_path = self._app_config.get_external_config_path(
            "app", file_name="app_config.toml"
        )
        default_path = self._app_config.get_default_config(
            "app", file_name="app_config.toml"
        )
        external_config = {}

        try:
            default_config = self._toml_file_service.read(config_path=default_path)
        except (OSError, UnicodeDecodeError) as e:
            msg = f"Cannot read the bundled default file App config: {default_path}"
            raise ConfigError(msg) from e

        if external_path.is_file():
            try:
                self._cli.print_status(
                    f"Loading app config from external file: {external_path}"
                )
                external_config = self._toml_file_service.read(external_path)

            except (
                ConfigError,
                OSError,
                TOMLDecodeError,
                UnicodeDecodeError,
            ):
                self._cli.print_status(
                    "Loading App Config app_config.toml from default."
                )
        config = self._app_config.merge_overrides(default_config, external_config)
        self._app_config.parse_app_config(config, "app_config.toml")
        return config

    def load_v10_settings(self):
        config = self._load_app_config()
        self._app_config.parse_v10_config(config, "app_config.toml")

    def load_v11_settings(self):
        config = self._load_app_config()
        self._app_config.parse_v11_config(config, "app_config.toml")

    def load_state_configs(self):
        self._state_config.clear_alias_set()
        common_config = self.load_state_common_config()
        provider_configs = self.load_state_provider_config()

        self._state_config.state_settings = StateSettings(
            common=common_config,
            providers=provider_configs,
        )

    def load_state_common_config(self):
        return self._load_state_config_helper(
            type_name="Common",
            folder="states",
            file_name="common.toml",
            write_file=True,
            parse_fn=self._state_config.parse_common_config,
        )

    def load_state_provider_config(self) -> list[ProviderStates]:
        providers_files = PROVIDER_FILES
        providers = []
        for provider in providers_files:
            provider_dc = self._load_state_config_helper(
                type_name="Provider",
                folder="states",
                file_name=provider,
                write_file=True,
                parse_fn=self._state_config.parse_provider_config,
            )
            providers.append(provider_dc)
        return providers

    def _load_state_config_helper(
        self,
        type_name: str,
        folder: str,
        file_name: str,
        write_file: bool,
        parse_fn: Callable[[dict[str, Any], str], T],
    ):
        external_path = self._state_config.get_external_config_path(
            folder, file_name=file_name
        )
        default_path = self._state_config.get_default_config(
            folder, file_name=file_name
        )
        data_class = None
        try:
            self._cli.print_status(
                f"Loading {type_name} config: {file_name} from external file: {external_path}"
            )
            raw_config = self._toml_file_service.read(external_path)
            data_class = parse_fn(raw_config, file_name)

        except (
            ConfigError,
            OSError,
            TOMLDecodeError,
            UnicodeDecodeError,
        ):
            self._cli.print_status(
                f"Loading {type_name} {file_name} config from default."
            )
            try:
                raw_config = self._toml_file_service.read(config_path=default_path)
            except (OSError, UnicodeDecodeError) as e:
                msg = (
                    f"Cannot read the bundled default file {file_name}: {default_path}"
                )
                raise ConfigError(msg) from e

            data_class = parse_fn(raw_config, file_name)

            if external_path.is_file():
                problem_path = external_path.with_name(f"problem_{file_name}")
                external_path.rename(problem_path)
                self._cli.print_warn(f"Renamed problem file as {problem_path.name}")
            self._toml_file_service.copy(default_path, external_path)

        self._cli.print_status(f"{type_name} config: {file_name} Successfully Loaded.")
        return data_class
