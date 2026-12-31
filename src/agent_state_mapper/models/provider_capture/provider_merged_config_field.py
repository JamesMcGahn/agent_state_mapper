from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..provider import ProviderConfigurationField
    from .configuration_field import ConfigurationField


from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderMergedConfigField:
    ui_field: ConfigurationField | None
    db_field: ProviderConfigurationField | None
    is_ambiguous: bool = False
