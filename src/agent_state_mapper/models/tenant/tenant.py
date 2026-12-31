from dataclasses import dataclass


@dataclass
class Tenant:
    tenant_id: int
    name: str
