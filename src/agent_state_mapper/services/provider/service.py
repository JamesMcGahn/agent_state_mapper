from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ...db import DBConnect
    from ...models.intra import TenantSelection
    from .query_worker import ProviderQueryWorker
    from ...cli import CLI
    from ...models.provider import Provider

from ...models.intra import StateResult
from ...models.provider import ProviderResult, ProvidersByCategory
from ...models.db import DBSettings
from ...enums import PROVIDER_CATEGORY


class ProviderService:

    def __init__(self, cli: CLI, db: DBConnect, worker: ProviderQueryWorker):
        self.cli = cli
        self.db = db
        self.worker = worker

    def fetch_state_providers(
        self, tenant_selection: TenantSelection
    ) -> ProviderResult:
        tenant = tenant_selection.tenant
        node = tenant_selection.node
        db_settings = DBSettings(
            server=node.db_server,
            database=node.mt_db,
            user_name=node.db_user_name,
            password=node.db_password,
        )
        self.db.connect(db_settings)
        try:
            self.cli.print_status(f"Querying {tenant.name} for ACDs Providers.")
            acd_providers = self.worker.acd_providers(self.db, tenant_selection)
            self.cli.print_status(f"Received {len(acd_providers)} ACDs.")

            self.cli.print_status(f"Querying {tenant.name} for IntraCall Provider.")
            intra_call_provider = self.worker.intra_call_provider(
                self.db, tenant_selection
            )
            self.cli.print_status(f"Querying {tenant.name} for Chats Providers.")
            chat_providers = self.worker.chat_providers(self.db, tenant_selection)
            self.cli.print_status(f"Received {len(chat_providers)} Chat Providers.")

            self.cli.print_status(
                f"Received {"1" if intra_call_provider is not None else "0"} IntraCall Provider."
            )

            return ProviderResult(
                acd_providers=acd_providers,
                chat_providers=chat_providers,
                intra_call_provider=intra_call_provider,
            )
        finally:
            self.db.disconnect()

    def fetch_intra_call_states(
        self,
        tenant_selection: TenantSelection,
        intra_call_provider: Provider,
    ) -> StateResult:
        tenant = tenant_selection.tenant
        node = tenant_selection.node
        db_settings = DBSettings(
            server=node.db_server,
            database=node.mt_db,
            user_name=node.db_user_name,
            password=node.db_password,
        )
        self.db.connect(db_settings)
        try:

            self.cli.print_status(
                f"Querying {tenant.name} for IntraCall Provider Mapped States. "
            )
            mapped_states = self.worker.fetch_intra_call_provider_state_config(
                self.db, tenant_selection, intra_call_provider
            )

            self.cli.print_status(
                f"Received {len(mapped_states)} States from IntraCall Provider."
            )

            return StateResult(provider=intra_call_provider, states=mapped_states)
        finally:
            self.db.disconnect()

    def fetch_state_rule_usage(
        self,
        tenant_selection: TenantSelection,
        acd_provider: Provider,
    ) -> StateResult:
        node = tenant_selection.node
        db_settings = DBSettings(
            server=node.db_server,
            database=node.mt_db,
            user_name=node.db_user_name,
            password=node.db_password,
        )
        self.db.connect(db_settings)
        try:

            self.cli.print_status(
                f"Querying {acd_provider.name} for states used in rules. "
            )
            mapped_states = self.worker.fetch_state_rule_usage(
                self.db, tenant_selection, acd_provider.guid
            )

            self.cli.print_status(
                f"Received {len(mapped_states)} States used in rules for {acd_provider.name}."
            )

            return StateResult(provider=acd_provider, states=mapped_states)
        finally:
            self.db.disconnect()

    def fetch_acd_provider_states(
        self,
        tenant_selection: TenantSelection,
        acd_provider: Provider,
    ) -> StateResult:
        node = tenant_selection.node
        db_settings = DBSettings(
            server=node.db_server,
            database=node.mt_db,
            user_name=node.db_user_name,
            password=node.db_password,
        )
        self.db.connect(db_settings)
        try:

            self.cli.print_status(f"Querying {acd_provider.name} for States. ")
            mapped_states = self.worker.fetch_acd_provider_states(
                self.db, tenant_selection, acd_provider.guid
            )

            self.cli.print_status(
                f"Received {len(mapped_states)} States {acd_provider.name}."
            )

            return StateResult(provider=acd_provider, states=mapped_states)
        finally:
            self.db.disconnect()

    def fetch_capture_providers(
        self, tenant_selection: TenantSelection
    ) -> list[Provider]:
        tenant = tenant_selection.tenant
        node = tenant_selection.node
        db_settings = DBSettings(
            server=node.db_server,
            database=node.mt_db,
            user_name=node.db_user_name,
            password=node.db_password,
        )
        self.db.connect(db_settings)
        try:
            self.cli.print_status(f"Querying {tenant.name} for ACDs Providers.")
            acd_providers = self.worker.acd_providers(self.db, tenant_selection)
            self.cli.print_status(f"Received {len(acd_providers)} ACDs.")

            self.cli.print_status(f"Querying {tenant.name} for Chats Providers.")
            chat_providers = self.worker.chat_providers(self.db, tenant_selection)
            self.cli.print_status(f"Received {len(chat_providers)} Chat Providers.")

            self.cli.print_status(f"Querying {tenant.name} for WFM Providers.")
            wfm_providers = self.worker.wfm_providers(self.db, tenant_selection)
            self.cli.print_status(f"Received {len(wfm_providers)} WFMs.")

            return acd_providers + chat_providers + wfm_providers
        finally:
            self.db.disconnect()

    def fetch_all_providers(
        self, tenant_selection: TenantSelection
    ) -> ProvidersByCategory:
        tenant = tenant_selection.tenant
        node = tenant_selection.node
        db_settings = DBSettings(
            server=node.db_server,
            database=node.mt_db,
            user_name=node.db_user_name,
            password=node.db_password,
        )
        self.db.connect(db_settings)
        try:
            self.cli.print_status(f"Querying {tenant.name} for ACDs Providers.")
            acd_providers = self.worker.acd_providers(self.db, tenant_selection)
            self.cli.print_status(f"Received {len(acd_providers)} ACDs.")

            self.cli.print_status(f"Querying {tenant.name} for WFM Providers.")
            wfm_providers = self.worker.wfm_providers(self.db, tenant_selection)
            self.cli.print_status(f"Received {len(wfm_providers)} WFMs.")

            self.cli.print_status(f"Querying {tenant.name} for Intra Providers.")
            intra_providers = self.worker.intra_providers(self.db, tenant_selection)
            self.cli.print_status(f"Received {len(intra_providers)} Intra Providers.")

            return ProvidersByCategory(
                acd_providers=acd_providers,
                wfm_providers=wfm_providers,
                intra_providers=intra_providers,
            )
        finally:
            self.db.disconnect()

    def fetch_provider_config(
        self, tenant_selection: TenantSelection, provider: Provider
    ) -> dict[str, Any]:
        tenant = tenant_selection.tenant
        node = tenant_selection.node
        db_settings = DBSettings(
            server=node.db_server,
            database=node.mt_db,
            user_name=node.db_user_name,
            password=node.db_password,
        )
        self.db.connect(db_settings)
        try:
            self.cli.print_status(
                f"Querying {tenant.name} - {provider.name} for config."
            )
            config = self.worker.fetch_provider_config(
                self.db, tenant_selection, provider.guid
            )
            self.cli.print_status(
                f"Received {len(config)} config pairs for {provider.name}."
            )
            if provider.provider_category == PROVIDER_CATEGORY.ACD:
                self.cli.print_status(
                    f"Querying {tenant.name} - {provider.name} for queues."
                )
                queues = self.worker.fetch_acd_queues(
                    self.db, tenant_selection, provider.guid
                )
                self.cli.print_status(
                    f"Received {len(queues)} queues for {provider.name}."
                )
                config["queues"] = queues
            return config
        finally:
            self.db.disconnect()
