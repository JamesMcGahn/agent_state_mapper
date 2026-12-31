@dataclass
class TenantCaptureReport:
    tenant: Tenant
    platform_version: INTRAVERSION
    captured_at: datetime
    providers: list[ProviderCaptureReport] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
