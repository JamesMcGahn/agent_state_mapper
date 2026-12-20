from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...enums import TYPO_REFERENCE

from dataclasses import dataclass


@dataclass(frozen=True)
class TypoMatch:
    original_value: str
    suggested_value: str
    similarity: float
    source: TYPO_REFERENCE
    occurrences: int | None = None
