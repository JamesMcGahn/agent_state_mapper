from __future__ import annotations

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from ...cli import CLI
    from ...models.provider import Provider
    from ...services.provider import ProviderResolver
    from ...models.intra import StateResult
    from ...models.elk import StatesResult as ElkStateResult
    from ...services.state_mapping import StateMappingAnalyzer, StateMappingSheetService
    from ...models.config import AppSettings
    from ...prompts import Prompts

from ...models.tenant import TenantSelection

from ...services.provider import ProviderService
from ...services.elk import ELKService
from ...models.states import ProviderAnalysis
from ...errors import UnresolvedProviderError


class TenantACDMappingFlow:

    def __init__(
        self,
        cli: CLI,
        prompts: Prompts,
        provider_service: ProviderService,
        elk_service: ELKService,
        provider_resolver: ProviderResolver,
        state_mapping_analyzer: StateMappingAnalyzer,
        reports: StateMappingSheetService,
        get_app_config: Callable[[], AppSettings],
    ):

        self._cli = cli
        self._prompts = prompts
        self._provider_service = provider_service
        self._elk_service = elk_service
        self._provider_resolver = provider_resolver
        self._state_mapping_analyzer = state_mapping_analyzer
        self._reports = reports
        self._get_app_config = get_app_config

    def run(self, tenant_selection: TenantSelection) -> None:
        call_providers = self._provider_service.fetch_state_providers(
            tenant_selection=tenant_selection
        )

        intra_call_mappings = None
        if call_providers.intra_call_provider is not None:
            intra_call_mappings = self._provider_service.fetch_intra_call_states(
                tenant_selection=tenant_selection,
                intra_call_provider=call_providers.intra_call_provider,
            )
        else:
            self._cli.print_info(
                "Skipping IntraCall Mappings as could not find IntraCall Provider."
            )

        state_providers = call_providers.acd_providers + call_providers.chat_providers
        providers_analysis = self._build_provider_analyses(
            tenant_selection,
            state_providers,
            intra_call_mappings,
        )

        pruned_provider_analysis = self._check_providers_for_missing_observed(
            providers_analysis
        )

        providers_state_mapping = self._get_state_mapping_analyses(
            pruned_provider_analysis
        )

        output_path = self._reports.get_output_path(
            file_name=f"{tenant_selection.tenant.name}_v11_state_mapping",
            tenant=tenant_selection.tenant,
        )
        self._reports.write_analyze(
            tenant_selection=tenant_selection,
            providers_mappings=providers_state_mapping,
            output_path=output_path,
        )

    def _build_provider_analyses(
        self,
        tenant_selection: TenantSelection,
        call_providers: list[Provider],
        intra_call_mappings: StateResult | None,
    ) -> list[ProviderAnalysis]:
        providers_result = []

        day_range = self._get_day_range_for_elk()

        for index, provider in enumerate(call_providers, start=1):
            self._cli.print_status(
                f"Provider {index}/{len(call_providers)}: {provider.name}"
            )

            provider_db_states = self._provider_service.fetch_acd_provider_states(
                tenant_selection, provider
            )
            provider_db_states = [state.state for state in provider_db_states.states]
            rule_states = self._provider_service.fetch_state_rule_usage(
                tenant_selection, provider
            )

            observed_states = self._get_distinct_states_elk(
                tenant_selection, provider, day_range
            )

            try:
                provider_resolution = self._provider_resolver.resolve(
                    provider=provider, observed_states=observed_states
                )
            except UnresolvedProviderError:
                msg = f"Skipping {provider.name} - {provider.guid} no matching provider configuration could be resolved from states or name."
                self._cli.print_error(msg)
                continue

            providers_result.append(
                ProviderAnalysis(
                    provider=provider,
                    db_states=provider_db_states,
                    intra_call_provider=intra_call_mappings,
                    observed_states=observed_states,
                    resolution=provider_resolution,
                    rule_states=rule_states,
                )
            )
        return providers_result

    def _get_day_range_for_elk(self) -> int:
        day_range = self._get_app_config().elk_query_days

        response = self._prompts.prompt_user_to_change_elk_days(day_range)

        return day_range if response == 0 else response

    def _get_distinct_states_elk(
        self, tenant_selection: TenantSelection, provider: Provider, day_range: int
    ) -> ElkStateResult:

        return self._elk_service.distinct_acd_states(
            tenant_selection=tenant_selection,
            provider_instance=provider,
            day_range=day_range,
        )

    def _get_state_mapping_analyses(self, providers_analysis: list[ProviderAnalysis]):
        return [
            self._state_mapping_analyzer.analyze(provider_analysis)
            for provider_analysis in providers_analysis
        ]

    def _check_providers_for_missing_observed(
        self, providers_results: list[ProviderAnalysis]
    ):
        pruned_provider_list = []
        for provider in providers_results:
            if not len(provider.observed_states.states):
                rule_count = len(provider.rule_states.states)
                provider_name_guid = f"{provider.provider.name} - {provider.provider.provider_type} - {provider.provider.guid}"
                question = f"No states were observed in ELK for this provider {provider_name_guid}\n"
                if rule_count:
                    question += (
                        f"{rule_count} state/AUX pair(s) are referenced by rules.\n"
                        "Excluding this provider may cause migration failure.\n"
                    )
                question += "Include this provider?"
                user_response = self._prompts.prompt_user_for_yes_no_question(question)
                if user_response:
                    self._cli.print_info(
                        f"Including {provider_name_guid} in mapping. "
                        "With no ELK observations, mapping will use any available database-defined states, "
                        "rule-referenced states, IntraCall mappings, and configured state/AUX pairs."
                    )
                    pruned_provider_list.append(provider)
                else:
                    self._cli.print_info(
                        f"Excluding {provider_name_guid} in mapping. No States will be mapped."
                    )
            else:
                pruned_provider_list.append(provider)
        return pruned_provider_list
