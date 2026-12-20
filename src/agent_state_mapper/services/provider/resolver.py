from __future__ import annotations

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from ...cli import CLI
    from ...prompts import Prompts
    from ...models.config import StateSettings
    from ...models.provider import Provider
    from ...models.elk import StatesResult
    from ...models.states import ProviderStates


from ...models.states import ProviderResolution
from ...enums import PROVIDER_MATCH_BY
from ...errors import UnresolvedProviderError


class ProviderResolver:

    def __init__(
        self, cli: CLI, prompts: Prompts, get_configs: Callable[[], StateSettings]
    ):
        self._cli = cli
        self._get_configs = get_configs
        self._prompt = prompts

    def resolve_by_alias(self, provider: Provider) -> ProviderStates | None:
        msg = f"Resolving Provider {provider.name} to configured providers."
        self._cli.print_info(msg)
        state_configs = self._get_configs()
        provider_configs = state_configs.providers
        for provider_config in provider_configs:
            if provider.provider_type in provider_config.aliases:
                return provider_config

        return None

    def resolve(
        self, provider: Provider, observed_states: StatesResult
    ) -> ProviderResolution:
        msg = f"Resolving Provider {provider.name} - {provider.guid} to configured providers."
        self._cli.print_info(msg)
        state_configs = self._get_configs()
        provider_configs = state_configs.providers

        match = self._find_matched_provider_by_alias(provider, observed_states)
        if match is not None:
            msg = f"Resolved Provider {provider.name} - {provider.guid} as {match.config.name}."
            self._cli.print_info(msg)
            return match

        matches = self._find_matched_providers_by_state(
            provider, provider_configs, observed_states
        )

        if not matches:
            selected_provider = self._prompt_for_manual_match(
                provider, provider_configs
            )

            if selected_provider is None:
                raise UnresolvedProviderError(msg)

            matched_states, unexpected_states, needs_review, match_percentage = (
                self._find_matched_states(selected_provider, observed_states)
            )
            return ProviderResolution(
                provider=provider,
                config=selected_provider,
                matched_by=PROVIDER_MATCH_BY.MANUAL,
                matched_states=matched_states,
                unexpected_states=unexpected_states,
                needs_review=needs_review,
                match_percentage=match_percentage,
            )

        if len(matches) == 1:
            match_winner = matches[0]
            msg = f"Resolved Provider {provider.name} - {provider.guid} as {match_winner.config.name}."
            self._cli.print_info(msg)
            return match_winner

        matches.sort(key=lambda candidate: candidate.match_percentage, reverse=True)
        match_winner = matches[0]
        if matches[0].match_percentage - matches[1].match_percentage > 10:
            msg = f"Resolved Provider {provider.name} - {provider.guid} as {match_winner.config.name}."
            self._cli.print_info(msg)
            return match_winner

        selected_provider = self._prompt_for_manual_match(provider, provider_configs)

        if selected_provider is None:
            raise UnresolvedProviderError(msg)

        matched_states, unexpected_states, needs_review, match_percentage = (
            self._find_matched_states(selected_provider, observed_states)
        )
        return ProviderResolution(
            provider=provider,
            config=selected_provider,
            matched_by=PROVIDER_MATCH_BY.MANUAL,
            matched_states=matched_states,
            unexpected_states=unexpected_states,
            needs_review=needs_review,
            match_percentage=match_percentage,
        )

    def _prompt_for_manual_match(
        self, provider: Provider, provider_states: list[ProviderStates]
    ) -> ProviderStates | None:
        msg = f"Could not find matching provider for {provider.name} - {provider.guid}"
        self._cli.print_error(msg)
        provider_selection = self._prompt.prompt_user_for_provider_resolution(
            provider_states
        )

        for provider_config in provider_states:
            if provider_selection == provider_config.name:
                msg = f"Resolved Provider {provider.name} - {provider.guid} as {provider_config.name}."
                self._cli.print_info(msg)
                return provider_config

        return None

    def _find_matched_provider_by_alias(
        self, provider: Provider, observed_states: StatesResult
    ) -> ProviderResolution | None:
        match_config = self.resolve_by_alias(provider)
        if match_config is None:
            return None

        matched_states, unexpected_states, needs_review, match_percentage = (
            self._find_matched_states(match_config, observed_states)
        )
        return ProviderResolution(
            provider=provider,
            config=match_config,
            matched_by=PROVIDER_MATCH_BY.ALIAS,
            matched_states=matched_states,
            unexpected_states=unexpected_states,
            needs_review=needs_review,
            match_percentage=match_percentage,
        )

    def _find_matched_providers_by_state(
        self,
        provider: Provider,
        provider_configs: list[ProviderStates],
        observed_states: StatesResult,
    ) -> list[ProviderResolution]:
        provider_matches = []

        for provider_config in provider_configs:
            matched_states, unexpected_states, needs_review, match_percentage = (
                self._find_matched_states(provider_config, observed_states)
            )

            if match_percentage >= 85.0:
                match_by = PROVIDER_MATCH_BY.STATES
                provider_match = ProviderResolution(
                    provider=provider,
                    config=provider_config,
                    matched_by=match_by,
                    matched_states=matched_states,
                    unexpected_states=unexpected_states,
                    needs_review=needs_review,
                    match_percentage=match_percentage,
                )
                provider_matches.append(provider_match)
        return provider_matches

    def _find_matched_states(
        self,
        provider_config: ProviderStates,
        observed_states: StatesResult,
    ):
        observed_states_name = {state.state for state in observed_states.states}

        unexpected_states = set(observed_states_name) - set(provider_config.base_states)
        matched_states = set(provider_config.base_states) & set(observed_states_name)

        needs_review = not observed_states_name or bool(unexpected_states)
        match_percentage = (
            len(matched_states) / len(observed_states_name) * 100
            if observed_states_name
            else 0.0
        )
        return (matched_states, unexpected_states, needs_review, match_percentage)
