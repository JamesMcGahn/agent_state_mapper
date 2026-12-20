from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .typo_match import TypoMatch

from dataclasses import dataclass


@dataclass(frozen=True)
class TypoMatchResult:
    match: TypoMatch | None = None
    is_ambiguous: bool = False
