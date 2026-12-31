from dataclasses import dataclass
from ..intra.node import Node
from .tenant import Tenant


@dataclass
class TenantSelection:
    tenant: Tenant
    node: Node
