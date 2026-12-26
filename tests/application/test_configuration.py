import pytest

from agent_state_mapper.enums.menus import MAIN_RUN_MENU as Main
from agent_state_mapper.errors import ConfigError
from agent_state_mapper.services.config import AppConfig, StateConfig
from agent_state_mapper.services.file import (
    JSONFileService,
    SheetService,
    TomlFileService,
)

NODE = dict(
    mt_db="mt",
    tenant_db="tenant",
    db_server="db.invalid",
    elk_endpoint="https://elk.invalid",
    elk_api_key="test",
)


@pytest.mark.parametrize(
    "days, expected", [(None, 7), ("3", 7), (True, 7), (-1, 7), (0, 7), (14, 14)]
)
def test_elk_days_and_optional_credentials(cli, days, expected):
    app = AppConfig(cli)
    raw = {"v10": {"nodes": {"A": dict(NODE, db_password=" ")}, "elk_query_days": days}}
    (node,) = app.parse_v10_config(raw, "app.toml")
    assert app.app_settings.elk_query_days == expected
    assert node.db_user_name is node.db_password is None


@pytest.mark.parametrize("bad", [{}, dict(NODE, typo=True), dict(NODE, db_server=" ")])
def test_skip_invalid_node_and_keep_valid_sibling(cli, bad):
    raw = {"v10": {"nodes": {"Bad": bad, "Valid": NODE}}}
    (node,) = AppConfig(cli).parse_v10_config(raw, "app.toml")
    assert node.name == "Valid"
    cli.print_error.assert_called_once()


@pytest.mark.parametrize(
    "version, key, entries",
    [
        ("v10", "nodes", {}),
        ("v10", "nodes", []),
        ("v10", "nodes", {"invalid": {}}),
        ("v10", "nodes", {"invalid": 1}),
        ("v10", "nodes", {"invalid": dict(NODE, db_password=123)}),
        ("v11", "namespaces", {}),
        ("v11", "namespaces", {"invalid": {}}),
        ("v11", "namespaces", "invalid"),
    ],
)
def test_reject_invalid_connection_settings(cli, version, key, entries):
    app = AppConfig(cli)
    parse = app.parse_v10_config if version == "v10" else app.parse_v11_config
    with pytest.raises(ConfigError):
        parse({version: {key: entries}}, "app.toml")


def test_recover_corrupt_state_config_and_reload_without_alias_collisions(offline):
    folder = offline.config / "states"
    folder.mkdir()
    common = folder / "common.toml"
    common.write_text("[broken")
    service = offline.app._config_service
    service.load_state_configs()
    assert (folder / "problem_common.toml").read_text() == "[broken"
    assert "legacy_states" in common.read_text()
    first = service.get_state_config()
    assert first.providers
    service.load_state_configs()
    assert service.get_state_config() == first


@pytest.mark.parametrize("choice", [Main.BEFORE_MIGRATION, Main.AFTER_MIGRATION])
def test_missing_settings_return_to_main_menu(offline, choice, capsys):
    offline.bundled.unlink()
    offline.run(choice, Main.QUIT)
    assert "Cannot read the bundled default file" in capsys.readouterr().out
    offline.sql.assert_not_called()
    offline.maria.assert_not_called()


@pytest.fixture
def raw_provider():
    return {
        "provider": {
            "name": "Demo",
            "aliases": ["alias"],
            "base_states": ["Busy"],
            "on_call_states": ["Busy"],
        },
        "states": {"Busy": "Talk"},
        "state_aux_mappings": [{"state": "Busy", "aux": "01", "target": "Talk"}],
    }


@pytest.mark.parametrize(
    "override",
    [
        {"aliases": "alias"},
        {"base_states": "Busy"},
        {"on_call_states": ["Missing"]},
    ],
)
def test_provider_schema(cli, raw_provider, override):
    raw_provider["provider"].update(override)
    with pytest.raises(ConfigError):
        StateConfig(cli).parse_provider_config(raw_provider, "provider.toml")


def test_bad_aux_entry_skipped_and_alias_cannot_be_reused(cli, raw_provider):
    parser = StateConfig(cli)
    raw_provider["state_aux_mappings"].append({"state": "Incomplete"})
    config = parser.parse_provider_config(raw_provider, "first.toml")
    assert config.state_aux_mappings == {("Busy", "01"): "Talk"}
    cli.print_warn.assert_called_once()
    with pytest.raises(ConfigError, match="alias already used"):
        parser.parse_provider_config(raw_provider, "second.toml")


def test_toml_round_trip_creates_parent_directories(cli, tmp_path):
    files = TomlFileService(cli)
    data = {"provider": {"name": "Café", "codes": ["01", "02"]}}
    path = tmp_path / "new" / "settings.toml"
    assert files.write(data, path) == path
    assert files.read(path) == data


