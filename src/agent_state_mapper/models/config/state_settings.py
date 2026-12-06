from dataclasses import dataclass, field
from ..states import CommonStates, ProviderStates


@dataclass(frozen=True)
class StateSettings:
    common: CommonStates
    providers: list[ProviderStates] = field(default_factory=list)
