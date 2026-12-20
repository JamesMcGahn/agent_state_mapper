import json
from datetime import datetime
from uuid import UUID

import pytest
from openpyxl import load_workbook
from requests import Response

from agent_state_mapper.enums.menus import MAIN_RUN_MENU as Main
from agent_state_mapper.enums.menus import V10_RUN_MENU as V10
from agent_state_mapper.enums.menus import V11_RUN_MENU as V11

TENANTS = [("Demo", "42"), ("Other", 43)]
ACD = ("p-1", "East", "p_1", "id_avaya")
START = (Main.BEFORE_MIGRATION, "North", 42)


def workbook(offline, name):
    (path,) = (offline.reports / "Demo").glob(f"report_Demo_{name}_*.xlsx")
    return load_workbook(path)


def test_switch_between_versions_retry_and_change_tenant(offline):
    invalid = [("", 3), ("Bad", None), ("Bad", "NaN")]
    for cursor in (offline.cursor, offline.maria_cursor):
        cursor.fetchall.side_effect = [invalid, TENANTS, TENANTS]
    offline.run(
        Main.BEFORE_MIGRATION,
        "North",
        "North",
        43,
        V10.CHANGE_TENANT,
        "North",
        42,
        V10.RETURN_TO_MAIN,
        Main.AFTER_MIGRATION,
        "South",
        "South",
        42,
        V11.CHANGE_TENANT,
        "South",
        43,
        V11.RETURN_TO_MAIN,
        Main.QUIT,
    )
    assert offline.sql.return_value.close.call_count == 3
    assert offline.maria.return_value.close.call_count == 3
    assert offline.maria_cursor.execute.call_args.args[1] == ("South",)
    assert offline.maria.call_args.kwargs["user"] == "tester"
    assert "UID=tester;" in offline.sql.call_args.args[0]
    settings = offline.app._config_service.get_app_config()
    assert settings.nodes[0].db_password is None
    assert settings.namespaces[0].db_password is None


@pytest.mark.parametrize(
    "answers",
    [
        (None,),
        (Main.BEFORE_MIGRATION, None),
        (Main.AFTER_MIGRATION, None),
        (*START, None),
        (Main.AFTER_MIGRATION, "South", 42, None),
    ],
)
def test_cancel_closes_session(offline, answers):
    offline.cursor.fetchall.return_value = TENANTS
    offline.maria_cursor.fetchall.return_value = TENANTS
    offline.run(*answers, exit_code=130)
    assert not offline.reports.exists()


def test_cleanup_and_ide_exports(offline):
    when = datetime(2025, 3, 2, 12, 10)
    offline.cursor.fetchall.side_effect = [
        TENANTS,
        [("Z", UUID(int=1)), ("A", UUID(int=2)), ("A", UUID(int=3))],
        [("Task", "task-id")],
        [("=1+2", "attribute-id", 2), ("Team", "group-id", 1)],
        [("Pause", "rule-id", when)],
        [
            ("A", "B", "ab", "Team", "team-id", "User", "public"),
            ("C", "D", "cd", "Mine", "mine-id", "Task", "private"),
        ],
        [
            ("9", "x", "bad", "Demo", "A", "B", "ab", when),
            ("10", "y", 42, "Demo", "C", "D", "cd", when),
        ],
    ]
    offline.run(*START, V10.CLEANUP_QUERIES, V10.TENANT_IDE_VERSIONS, V10.QUIT)
    book = workbook(offline, "cleanup")
    assert list(book["User Filters"].values) == [
        ("User Filters Name", "User Filter Guid"),
        ("A", str(UUID(int=2))),
        ("A", str(UUID(int=3))),
        ("Z", str(UUID(int=1))),
    ]
    assert list(book["Task Filters"].values) == [
        ("Task Filters", "Task Filter Guid"),
        ("Task", "task-id"),
    ]
    assert list(book["Attributes"].values) == [
        ("Attributes", "Attribute Guid", "Data Type"),
        ("=1+2", "attribute-id", 2),
        ("Team", "group-id", 1),
    ]
    assert book["Attributes"]["A2"].data_type == "s"
    assert list(book["Paused Rules"].values) == [
        ("Rule", "Rule Guid", "Paused Time"),
        ("Pause", "rule-id", "2025-03-02 12:10:00"),
    ]
    assert list(book["Assignment Filter"].values) == [
        (
            "First Name",
            "Last Name",
            "Login",
            "Filter Name",
            "Filter Guid",
            "Filter Type",
            "Public or Private",
        ),
        ("C", "D", "cd", "Mine", "mine-id", "Task", "private"),
        ("A", "B", "ab", "Team", "team-id", "User", "public"),
    ]
    ide = workbook(offline, "ide_versions")["IDE Versions"]
    assert list(ide.values)[1:] == [
        ("10", "y", "cd", "C", "D", "Demo", "2025-03-02 12:10:00")
    ]
    assert offline.cursor.execute.call_args_list[1].args[1] == (42,)


