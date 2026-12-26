from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent_state_mapper.cli import CLI

from ...enums import EXECUTION_ENVIRONMENT
import os
import platform


class EnvironmentService:

    def __init__(self, cli: CLI):
        self._cli = cli

    def get_environment(self) -> EXECUTION_ENVIRONMENT:
        system = platform.system()
        if system == "Windows":
            session = os.environ.get("SESSIONNAME", "").strip().upper()
            if session.startswith("RDP-"):
                return EXECUTION_ENVIRONMENT.RDP
            elif session == "CONSOLE":
                return EXECUTION_ENVIRONMENT.LOCAL
        elif system == "Darwin":
            return EXECUTION_ENVIRONMENT.LOCAL
        return EXECUTION_ENVIRONMENT.UNKNOWN

    def is_remote_session(self) -> bool:
        return self.get_environment() == EXECUTION_ENVIRONMENT.RDP

    def is_local_session(self) -> bool:
        return self.get_environment() == EXECUTION_ENVIRONMENT.LOCAL
