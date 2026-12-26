from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent_state_mapper.cli import CLI

from ...errors.lifecycle import PlaywrightInstallError
from .environment_service import EnvironmentService
from .precheck import PreCheck
from ...errors import ConfigError


class StartupCoordinator:

    def __init__(
        self,
        cli: CLI,
        environment_service: EnvironmentService,
        local_checks: list[PreCheck],
    ):
        self._cli = cli
        self._environment_service = environment_service
        self._local_checks = local_checks

    def run_app_start_checks(self) -> None:
        if not self._environment_service.is_local_session():
            return
        try:
            for check in self._local_checks:
                check.pre_check()
        except (PlaywrightInstallError, ConfigError, OSError) as e:
            self._cli.print_error(str(e))
