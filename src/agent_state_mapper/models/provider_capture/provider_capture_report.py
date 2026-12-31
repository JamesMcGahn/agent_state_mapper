from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .provider_capture import ProviderCapture
    from .provider_merged_config_field import ProviderMergedConfigField


from dataclasses import dataclass, field


@dataclass
class ProviderCaptureReport:
    capture: ProviderCapture
    database_retrieved: bool = False
    merged_configuration: list[ProviderMergedConfigField] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
