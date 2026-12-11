from dataclasses import dataclass, field


@dataclass(frozen=True)
class DBSettings:
    server: str
    database: str
    user_name: str = field(repr=False)
    password: str = field(repr=False)
