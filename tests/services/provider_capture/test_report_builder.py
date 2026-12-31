from copy import deepcopy
from unittest.mock import Mock

import pytest

from agent_state_mapper.errors.db import DBConnectionError, DBQueryError
from agent_state_mapper.models.provider import ProviderConfigurationField
from agent_state_mapper.models.provider_capture import (
    ConfigurationField,
    ProviderCapture,
    ProviderMergedConfigField,
    TriggerCapture,
)
from agent_state_mapper.models.tenant import TenantSelection
from agent_state_mapper.services.provider import ProviderService
from agent_state_mapper.services.provider_capture import (
    ProviderCaptureReportBuilder,
    ProviderConfigurationMerger,
)


@pytest.fixture
def service():
    return Mock(spec=ProviderService)


@pytest.fixture
def builder(service):
    return ProviderCaptureReportBuilder(service, ProviderConfigurationMerger())


@pytest.fixture
def selection():
    return Mock(spec=TenantSelection)


def test_build_preserves_browser_capture_and_both_values(
    builder, service, selection, providers, tmp_path
):
    ui = ConfigurationField("Enabled", False)
    db = ProviderConfigurationField("enabled", "Enabled", True)
    capture = ProviderCapture(
        providers[0],
        configuration=[ui],
        triggers=[TriggerCapture("Ready", True)],
        screenshots=[tmp_path / "configuration.png"],
        errors=["Trigger screenshot failed"],
    )
    original = deepcopy(capture)
    service.fetch_provider_config.return_value = [db]

    report = builder.build(selection, capture)

    service.fetch_provider_config.assert_called_once_with(selection, capture.provider)
    assert report.capture is capture
    assert capture == original
    assert report.database_retrieved is True
    assert report.merged_configuration == [ProviderMergedConfigField(ui, db)]
    assert report.errors == []


def test_empty_database_result_is_successful(builder, service, selection, providers):
    ui = ConfigurationField("Mode", "Auto")
    service.fetch_provider_config.return_value = []

    report = builder.build(selection, ProviderCapture(providers[0], configuration=[ui]))

    assert report.database_retrieved is True
    assert report.merged_configuration == [ProviderMergedConfigField(ui, None)]
    assert report.errors == []


def test_database_fields_survive_failed_ui_extraction(
    builder, service, selection, providers
):
    capture = ProviderCapture(providers[0], errors=["UI extraction failed"])
    db = ProviderConfigurationField("queues", None, ["Sales"])
    service.fetch_provider_config.return_value = [db]

    report = builder.build(selection, capture)

    assert report.database_retrieved is True
    assert report.merged_configuration == [ProviderMergedConfigField(None, db)]
    assert report.capture.errors == ["UI extraction failed"]
    assert report.errors == []


@pytest.mark.parametrize("error_type", [DBConnectionError, DBQueryError])
@pytest.mark.parametrize("has_ui", [True, False])
def test_database_failure_keeps_available_fields_and_errors_separate(
    builder, service, selection, providers, error_type, has_ui
):
    ui = ConfigurationField("Port", "80")
    capture = ProviderCapture(
        providers[0],
        configuration=[ui] if has_ui else [],
        errors=["Browser error"],
    )
    service.fetch_provider_config.side_effect = error_type("Database unavailable")

    report = builder.build(selection, capture)

    assert report.database_retrieved is False
    assert report.errors == ["Database unavailable"]
    assert report.capture.errors == ["Browser error"]
    assert report.merged_configuration == (
        [ProviderMergedConfigField(ui, None)] if has_ui else []
    )


def test_unexpected_errors_propagate(builder, service, selection, providers):
    service.fetch_provider_config.side_effect = TypeError("unexpected row type")

    with pytest.raises(TypeError, match="unexpected row type"):
        builder.build(selection, ProviderCapture(providers[0]))


def test_database_failure_does_not_affect_next_provider(
    builder, service, selection, providers
):
    service.fetch_provider_config.side_effect = [DBQueryError("first query failed"), []]

    first = builder.build(selection, ProviderCapture(providers[0]))
    second = builder.build(selection, ProviderCapture(providers[1]))

    assert first.errors == ["first query failed"]
    assert first.database_retrieved is False
    assert second.errors == []
    assert second.database_retrieved is True
