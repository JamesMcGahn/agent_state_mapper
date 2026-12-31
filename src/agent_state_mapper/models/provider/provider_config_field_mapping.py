from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderConfigFieldMapping:
    key: str
    value: str
