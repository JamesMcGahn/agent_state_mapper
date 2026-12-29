from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...enums import PROVIDERCAPTURESTEP


from dataclasses import dataclass, field


@dataclass(frozen=True)
class ProviderCaptureState:
    completed_steps: set[PROVIDERCAPTURESTEP] = field(default_factory=set)
    pending_errors: dict[PROVIDERCAPTURESTEP, str] = field(default_factory=dict)

    def is_completed(self, step: PROVIDERCAPTURESTEP) -> bool:
        return step in self.completed_steps

    def mark_completed(self, step: PROVIDERCAPTURESTEP) -> None:
        self.completed_steps.add(step)
        self.pending_errors.pop(step, None)

    def mark_failed(self, step: PROVIDERCAPTURESTEP, message: str) -> None:
        self.completed_steps.discard(step)
        self.pending_errors[step] = message
