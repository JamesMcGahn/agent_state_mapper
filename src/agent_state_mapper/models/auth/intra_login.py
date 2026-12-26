from dataclasses import dataclass, field
from ...enums import INTRAVERSION


@dataclass(frozen=True)
class IntraLogin:
    user_name: str
    password: str = field(repr=False)
    tenant: str
    platform_version: INTRAVERSION
