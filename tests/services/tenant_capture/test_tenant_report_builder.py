from datetime import datetime
from unittest.mock import Mock, call

import pytest

from agent_state_mapper.enums import INTRAVERSION
from agent_state_mapper.errors.db import DBQueryError
from agent_state_mapper.models.provider import ProviderConfigurationField
from agent_state_mapper.models.provider_capture import (
    ConfigurationField,
    ProviderCapture,
    ProviderCaptureReport,
    ProviderMergedConfigField,
)
from agent_state_mapper.models.tenant import Tenant, TenantCapture, TenantSelection
from agent_state_mapper.services.provider import ProviderService
from agent_state_mapper.services.provider_capture import (
    ProviderCaptureReportBuilder,
    ProviderConfigurationMerger,
)
from agent_state_mapper.services.tenant_capture.report_builder import (
    TenantCaptureReportBuilder,
)


@pytest.fixture
def selection():
    return TenantSelection(Tenant(42, "Demo"), Mock())


@pytest.fixture
def capture(selection):
    return TenantCapture(
        selection.tenant, INTRAVERSION.V10, datetime(2026, 1, 2, 3, 4, 5)
    )


def test_empty_capture_preserves_metadata_without_provider_queries(selection, capture):
    provider_builder = Mock(spec=ProviderCaptureReportBuilder)

    report = TenantCaptureReportBuilder(provider_builder).build(selection, capture)

    assert report.tenant is capture.tenant
    assert report.platform_version == capture.platform_version
    assert report.captured_at == capture.captured_at
    assert report.providers == []
    assert report.errors == []
    provider_builder.build.assert_not_called()


def test_delegates_once_per_provider_in_capture_order(selection, capture, providers):
    first, second = ProviderCapture(providers[2]), ProviderCapture(providers[0])
    capture.providers.extend([first, second])
    expected = [ProviderCaptureReport(first), ProviderCaptureReport(second)]
    provider_builder = Mock(spec=ProviderCaptureReportBuilder)
    provider_builder.build.side_effect = expected

    report = TenantCaptureReportBuilder(provider_builder).build(selection, capture)

    assert provider_builder.build.call_args_list == [
        call(selection, first),
        call(selection, second),
    ]
    assert report.providers == expected
    assert capture.providers == [first, second]


def test_query_failure_stays_with_provider_and_next_provider_is_enriched(
    selection, capture, providers
):
    ui = ConfigurationField("Enabled", False)
    db = ProviderConfigurationField("enabled", "Enabled", True)
    first = ProviderCapture(providers[0], configuration=[ui])
    second = ProviderCapture(providers[1], configuration=[ui])
    capture.providers.extend([first, second])
    service = Mock(spec=ProviderService)
    service.fetch_provider_config.side_effect = [DBQueryError("offline"), [db]]
    builder = TenantCaptureReportBuilder(
        ProviderCaptureReportBuilder(service, ProviderConfigurationMerger())
    )

    report = builder.build(selection, capture)

    failed, succeeded = report.providers
    assert failed.capture is first
    assert failed.database_retrieved is False
    assert failed.errors == ["offline"]
    assert failed.merged_configuration == [ProviderMergedConfigField(ui, None)]
    assert succeeded.capture is second
    assert succeeded.database_retrieved is True
    assert succeeded.errors == []
    assert succeeded.merged_configuration == [ProviderMergedConfigField(ui, db)]
    assert report.errors == []


def test_unexpected_builder_failure_propagates(selection, capture, providers):
    capture.providers.append(ProviderCapture(providers[0]))
    provider_builder = Mock(spec=ProviderCaptureReportBuilder)
    provider_builder.build.side_effect = TypeError("invalid field")

    with pytest.raises(TypeError, match="invalid field"):
        TenantCaptureReportBuilder(provider_builder).build(selection, capture)
