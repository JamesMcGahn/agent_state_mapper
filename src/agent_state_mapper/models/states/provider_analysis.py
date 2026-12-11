from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..provider.provider import Provider
    from ..elk import StatesResult as ElkStateResult
    from ..intra import StateResult
    from .provider_resolution import ProviderResolution

from dataclasses import dataclass, field


@dataclass
class ProviderAnalysis:
    provider: Provider
    intra_call_provider: StateResult | None
    observed_states: ElkStateResult
    resolution: ProviderResolution | None
    rule_states: StateResult
    db_states: list[str] = field(default_factory=list)
