from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...db import DBConnect
    from ...models.tenant import TenantSelection
    from .query_worker import TenantIDEAuditQueryWorker
    from ...cli import CLI

from ...models.ide_audit import TenantIDEAuditResult
from ...models.db import DBSettings


class TenantIDEAuditService:

    def __init__(self, cli: CLI, db: DBConnect, worker: TenantIDEAuditQueryWorker):
        self.cli = cli
        self.db = db
        self.worker = worker

    def clean_up_audit(self, tenant_selection: TenantSelection) -> TenantIDEAuditResult:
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
                f"Querying {tenant.name} for User's IDE Versions for the last 30 days."
            )
            user_ide_versions = self.worker.user_ide_versions(self.db, tenant_selection)
            self.cli.print_status(f"Receieved {len(user_ide_versions)} User Records.")

            return TenantIDEAuditResult(tenant=tenant, users_ide=user_ide_versions)
        finally:
            self.db.disconnect()
