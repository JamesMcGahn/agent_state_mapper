from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent_state_mapper.cli import CLI

import subprocess
from playwright._impl._driver import compute_driver_executable, get_driver_env
from ..file import FileUtil
from pathlib import Path
from ...errors.lifecycle import PlaywrightInstallError


class PlaywrightInstaller:
    def __init__(self, cli: CLI):
        self._cli = cli

    def pre_check(self) -> None:
        try:
            folder = FileUtil.create_folder_in_app_data("playwright")
            env = get_driver_env()
            env["PLAYWRIGHT_BROWSERS_PATH"] = str(folder)
            node_executable, cli_path = compute_driver_executable()
            self._cli.print_info(
                "Ensuring Playwright is installed. ** This can take a while. **",
            )
            self._cli.print_info(f"Node: {node_executable}")
            self._cli.print_info(f"Node exists: {Path(node_executable).exists()}")

            self._cli.print_info(f"CLI: {cli_path}")
            self._cli.print_info(f"CLI exists: {Path(cli_path).exists()}")

            self._cli.print_info(
                f"PLAYWRIGHT_BROWSERS_PATH: {env.get('PLAYWRIGHT_BROWSERS_PATH')}"
            )
            command = [
                node_executable,
                cli_path,
                "install",
                "chromium",
            ]
            self._cli.print_info(f"Command: {command}")

            # trunk-ignore(bandit/B603)
            result = subprocess.run(
                command,
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )

            if result.stdout:
                self._cli.print_status(f"Playwright install output:\n{result.stdout}")

            if result.stderr:
                self._cli.print_warn(
                    f"Playwright install error output:\n{result.stderr}"
                )

            self._cli.print_status("Playwright Chromium is ready.")
        except subprocess.CalledProcessError as e:
            if e.stdout:
                self._cli.print_error(
                    f"Playwright install stdout before failure:\n{e.stdout}"
                )
            if e.stderr:
                self._cli.print_error(
                    f"Playwright install stderr before failure:\n{e.stderr}",
                )
            raise PlaywrightInstallError(
                f"Playwright browser install failed with exit code {e.returncode}."
            ) from e
        except Exception as e:
            raise PlaywrightInstallError(
                f"Playwright browser install failed: {e}."
            ) from e
