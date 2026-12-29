from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..provider import Provider
    from pathlib import Path
    from .configuration_field import ConfigurationField
    from .trigger_capture import TriggerCapture


from dataclasses import dataclass, field


@dataclass
class ProviderCapture:
    provider: Provider
    configuration: list[ConfigurationField] = field(default_factory=list)
    triggers: list[TriggerCapture] = field(default_factory=list)
    screenshots: list[Path] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
