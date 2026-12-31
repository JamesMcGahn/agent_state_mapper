import pytest

from agent_state_mapper.models.provider import ProviderConfigurationField
from agent_state_mapper.models.provider_capture import (
    ConfigurationField,
    ProviderMergedConfigField,
)
from agent_state_mapper.services.provider_capture import ProviderConfigurationMerger


@pytest.fixture
def merger():
    return ProviderConfigurationMerger()


@pytest.mark.parametrize(
    ("ui_count", "db_count", "ambiguous"),
    [
        (0, 0, False),
        (1, 0, False),
        (0, 1, False),
        (2, 0, False),
        (0, 2, False),
        (1, 2, True),
        (2, 1, True),
        (2, 2, True),
    ],
)
def test_unpaired_fields_are_preserved_once(merger, ui_count, db_count, ambiguous):
    ui = [ConfigurationField("Timeout", "30") for _ in range(ui_count)]
    db = [
        ProviderConfigurationField(f"timeout_{i}", " Timeout ", 30)
        for i in range(db_count)
    ]

    result = merger.merge(ui, db)

    assert result == [
        *[
            ProviderMergedConfigField(field, None, is_ambiguous=ambiguous)
            for field in ui
        ],
        *[
            ProviderMergedConfigField(None, field, is_ambiguous=ambiguous)
            for field in db
        ],
    ]
    # Equal UI fields still represent separate rows.
    for row, original in zip(result[:ui_count], ui, strict=True):
        assert row.ui_field is original


def test_unique_match_preserves_conflicting_values_and_original_labels(merger):
    ui = ConfigurationField(" Enabled", False)
    db = ProviderConfigurationField("enabled", "Enabled ", True)

    (row,) = merger.merge([ui], [db])

    assert row.ui_field is ui
    assert row.db_field is db
    assert row.is_ambiguous is False


@pytest.mark.parametrize("db_name", [None, "", "   "])
def test_blank_labels_never_match(merger, db_name):
    ui = ConfigurationField("  ", None)
    db = ProviderConfigurationField("button", db_name, None)

    assert merger.merge([ui], [db]) == [
        ProviderMergedConfigField(ui, None, is_ambiguous=False),
        ProviderMergedConfigField(None, db, is_ambiguous=False),
    ]


def test_matching_is_case_sensitive(merger):
    ui = ConfigurationField("Server", "east")
    db = ProviderConfigurationField("Server", "server", "east")

    assert merger.merge([ui], [db]) == [
        ProviderMergedConfigField(ui, None, is_ambiguous=False),
        ProviderMergedConfigField(None, db, is_ambiguous=False),
    ]


def test_ui_order_then_remaining_database_order_with_interleaved_duplicates(merger):
    first = ConfigurationField("Timeout", "10")
    port = ConfigurationField("Port", "80")
    second = ConfigurationField(" Timeout ", "20")
    extra = ConfigurationField("Mode", "Automatic")
    queues = ProviderConfigurationField("queues", None, ["Sales"])
    timeout = ProviderConfigurationField("timeout", "Timeout", 10)
    db_port = ProviderConfigurationField("port", "Port", 80)
    internal = ProviderConfigurationField("internal", "Internal", 0)
    ui = [first, port, second, extra]
    db = [queues, timeout, db_port, internal]

    assert merger.merge(ui, db) == [
        ProviderMergedConfigField(first, None, is_ambiguous=True),
        ProviderMergedConfigField(port, db_port, is_ambiguous=False),
        ProviderMergedConfigField(second, None, is_ambiguous=True),
        ProviderMergedConfigField(extra, None, is_ambiguous=False),
        ProviderMergedConfigField(None, queues, is_ambiguous=False),
        ProviderMergedConfigField(None, timeout, is_ambiguous=True),
        ProviderMergedConfigField(None, internal, is_ambiguous=False),
    ]
    assert ui == [first, port, second, extra]
    assert db == [queues, timeout, db_port, internal]
