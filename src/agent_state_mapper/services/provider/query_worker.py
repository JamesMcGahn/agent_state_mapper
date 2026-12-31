from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .dal import ProviderDAL
    from ...db import DBConnect
    from ...cli import CLI
    from ...models.tenant import TenantSelection

from datetime import date, time

from ...models.intra import State
from ...enums import PROVIDER_CATEGORY
from ...models.provider import (
    Provider,
    ProviderConfigurationField,
    ProviderConfigFieldMapping,
)
from dataclasses import replace


class ProviderQueryWorker:
    _MAPPED_CONFIG_KEYS = frozenset(
        {
            "id_statistics_monitored_key_values",
            "id_define_call_status_agent_state_aux_code",
            "id_intra_call_tenant_state_mapping_key_values",
            "id_agent_statistics_monitored_key_values",
        }
    )

    _LIST_CONFIG_KEYS = frozenset(
        {
            "wfm_interrupt_codes",
            "wfm_interrupt_codes_coach_now",
            "wfm_interrupt_codes_coaching",
        }
    )

    def __init__(self, cli: CLI, dal: ProviderDAL):
        self.cli = cli
        self.dal = dal

    def acd_providers(
        self, db: DBConnect, tenant_selection: TenantSelection
    ) -> list[Provider]:
        acd_providers = []
        tenant = tenant_selection.tenant

        for guid, name, underscored_guid, provider_type in self.dal.fetch_acd_providers(
            db, tenant.tenant_id
        ):

            acd_providers.append(
                Provider(
                    name=name,
                    guid=guid,
                    guid_underscored=underscored_guid,
                    provider_category=PROVIDER_CATEGORY.ACD,
                    provider_type=provider_type,
                )
            )
        return acd_providers

    def chat_providers(
        self, db: DBConnect, tenant_selection: TenantSelection
    ) -> list[Provider]:
        acd_providers = []
        tenant = tenant_selection.tenant

        for (
            guid,
            name,
            underscored_guid,
            provider_type,
        ) in self.dal.fetch_chat_providers(db, tenant.tenant_id):

            acd_providers.append(
                Provider(
                    name=name,
                    guid=guid,
                    guid_underscored=underscored_guid,
                    provider_category=PROVIDER_CATEGORY.CHAT,
                    provider_type=provider_type,
                )
            )
        return acd_providers

    def wfm_providers(
        self, db: DBConnect, tenant_selection: TenantSelection
    ) -> list[Provider]:
        wfm_providers = []
        tenant = tenant_selection.tenant

        for guid, name, underscored_guid, provider_type in self.dal.fetch_wfm_providers(
            db, tenant.tenant_id
        ):

            wfm_providers.append(
                Provider(
                    name=name,
                    guid=guid,
                    guid_underscored=underscored_guid,
                    provider_category=PROVIDER_CATEGORY.WFM,
                    provider_type=provider_type,
                )
            )
        return wfm_providers

    def intra_providers(
        self, db: DBConnect, tenant_selection: TenantSelection
    ) -> list[Provider]:
        intra_providers = []
        tenant = tenant_selection.tenant

        for (
            guid,
            name,
            underscored_guid,
            provider_type,
        ) in self.dal.fetch_intra_providers(db, tenant.tenant_id):
            if name is None:
                name = provider_type
            intra_providers.append(
                Provider(
                    name=name,
                    guid=guid,
                    guid_underscored=underscored_guid,
                    provider_category=PROVIDER_CATEGORY.INTRA,
                    provider_type=provider_type,
                )
            )
        return intra_providers

    def intra_call_provider(
        self, db: DBConnect, tenant_selection: TenantSelection
    ) -> Provider | None:
        intra_call_provider = None
        tenant = tenant_selection.tenant
        row = self.dal.fetch_intra_call_provider(db, tenant.tenant_id)
        if not row:
            return None

        guid, name, underscored_guid, provider_type = row

        intra_call_provider = Provider(
            name=name,
            guid=guid,
            guid_underscored=underscored_guid,
            provider_category=PROVIDER_CATEGORY.INTRA,
            provider_type=provider_type,
        )

        return intra_call_provider

    def fetch_intra_call_provider_state_config(
        self,
        db: DBConnect,
        tenant_selection: TenantSelection,
        intra_call_provider: Provider,
    ) -> list[State]:
        tenant = tenant_selection.tenant
        row = self.dal.fetch_intra_call_state_config(
            db, tenant.tenant_id, intra_call_provider.guid
        )
        if not row:
            return []

        state_mappings = row

        return self._parse_state_mappings(state_mappings)

    def fetch_provider_config(
        self, db: DBConnect, tenant_selection: TenantSelection, provider_guid: str
    ) -> list[ProviderConfigurationField]:
        tenant = tenant_selection.tenant
        config = []
        for (
            name,
            display_name,
            string_value,
            int_value,
            bool_value,
            guid_value,
            double_value,
            date_value,
            time_value,
        ) in self.dal.fetch_provider_config(db, tenant.tenant_id, provider_guid):
            if not name:
                continue
            values = (
                string_value,
                int_value,
                bool(bool_value) if bool_value is not None else None,
                guid_value,
                double_value,
                date_value,
                time_value,
            )
            value = next((value for value in values if value is not None), None)

            if isinstance(value, (date, time)):
                value = value.isoformat()

            field = ProviderConfigurationField(
                db_key=name,
                display_name=display_name,
                value=value,
            )
            config.append(self._parse_configuration_field(field))
        return config

    def fetch_acd_queues(
        self, db: DBConnect, tenant_selection: TenantSelection, provider_guid: str
    ) -> list[str]:
        tenant = tenant_selection.tenant
        return [
            record
            for (record,) in self.dal.fetch_acd_queues(
                db, tenant.tenant_id, provider_guid
            )
            if record
        ]

    def fetch_acd_provider_states(
        self, db: DBConnect, tenant_selection: TenantSelection, provider_guid: str
    ) -> list[State]:
        tenant = tenant_selection.tenant
        return [
            State(state=record, aux="")
            for (record,) in self.dal.fetch_acd_provider_states(
                db, tenant.tenant_id, provider_guid
            )
        ]

    def fetch_state_rule_usage(
        self, db: DBConnect, tenant_selection: TenantSelection, provider_guid: str
    ) -> list[State]:
        tenant = tenant_selection.tenant
        state_in_rules = []
        for record in self.dal.fetch_state_rule_usage(
            db, tenant.tenant_id, provider_guid
        ):
            _, state, aux, usage_count = record

            state_in_rules.append(State(state=state, aux="" if aux is None else aux))
        return state_in_rules

    def _parse_state_mappings(self, state_mappings: str) -> list[tuple[str, State]]:
        mappings = []

        for entry in state_mappings.split("|"):
            if not entry:
                continue

            _, acd_state, original_mapping = entry.split(":", 2)
            state, _, aux = acd_state.partition(".")

            mappings.append(
                State(
                    state=state,
                    aux=aux,
                    original_mapping=original_mapping,
                )
            )

        return mappings

    def _parse_str_list(self, config_value: str) -> list[str]:

        return [val.strip() for val in config_value.split(",") if val.strip()]

    def _parse_mapped_str_list(
        self, config_value: str
    ) -> list[ProviderConfigFieldMapping]:
        mappings = []

        for entry in config_value.split("|"):
            if not entry:
                continue

            _, first_sep, key_and_value = entry.partition(":")
            key, second_sep, value = key_and_value.partition(":")
            if not (first_sep == ":" and second_sep == ":" and key):
                continue

            mappings.append(ProviderConfigFieldMapping(key, value))
        return mappings

    def _parse_configuration_field(
        self,
        field: ProviderConfigurationField,
    ) -> ProviderConfigurationField:
        if not isinstance(field.value, str):
            return field

        if field.db_key in self._MAPPED_CONFIG_KEYS:
            new_value = self._parse_mapped_str_list(field.value)
        elif field.db_key in self._LIST_CONFIG_KEYS:
            new_value = self._parse_str_list(field.value)
        else:
            return field

        return replace(field, value=new_value)
