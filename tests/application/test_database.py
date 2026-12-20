from unittest.mock import Mock

import pytest

from agent_state_mapper.db import mariadb_connect_manager as maria
from agent_state_mapper.db import sql_connect_manager as sql
from agent_state_mapper.errors.db import DBConnectionError, DBQueryError
from agent_state_mapper.models.db import DBSettings
from agent_state_mapper.services.tenant_cleanup_audit.dal import TenantCleanupAuditDAL

SETTINGS = DBSettings("db.invalid", "demo", "tester", "test-password")


@pytest.fixture(params=["sql", "maria"])
def database(offline, request):
    if request.param == "sql":
        return offline.app._sql_conn_manager, offline.sql, sql.SQLERROR
    return offline.app._mariadb_conn_manager, offline.maria, maria.MySQLError


def test_connection_lifecycle_and_parameter_binding(database):
    manager, connect, _ = database
    manager.connect(SETTINGS)
    with pytest.raises(RuntimeError, match="already"):
        manager.connect(SETTINGS)
    connect.assert_called_once()
    cursor = connect.return_value.cursor.return_value
    cursor.fetchone.side_effect = [[1, "East"], None]
    query = "SELECT id, name FROM tenant WHERE id = " + (
        "?" if isinstance(manager, sql.SQLConnectionManager) else "%s"
    )
    assert manager.fetch_one(query, (42,)) == (1, "East")
    cursor.execute.assert_called_once_with(query, (42,))
    assert manager.fetch_one(query, (43,)) is None
    cursor.execute.assert_called_with(query, (43,))
    assert cursor.close.call_count == 2
    manager.disconnect()
    manager.disconnect()
    connect.return_value.close.assert_called_once()
    assert manager.connection is None


@pytest.mark.parametrize("stage", ["execute", "fetchone", "fetchall", "unexpected"])
def test_query_failure_always_closes_cursor(database, stage):
    manager, connect, error = database
    manager.connect(SETTINGS)
    cursor = connect.return_value.cursor.return_value
    if stage == "unexpected":
        cursor.execute.side_effect = ValueError("invalid argument")
    else:
        getattr(cursor, stage).side_effect = error("driver failure", "test")
    fetch = manager.fetch_one if stage == "fetchone" else manager.fetch_all
    with pytest.raises(ValueError if stage == "unexpected" else DBQueryError):
        fetch("SELECT 1")
    cursor.close.assert_called_once()


def test_maria_requires_open_connection(offline):
    with pytest.raises(RuntimeError, match="not open"):
        offline.app._mariadb_conn_manager.fetch_all("SELECT 1")


@pytest.mark.parametrize("version", ["sql", "maria"])
def test_offline_server_connection_error(offline, version):
    if version == "sql":
        manager = offline.app._sql_conn_manager
        offline.sql.side_effect = sql.OperationalError(
            "Client unable to establish connection", "test"
        )
    else:
        manager = offline.app._mariadb_conn_manager
        offline.maria.side_effect = maria.MySQLError(2003, "connection failed")
    with pytest.raises(DBConnectionError):
        manager.connect(SETTINGS)
    assert manager.connection is None


@pytest.mark.parametrize("name", ["", "invalid name", "db]", "a" * 129, None])
def test_invalid_ide_database_name_rejected_before_query(offline, name):
    with pytest.raises(ValueError, match="Invalid database name"):
        offline.app._tenant_idea_dal.fetch_user_ide_versions(
            offline.app._sql_conn_manager, 42, name
        )
    offline.cursor.execute.assert_not_called()


@pytest.mark.parametrize("rows", [[], [[1, "East"], [2, "West"]]])
def test_fetch_all_binds_parameters_and_closes_cursor(database, rows):
    manager, connect, _ = database
    manager.connect(SETTINGS)
    cursor = connect.return_value.cursor.return_value
    cursor.fetchall.return_value = rows
    placeholder = "?" if isinstance(manager, sql.SQLConnectionManager) else "%s"
    query = f"SELECT id, name FROM tenant WHERE active = {placeholder}"
    assert manager.fetch_all(query, (1,)) == [tuple(row) for row in rows]
    cursor.execute.assert_called_once_with(query, (1,))
    cursor.close.assert_called_once()


def test_sql_operational_error_is_not_misreported_as_offline(offline, capsys):
    error = sql.OperationalError("Database unavailable", "test")
    offline.sql.side_effect = error
    manager = offline.app._sql_conn_manager
    with pytest.raises(sql.OperationalError) as caught:
        manager.connect(SETTINGS)
    assert caught.value is error
    assert manager.connection is None
    output = capsys.readouterr().out
    assert "Operational Error" in output and "VPN" not in output


def test_maria_login_failure_does_not_suggest_network_issue(offline, capsys):
    offline.maria.side_effect = maria.MySQLError(1045, "Access denied")
    manager = offline.app._mariadb_conn_manager
    with pytest.raises(DBConnectionError, match="Access denied"):
        manager.connect(SETTINGS)
    assert manager.connection is None
    assert "VPN" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("fetch", "projection"),
    [
        (
            TenantCleanupAuditDAL().fetch_not_inuse_user_filters,
            "obf.name, obf.object_filter_guid",
        ),
        (
            TenantCleanupAuditDAL().fetch_not_inuse_task_filters,
            "obf.name, obf.object_filter_guid",
        ),
        (
            TenantCleanupAuditDAL().fetch_not_inuse_custom_attributes,
            "case when ca.data_type = 1 then cg.custom_attribute_group_guid "
            "else ca.custom_attribute_guid end as attribute_guid, ca.data_type",
        ),
    ],
)
def test_cleanup_intersects_by_guid_in_every_select(fetch, projection):
    # Mocked database rows cannot catch a branch that still selects only names.
    db = Mock()
    db.fetch_all.return_value = []
    fetch(db, 42)
    query, params = db.fetch_all.call_args.args
    assert params == (42,)
    branches = " ".join(query.lower().split()).split(" intersect ")
    for branch in branches:
        select = branch.partition(" from ")[0]
        assert projection in select
