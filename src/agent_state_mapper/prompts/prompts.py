from ..models.states import ProviderStates

from questionary import Choice

from ..__version__ import __version__
from ..cli import CLI
from ..enums.menus import MAIN_RUN_MENU, V10_RUN_MENU, V11_RUN_MENU
from ..models.intra import NameSpace, Node
from ..models.auth import IntraLogin
from ..models.provider import Provider
from pathlib import Path
from ..enums import INTRAVERSION
from ..models.tenant import Tenant


class Prompts:
    def __init__(self, cli: CLI):
        self.cli = cli

    def welcome_message(self) -> None:
        self.cli.print_color(
            f"\nWelcome to the V11 Migration Tools (v{__version__})",
            "green",
        )
        self.cli.print_color("-----------------------------------------------", "green")

    def welcome_main_menu(self) -> MAIN_RUN_MENU:
        choice = self.cli.select("Select : ", [code.value for code in MAIN_RUN_MENU])
        if choice is None:
            raise KeyboardInterrupt
        return MAIN_RUN_MENU(choice)

    def welcome_v10_menu(self) -> V10_RUN_MENU:
        choice = self.cli.select("Select : ", [code.value for code in V10_RUN_MENU])
        if choice is None:
            raise KeyboardInterrupt
        return V10_RUN_MENU(choice)

    def welcome_v11_menu(self) -> V11_RUN_MENU:
        choice = self.cli.select("Select : ", [code.value for code in V11_RUN_MENU])
        if choice is None:
            raise KeyboardInterrupt
        return V11_RUN_MENU(choice)

    def enter_client_id(self) -> str:
        return self.cli.text_input("Enter the Client ID: ")

    def enter_client_secret(self) -> str:
        return self.cli.password_input("Enter the Client Secret: ")

    def enter_user_name(self) -> str:
        return self.cli.text_input("Enter Your Username: ")

    def enter_password(self) -> str:
        return self.cli.password_input("Enter Your Password: ")

    def prompt_user_username_password(
        self, tenant: Tenant, intra_version: INTRAVERSION
    ) -> IntraLogin:
        username = ""
        # trunk-ignore(bandit/B105)
        password = ""

        while not username:
            username = self.enter_user_name()
            if username is None:
                raise KeyboardInterrupt
            username = username.strip()

        while not password:
            password = self.enter_password()
            if password is None:
                raise KeyboardInterrupt

        return IntraLogin(username, password, tenant.name, intra_version)

    def prompt_user_for_node_selection(self, config: list[Node]) -> Node:
        node_list = [Choice(title=node.name, value=node.name) for node in config]
        node_name = self.cli.select("Select Node: ", node_list)
        if node_name is None:
            raise KeyboardInterrupt

        for node in config:
            if node.name == node_name:
                return node

        raise RuntimeError(f"Selected node was not found: {node_name}")

    def prompt_user_for_namespace_selection(self, config: list[NameSpace]) -> NameSpace:
        namespace_list = [
            Choice(title=namespace.name, value=namespace.name) for namespace in config
        ]
        node_name = self.cli.select("Select Namespace: ", namespace_list)
        if node_name is None:
            raise KeyboardInterrupt

        for node in config:
            if node.name == node_name:
                return node

        raise RuntimeError(f"Selected node was not found: {node_name}")

    def prompt_user_for_tenant_selection(self, node_tenants: list[Tenant]) -> Tenant:
        tenant_list = sorted(
            [
                Choice(title=tenant.name, value=tenant.tenant_id)
                for tenant in node_tenants
            ],
            key=lambda b: b.title,
        )
        tenant_selection = self.cli.select("Select Tenant:", tenant_list)
        if tenant_selection is None:
            raise KeyboardInterrupt

        for tenant in node_tenants:
            if tenant.tenant_id == tenant_selection:
                return tenant

        raise RuntimeError(f"Selected tenant was not found: {tenant_selection}")

    def prompt_user_to_change_elk_days(self, number_of_days: int) -> int:
        response = self.cli.select(
            f"Elk query days is set to {number_of_days}. Change it? ",
            [Choice("Yes", True), Choice("No", False)],
        )
        if response is None:
            return 0

        if response:
            response = self.cli.number_input(
                "Enter Amount of Days to Query 1-30:", (1, 30)
            )
            return response
        return 0

    def prompt_user_for_yes_no_question(self, message: str) -> bool:
        response = self.cli.select(
            message,
            [Choice("Yes", True), Choice("No", False)],
        )
        if response is None:
            return False

        return response

    def prompt_user_for_provider_resolution(
        self, provider_configs: list[ProviderStates]
    ) -> str | None:
        provider_list = [
            Choice(title=provider.name, value=provider.name)
            for provider in provider_configs
        ]
        provider_list.append(Choice(title="None of the above", value=None))
        provider_selection = self.cli.select(
            "Select Provider to resolve to:", provider_list
        )
        if provider_selection is None:
            raise KeyboardInterrupt

        return provider_selection

    def prompt_user_for_csv_file(self) -> Path:

        while True:
            path = self.cli.path_input("Enter the path to the CSV file:")
            if path is None:
                raise KeyboardInterrupt
            path = path.strip()

            if len(path) >= 2 and path[0] == path[-1] and path[0] in ('"', "'"):
                path = path[1:-1]

            csv_path = Path(path).expanduser()
            if csv_path.is_file() and csv_path.suffix.lower() == ".csv":
                return csv_path

            self.cli.print_warn("Please select a valid .csv file.")

    def prompt_for_provider_selection(
        self,
        providers: list[Provider],
        show_details: bool = False,
    ) -> list[Provider] | None:
        provider_list = [
            Choice(
                title=self._format_provider_choice(provider, show_details),
                value=provider,
                checked=True,
            )
            for provider in providers
        ]
        provider_selection = self.cli.checkbox("Select Providers:", provider_list)
        if provider_selection is None:
            return None
        return provider_selection

    def _format_provider_choice(self, provider: Provider, show_details: bool) -> str:
        if not show_details:
            return provider.name

        return f"{provider.provider_category:<4} - {provider.name}"
