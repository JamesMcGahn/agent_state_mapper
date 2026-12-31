from dataclasses import replace
from unittest.mock import Mock, call

import pytest

from agent_state_mapper.db import DBConnect
from agent_state_mapper.enums import PROVIDER_CATEGORY
from agent_state_mapper.errors.db import DBConnectionError, DBQueryError
from agent_state_mapper.models.db import DBSettings
from agent_state_mapper.models.intra import Node
from agent_state_mapper.models.tenant import Tenant, TenantSelection
from agent_state_mapper.models.provider import ProviderConfigurationField
from agent_state_mapper.services.provider import ProviderQueryWorker, ProviderService


@pytest.fixture
def selection():
    node = Node(
        name="Test",
        mt_db="shared",
        tenant_db="tenant",
        db_server="sql.test",
        db_user_name="reader",
        db_password="dummy",
        elk_endpoint="",
        elk_api_key="",
    )
    return TenantSelection(Tenant(42, "Demo"), node)


@pytest.fixture
def service(cli):
    return ProviderService(cli, Mock(spec=DBConnect), Mock(spec=ProviderQueryWorker))


@pytest.mark.parametrize("queues", [[], ["Sales", "Support"]])
def test_acd_appends_queues_on_the_same_connection(
    service, selection, providers, queues
):
    provider = providers[0]
    field = ProviderConfigurationField("enabled", "Enabled", False)
    service.worker.fetch_provider_config.return_value = [field]
    service.worker.fetch_acd_queues.return_value = queues
    calls = Mock()
    calls.attach_mock(service.db, "db")
    calls.attach_mock(service.worker, "worker")

    fields = service.fetch_provider_config(selection, provider)

    assert fields == [
        field,
        ProviderConfigurationField("id_manage_acd_queues", "Manage Queues", queues),
    ]
    assert calls.mock_calls == [
        call.db.connect(DBSettings("sql.test", "shared", "reader", "dummy")),
        call.worker.fetch_provider_config(service.db, selection, provider.guid),
        call.worker.fetch_acd_queues(service.db, selection, provider.guid),
        call.db.disconnect(),
    ]


@pytest.mark.parametrize("category", [PROVIDER_CATEGORY.WFM, PROVIDER_CATEGORY.CHAT])
def test_non_acd_preserves_fields_without_querying_queues(
    service, selection, providers, category
):
    provider = replace(providers[0], provider_category=category)
    field = ProviderConfigurationField("setting", None, None)
    service.worker.fetch_provider_config.return_value = [field]

    assert service.fetch_provider_config(selection, provider) == [field]

    service.worker.fetch_provider_config.assert_called_once_with(
        service.db, selection, provider.guid
    )
    service.worker.fetch_acd_queues.assert_not_called()
    service.db.disconnect.assert_called_once_with()


def test_acd_can_have_queues_without_configuration_rows(service, selection, providers):
    service.worker.fetch_provider_config.return_value = []
    service.worker.fetch_acd_queues.return_value = ["Sales"]

    assert service.fetch_provider_config(selection, providers[0]) == [
        ProviderConfigurationField("id_manage_acd_queues", "Manage Queues", ["Sales"])
    ]


@pytest.mark.parametrize("query", ["fetch_provider_config", "fetch_acd_queues"])
def test_query_failure_propagates_and_disconnects(service, selection, providers, query):
    service.worker.fetch_provider_config.return_value = []
    getattr(service.worker, query).side_effect = DBQueryError("query failed")

    with pytest.raises(DBQueryError, match="query failed"):
        service.fetch_provider_config(selection, providers[0])

    if query == "fetch_provider_config":
        service.worker.fetch_acd_queues.assert_not_called()
    service.db.disconnect.assert_called_once_with()


def test_connection_failure_skips_both_queries(service, selection, providers):
    service.db.connect.side_effect = DBConnectionError("offline")

    with pytest.raises(DBConnectionError, match="offline"):
        service.fetch_provider_config(selection, providers[0])

    service.worker.fetch_provider_config.assert_not_called()
    service.worker.fetch_acd_queues.assert_not_called()


def test_capture_providers_queries_only_acd_chat_and_wfm(service, selection, providers):
    acd, other, chat = providers
    wfm = replace(other, provider_category=PROVIDER_CATEGORY.WFM)
    service.worker.acd_providers.return_value = [acd]
    service.worker.chat_providers.return_value = [chat]
    service.worker.wfm_providers.return_value = [wfm]

    assert service.fetch_capture_providers(selection) == [acd, chat, wfm]

    assert service.worker.method_calls == [
        call.acd_providers(service.db, selection),
        call.chat_providers(service.db, selection),
        call.wfm_providers(service.db, selection),
    ]
    service.db.disconnect.assert_called_once_with()
