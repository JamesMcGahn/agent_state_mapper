from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .configuration_merger import ProviderConfigurationMerger
    from ..provider import ProviderService
    from ...models.tenant import TenantSelection
    from ...models.provider_capture import ProviderCapture

from ...models.provider_capture import ProviderCaptureReport
from ...errors.db import DBConnectionError, DBQueryError


class ProviderCaptureReportBuilder:

    def __init__(
        self,
        provider_service: ProviderService,
        configuration_merger: ProviderConfigurationMerger,
    ):
        self._provider_service = provider_service
        self._configuration_merger = configuration_merger

    def build(
        self, tenant_selection: TenantSelection, capture: ProviderCapture
    ) -> ProviderCaptureReport:
        report = ProviderCaptureReport(capture=capture)
        provider_config = []
        try:
            provider_config = self._provider_service.fetch_provider_config(
                tenant_selection, capture.provider
            )
            report.database_retrieved = True
        except (DBConnectionError, DBQueryError) as e:
            report.errors.append(str(e))
            report.database_retrieved = False

        report.merged_configuration = self._configuration_merger.merge(
            capture.configuration, provider_config
        )
        return report
