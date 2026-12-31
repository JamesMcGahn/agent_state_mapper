from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .provider_config_field_mapping import ProviderConfigFieldMapping

from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderConfigurationField:
    db_key: str
    display_name: str | None
    value: (
        str | int | float | bool | list[str] | list[ProviderConfigFieldMapping] | None
    )