@pytest.mark.parametrize("service", [TomlFileService, JSONFileService])
def test_unwritable_destination_is_reported(cli, tmp_path, service):
    with pytest.raises(OSError):
        service(cli).write({}, tmp_path)
    cli.print_error.assert_called_once()


def test_empty_workbook_rejected(cli, tmp_path):
    path = tmp_path / "empty.xlsx"
    with pytest.raises(ValueError, match="at least one sheet"):
        SheetService(cli).write(path, [])
    assert not path.exists()


@pytest.mark.parametrize("version", ["v10", "v11"])
def test_non_table_version_section_is_reported_as_config_error(cli, version):
    app = AppConfig(cli)
    parse = app.parse_v10_config if version == "v10" else app.parse_v11_config
    with pytest.raises(ConfigError, match="app.toml"):
        parse({version: "invalid"}, "app.toml")


def test_empty_aux_mappings_are_valid(cli, raw_provider):
    raw_provider["state_aux_mappings"] = []
    config = StateConfig(cli).parse_provider_config(raw_provider, "provider.toml")
    assert config.state_aux_mappings == {}
    assert config.states == {"Busy": "Talk"}
    cli.print_warn.assert_not_called()


@pytest.mark.parametrize("contents", [None, b"", b"[broken", b"\xff"])
def test_external_file_fallback_preserves_user_file(offline, contents):
    external = offline.config / "app/app_config.toml"
    if contents is not None:
        external.write_bytes(contents)
    service = offline.app._config_service
    service.load_v10_settings()
    assert [node.name for node in service.get_app_config().nodes] == ["North"]
    assert service.get_login_timeout() == 180
    if contents is None:
        assert not external.exists()
    else:
        assert external.read_bytes() == contents


def test_corrupt_bundled_settings_exit_cleanly(offline, capsys):
    offline.bundled.write_text("[broken")
    offline.run(Main.BEFORE_MIGRATION, exit_code=1)
    assert "Error:" in capsys.readouterr().out
    offline.sql.assert_not_called()


def test_partial_overrides_keep_unmentioned_settings(offline):
    external = offline.config / "app/app_config.toml"
    external.write_text("""
[v10.nodes.North]
db_user_name = "v10_user"
[v11.namespaces.South]
db_user_name = "v11_user"
""")
    service = offline.app._config_service
    service.load_v10_settings()
    service.load_v11_settings()
    settings = service.get_app_config()
    (node,) = settings.nodes
    (namespace,) = settings.namespaces
    assert (node.db_user_name, node.db_server) == ("v10_user", "sql.invalid")
    assert (namespace.db_user_name, namespace.db_server) == ("v11_user", "maria.invalid")
    assert settings.elk_query_days == 1
    assert service.get_login_timeout() == 180


def test_merge_warns_for_each_invalid_path_and_keeps_valid_siblings(cli):
    defaults = {"v10": {"nodes": {"North": {"db_server": "old", "db_user_name": ""}}}}
    overrides = {"v10": {"nodes": {"North": {
        "typo": "ignored", "db_server": 42, "db_user_name": "tester",
    }}}}
    merged = AppConfig(cli).merge_overrides(defaults, overrides)
    assert merged["v10"]["nodes"]["North"] == {"db_server": "old", "db_user_name": "tester"}
    assert defaults["v10"]["nodes"]["North"]["db_user_name"] == ""
    unknown, mismatch = [call.args[0] for call in cli.print_warn.call_args_list]
    assert "v10.nodes.North.typo" in unknown
    assert "v10.nodes.North.db_server" in mismatch
    assert "str" in mismatch and "int" in mismatch


@pytest.mark.parametrize("loader", ["load_v10_settings", "load_v11_settings"])
def test_login_timeout_reloads_from_partial_app_config(offline, loader):
    service = offline.app._config_service
    load = getattr(service, loader)
    external = offline.config / "app/app_config.toml"
    external.write_text("[app]\nlogin_timeout = 45")
    load()
    assert service.get_login_timeout() == 45
    external.unlink()
    load()
    assert service.get_login_timeout() == 180


@pytest.mark.parametrize("value", ['"45"', "true", "2.5", "0", "-1"])
def test_invalid_timeout_preserves_default_and_valid_overrides(offline, value):
    external = offline.config / "app/app_config.toml"
    external.write_text(f"[app]\nlogin_timeout = {value}\n[v10]\nelk_query_days = 14")
    service = offline.app._config_service
    service.load_v10_settings()
    assert service.get_app_config().elk_query_days == 14
    assert service.get_login_timeout() == 180


@pytest.mark.parametrize("config", [{}, {"app": {}}, {"app": "invalid"}])
def test_general_settings_require_timeout_in_bundled_config(cli, config):
    with pytest.raises(ConfigError, match="app_config.toml"):
        AppConfig(cli).parse_app_config(config, "app_config.toml")
