"""Run real workflows with disposable settings and offline drivers."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import questionary
import requests

import agent_state_mapper
from agent_state_mapper.db import mariadb_connect_manager, sql_connect_manager
from agent_state_mapper.services.config.base_config import BaseConfig


@pytest.fixture
def offline(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "config"
    (config / "app").mkdir(parents=True)
    (config / "app/app_config.toml").write_text("""
[v10]
elk_query_days = 1
[v10.nodes.North]
mt_db = "master_test"
tenant_db = "tenant_test"
db_server = "sql.invalid"
elk_endpoint = "https://elk.invalid"
elk_api_key = "test"
[v11.namespaces.South]
namespace_db = "namespace_test"
tenant_db = "tenant_test"
db_server = "maria.invalid"
""")
    monkeypatch.setattr(
        BaseConfig,
        "get_external_config_path",
        lambda self, folder, file_name: config / folder / file_name,
    )
    sql, maria = Mock(), Mock()
    monkeypatch.setattr(sql_connect_manager, "connect", sql)
    monkeypatch.setattr(mariadb_connect_manager.pymysql, "connect", maria)
    http = Mock(side_effect=AssertionError("Unexpected HTTP request"))
    monkeypatch.setattr(requests.Session, "request", http)
    sleep = Mock()
    monkeypatch.setattr(
        "agent_state_mapper.services.network.network_throttle.sleep", sleep
    )
    for prompt, answer in (("text", " tester "), ("password", "test-password")):
        dialog = Mock()
        dialog.return_value.ask.return_value = answer
        monkeypatch.setattr(questionary, prompt, dialog)

    monkeypatch.setattr(questionary, "print", lambda message, **kwargs: print(message))
    app = agent_state_mapper.App()
    monkeypatch.setattr(agent_state_mapper, "App", lambda: app)
    close = Mock(wraps=app._http_session.close)
    monkeypatch.setattr(app._http_session, "close", close)

    def run(*answers, exit_code=0):
        remaining = list(answers)

        def select(message, choices):
            assert remaining, f"Unexpected prompt {message}"
            answer = remaining.pop(0)
            if answer is not None:
                assert answer in [getattr(item, "value", item) for item in choices]
            dialog = Mock()
            dialog.ask.return_value = answer
            return dialog

        monkeypatch.setattr(questionary, "select", select)
        with pytest.raises(SystemExit) as exc:
            agent_state_mapper.main()
        assert exc.value.code == exit_code
        assert remaining == []
        close.assert_called_once_with()

    return SimpleNamespace(
        app=app,
        run=run,
        config=config,
        reports=tmp_path / "reports",
        sql=sql,
        maria=maria,
        http=http,
        sleep=sleep,
        cursor=sql.return_value.cursor.return_value,
        maria_cursor=maria.return_value.cursor.return_value,
    )
