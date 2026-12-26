from dataclasses import dataclass
from ...enums import INTRAVERSION
from .executor_selectors import ExecutorSelectors


@dataclass(frozen=True)
class BrowserProfile:
    version: INTRAVERSION
    selectors: ExecutorSelectors
