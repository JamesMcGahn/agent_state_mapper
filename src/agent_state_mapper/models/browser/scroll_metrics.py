from dataclasses import dataclass


@dataclass(frozen=True)
class ScrollMetrics:
    client_height: int
    scroll_height: int
    scroll_top: float
