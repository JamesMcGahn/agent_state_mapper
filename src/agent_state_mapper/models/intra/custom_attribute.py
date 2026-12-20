from dataclasses import dataclass


@dataclass
class CustomAttribute:
    name: str
    guid: str
    data_type: int
