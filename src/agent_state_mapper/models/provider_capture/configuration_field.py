from dataclasses import dataclass


@dataclass(frozen=True)
class ConfigurationField:
    name: str
    value: str | bool | list[str] | None
