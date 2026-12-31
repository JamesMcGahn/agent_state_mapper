from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ....db import DBConnect
    from ....models.tenant import Tenant
    from .query_worker import TenantQueryWorker
    from ....cli import CLI

from ....models.intra import NameSpace
from ....models.db import DBSettings


class TenantService:
    def __init__(self, cli: CLI, db: DBConnect, worker: TenantQueryWorker):
        self.cli = cli
        self.db = db
        self.worker = worker

    def list_tenants(self, namespace: NameSpace) -> list[Tenant]:
        self.cli.print_status(f"Getting Tenants for {namespace.name}")
        db_settings = DBSettings(
            server=namespace.db_server,
            database=namespace.tenant_db,
            user_name=namespace.db_user_name,
            password=namespace.db_password,
        )
        self.db.connect(db_settings)
        try:
            return self.worker.run(self.db, namespace)
        finally:
            self.db.disconnect()
