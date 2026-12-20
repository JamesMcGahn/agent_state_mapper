from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...services.provider import ProviderResolver

from ...models.mapping import (
    MappingLookup,
    TypoReferences,
    ProviderRuleCoverage,
    CSVValidationResult,
)
from collections import Counter
from ...models.provider import Provider
from ...enums import V11_STATE


class TypoReferenceBuilder:

    def __init__(self, provider_resolver: ProviderResolver):
        self._provider_resolver = provider_resolver

    def build_references(
        self,
        result: CSVValidationResult,
        providers: list[Provider],
    ) -> TypoReferences:
        typo_ref = TypoReferences()
        self._build_csv_references(result.mapping_lookup, typo_ref)
        self._build_rule_references(result.rule_coverage, typo_ref)
        self._build_intradiem_references(typo_ref)
        self._build_provider_references(providers, typo_ref)
        return typo_ref

    def _build_csv_references(
        self, mapping_lookup: MappingLookup, references: TypoReferences
    ) -> None:
        for provider_name, provider_mappings in mapping_lookup.items():
            for state, mappings in provider_mappings.items():
                for mapping in mappings:
                    references.csv_provider_names[mapping.provider_instance_name] += 1
                    references.csv_intradiem_states[mapping.intradiem_state] += 1

                    provider_states = references.csv_provider_states.setdefault(
                        provider_name, Counter()
                    )
                    provider_states[state.state] += 1
                    if not state.aux:
                        continue
                    aux_codes = references.csv_aux_codes.setdefault(
                        (provider_name, state.state), Counter()
                    )
                    aux_codes[state.aux] += 1

    def _build_rule_references(
        self, rule_coverage: dict[str, ProviderRuleCoverage], references: TypoReferences
    ) -> None:
        for provider_name, coverage in rule_coverage.items():
            for state in coverage.required_states:
                rule_states = references.rule_states.setdefault(provider_name, set())
                rule_states.add(state.state)
                if not state.aux:
                    continue
                aux_states = references.rule_aux_codes.setdefault(
                    (provider_name, state.state), set()
                )
                aux_states.add(state.aux)

    def _build_intradiem_references(self, references: TypoReferences) -> None:
        states = [state.value for state in V11_STATE if state != V11_STATE.NOT_MAPPED]
        references.intradiem_states.update(states)

    def _build_provider_references(
        self,
        providers: list[Provider],
        references: TypoReferences,
    ) -> None:

        for provider in providers:
            references.provider_names.add(provider.name)
            provider_states = self._provider_resolver.resolve_by_alias(provider)
            if provider_states is None:
                continue
            provider_config_states = references.provider_config_states.setdefault(
                provider.name, set()
            )
            provider_config_states.update(provider_states.base_states)
