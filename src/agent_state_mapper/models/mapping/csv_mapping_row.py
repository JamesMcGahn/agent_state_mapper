from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..intra import State
from dataclasses import dataclass


@dataclass(frozen=True)
class CSVMappingRow:
    line_num: int
    provider_instance_name: str
    intradiem_state: str
    provider_state: State
    is_on_call_state: str
