from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ....db import DBConnect


class TenantDAL:

    def fetch_tenant_rows(self, db: DBConnect, namespace: str):
        TENANT_QUERY = """
        SELECT name, id FROM tenant_service.TB_TENANT 
        WHERE active =1 AND name <> %s
        ORDER BY name
        """
        rows = db.fetch_all(TENANT_QUERY, (namespace,))
        return [(str(row[0]), row[1]) for row in rows]
