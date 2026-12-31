from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...models.tenant import TenantSelectionV11
    from ...cli import CLI
    from ...prompts import Prompts
    from ...services.config import ConfigService

from ...enums.menus import V11_RUN_MENU
import sys

from .tenant_selection_flow import V11TenantSelectionFlow
from .v11_tenant_action import V11TenantAction
from ...errors import ConfigError


from ...errors import TenantSelectionError
from ...errors.db import DBConnectionError, DBQueryError


class V11_Runner:

    def __init__(
        self,
        cli: CLI,
        prompts: Prompts,
        config_service: ConfigService,
        tenant_selection_flow: V11TenantSelectionFlow,
    ):
        self._user_tenant_selection: TenantSelectionV11 | None = None

        self._prompts = prompts
        self._config_service = config_service
        self._cli = cli
        self._tenant_selection_flow = tenant_selection_flow

        # -----TENANT SELECTION-------

    @property
    def user_tenant_selection(self):
        return self._user_tenant_selection

    @user_tenant_selection.setter
    def user_tenant_selection(self, tenant_selection: TenantSelectionV11):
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
            self._config_service.load_v11_settings()
        except ConfigError as e:
            self._cli.print_error(f"Error loading v11 config: {e}")
            return
        self.prompt_user_for_tenant()
        while True:
            choice = self._prompts.welcome_v11_menu()
            if choice == V11_RUN_MENU.QUIT:
                sys.exit(0)
            elif choice == V11_RUN_MENU.RETURN_TO_MAIN:
                return
            elif choice == V11_RUN_MENU.CHANGE_TENANT:
                self.prompt_user_for_tenant()
            else:
                self.run_v10_choice(choice)

    def run_v10_choice(self, choice: V11_RUN_MENU):
        workflows: dict[V11_RUN_MENU, V11TenantAction] = {}
        try:
            if self.user_tenant_selection is None:
                raise TenantSelectionError("Select a tenant first.")
            workflows[choice].run(self.user_tenant_selection)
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
