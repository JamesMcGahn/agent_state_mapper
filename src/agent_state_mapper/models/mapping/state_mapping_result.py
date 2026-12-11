from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..intra import State
    from ...enums import V11_STATE, MAPPING_SOURCE, STATE_SOURCE

from dataclasses import dataclass


@dataclass
class StateMappingResult:
    state: State
    target: V11_STATE
    source: STATE_SOURCE
    mapping_source: MAPPING_SOURCE
    is_on_call: bool
    needs_review: bool
    reason: str | None = None
