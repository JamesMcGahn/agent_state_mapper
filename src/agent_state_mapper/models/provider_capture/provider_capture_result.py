from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .provider_capture import ProviderCapture


from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderCaptureResult:
    capture: ProviderCapture
    browser_recovery_required: bool = False
    browser_closed: bool = False
