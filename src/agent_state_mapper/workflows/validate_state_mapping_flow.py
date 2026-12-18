from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..models.intra import TenantSelection
    from ..cli import CLI
    from ..prompts import Prompts
    from ..services.file import CSVFileService
    from ..services.state_mapping import (
        CSVValidationService,
        RuleStateCoverageService,
        CSVValidationReportService,
    )
    from .v10.tenant_selection_flow import V10TenantSelectionFlow
    from ..services.config import ConfigService
    from ..services.provider import ProviderService

from ..models.mapping import CSVValidationResult, CSVValidationIssue
from ..enums import VALIDATION_CHECK, VALIDATION_SEVERITY, VALIDATION_STATUS
from pathlib import Path
from ..errors import TenantSelectionError, ConfigError
from ..errors.db import DBConnectionError, DBQueryError
from ..errors.file import InvalidCSVFormatError


class ValidateCSVStateMappingFlow:

    def __init__(
        self,
        cli: CLI,
        prompts: Prompts,
        config_service: ConfigService,
        provider_service: ProviderService,
        tenant_selection_flow: V10TenantSelectionFlow,
        csv_file_service: CSVFileService,
        csv_validation_service: CSVValidationService,
        rule_state_coverage_service: RuleStateCoverageService,
        csv_validation_report_service: CSVValidationReportService,
    ):
        self._config_service = config_service
        self._prompts = prompts
        self._cli = cli
        self._csv_file_service = csv_file_service
        self._csv_validation_service = csv_validation_service
        self._rule_state_coverage_service = rule_state_coverage_service
        self._tenant_selection_flow = tenant_selection_flow
        self._provider_service = provider_service
        self._csv_validation_report_service = csv_validation_report_service

    def run(self) -> None:
        path = self._prompts.prompt_user_for_csv_file()
        validation_result = self._validate_csv(path)
        if not self._can_validate_rule_coverage(validation_result):
            self._cli.print_warn(
                "Skipping rule state coverage due to file format "
                "or header validation errors."
            )
        elif not self._load_v10_app_config():
            validation_result.coverage_incomplete = True
        else:
            tenant_selection = self.prompt_user_for_tenant()
            if tenant_selection is None:
                validation_result.coverage_incomplete = True
                self._cli.print_warn("Skipping rule state coverage")
            else:
                self._validate_rule_coverage(tenant_selection, validation_result)

        self._csv_validation_report_service.display(validation_result)

    def _validate_rule_coverage(
        self,
        tenant_selection: TenantSelection,
        result: CSVValidationResult,
    ) -> None:
        try:
            call_providers = self._provider_service.fetch_state_providers(
                tenant_selection=tenant_selection
            )
            state_providers = (
                call_providers.acd_providers + call_providers.chat_providers
            )
            if not state_providers:
                result.coverage_incomplete = True
                self._cli.print_warn(
                    "No ACD or chat providers were found for this tenant."
                )
                return
        except DBQueryError, DBConnectionError:
            self._cli.print_warn(
                "Error retreiving Providers from database. Skipping rule state coverage."
            )
            result.coverage_incomplete = True
            return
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

    def prompt_user_for_tenant(self) -> TenantSelection | None:
        while True:
            try:
                return self._tenant_selection_flow.run()
            except TenantSelectionError:
                response = self._handle_prompt_tenant_error(
                    "Please select a tenant before running one of the actions."
                )
                if not response:
                    return None
            except DBConnectionError:
                response = self._handle_prompt_tenant_error()
                if not response:
                    return None
            except DBQueryError:
                response = self._handle_prompt_tenant_error("Query Failed - Try again.")
                if not response:
                    return None

    def _handle_prompt_tenant_error(self, msg: str | None = None) -> bool:
        if msg:
            self._cli.print_error(msg)
        self._cli.print_warn("Remember to run the application on the VPN!")
        return self._prompts.prompt_user_for_yes_no_question(
            "Retry tenant selection? Select No to display local results only."
        )

    def _can_validate_rule_coverage(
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

    def _load_v10_app_config(self) -> bool:
        try:
            self._config_service.load_v10_settings()
            return True
        except ConfigError as e:
            self._cli.print_error(f"Error loading v10 config: {e}")
        return False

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
