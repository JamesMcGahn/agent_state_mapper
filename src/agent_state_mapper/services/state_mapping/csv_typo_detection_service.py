from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...cli import CLI
    from .typo_ref_builder import TypoReferenceBuilder
    from .typo_matcher import TypoMatcher
    from ...models.mapping import CSVValidationResult, MappingLookup
    from ...models.provider import Provider

from ...models.mapping import (
    TypoReferences,
)
from collections import Counter
from ...enums import (
    STATE_MAPPING_COLUMN,
    TYPO_REFERENCE,
    VALIDATION_CHECK,
    VALIDATION_SEVERITY,
)
from ...models.mapping import TypoMatch, TypoLookupKey, TypoLookup, CSVValidationIssue


class CSVTypoDetectionService:

    def __init__(
        self, cli: CLI, reference_builder: TypoReferenceBuilder, matcher: TypoMatcher
    ):
        self._cli = cli
        self._reference_builder = reference_builder
        self._matcher = matcher

    def validate(
        self,
        result: CSVValidationResult,
        providers: list[Provider],
    ) -> None:
        result.checks_run.add(VALIDATION_CHECK.POTENTIAL_TYPO)
        references = self._reference_builder.build_references(result, providers)
        lookups = self._collect_typo_lookups(result.mapping_lookup)
        for key, line_numbers in lookups.items():
            match = self._find_lookup_match(key, references)
            if match is None:
                continue
            self._add_typo_warning(key, match, line_numbers, result)

    def _find_lookup_match(
        self,
        key: TypoLookupKey,
        references: TypoReferences,
    ) -> TypoMatch | None:

        match key.column:
            case STATE_MAPPING_COLUMN.PROVIDER_INSTANCE_NAME:
                return self._find_provider_name_match(key.original_value, references)
            case STATE_MAPPING_COLUMN.INTRADIEM_STATE:
                return self._find_intradiem_state_match(key.original_value, references)
            case STATE_MAPPING_COLUMN.PROVIDER_STATE:
                if key.provider_name is None:
                    return None
                return self._find_provider_state_match(
                    key.provider_name, key.original_value, references
                )
            case STATE_MAPPING_COLUMN.AUX_CODE:
                if key.provider_name is None or key.provider_state is None:
                    return None
                return self._find_aux_code_match(
                    key.provider_name,
                    key.provider_state,
                    key.original_value,
                    references,
                )
            case _:
                return None

    def _add_typo_warning(
        self,
        key: TypoLookupKey,
        match: TypoMatch,
        line_numbers: set[int],
        result: CSVValidationResult,
    ) -> None:

        affected_lines = tuple(sorted(line_numbers))
        line_num = affected_lines[0] if affected_lines else None

        message_parts = []

        if key.provider_name is not None:
            message_parts.append(f"Provider: {key.provider_name}")
        if key.provider_state is not None:
            message_parts.append(f"Provider State: {key.provider_state}")

        message_parts.append(f"Value: {match.original_value!r}")
        message_parts.append(f"Possible Match: {match.suggested_value!r}")

        reference = f"Reference: {match.source}"

        if match.occurrences is not None:
            reference += f" ({match.occurrences} occurrences)"

        message_parts.append(reference)

        message = "\n".join(message_parts)

        result.issues.append(
            CSVValidationIssue(
                check=VALIDATION_CHECK.POTENTIAL_TYPO,
                severity=VALIDATION_SEVERITY.WARNING,
                field_name=key.column.value,
                message=message,
                line_num=line_num,
                affected_lines=affected_lines,
            )
        )

    def _find_provider_name_match(
        self, original: str, references: TypoReferences
    ) -> TypoMatch | None:

        return self._matcher.find_prioritized_match(
            original,
            STATE_MAPPING_COLUMN.PROVIDER_INSTANCE_NAME,
            [
                (TYPO_REFERENCE.V10_PROVIDER, references.provider_names),
            ],
            references.csv_provider_names,
        )

    def _find_intradiem_state_match(
        self, original: str, references: TypoReferences
    ) -> TypoMatch | None:

        return self._matcher.find_prioritized_match(
            original,
            STATE_MAPPING_COLUMN.INTRADIEM_STATE,
            [
                (TYPO_REFERENCE.V11_STATE, references.intradiem_states),
            ],
            references.csv_intradiem_states,
        )

    def _find_provider_state_match(
        self, provider_name: str, original: str, references: TypoReferences
    ) -> TypoMatch | None:
        rule_states = references.rule_states.get(provider_name, set())

        config_states = references.provider_config_states.get(provider_name, set())
        csv_states = references.csv_provider_states.get(provider_name, Counter())

        return self._matcher.find_prioritized_match(
            original,
            STATE_MAPPING_COLUMN.PROVIDER_STATE,
            [
                (TYPO_REFERENCE.V10_RULE_STATE, rule_states),
                (TYPO_REFERENCE.PROVIDER_CONFIG, config_states),
            ],
            csv_states,
        )

    def _find_aux_code_match(
        self,
        provider_name: str,
        provider_state: str,
        original: str,
        references: TypoReferences,
    ) -> TypoMatch | None:
        key = (provider_name, provider_state)
        rule_aux = references.rule_aux_codes.get(key, set())
        csv_aux = references.csv_aux_codes.get(key, Counter())
        return self._matcher.find_prioritized_match(
            original,
            STATE_MAPPING_COLUMN.AUX_CODE,
            [(TYPO_REFERENCE.V10_RULE_STATE, rule_aux)],
            csv_aux,
        )

    def _collect_typo_lookups(
        self,
        mapping_lookup: MappingLookup,
    ) -> TypoLookup:
        lookups: TypoLookup = {}

        for provider_name, provider_mappings in mapping_lookup.items():
            for state, mappings in provider_mappings.items():
                for mapping in mappings:

                    lookups.setdefault(
                        TypoLookupKey(
                            column=STATE_MAPPING_COLUMN.PROVIDER_INSTANCE_NAME,
                            original_value=mapping.provider_instance_name,
                        ),
                        set(),
                    ).add(mapping.line_num)

                    lookups.setdefault(
                        TypoLookupKey(
                            column=STATE_MAPPING_COLUMN.INTRADIEM_STATE,
                            original_value=mapping.intradiem_state,
                        ),
                        set(),
                    ).add(mapping.line_num)

                    lookups.setdefault(
                        TypoLookupKey(
                            column=STATE_MAPPING_COLUMN.PROVIDER_STATE,
                            original_value=state.state,
                            provider_name=provider_name,
                        ),
                        set(),
                    ).add(mapping.line_num)

                    if state.aux:
                        lookups.setdefault(
                            TypoLookupKey(
                                column=STATE_MAPPING_COLUMN.AUX_CODE,
                                original_value=state.aux,
                                provider_name=provider_name,
                                provider_state=state.state,
                            ),
                            set(),
                        ).add(mapping.line_num)

        return lookups
