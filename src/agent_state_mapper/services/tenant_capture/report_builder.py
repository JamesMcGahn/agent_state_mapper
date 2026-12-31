from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..provider_capture import ProviderCaptureReportBuilder
    from ...models.tenant import TenantCapture, TenantSelection

from ...models.tenant import TenantCaptureReport


class TenantCaptureReportBuilder:

    def __init__(
        self,
        provider_report_builder: ProviderCaptureReportBuilder,
    ):
        self._provider_report_builder = provider_report_builder

    def build(
        self, tenant_selection: TenantSelection, capture: TenantCapture
    ) -> TenantCaptureReport:
        report = TenantCaptureReport(
            tenant=capture.tenant,
            platform_version=capture.platform_version,
            captured_at=capture.captured_at,
        )

        for provider_cap in capture.providers:
            prov_report = self._provider_report_builder.build(
                tenant_selection, provider_cap
            )
            report.providers.append(prov_report)
        return report
