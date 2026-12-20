from dataclasses import dataclass, field
from collections import Counter


@dataclass()
class TypoReferences:
    provider_names: set[str] = field(default_factory=set)
    intradiem_states: set[str] = field(default_factory=set)
    provider_config_states: dict[str, set[str]] = field(default_factory=dict)
    rule_states: dict[str, set[str]] = field(default_factory=dict)
    rule_aux_codes: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    csv_provider_names: Counter[str] = field(default_factory=Counter)
    csv_intradiem_states: Counter[str] = field(default_factory=Counter)
    csv_provider_states: dict[str, Counter[str]] = field(default_factory=dict)
    csv_aux_codes: dict[tuple[str, str], Counter[str]] = field(default_factory=dict)