def test_provider_json_preserves_types_and_mapping_values(offline):
    def setting(key, value):
        return (key, value, None, None, None, None, None, None)

    mapping = "id_define_call_status_agent_state_aux_code"
    stats = "id_statistics_monitored_key_values"
    intra = "id_intra_call_tenant_state_mapping_key_values"
    offline.cursor.fetchall.side_effect = [
        TENANTS,
        [ACD],
        [("w", "Plan", "w", "wfm")],
        [("i", None, "i", "Internal")],
        [setting(mapping, "1:Ready:01|"), setting(stats, "1:key:a:b")],
        [("Sales",), (None,)],
        [
            ("enabled", None, None, 0, None, None, None, None),
            ("count", None, 0, None, None, None, None, None),
        ],
        [
            setting(intra, "1:Busy:Talk"),
            setting("wfm_interrupt_codes", "01,02"),
            setting("wfm_interrupt_codes_coach_now", "A,B"),
            setting("wfm_interrupt_codes_coaching", "C"),
        ],
    ]
    offline.run(*START, V10.PROVIDERS_CONFIGS, V10.QUIT)
    (path,) = (offline.reports / "Demo").glob("*.json")
    result = json.loads(path.read_text())
    assert result["acds"]["East"] == {
        mapping: [["Ready", "01"]],
        stats: [["key", "a:b"]],
        "queues": ["Sales"],
    }
    assert result["wfms"]["Plan"]["enabled"] is False
    assert result["wfms"]["Plan"]["count"] == 0
    assert result["intra"]["Internal"] == {
        intra: [["Busy", "Talk"]],
        "wfm_interrupt_codes": ["01", "02"],
        "wfm_interrupt_codes_coach_now": ["A", "B"],
        "wfm_interrupt_codes_coaching": ["C"],
    }


def test_mapping_from_database_rules_and_hourly_elk_windows(offline):
    offline.cursor.fetchall.side_effect = [
        TENANTS,
        [ACD],
        [],
        [("AgentReady",)],
        [("p", "RuleOnly", "01", 2)],
    ]
    offline.cursor.fetchone.side_effect = [
        ("i", "Internal", "i", "intra"),
        ("1:AgentReady:Ready|",),
    ]
    response = Response()
    response.status_code = 200
    response.headers["Content-Type"] = "application/json"
    response._content = json.dumps(
        {
            "aggregations": {
                "by_state": {
                    "buckets": [
                        {"key": "AgentBusy", "by_aux": {"buckets": [{"key": None}]}},
                    ]
                }
            }
        }
    ).encode()
    offline.http.side_effect = None
    offline.http.return_value = response
    offline.run(*START, V10.STATE_MAPPING, False, V10.QUIT)
    calls = offline.http.call_args_list
    assert len(calls) == 24
    filters = [c.kwargs["json"]["query"]["bool"]["filter"] for c in calls]
    assert filters[0][0]["term"] == {"fields.ProviderInstance": "p_1"}
    windows = [f[2]["range"]["@timestamp"] for f in filters]
    assert all(a["lt"] == b["gte"] for a, b in zip(windows, windows[1:]))
    sheet = workbook(offline, "v11_state_mapping").active
    headers, *rows = sheet.values
    assert headers[:5] == (
        "ProviderInstanceName",
        "IntradiemState",
        "ProviderState",
        "AuxCode",
        "IsOnCallState",
    )
    assert sheet.freeze_panes == "A2"
    pairs = [row[:5] for row in rows]
    assert pairs.count(("East", "Talk", "AgentBusy", None, True)) == 1
    assert any(row[2:4] == ("RuleOnly", "01") for row in rows)
    assert any(row[2] == "AgentReady" for row in rows)


