from __future__ import annotations
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ...models.tenant import TenantSelection


class V10TenantAction(Protocol):
    def run(self, tenant_selection: TenantSelection) -> None: ...
