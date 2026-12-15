from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..cli import CLI
    from ..prompts import Prompts


class ValidateStateMappingFlow:

    def __init__(self, cli: CLI, prompts: Prompts):

        self._prompts = prompts

        self._cli = cli

    def run(self) -> None:
        print("hi")
