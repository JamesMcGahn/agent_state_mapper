import sys

import pytest

from agent_state_mapper.services.config import base_config
from agent_state_mapper.services.file import JSONFileService, TomlFileService


def test_packaged_config_and_reports_follow_executable(cli, monkeypatch, tmp_path):
    executable = tmp_path / "Install Folder" / "Mapper.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.chdir(tmp_path)
    config = base_config.BaseConfig(cli)
    path = config.get_external_config_path("app", "settings.toml")
    assert path == executable.parent / "config/app/settings.toml"
    report = JSONFileService(cli).get_output_path(file_name="test", file_ext=".json")
    assert report.parent.parent == executable.parent / "reports"
    assert report.name == f"report_test_{report.parent.name}.json"


def test_source_config_independent_of_working_directory(cli, monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "project"
    module = root / "src/agent_state_mapper/services/config/base_config.py"
    monkeypatch.setattr(base_config, "__file__", str(module))
    config = base_config.BaseConfig(cli)
    assert config.get_external_config_path("states", "common.toml") == (
        root / "config/states/common.toml"
    )


def test_external_config_overrides_default_only_when_present(cli, tmp_path):
    config = base_config.BaseConfig(cli)
    default = tmp_path / "bundled.toml"
    default.write_text("days = 7")
    external = tmp_path / "config/app/settings.toml"
    assert config.get_config_path("app", "settings.toml", default, tmp_path) == default
    external.parent.mkdir(parents=True)
    external.write_text("days = 3")
    assert config.get_config_path("app", "settings.toml", default, tmp_path) == external


@pytest.mark.parametrize(
    "service, serializer, filename",
    [(JSONFileService, "json.dump", "report.json"), (TomlFileService, "toml.dump", "app.toml")],
)
def test_serialization_failure_is_reported_and_reraised(
    cli, tmp_path, monkeypatch, service, serializer, filename
):
    def fail(*args, **kwargs):
        raise TypeError("unsupported value")

    monkeypatch.setattr(serializer, fail)
    path = tmp_path / filename
    with pytest.raises(TypeError, match="unsupported value"):
        service(cli).write({"item": object()}, path)
    cli.print_error.assert_called_once()
    assert str(path) in cli.print_error.call_args.args[0]
    cli.print_status.assert_not_called()


def test_failed_copy_reports_both_paths(cli, tmp_path):
    source, dest = tmp_path / "missing", tmp_path / "backup/config.toml"
    with pytest.raises(FileNotFoundError):
        TomlFileService(cli).copy(source, dest)
    message = cli.print_error.call_args.args[0]
    assert str(source) in message and str(dest) in message
    assert not dest.exists()
