from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...models.tenant import TenantSelection
    from ...cli import CLI
    from ...prompts import Prompts
    from ...services.file import CSVFileService, TextFileService
    from ...services.state_mapping import (
        CSVValidationService,
        RuleStateCoverageService,
        CSVValidationReportService,
        CSVTypoDetectionService,
    )

    from ...services.provider import ProviderService
    from ...models.provider import Provider

from ...models.mapping import CSVValidationResult, CSVValidationIssue
from ...enums import VALIDATION_CHECK, VALIDATION_SEVERITY, VALIDATION_STATUS
from pathlib import Path
from ...errors.db import DBConnectionError, DBQueryError
from ...errors.file import InvalidCSVFormatError


class ValidateCSVStateMappingFlow:

    def __init__(
        self,
        cli: CLI,
        prompts: Prompts,
        provider_service: ProviderService,
        csv_file_service: CSVFileService,
        csv_validation_service: CSVValidationService,
        rule_state_coverage_service: RuleStateCoverageService,
        csv_validation_report_service: CSVValidationReportService,
        csv_typo_detection_service: CSVTypoDetectionService,
        text_file_service: TextFileService,
    ):
        self._prompts = prompts
        self._cli = cli
        self._csv_file_service = csv_file_service
        self._csv_validation_service = csv_validation_service
        self._rule_state_coverage_service = rule_state_coverage_service
        self._provider_service = provider_service
        self._csv_validation_report_service = csv_validation_report_service
        self._csv_typo_detection_service = csv_typo_detection_service
        self._text_file_service = text_file_service

    def run(self, tenant_selection: TenantSelection) -> None:
        path = self._prompts.prompt_user_for_csv_file()
        validation_result = self._validate_csv(path)
        if not self._can_validate_mappings(validation_result):
            self._cli.print_warn(
                "Skipping rule state coverage and typo detection due to file format or header validation errors."
            )
            self._display_and_export_report(tenant_selection, validation_result)
            return
        else:
            state_providers: list[Provider] = []
            try:
                state_providers.extend(self._fetch_state_providers(tenant_selection))
            except DBQueryError, DBConnectionError:
                self._cli.print_warn(
                    "Could not load providers. Skipping rule state coverage. Local typo detection will continue."
                )
                validation_result.coverage_incomplete = True

            else:
                if not state_providers:
                    self._cli.print_warn(
                        "No Providers found - Skipping Rule State Coverage"
                    )

                if state_providers:
                    self._validate_rule_coverage(
                        tenant_selection=tenant_selection,
                        state_providers=state_providers,
                        result=validation_result,
                    )
                else:
                    validation_result.coverage_incomplete = True

            self._csv_typo_detection_service.validate(
                result=validation_result,
                providers=state_providers,
            )
        self._display_and_export_report(tenant_selection, validation_result)

    def _display_and_export_report(
        self, tenant_selection: TenantSelection, result: CSVValidationResult
    ) -> None:
        with self._cli.capture_output() as report_buffer:
            self._csv_validation_report_service.display(result)
        report_text = report_buffer.getvalue()
        if report_text:
            try:
                output_path = self._text_file_service.get_output_path(
                    file_name=f"{tenant_selection.tenant.name}_CSV_validation",
                    file_ext=".txt",
                    tenant=tenant_selection.tenant,
                )
                self._text_file_service.write(report_text, output_path)
            except OSError as e:
                self._cli.print_error(
                    f"Error in saving the file. View the terminal screen for report. Error: {e}"
                )

    def _fetch_state_providers(
        self, tenant_selection: TenantSelection
    ) -> list[Provider]:
        call_providers = self._provider_service.fetch_state_providers(
            tenant_selection=tenant_selection
        )
        return call_providers.acd_providers + call_providers.chat_providers

    def _validate_rule_coverage(
        self,
        tenant_selection: TenantSelection,
        state_providers: list[Provider],
        result: CSVValidationResult,
    ) -> None:

        providers_selection = self._prompts.prompt_for_provider_selection(
            state_providers
        )
        if providers_selection is None:
            result.coverage_incomplete = True
            self._cli.print_warn(
                "Provider Selection Exited. Skipping rule state coverage."
            )
            return
        selected_guids = {provider.guid for provider in providers_selection}

        result.excluded_providers.update(
            provider.name
            for provider in state_providers
            if provider.guid not in selected_guids
        )

        if not providers_selection:
            result.coverage_incomplete = True
            self._cli.print_warn("No providers selected. Skipping rule state coverage.")
            return

        providers_rule_states = []
        for provider in providers_selection:
            try:
                rule_states = self._provider_service.fetch_state_rule_usage(
                    tenant_selection, provider
                )
                providers_rule_states.append(rule_states)
            except DBQueryError, DBConnectionError:
                self._cli.print_warn(
                    f"Error retreiving Provider {provider.name} from database. Skipping rule state coverage."
                )
                result.failed_providers.add(provider.name)
                result.coverage_incomplete = True
                continue

        self._rule_state_coverage_service.validate(providers_rule_states, result)

    def _can_validate_mappings(
        self,
        result: CSVValidationResult,
    ) -> bool:
        required_checks = (
            VALIDATION_CHECK.FILE_FORMAT,
            VALIDATION_CHECK.HEADER,
        )

        acceptable_statuses = {
            VALIDATION_STATUS.PASSED,
            VALIDATION_STATUS.PASSED_WITH_WARNINGS,
        }
        return all(
            result.get_check_status(check) in acceptable_statuses
            for check in required_checks
        )

    def _validate_csv(self, csv_path: Path) -> CSVValidationResult:
        try:
            csv_file = self._csv_file_service.read(csv_path)
        except InvalidCSVFormatError as e:
            return self._file_validation_error(str(e))
        except UnicodeDecodeError:
            return self._file_validation_error(
                "Unable to read CSV as UTF-8. Verify the file format."
            )
        except PermissionError:
            return self._file_validation_error(
                "Unable to access CSV file. Permission denied."
            )
        except FileNotFoundError:
            return self._file_validation_error(
                "Cannot find CSV file. Make sure you selected the correct path."
            )
        except OSError as e:
            return self._file_validation_error(
                f"There was a problem with your file. {e}"
            )

        validation_result = self._csv_validation_service.validate(csv_file)
        return validation_result

    def _file_validation_error(
        self,
        message: str,
    ) -> CSVValidationResult:
        self._cli.print_error(message)
        result = CSVValidationResult()

        result.checks_run.add(VALIDATION_CHECK.FILE_FORMAT)

        result.issues.append(
            CSVValidationIssue(
                check=VALIDATION_CHECK.FILE_FORMAT,
                severity=VALIDATION_SEVERITY.ERROR,
                message=message,
            )
        )
        return result
