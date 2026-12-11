from __future__ import annotations
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ...models.intra import TenantSelectionV11


class V11TenantAction(Protocol):

    def run(self, tenant_selection: TenantSelectionV11) -> None: ...
