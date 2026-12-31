from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .tenant import Tenant
    from ...enums import INTRAVERSION
    from datetime import datetime
    from ..provider_capture.provider_capture import ProviderCapture

from dataclasses import dataclass, field


@dataclass
class TenantCapture:
    tenant: Tenant
    platform_version: INTRAVERSION
    captured_at: datetime
    providers: list[ProviderCapture] = field(default_factory=list)
