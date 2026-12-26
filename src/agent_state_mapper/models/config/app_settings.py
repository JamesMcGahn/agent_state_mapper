from dataclasses import dataclass, field
from ..intra import Node
from ..intra import NameSpace


@dataclass
class AppSettings:
    elk_query_days: int = 7
    login_timeout: int = 180
    nodes: list[Node] = field(default_factory=list)
    namespaces: list[NameSpace] = field(default_factory=list)
