from dataclasses import dataclass


@dataclass
class TaskFilter:
    name: str
    guid: str
