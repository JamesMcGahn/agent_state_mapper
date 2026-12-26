import subprocess
from unittest.mock import Mock

import pytest

from agent_state_mapper.errors.lifecycle import PlaywrightInstallError
from agent_state_mapper.services.lifecycle import (
    EnvironmentService,
    PlaywrightInstaller,
    StartupCoordinator,
    playwright_installer,
)


@pytest.mark.parametrize(
    "system,session,local,remote",
    [
        ("Windows", " RDP-Tcp#2 ", False, True),
        ("Windows", "Console", True, False),
        ("Windows", "", False, False),
        ("Darwin", "", True, False),
        ("Linux", "", False, False),
    ],
)
def test_only_local_sessions_run_browser_checks(
    cli, monkeypatch, system, session, local, remote
):
    monkeypatch.setattr("platform.system", lambda: system)
    monkeypatch.setenv("SESSIONNAME", session)
    environment = EnvironmentService(cli)
    assert environment.is_remote_session() is remote
    profiles, installer = Mock(), Mock()
    StartupCoordinator(cli, environment, [profiles, installer]).run_app_start_checks()
    assert profiles.pre_check.called is local
    assert installer.pre_check.called is local


@pytest.fixture
def install(monkeypatch, tmp_path):
    run = Mock()
    monkeypatch.setattr(
        playwright_installer, "compute_driver_executable", lambda: ("node", "cli.js")
    )
    monkeypatch.setattr(playwright_installer, "get_driver_env", dict)
    monkeypatch.setattr(
        playwright_installer.FileUtil,
        "create_folder_in_app_data",
        lambda folder: tmp_path / folder,
    )
    monkeypatch.setattr(playwright_installer.subprocess, "run", run)
    return run


def test_install_uses_app_browser_directory(cli, install, tmp_path):
    install.return_value = subprocess.CompletedProcess([], 0, "ready", "warning")
    PlaywrightInstaller(cli).pre_check()
    install.assert_called_once()
    assert install.call_args.args[0] == ["node", "cli.js", "install", "chromium"]
    assert install.call_args.kwargs["env"]["PLAYWRIGHT_BROWSERS_PATH"] == str(
        tmp_path / "playwright"
    )
    assert install.call_args.kwargs["check"]
    cli.print_warn.assert_called_once()


def test_driver_failure_is_wrapped(cli, install):
    install.side_effect = OSError("missing driver")
    with pytest.raises(PlaywrightInstallError, match="missing driver"):
        PlaywrightInstaller(cli).pre_check()


def test_startup_reports_failed_install_without_aborting_app(cli, install):
    install.side_effect = subprocess.CalledProcessError(
        2, "node", output="output", stderr="error"
    )
    env = Mock()
    env.is_local_session.return_value = True
    StartupCoordinator(cli, env, [PlaywrightInstaller(cli)]).run_app_start_checks()
    assert "exit code 2" in cli.print_error.call_args.args[0]
