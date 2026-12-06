from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..provider.provider import Provider
    from .state import State


from dataclasses import dataclass


@dataclass
class StateResult:
    provider: Provider
    states: list[State]
