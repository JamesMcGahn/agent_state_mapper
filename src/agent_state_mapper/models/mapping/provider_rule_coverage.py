from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..intra.state import State

from dataclasses import dataclass


@dataclass
class ProviderRuleCoverage:
    provider_name: str
    required_states: set[State]
    mapped_states: set[State]

    @property
    def covered_states(self) -> set[State]:
        return self.required_states & self.mapped_states

    @property
    def missing_states(self) -> set[State]:
        return self.required_states - self.mapped_states

    @property
    def required_count(self) -> int:
        return len(self.required_states)

    @property
    def covered_count(self) -> int:
        return len(self.covered_states)

    @property
    def missing_count(self) -> int:
        return len(self.missing_states)

    @property
    def is_complete(self) -> bool:
        return self.missing_count == 0
