from dataclasses import dataclass, field


@dataclass
class NameSpace:
    name: str
    namespace_db: str
    tenant_db: str
    db_server: str
    db_user_name: str | None = field(repr=False)
    db_password: str | None = field(repr=False)
