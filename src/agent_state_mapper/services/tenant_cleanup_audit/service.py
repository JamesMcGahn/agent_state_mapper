from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...db import DBConnect
    from ...models.tenant import TenantSelection
    from .query_worker import TenantCleanupAuditQueryWorker
    from ...cli import CLI

from ...models.tenant_cleanup_audit import TenantCleanupAuditResult
from ...models.db import DBSettings


class TenantCleanUpAuditService:
    def __init__(self, cli: CLI, db: DBConnect, worker: TenantCleanupAuditQueryWorker):
        self.cli = cli
        self.db = db
        self.worker = worker

    def clean_up_audit(
        self, tenant_selection: TenantSelection
    ) -> TenantCleanupAuditResult:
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
                f"Querying {tenant.name} for Not In Use User Filters."
            )
            user_filters = self.worker.not_inuse_user_filters(self.db, tenant)
            self.cli.print_status(f"Receieved {len(user_filters)} User Filters.")

            self.cli.print_status(
                f"Querying {tenant.name} for Not In Use Task Filters."
            )
            task_filters = self.worker.not_inuse_task_filters(self.db, tenant)
            self.cli.print_status(f"Receieved {len(task_filters)} Task Filters.")

            self.cli.print_status(
                f"Querying {tenant.name} for Not In Use Custom Attributes."
            )
            custom_attributes = self.worker.not_inuse_custom_attributes(self.db, tenant)
            self.cli.print_status(
                f"Receieved {len(custom_attributes)} Custom Attributes."
            )

            self.cli.print_status(f"Querying {tenant.name} for Paused Rules.")
            paused_rules = self.worker.paused_rules(self.db, tenant)
            self.cli.print_status(f"Receieved {len(paused_rules)} Paused Rules.")

            self.cli.print_status(f"Querying {tenant.name} for Assignment Filters.")
            assignment_filters = self.worker.assignment_filters(self.db, tenant)
            self.cli.print_status(
                f"Receieved {len(assignment_filters)} Assignment Filters."
            )

            return TenantCleanupAuditResult(
                tenant=tenant,
                user_filters=user_filters,
                task_filters=task_filters,
                custom_attributes=custom_attributes,
                paused_rules=paused_rules,
                assignment_filters=assignment_filters,
            )
        finally:
            self.db.disconnect()
