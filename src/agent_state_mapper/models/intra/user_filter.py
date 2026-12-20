from dataclasses import dataclass


@dataclass
class UserFilter:
    name: str
    guid: str
