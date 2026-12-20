from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...enums import STATE_MAPPING_COLUMN

from dataclasses import dataclass


@dataclass(frozen=True)
class TypoLookupKey:
    column: STATE_MAPPING_COLUMN
    original_value: str
    provider_name: str | None = None
    provider_state: str | None = None