@pytest.mark.parametrize(
    "index, guid, name, aux", [(0, "p-1", "East", "01"), (1, "c", "Chat", None)]
)
def test_csv_menu_only_queries_selected_providers(
    offline, monkeypatch, write_csv, header, capsys, index, guid, name, aux
):
    from unittest.mock import Mock

    path = write_csv(f"{header}\n{name},Ready,Idle,{aux or ''},false\n")
    file_prompt = Mock()
    file_prompt.return_value.ask.return_value = str(path)
    monkeypatch.setattr("questionary.path", file_prompt)

    def choose_provider(message, choices):
        assert [item.title for item in choices] == ["East", "Chat"]
        assert all(item.checked for item in choices)
        dialog = Mock()
        dialog.ask.return_value = [choices[index].value]
        return dialog

    monkeypatch.setattr("questionary.checkbox", choose_provider)
    offline.cursor.fetchall.side_effect = [
        TENANTS,
        [ACD],
        [("c", "Chat", "c", "chat")],
        [(guid, "Idle", aux, 1)],
    ]
    offline.cursor.fetchone.return_value = None
    offline.run(*START, V10.VALIDATE_STATE_MAPPING_CSV, V10.RETURN_TO_MAIN, Main.QUIT)
    output = " ".join(capsys.readouterr().out.split())
    assert "Excluded Providers 1" in output
    assert "Queried Provider Totals 1 1 0" in output
    assert offline.cursor.fetchall.call_count == 4
    assert offline.cursor.execute.call_args.args[1] == (42, guid)
    assert "Overall Validation PASSED" in output
    assert "Errors 0 Warnings 0" in output
    offline.http.assert_not_called()


@pytest.mark.parametrize(
    "error, text",
    [
        (PermissionError(), "Close it in Excel"),
        (OSError("full"), "Cannot save the report"),
    ],
)
def test_report_failure_keeps_menu_available(offline, monkeypatch, error, text, capsys):
    def fail(*args, **kwargs):
        raise error

    offline.cursor.fetchall.side_effect = [TENANTS, []]
    monkeypatch.setattr(offline.app._tenant_idea_sheet_service, "write", fail)
    offline.run(*START, V10.TENANT_IDE_VERSIONS, V10.RETURN_TO_MAIN, Main.QUIT)
    assert text in capsys.readouterr().out
    assert offline.app._sql_conn_manager.connection is None


@pytest.mark.parametrize(
    "version, source, quit_choice",
    [
        (Main.BEFORE_MIGRATION, "North", V10.QUIT),
        (Main.AFTER_MIGRATION, "South", V11.QUIT),
    ],
)
def test_tenant_retry_after_connection_and_query_failures(
    offline, version, source, quit_choice
):
    from agent_state_mapper.errors.db import DBConnectionError, DBQueryError

    if version == Main.BEFORE_MIGRATION:
        driver, cursor = offline.sql, offline.cursor
    else:
        driver, cursor = offline.maria, offline.maria_cursor
    driver.side_effect = [
        DBConnectionError("offline"),
        driver.return_value,
        driver.return_value,
    ]
    cursor.fetchall.side_effect = [DBQueryError("failed"), TENANTS]
    offline.run(version, source, source, source, 42, quit_choice)
    assert driver.call_count == 3
    assert driver.return_value.close.call_count == 2


