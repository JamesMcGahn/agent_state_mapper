from dataclasses import dataclass


@dataclass(frozen=True)
class ConfigurationField:
    name: str
    value: str | bool | list[str] | None
    db_key: str | None = None
