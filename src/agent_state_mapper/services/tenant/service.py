from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .dal import TenantDAL
    from ...db import DBConnect
    from ...models.intra import Tenant
    from .query_worker import TenantQueryWorker
    from ...cli import CLI

from ...models.intra import Tenant, Node
from ...models.db import DBSettings


class TenantService:
    def __init__(self, cli: CLI, db: DBConnect, worker: TenantQueryWorker):
        self.cli = cli
        self.db = db
        self.worker = worker

    def list_tenants(self, node: Node) -> list[Tenant]:
        self.cli.print_status(f"Getting Tenants for {node.name}")
        db_settings = DBSettings(
            server=node.db_server,
            database=node.tenant_db,
            user_name=node.db_user_name,
            password=node.db_password,
        )
        self.db.connect(db_settings)
        try:
            return self.worker.run(self.db)
        finally:
            self.db.disconnect()
