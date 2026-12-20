from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...models.intra import TenantSelection
    from ...cli import CLI
    from ...prompts import Prompts
    from ...services.config import ConfigService

from ...enums.menus import V10_RUN_MENU
import sys
from .tenant_cleanup_audit_flow import TenantCleanUpAuditFlow
from .tenant_acd_mapping_flow import TenantACDMappingFlow
from .tenant_ide_audit_flow import TenantIDEAuditFlow
from .tenant_selection_flow import V10TenantSelectionFlow
from .tenant_providers_config_flow import TenantProvidersConfig
from .validate_csv_state_mapping_flow import ValidateCSVStateMappingFlow
from .v10_tenant_action import V10TenantAction
from ...errors import ConfigError
from ...errors.network import (
    NetworkResponseException,
    RetryableNetworkException,
    NotAuthenticatedException,
)


from ...errors import TenantSelectionError
from ...errors.db import DBConnectionError, DBQueryError


class V10_Runner:

    def __init__(
        self,
        cli: CLI,
        prompts: Prompts,
        config_service: ConfigService,
        tenant_selection_flow: V10TenantSelectionFlow,
        tenant_cua_flow: TenantCleanUpAuditFlow,
        tenant_idea_flow: TenantIDEAuditFlow,
        tenant_state_map_flow: TenantACDMappingFlow,
        tenant_providers_config_flow: TenantProvidersConfig,
        validate_csv_state_mapping_flow: ValidateCSVStateMappingFlow,
    ):
        self._user_tenant_selection: TenantSelection | None = None

        self._prompts = prompts
        self._config_service = config_service
        self._cli = cli

        self._tenant_selection_flow = tenant_selection_flow
        self._tenant_cua_flow = tenant_cua_flow
        self._tenant_idea_flow = tenant_idea_flow
        self._tenant_state_map_flow = tenant_state_map_flow
        self._tenant_providers_config_flow = tenant_providers_config_flow
        self._validate_csv_state_mapping_flow = validate_csv_state_mapping_flow

        # -----TENANT SELECTION-------

    @property
    def user_tenant_selection(self):
        return self._user_tenant_selection

    @user_tenant_selection.setter
    def user_tenant_selection(self, tenant_selection: TenantSelection):
        self._user_tenant_selection = tenant_selection

    def prompt_user_for_tenant(self):
        while True:
            try:
                self.user_tenant_selection = self._tenant_selection_flow.run()
                return
            except TenantSelectionError:
                self._cli.print_error(
                    "Please select a tenant before running one of the actions."
                )
                self._cli.print_warn("Remember to run the application on the VPN!")
            except DBConnectionError:
                self._cli.print_warn("Remember to run the application on the VPN!")
            except DBQueryError:
                self._cli.print_warn("Query Failed - Try again.")

    def run(self) -> None:
        try:
            self._config_service.load_v10_settings()
            self._config_service.load_state_configs()
        except ConfigError as e:
            self._cli.print_error(f"Error loading v10 config: {e}")
            return
        self._cli.print_warn("STATE MAPPING MUST BE RAN ON AWS RDP!")
        self.prompt_user_for_tenant()
        while True:
            choice = self._prompts.welcome_v10_menu()
            if choice == V10_RUN_MENU.QUIT:
                sys.exit(0)
            elif choice == V10_RUN_MENU.RETURN_TO_MAIN:
                return
            elif choice == V10_RUN_MENU.CHANGE_TENANT:
                self.prompt_user_for_tenant()
            else:
                self.run_v10_choice(choice)

    def run_v10_choice(self, choice: V10_RUN_MENU):
        workflows: dict[V10_RUN_MENU, V10TenantAction] = {
            V10_RUN_MENU.CLEANUP_QUERIES: self._tenant_cua_flow,
            V10_RUN_MENU.TENANT_IDE_VERSIONS: self._tenant_idea_flow,
            V10_RUN_MENU.STATE_MAPPING: self._tenant_state_map_flow,
            V10_RUN_MENU.PROVIDERS_CONFIGS: self._tenant_providers_config_flow,
            V10_RUN_MENU.VALIDATE_STATE_MAPPING_CSV: self._validate_csv_state_mapping_flow,
        }
        try:
            if self.user_tenant_selection is None:
                raise TenantSelectionError("Select a tenant first.")
            workflows[choice].run(self.user_tenant_selection)
        except RetryableNetworkException as error:
            self._cli.print_error(
                "Network is temporarily unavailable or rate limiting requests. "
                "Wait before trying again."
            )
            self._cli.print_error(f"{error}")
        except NetworkResponseException as error:
            if error.status == 0:
                self._cli.print_error("Cannot reach network. Check your connection.")
                self._cli.print_error(f"{error}")
                self._cli.print_warn("ELK TASKS MUST BE RAN ON AWS RDP!")
            elif error.status == 403:
                self._cli.print_error("Access denied. Check the client's permissions.")
            else:
                self._cli.print_error(f"Network request failed: {error}")
                self._cli.print_warn("ELK TASKS MUST BE RAN ON AWS RDP!")
        except PermissionError:
            self._cli.print_error(
                "Cannot write the report. Close it in Excel "
                "and check the output folder's permissions."
            )
        except OSError as error:
            self._cli.print_error(f"Cannot save the report: {error}")
        except TenantSelectionError:
            self._cli.print_error(
                "Please select a tenant before running one of the actions."
            )
            self._cli.print_warn("Remember to run the application on the VPN!")
        except DBConnectionError as error:
            self._cli.print_warn("Remember to run the application on the VPN!")
            self._cli.print_error(f"{error}")
        except DBQueryError:
            self._cli.print_error("Query Failed - Try again.")
        except NotAuthenticatedException as error:
            self._cli.print_error(
                "Please check the ELK API key. Make sure to Run from RDP Server and not your local Machine."
            )
            self._cli.print_error(f"{error}")
