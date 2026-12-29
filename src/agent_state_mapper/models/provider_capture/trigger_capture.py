from dataclasses import dataclass


@dataclass(frozen=True)
class TriggerCapture:
    name: str
    enabled: bool | None
