from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...cli import CLI

    from ...prompts import Prompts
    from ...services.config import ConfigService
    from ...services.tenant import TenantService

from ...models.intra import Node
from ...models.tenant import TenantSelection
from ...errors import TenantSelectionError
from dataclasses import replace


class V10TenantSelectionFlow:

    def __init__(
        self,
        cli: CLI,
        prompts: Prompts,
        config_service: ConfigService,
        tenant_service: TenantService,
    ):

        self._prompts = prompts
        self._config_service = config_service
        self._cli = cli
        self._tenant_service = tenant_service

    def run(self) -> TenantSelection:
        while True:
            app_config = self._config_service.get_app_config()
            node_list = app_config.nodes
            node = self._prompts.prompt_user_for_node_selection(node_list)
            if not node:
                msg = "Node was not selected"
                self._cli.print_error(msg)
                raise TenantSelectionError(msg)

            node = self.check_for_credentials(node)

            tenants = self._tenant_service.list_tenants(node)

            if not tenants:
                msg = "Database did not return any tenants."
                self._cli.print_error(msg)
                raise TenantSelectionError(msg)

            tenant = self._prompts.prompt_user_for_tenant_selection(tenants)
            return TenantSelection(tenant=tenant, node=node)

    def check_for_credentials(self, node: Node) -> Node:
        user_name = node.db_user_name
        db_password = node.db_password

        while not user_name:
            user_name = self._cli.text_input("Enter the DB Username: ")
            if user_name is None:
                raise KeyboardInterrupt
            user_name = user_name.strip()

        while not db_password:
            db_password = self._cli.password_input("Enter the DB Password: ")
            if db_password is None:
                raise KeyboardInterrupt

        return replace(
            node,
            db_user_name=user_name,
            db_password=db_password,
        )
