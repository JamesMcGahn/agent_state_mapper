from dataclasses import dataclass
from .name_space import NameSpace
from .tenant import Tenant


@dataclass
class TenantSelectionV11:
    tenant: Tenant
    namespace: NameSpace
