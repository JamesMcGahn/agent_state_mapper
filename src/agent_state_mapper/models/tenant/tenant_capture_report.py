from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .tenant import Tenant
    from ...enums import INTRAVERSION
    from datetime import datetime
    from ..provider_capture import ProviderCaptureReport

from dataclasses import dataclass, field


@dataclass
class TenantCaptureReport:
    tenant: Tenant
    platform_version: INTRAVERSION
    captured_at: datetime
    providers: list[ProviderCaptureReport] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
