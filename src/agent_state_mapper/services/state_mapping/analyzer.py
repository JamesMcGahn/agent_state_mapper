from __future__ import annotations
import re
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from ...cli import CLI
    from ...models.states import ProviderAnalysis
    from ...models.config import StateSettings
    from ...models.states import ProviderResolution

from ...enums import V11_STATE, MAPPING_SOURCE, STATE_SOURCE

from ...models.mapping import StateMappingResult, ProviderMappingResult
from ...errors import UnresolvedProviderError
from ...models.intra import State


class StateMappingAnalyzer:

    def __init__(self, cli: CLI, get_configs: Callable[[], StateSettings]):
        self._cli = cli
        self._get_configs = get_configs
        self._states_mapped: dict[tuple[str, str], StateMappingResult] = {}

        self._state_map_count_before: int = 0

    def reset_mapping_cache(self):
        self._states_mapped = {}

    def analyze(self, provider_analysis: ProviderAnalysis) -> ProviderMappingResult:
        self.reset_mapping_cache()
        resolution = provider_analysis.resolution
        self._cli.print_info(
            f"Starting State Analyzation for {provider_analysis.provider.name}"
        )

        if resolution is None or resolution.config is None:
            msg = f"Cannot map states for unresolved provider: {provider_analysis.provider.name}"
            self._cli.print_error(msg)
            raise UnresolvedProviderError(msg)

        self._start_status_message("IntraCall")
        self._map_call_analysis_provider(resolution, provider_analysis)
        self._end_status_message("IntraCall")

        self._start_status_message("Provider Config State/Aux")
        self._map_provider_config_state_aux_mappings(resolution, provider_analysis)
        self._end_status_message("Provider Config State/Aux")

        self._start_status_message("Common Config Exact Aux")
        self._map_observed_states_on_common_aux_exact(resolution, provider_analysis)
        self._end_status_message("Common Config Exact Aux")

        self._start_status_message("Common Config Aux Keywords")
        self._map_observed_states_on_common_aux_keywords(resolution, provider_analysis)
        self._end_status_message("Common Config Aux Keywords")

        self._start_status_message("Provider DB Agent States")
        self._map_provider_db_agent_states(resolution, provider_analysis)
        self._end_status_message("Provider DB Agent States")

        self._start_status_message("Unmatched Observed States")
        self._map_observed_unmatched_state(resolution, provider_analysis)
        self._end_status_message("Unmatched Observed States")

        self._start_status_message("Provider Rule States")
        self._map_provider_states_in_rules(resolution, provider_analysis)
        self._end_status_message("Provider Rule States")

        needs_review = [
            state for state in self._states_mapped.values() if state.needs_review
        ]
        self._cli.print_status(
            f"Completed State Analyzation for {provider_analysis.provider.name}. Added {len(self._states_mapped)} mappings, {len(needs_review)} requiring review."
        )
        return ProviderMappingResult(
            analysis=provider_analysis,
            mappings=self._collect_states(),
        )

    def _collect_states(self) -> list[StateMappingResult]:
        return list(self._states_mapped.values())

    def _start_status_message(self, mapping_step_name: str):
        self._cli.print_info(f"Starting {mapping_step_name} mapping...")
        self._state_map_count_before = len(self._states_mapped)

    def _end_status_message(self, mapping_step_name: str):
        states_added = len(self._states_mapped) - self._state_map_count_before
        self._cli.print_status(
            f"Completed {mapping_step_name} mapping: {states_added} mappings added"
        )

    def _map_observed_unmatched_state(
        self,
        provider_resolution: ProviderResolution,
        provider_analysis: ProviderAnalysis,
    ):
        provider_config = provider_resolution.config
        for state in provider_analysis.observed_states.states:

            target = provider_config.states.get(state.state)
            target = self.convert_state_str_to_v11_state(target)
            key = (state.state, state.aux)

            if key in self._states_mapped:
                continue
            is_on_call = state.state in provider_config.on_call_states
            self._states_mapped[key] = StateMappingResult(
                state=state,
                target=target,
                source=STATE_SOURCE.ELK,
                mapping_source=(
                    MAPPING_SOURCE.NO_SOURCE
                    if target == V11_STATE.NOT_MAPPED
                    else MAPPING_SOURCE.PROVIDER_STATE_MAPPING
                ),
                is_on_call=is_on_call,
                needs_review=True,
                reason=(
                    "No state/AUX or default state mapping found."
                    if target == V11_STATE.NOT_MAPPED
                    else "No state/AUX mapping found. Defaulted to the configured state mapping."
                ),
            )

    def _map_provider_db_agent_states(
        self,
        provider_resolution: ProviderResolution,
        provider_analysis: ProviderAnalysis,
    ):
        provider_config = provider_resolution.config
        provider_db_states = provider_analysis.db_states

        for state_name in provider_db_states:
            state_aux_pair = (state_name, "")
            if state_aux_pair in self._states_mapped:
                continue

            target = provider_config.states.get(state_name)
            target = self.convert_state_str_to_v11_state(target)

            state = State(state=state_name, aux="")
            is_on_call = state_name in provider_config.on_call_states
            self._states_mapped[state_aux_pair] = StateMappingResult(
                state=state,
                target=target,
                source=STATE_SOURCE.DB_AGENT_STATES,
                mapping_source=(
                    MAPPING_SOURCE.NO_SOURCE
                    if target == V11_STATE.NOT_MAPPED
                    else MAPPING_SOURCE.PROVIDER_BASE_STATE
                ),
                is_on_call=is_on_call,
                needs_review=target == V11_STATE.NOT_MAPPED,
                reason=(
                    "Cannot find V11 State for base state."
                    if target == V11_STATE.NOT_MAPPED
                    else None
                ),
            )

    def _map_provider_states_in_rules(
        self,
        provider_resolution: ProviderResolution,
        provider_analysis: ProviderAnalysis,
    ):
        provider_config = provider_resolution.config
        rule = provider_analysis.rule_states

        for state in rule.states:

            target = provider_config.states.get(state.state)
            target = self.convert_state_str_to_v11_state(target)
            state_aux_pair = (state.state, state.aux)

            if state_aux_pair not in self._states_mapped:
                is_on_call = state.state in provider_config.on_call_states
                self._states_mapped[state_aux_pair] = StateMappingResult(
                    state=state,
                    target=target,
                    mapping_source=(
                        MAPPING_SOURCE.NO_SOURCE
                        if target == V11_STATE.NOT_MAPPED
                        else MAPPING_SOURCE.PROVIDER_STATE_MAPPING
                    ),
                    source=STATE_SOURCE.RULES,
                    is_on_call=is_on_call,
                    needs_review=True,
                    reason=(
                        "Referenced by a rule. No state/AUX or default state mapping found."
                        if target == V11_STATE.NOT_MAPPED
                        else "Referenced by a rule. No state/AUX mapping found. Defaulted to the configured state mapping."
                    ),
                )

    def _map_provider_config_state_aux_mappings(
        self,
        provider_resolution: ProviderResolution,
        provider_analysis: ProviderAnalysis,
    ):
        provider_config = provider_resolution.config

        state_sources = {
            (state.state, state.aux): STATE_SOURCE.RULES
            for state in provider_analysis.rule_states.states
        }

        state_sources.update(
            {
                (state.state, state.aux): STATE_SOURCE.ELK
                for state in provider_analysis.observed_states.states
            }
        )

        for (state_name, aux), target in provider_config.state_aux_mappings.items():
            target = self.convert_state_str_to_v11_state(target)
            state_aux_pair = (state_name, aux)
            if state_aux_pair in self._states_mapped:
                continue

            state = State(state=state_name, aux=aux)
            is_on_call = state_name in provider_config.on_call_states
            source = state_sources.get(state_aux_pair, STATE_SOURCE.CONFIG_FILE)
            self._states_mapped[state_aux_pair] = StateMappingResult(
                state=state,
                target=target,
                source=source,
                mapping_source=(
                    MAPPING_SOURCE.PROVIDER_STATE_AUX_DEFAULT
                    if source == STATE_SOURCE.CONFIG_FILE
                    else MAPPING_SOURCE.PROVIDER_STATE_AUX_MATCH
                ),
                is_on_call=is_on_call,
                needs_review=target == V11_STATE.NOT_MAPPED,
                reason=(
                    "Cannot find V11 State" if target == V11_STATE.NOT_MAPPED else None
                ),
            )

    def _map_observed_states_on_common_aux_exact(
        self,
        provider_resolution: ProviderResolution,
        provider_analysis: ProviderAnalysis,
    ):
        state_settings = self._get_configs()
        if state_settings is None:
            raise RuntimeError("State Settings is None.")

        provider_config = provider_resolution.config

        exact_aux = state_settings.common.exact_aux_matches

        state_inputs = (
            (provider_analysis.observed_states.states, STATE_SOURCE.ELK),
            (provider_analysis.rule_states.states, STATE_SOURCE.RULES),
        )

        for states, source in state_inputs:
            for state in states:
                if state.aux not in exact_aux:
                    continue

                state_aux_pair = (state.state, state.aux)

                if state_aux_pair in self._states_mapped:
                    continue
                is_on_call = state.state in provider_config.on_call_states
                target = self.convert_state_str_to_v11_state(exact_aux[state.aux])

                self._states_mapped[state_aux_pair] = StateMappingResult(
                    state=state,
                    target=target,
                    source=source,
                    mapping_source=MAPPING_SOURCE.COMMON_AUX_MATCH,
                    is_on_call=is_on_call,
                    needs_review=target == V11_STATE.NOT_MAPPED,
                    reason=(
                        "Cannot find V11 State"
                        if target == V11_STATE.NOT_MAPPED
                        else None
                    ),
                )

    def _map_observed_states_on_common_aux_keywords(
        self,
        provider_resolution: ProviderResolution,
        provider_analysis: ProviderAnalysis,
    ):
        state_settings = self._get_configs()
        if state_settings is None:
            raise RuntimeError("State Settings is None.")

        provider_config = provider_resolution.config
        keywords_aux = state_settings.common.aux_keywords
        state_inputs = (
            (provider_analysis.observed_states.states, STATE_SOURCE.ELK),
            (provider_analysis.rule_states.states, STATE_SOURCE.RULES),
        )

        for states, source in state_inputs:
            for state in states:
                state_aux_pair = (state.state, state.aux)
                if state_aux_pair in self._states_mapped:
                    continue

                is_on_call = state.state in provider_config.on_call_states
                matches = []
                for keyword, target in keywords_aux.items():
                    keyword = keyword.strip()
                    if not keyword:
                        continue

                    pattern = rf"(?<!\w){re.escape(keyword)}(?!\w)"
                    if re.search(pattern, state.aux, flags=re.IGNORECASE):
                        matches.append((keyword, target))

                targets = {target for _, target in matches}

                if not targets:
                    continue

                if len(targets) == 1:
                    target = next(iter(targets))
                    target = self.convert_state_str_to_v11_state(target)
                    if target == V11_STATE.NOT_MAPPED:
                        continue

                    self._states_mapped[state_aux_pair] = StateMappingResult(
                        state=state,
                        target=target,
                        source=source,
                        mapping_source=MAPPING_SOURCE.COMMON_KEYWORD_MATCH,
                        is_on_call=is_on_call,
                        needs_review=target == V11_STATE.NOT_MAPPED,
                        reason=(
                            "Cannot find V11 State"
                            if target == V11_STATE.NOT_MAPPED
                            else None
                        ),
                    )

    def _map_call_analysis_provider(
        self,
        provider_resolution: ProviderResolution,
        provider_analysis: ProviderAnalysis,
    ):
        call_analysis_mapping = provider_analysis.intra_call_provider
        provider_config = provider_resolution.config
        provider_db_states = provider_analysis.db_states

        if call_analysis_mapping is None:
            self._cli.print_info(
                "Skipping Call Analysis Mapping as IntraCall Provider is not available."
            )
            return

        for state in call_analysis_mapping.states:
            if state.state not in provider_db_states:
                continue

            target = self.convert_legacy_to_v11_state(state.original_mapping)
            state_aux_pair = (state.state, state.aux)

            if state_aux_pair not in self._states_mapped:
                is_on_call = state.state in provider_config.on_call_states
                self._states_mapped[state_aux_pair] = StateMappingResult(
                    state=state,
                    target=target,
                    mapping_source=MAPPING_SOURCE.CALL_ANALYSIS,
                    source=STATE_SOURCE.INTRA_CALL,
                    is_on_call=is_on_call,
                    needs_review=target == V11_STATE.NOT_MAPPED,
                    reason=(
                        "Cannot find V11 State"
                        if target == V11_STATE.NOT_MAPPED
                        else None
                    ),
                )

    def convert_legacy_to_v11_state(self, original_mapping: str) -> V11_STATE:
        state_settings = self._get_configs()
        if state_settings is None:
            raise RuntimeError("State Settings is None.")

        legacy_states = state_settings.common.legacy_states
        try:
            new_state = legacy_states.get(original_mapping)
            return V11_STATE(new_state)
        except ValueError:
            return V11_STATE.NOT_MAPPED

    def convert_state_str_to_v11_state(self, state_str: str) -> V11_STATE:
        try:
            return V11_STATE(state_str)
        except ValueError:
            return V11_STATE.NOT_MAPPED