@pytest.mark.parametrize("answer, expected", [("1", 1), ("30", 30), (None, 0)])
def test_query_day_input_validation(offline, monkeypatch, answer, expected):
    from unittest.mock import Mock

    def ask_number(question, validate):
        assert validate("1") is True and validate("30") is True
        for invalid in ("0", "31", "bad", ""):
            assert isinstance(validate(invalid), str)
        prompt = Mock()
        prompt.ask.return_value = answer
        return prompt

    monkeypatch.setattr("questionary.text", ask_number)
    monkeypatch.setattr(offline.app.cli, "select", lambda *args: True)
    assert offline.app.prompts.prompt_user_to_change_elk_days(7) == expected


@pytest.mark.parametrize("failure", ["connect", "query"])
def test_database_action_failure_allows_retry_in_same_tenant(offline, failure, capsys):
    from agent_state_mapper.db.sql_connect_manager import OperationalError, SQLERROR

    if failure == "connect":
        connection = offline.sql.return_value
        offline.sql.side_effect = [
            connection,
            OperationalError("Client unable to establish connection", "test"),
            connection,
        ]
        offline.cursor.fetchall.side_effect = [TENANTS, []]
        expected = "Remember to run the application on the VPN"
    else:
        offline.cursor.fetchall.side_effect = [TENANTS, SQLERROR("failure", "test"), []]
        expected = "Query Failed"

    offline.run(*START, V10.TENANT_IDE_VERSIONS, V10.TENANT_IDE_VERSIONS, V10.QUIT)
    assert expected in capsys.readouterr().out
    assert offline.sql.call_count == 3
    assert offline.app._sql_conn_manager.connection is None
    assert workbook(offline, "ide_versions")["IDE Versions"].max_row == 1


def test_optional_provider_settings_and_date_values(offline):
    from datetime import date, time

    offline.cursor.fetchall.side_effect = [
        TENANTS,
        [ACD],
        [],
        [("i", "Internal", "i", "IntraCall")],
        [
            ("", "skip", None, None, None, None, None, None),
            ("day", None, None, None, None, None, date(2026, 1, 2), None),
            ("start", None, None, None, None, None, None, time(9, 10)),
        ],
        [],
        [],
    ]
    offline.run(*START, V10.PROVIDERS_CONFIGS, V10.QUIT)
    (path,) = offline.reports.rglob("*.json")
    assert json.loads(path.read_text()) == {
        "acds": {"East": {"day": "2026-01-02", "start": "09:10:00", "queues": []}},
        "wfms": {},
        "intra": {"Internal": {}},
    }


def test_unresolved_provider_does_not_block_next_provider(offline, monkeypatch, capsys):
    from agent_state_mapper.errors import UnresolvedProviderError
    from agent_state_mapper.models.elk import StatesResult
    from agent_state_mapper.models.intra import State

    offline.cursor.fetchall.side_effect = [
        TENANTS,
        [("bad", "Unknown", "bad", "unknown"), ACD],
        [],
        [], [],
        [("AgentReady",)], [],
    ]
    offline.cursor.fetchone.side_effect = [("i", "Internal", "i", "intra"), None]
    resolver = offline.app._provider_resolver
    resolve = resolver.resolve

    def resolve_known(provider, observed_states):
        if provider.name == "Unknown":
            raise UnresolvedProviderError()
        return resolve(provider, observed_states)

    monkeypatch.setattr(resolver, "resolve", resolve_known)
    monkeypatch.setattr(
        offline.app._elk_service,
        "distinct_acd_states",
        lambda **kwargs: StatesResult(
            datetime(2025, 1, 1), datetime(2025, 1, 2), [State("AgentReady", "")]
        ),
    )
    offline.run(*START, V10.STATE_MAPPING, False, V10.QUIT)
    assert "Skipping Unknown" in capsys.readouterr().out
    _, *rows = workbook(offline, "v11_state_mapping").active.values
    assert {row[0] for row in rows} == {"East"}
    assert any(row[2] == "AgentReady" for row in rows)


