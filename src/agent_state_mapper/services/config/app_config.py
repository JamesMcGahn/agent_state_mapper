from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ...cli import CLI

from ...cli import CLI
from ...errors import ConfigError
from ...models.intra import Node, NameSpace
from ...models.config import AppSettings
from dataclasses import fields, replace
from .base_config import BaseConfig
from ...models.base import DataclassInstance
from copy import deepcopy


class AppConfig(BaseConfig):
    def __init__(self, cli: CLI):
        super().__init__(cli)
        self._node_list = []
        self._app_config = AppSettings()
        self._raw_config: dict[str, Any] | None = None

    @property
    def app_settings(self) -> AppSettings:
        return self._app_config

    def apply_raw_config(self, config):
        self._raw_config = config

    def merge_overrides(
        self, defaults: dict[str, Any], overrides: dict[str, Any]
    ) -> dict[str, Any]:
        copy_defaults = deepcopy(defaults)
        self._apply_merge_overrides(copy_defaults, overrides, "")
        return copy_defaults

    def _apply_merge_overrides(
        self, defaults: dict[str, Any], overrides: dict[str, Any], path: str
    ) -> None:
        for key, value in overrides.items():
            current_path = f"{path}{key}"

            if key not in defaults:
                self._cli.print_warn(
                    f"{current_path} doesnt exist in config file or the key is on the wrong level."
                )
                continue

            if type(defaults[key]) is not type(value):
                self._cli.print_warn(
                    f"{current_path} type mismatch between expected: {type(defaults[key]).__name__} and given: {type(value).__name__}"
                )
                continue

            if isinstance(value, dict):
                self._apply_merge_overrides(defaults[key], value, f"{current_path}.")
            else:
                defaults[key] = value

    def parse_app_config(self, config: dict[str, Any], file_name: str) -> None:
        self._check_raise_missing_keys(config, ["app"], file_name)
        self._check_raise_missing_keys(config["app"], ["login_timeout"], file_name)

        login_timeout = config["app"]["login_timeout"]
        if not isinstance(login_timeout, int) or login_timeout <= 0:
            self._app_config.login_timeout = 180
        else:
            self._app_config.login_timeout = login_timeout

    def parse_v11_config(
        self, config: dict[str, Any], file_name: str
    ) -> list[NameSpace]:

        self._check_raise_missing_keys(config, ["v11"], file_name)
        self._check_raise_missing_keys(config["v11"], ["namespaces"], file_name)
        self._check_key_passed_dict(config, "v11")
        self._check_raise_missing_keys(config, ["v11"], file_name)
        self._check_key_passed_dict(config["v11"], "namespaces")
        namespaces: dict[str, str] = config["v11"].get("namespaces")
        if not namespaces or namespaces is None:
            msg = "App config file doesn't have any namespaces. Make sure to write the nodes like [v11.namespaces.usmt1]"
            self._cli.print_error(msg)
            raise ConfigError(msg)

        optional = {"db_user_name", "db_password"}
        allow_blank = {"db_user_name", "db_password"}
        required = {field.name for field in fields(NameSpace)} - optional - {"name"}
        namespaces_list = self.field_checker(
            namespaces, required, optional, allow_blank, NameSpace, "NameSpace"
        )
        if not namespaces_list:
            msg = "Failed to load app config file. No NameSpace exist."
            raise ConfigError(msg)
        self._cli.print_status("App v11 config succesfully loaded.")
        self._app_config = replace(self._app_config, namespaces=namespaces_list)
        return namespaces_list

    def parse_v10_config(self, config: dict[str, Any], file_name: str) -> list[Node]:
        self._check_raise_missing_keys(config, ["v10"], file_name)
        self._check_raise_missing_keys(config["v10"], ["nodes"], file_name)
        self._check_key_passed_dict(config, "v10")

        elk_query_days = config["v10"].get("elk_query_days")
        if type(elk_query_days) is not int:
            self._app_config.elk_query_days = 7
            self._cli.print_warn(
                "Elk query days config not an int. Setting to default 7 days."
            )
        else:
            if elk_query_days <= 0:
                self._cli.print_warn(
                    "Elk query days config is zero or a negative number. Setting to default 7 days."
                )
                elk_query_days = 7
            self._app_config.elk_query_days = elk_query_days
        self._check_key_passed_dict(config["v10"], "nodes")
        nodes: dict[str, str] = config["v10"].get("nodes")
        if not nodes or nodes is None:
            msg = "App config file doesn't have any nodes. Make sure to write the nodes like [v10.nodes.Node03]"
            self._cli.print_error(msg)
            raise ConfigError(msg)

        optional = {"db_user_name", "db_password"}
        allow_blank = {"db_user_name", "db_password"}
        required = {field.name for field in fields(Node)} - optional - {"name"}

        nodes_list = self.field_checker(
            nodes, required, optional, allow_blank, Node, "Node"
        )
        if not nodes_list:
            msg = "Failed to load app config file. No Nodes exist."
            raise ConfigError(msg)
        self._cli.print_status("App v10 config succesfully loaded.")
        self._app_config = replace(self._app_config, nodes=nodes_list)
        return nodes_list

    def field_checker(
        self,
        nodes: dict[dict[str, str]],
        required: set[str],
        optional: set[str],
        allow_blank: set[str],
        dc: DataclassInstance,
        node_type: str,
    ):
        checked_list = []
        for node_name, node_settings in nodes.items():
            if not isinstance(node_settings, dict):
                msg = "App config file is formatted improperly."
                raise ConfigError(msg)

            missing = required - node_settings.keys()
            unknown = node_settings.keys() - required - optional

            if missing:
                msg = f"{node_name} is missing the {", ".join(missing)} in the app config file. Skipping {node_type}..."
                self._cli.print_error(msg)
                continue

            if unknown:
                msg = f"{node_name} is has unexpected key(s) {", ".join(unknown)} in the app config file. Skipping {node_type}..."
                self._cli.print_error(msg)
                continue

            invalid_fields = [
                key
                for key in sorted(required)
                if not isinstance(node_settings[key], str)
                or not node_settings[key].strip()
            ]

            if invalid_fields:
                msg = f"{node_name} has invalid fields {", ".join(invalid_fields)} in the app config file. Fields need to be strings. Skipping {node_type}..."
                self._cli.print_error(msg)
                continue

            settings_copy = dict(node_settings)

            for field in allow_blank:
                value = node_settings.get(field, "")

                if value is not None and not isinstance(value, str):
                    raise ConfigError(f"{node_name}.{field} must be a string.")
                settings_copy[field] = None if value.strip() == "" else value

            checked_list.append(dc(name=node_name, **settings_copy))
        return checked_list
