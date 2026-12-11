from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ...cli import CLI
    from ...models.provider import Provider
    from ...services.provider import ProviderService
    from ...services.file import JSONFileService

from ...models.intra import TenantSelection
from ...models.provider import ProviderConfiguration


class TenantProvidersConfig:

    def __init__(
        self, cli: CLI, provider_service: ProviderService, json_service: JSONFileService
    ):
        self._cli = cli
        self._provider_service = provider_service
        self._json_service = json_service

    def run(self, tenant_selection: TenantSelection) -> None:
        self._cli.print_status("Querying Providers...")
        providers = self._provider_service.fetch_all_providers(tenant_selection)

        acd_configs = self.get_providers_configs(
            tenant_selection, providers.acd_providers
        )
        wfm_configs = self.get_providers_configs(
            tenant_selection, providers.wfm_providers
        )
        intra_configs = self.get_providers_configs(
            tenant_selection, providers.intra_providers
        )

        output_path = self._json_service.get_output_path(
            file_name=f"{tenant_selection.tenant.name}_v10_config",
            file_ext=".json",
            tenant=tenant_selection.tenant,
        )
        payload = self._build_json_config(acd_configs, wfm_configs, intra_configs)
        self._cli.print_status(f"Writing Providers config - {output_path}")
        self._json_service.write(payload, output_path)

    def get_providers_configs(
        self, tenant_selection: TenantSelection, providers: list[Provider]
    ) -> list[ProviderConfiguration]:
        providers_configs = []
        for provider in providers:
            config = self._provider_service.fetch_provider_config(
                tenant_selection, provider
            )
            providers_configs.append(
                ProviderConfiguration(provider=provider, config=config)
            )
        return providers_configs

    def _build_json_config(
        self,
        acd_configs: list[ProviderConfiguration],
        wfm_configs: list[ProviderConfiguration],
        intra_configs: list[ProviderConfiguration],
    ):
        output = {"acds": {}, "wfms": {}, "intra": {}}

        for provider in acd_configs:
            config = {} if provider.config is None else provider.config
            if "id_statistics_monitored_key_values" in config:
                config["id_statistics_monitored_key_values"] = (
                    self._parse_mapped_str_list(
                        config["id_statistics_monitored_key_values"]
                    )
                )
            if "id_define_call_status_agent_state_aux_code" in config:
                config["id_define_call_status_agent_state_aux_code"] = (
                    self._parse_mapped_str_list(
                        config["id_define_call_status_agent_state_aux_code"]
                    )
                )

            output["acds"][provider.provider.name] = config

        for provider in wfm_configs:
            config = {} if provider.config is None else provider.config

            output["wfms"][provider.provider.name] = config

        for provider in intra_configs:
            config = {} if provider.config is None else provider.config

            if "id_intra_call_tenant_state_mapping_key_values" in config:
                config["id_intra_call_tenant_state_mapping_key_values"] = (
                    self._parse_mapped_str_list(
                        config["id_intra_call_tenant_state_mapping_key_values"]
                    )
                )

            if "wfm_interrupt_codes" in config:
                config["wfm_interrupt_codes"] = self._parse_str_list(
                    config["wfm_interrupt_codes"]
                )
            output["intra"][provider.provider.name] = config

            if "wfm_interrupt_codes_coach_now" in config:
                config["wfm_interrupt_codes_coach_now"] = self._parse_str_list(
                    config["wfm_interrupt_codes_coach_now"]
                )
            output["intra"][provider.provider.name] = config

            if "wfm_interrupt_codes_coaching" in config:
                config["wfm_interrupt_codes_coaching"] = self._parse_str_list(
                    config["wfm_interrupt_codes_coaching"]
                )
            output["intra"][provider.provider.name] = config

        return output

    def _parse_str_list(self, config_value: str) -> list[str]:
        if isinstance(config_value, str):
            return config_value.split(",")

    def _parse_mapped_str_list(self, config_value: str) -> list[Any]:
        mappings = []
        if isinstance(config_value, str):
            for entry in config_value.split("|"):
                if not entry:
                    continue

                _, _, key_and_value = entry.partition(":")
                key, _, value = key_and_value.partition(":")
                mappings.append([key, value])
        return mappings
