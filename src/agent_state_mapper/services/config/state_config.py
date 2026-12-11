from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ...cli import CLI

from ...cli import CLI
from ...errors import ConfigError
from ...models.states import CommonStates, ProviderStates
from ...models.config import StateSettings
from .base_config import BaseConfig


class StateConfig(BaseConfig):
    def __init__(self, cli: CLI):
        super().__init__(cli)
        self._state_config: None | StateSettings = None
        self._alias_set = set()

    @property
    def state_settings(self) -> StateSettings:
        return self._state_config

    @state_settings.setter
    def state_settings(self, settings: StateSettings) -> StateSettings:
        self._state_config = settings

    def clear_alias_set(self):
        self._alias_set = set()

    def parse_common_config(
        self, config: dict[str, Any], file_name: str
    ) -> CommonStates:
        self._check_raise_missing_keys(config, CommonStates, file_name)
        self._check_key_passed_dict(config, "legacy_states")
        self._check_key_passed_dict(config, "exact_aux_matches")
        self._check_key_passed_dict(config, "aux_keywords")
        return CommonStates(
            legacy_states=config["legacy_states"],
            exact_aux_matches=config["exact_aux_matches"],
            aux_keywords=config["aux_keywords"],
        )

    def parse_provider_config(
        self, config: dict[str, Any], file_name: str
    ) -> ProviderStates:
        self._check_raise_missing_keys(
            config, ["provider", "states", "state_aux_mappings"], file_name
        )

        self._check_raise_missing_keys(
            config["provider"],
            ["name", "aliases", "base_states", "on_call_states"],
            file_name,
        )

        provider = config["provider"]
        state_aux_mappings = config["state_aux_mappings"]

        self._check_key_passed_list(config, "state_aux_mappings")
        self._check_key_passed_list(provider, "base_states")
        self._check_key_passed_list(provider, "on_call_states")
        self._base_states_in_on_call_states(provider, file_name)

        aux_mappings = {}
        if len(state_aux_mappings):
            for mapping in state_aux_mappings:
                try:
                    self._check_raise_missing_keys(
                        mapping, ["state", "aux", "target"], file_name, False
                    )
                    aux_mappings[(mapping["state"], mapping["aux"])] = mapping["target"]
                except Exception as e:
                    self._cli.print_warn(f"Skipping Aux Mapping from {file_name}: {e}")
                    continue

        self._check_aliases(config["provider"], file_name)

        return ProviderStates(
            name=provider["name"],
            aliases=provider["aliases"],
            base_states=provider["base_states"],
            on_call_states=provider["on_call_states"],
            states=config["states"],
            state_aux_mappings=aux_mappings,
        )

    def _check_aliases(self, config: dict[str, Any], file_name: str):
        aliases = config["aliases"]
        if not isinstance(aliases, list):
            msg = f"Config passed as 'aliases' {type(config)} for {file_name}. aliases must be a list."
            self._cli.print_error(msg)
            raise ConfigError(msg)

        provider_alias_no_match = set()

        for alias in aliases:
            if alias in self._alias_set:
                msg = f"Config passed {alias} in aliases for {file_name} but alias already used for a different config."
                self._cli.print_error(msg)
                raise ConfigError(msg)
            provider_alias_no_match.add(alias)

        self._alias_set.update(provider_alias_no_match)

    def _base_states_in_on_call_states(self, config: dict[str, Any], file_name: str):
        unknown_states = set(config["on_call_states"]) - set(config["base_states"])

        if unknown_states:
            raise ConfigError(
                f"{file_name}: on_call_states contains states absent from "
                f"base_states: {', '.join(sorted(unknown_states))}"
            )
