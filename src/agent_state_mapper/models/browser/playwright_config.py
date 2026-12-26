from dataclasses import dataclass


@dataclass(frozen=True)
class PlaywrightConfig:
    headless: bool = False
    slow_mo: int = 500
    load_cookies: bool = False
