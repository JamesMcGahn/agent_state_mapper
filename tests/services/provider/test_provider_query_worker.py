from datetime import date, time
from unittest.mock import Mock

import pytest

from agent_state_mapper.models.tenant import Tenant, TenantSelection
from agent_state_mapper.models.provider import (
    ProviderConfigFieldMapping,
    ProviderConfigurationField,
)
from agent_state_mapper.services.provider.dal import ProviderDAL
from agent_state_mapper.services.provider.query_worker import ProviderQueryWorker


@pytest.fixture
def fetch_fields():
    db = Mock()
    worker = ProviderQueryWorker(Mock(), ProviderDAL())
    selection = TenantSelection(tenant=Tenant(42, "Demo"), node=Mock())

    def fetch(rows):
        db.fetch_all.return_value = rows
        fields = worker.fetch_provider_config(db, selection, "instance")
        assert db.fetch_all.call_args.args[1] == (42, "instance")
        return fields

    return fetch


def setting(key, value):
    return (key, "Label", value, None, None, None, None, None, None)


@pytest.mark.parametrize(
    "key",
    [
        "id_statistics_monitored_key_values",
        "id_define_call_status_agent_state_aux_code",
        "id_intra_call_tenant_state_mapping_key_values",
        "id_agent_statistics_monitored_key_values",
    ],
)
def test_mappings_preserve_order_duplicate_keys_and_empty_values(fetch_fields, key):
    raw = "a:READY:|broken|b:MissingValue|c::NoKey||d:READY:Available:Internal|"
    assert fetch_fields([setting(key, raw)]) == [
        ProviderConfigurationField(
            key,
            "Label",
            [
                ProviderConfigFieldMapping("READY", ""),
                ProviderConfigFieldMapping("READY", "Available:Internal"),
            ],
        )
    ]


@pytest.mark.parametrize(
    "key",
    [
        "wfm_interrupt_codes",
        "wfm_interrupt_codes_coach_now",
        "wfm_interrupt_codes_coaching",
    ],
)
def test_code_lists_preserve_order_duplicates_and_leading_zeros(fetch_fields, key):
    assert fetch_fields([setting(key, "01,,02,01,")]) == [
        ProviderConfigurationField(key, "Label", ["01", "02", "01"])
    ]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", []),
        (" , , ", []),
        ("01, 02, 03 ", ["01", "02", "03"]),
        (" 01 , , On Call ,", ["01", "On Call"]),
    ],
)
def test_code_lists_trim_each_code_and_skip_blanks(fetch_fields, raw, expected):
    (field,) = fetch_fields([setting("wfm_interrupt_codes", raw)])
    assert field.value == expected


def test_nulls_unknown_keys_and_missing_labels(fetch_fields):
    rows = [
        setting("", "skip"),
        setting("wfm_interrupt_codes", None),
        setting("id_statistics_monitored_key_values", None),
        setting("unknown", "a:b:c|d,e"),
        ("button", None, None, None, None, None, None, None, None),
    ]
    assert fetch_fields(rows) == [
        ProviderConfigurationField("wfm_interrupt_codes", "Label", None),
        ProviderConfigurationField("id_statistics_monitored_key_values", "Label", None),
        ProviderConfigurationField("unknown", "Label", "a:b:c|d,e"),
        ProviderConfigurationField("button", None, None),
    ]


@pytest.mark.parametrize(
    ("index", "raw", "expected"),
    [
        (0, "", ""),
        (1, 0, 0),
        (2, 0, False),
        (3, "guid", "guid"),
        (4, 1.5, 1.5),
        (5, date(2026, 1, 2), "2026-01-02"),
        (6, time(9, 10), "09:10:00"),
    ],
)
def test_typed_database_values(fetch_fields, index, raw, expected):
    values = [None] * 7
    values[index] = raw
    (field,) = fetch_fields([("key", "Label", *values)])
    assert field.value == expected
    assert type(field.value) is type(expected)
