from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .provider import Provider

from dataclasses import dataclass, field


@dataclass
class ProvidersByCategory:
    acd_providers: list[Provider] = field(default_factory=list)
    intra_providers: list[Provider] = field(default_factory=list)
    wfm_providers: list[Provider] = field(default_factory=list)
