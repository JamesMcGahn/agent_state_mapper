from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .dal import ProviderDAL
    from ...db import DBConnect
    from ...cli import CLI
    from ...models.intra import TenantSelection

from datetime import date, time

from ...models.intra import State
from ...enums import PROVIDER_CATEGORY
from ...models.provider import Provider


class ProviderQueryWorker:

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
    ) -> dict[str, Any]:
        tenant = tenant_selection.tenant
        config = {}
        for (
            name,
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
            config[name] = value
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
