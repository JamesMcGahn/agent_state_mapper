from typing import Protocol


class PreCheck(Protocol):
    def pre_check(self) -> None: ...