def test_null_optional_lists_do_not_create_bogus_provider_entries(offline):
    mapping = "id_statistics_monitored_key_values"
    codes = "wfm_interrupt_codes"
    offline.cursor.fetchall.side_effect = [
        TENANTS, [ACD], [], [("i", "Internal", "i", "IntraCall")],
        [(mapping, *([None] * 7))], [], [(codes, *([None] * 7))],
    ]
    offline.run(*START, V10.PROVIDERS_CONFIGS, V10.QUIT)
    (path,) = offline.reports.rglob("*.json")
    output = json.loads(path.read_text())
    assert output["acds"]["East"][mapping] == []
    assert output["intra"]["Internal"][codes] is None


def test_unobserved_provider_without_rules_does_not_warn_of_rule_loss(offline, monkeypatch):
    from unittest.mock import Mock
    from agent_state_mapper.models.elk import StatesResult

    offline.cursor.fetchall.side_effect = [TENANTS, [ACD], [], [], []]
    offline.cursor.fetchone.return_value = None
    empty = StatesResult(datetime(2025, 1, 1), datetime(2025, 1, 2), [])
    monkeypatch.setattr(offline.app._elk_service, "distinct_acd_states", Mock(return_value=empty))
    include = Mock(return_value=False)
    monkeypatch.setattr(offline.app.prompts, "prompt_user_for_yes_no_question", include)
    offline.run(*START, V10.STATE_MAPPING, False, V10.QUIT)
    include.assert_called_once()
    question = include.call_args.args[0]
    assert "East" in question and "Include this provider?" in question
    assert "migration failure" not in question
    assert workbook(offline, "v11_state_mapping").active.max_row == 1


def test_missing_tenant_prevents_report_action(offline, monkeypatch, capsys):
    monkeypatch.setattr(offline.app._v10_tenant_selection_flow, "run", lambda: None)
    offline.run(Main.BEFORE_MIGRATION, V10.TENANT_IDE_VERSIONS, V10.QUIT)
    assert "Please select a tenant" in capsys.readouterr().out
    offline.sql.assert_not_called()
    assert not offline.reports.exists()


def test_audit_exports_preserve_mixed_timestamps(offline):
    formatted = "2025-03-02T12:10:00Z"
    timestamps = [None, formatted, datetime(2025, 3, 2, 12, 10)]
    offline.cursor.fetchall.side_effect = [
        TENANTS,
        [],  # User filters
        [],  # Task filters
        [],  # Attributes
        [(f"Rule {i}", f"rule-{i}", stamp) for i, stamp in enumerate(timestamps)],
        [],  # Assignment filters
        [
            (f"v{i}", f"id{i}", 42, "Demo", "A", "B", f"user{i}", stamp)
            for i, stamp in enumerate(timestamps)
        ],
    ]
    offline.run(*START, V10.CLEANUP_QUERIES, V10.TENANT_IDE_VERSIONS, V10.QUIT)

    cleanup = workbook(offline, "cleanup")
    assert list(cleanup["Paused Rules"].values)[1:] == [
        ("Rule 0", "rule-0", None),
        ("Rule 1", "rule-1", formatted),
        ("Rule 2", "rule-2", "2025-03-02 12:10:00"),
    ]
    ide = workbook(offline, "ide_versions")
    rows = list(ide["IDE Versions"].values)[1:]
    assert [(row[2], row[6]) for row in rows] == [
        ("user0", None),
        ("user1", formatted),
        ("user2", "2025-03-02 12:10:00"),
    ]
