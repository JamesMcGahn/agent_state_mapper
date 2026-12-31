from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...cli import CLI
    from ...services.lifecycle import EnvironmentService
    from ...prompts import Prompts
    from ...services.browser import BrowserSessionFactory
    from ...services.browser.ports import BrowserPort
    from ...services.auth import BrowserAuthService
    from ...services.navigation.v10 import ProviderNavigator
    from ...services.provider_capture.v10 import ProviderCaptureService
    from ...services.file import BinaryFileService
    from ...models.tenant import Tenant
    from ...models.provider import Provider
    from ...models.auth import IntraLogin
    from ...services.browser import PlaywrightSessionManager

from playwright.sync_api import Error as PlaywrightError

from pathlib import Path
from datetime import datetime

from ...models.provider_capture import ProviderCapture
from ...enums import INTRAVERSION
from ...services.file import FileUtil


class ProviderCaptureFlow:

    def __init__(
        self,
        cli: CLI,
        prompts: Prompts,
        environment_service: EnvironmentService,
        browser_session_factory: BrowserSessionFactory,
        browser_auth_service: BrowserAuthService,
        provider_navigator: ProviderNavigator,
        provider_capture_service: ProviderCaptureService,
        binary_file_service: BinaryFileService,
    ):
        self._cli = cli
        self._prompts = prompts
        self._environment_service = environment_service
        self._browser_session_factory = browser_session_factory
        self._browser_auth_service = browser_auth_service
        self._provider_navigator = provider_navigator
        self._provider_capture_service = provider_capture_service
        self._binary_file_service = binary_file_service

    def execute(
        self, tenant: Tenant, providers: list[Provider], captured_at: datetime | None
    ) -> list[ProviderCapture] | None:
        if captured_at is None:
            captured_at = datetime.now()

        if not self._environment_service.is_local_session():
            environment = self._environment_service.get_environment()
            msg = f"Please run Provider Capture from your local machine. Currently on: {environment}"
            self._cli.print_error(msg)
            return

        if not providers:
            raise ValueError("Providers are empty")

        providers = self._prompts.prompt_for_provider_selection(
            providers, show_details=True
        )
        if providers is None:
            raise KeyboardInterrupt

        if not providers:
            self._cli.print_warn("No providers selected.")
            return

        credentials = self._prompts.prompt_user_username_password(
            tenant, INTRAVERSION.V10
        )

        session_manager = self._browser_session_factory.create_session(
            provider=credentials.platform_version,
            tenant=credentials.tenant,
        )

        with session_manager as session:
            browser_port = session.browser_adapter
            if not self._initialize_browser(credentials, browser_port, session_manager):
                return

            output_dir = self._binary_file_service.get_output_directory(
                tenant=tenant,
                captured_at=captured_at,
                prefix="provider_capture",
            )

            return self._capture_providers(
                tenant.name,
                browser_port=browser_port,
                providers=providers,
                output_dir=output_dir,
            )

    def _initialize_browser(
        self,
        credentials: IntraLogin,
        browser_port: BrowserPort,
        session_manager: PlaywrightSessionManager,
    ) -> bool:
        try:
            if self._is_browser_closed(browser_port):
                return False
            auth_result = self._browser_auth_service.ensure_auth(
                creds=credentials,
                browser_port=browser_port,
                session_manager=session_manager,
            )
            if self._is_browser_closed(browser_port):
                return False

            if not auth_result.success:
                self._cli.print_error(f"{auth_result.message}")
                return False

            self._provider_navigator.navigate_to_providers(
                credentials.tenant, browser_port
            )
            if self._is_browser_closed(browser_port):
                return False

            return True
        except PlaywrightError as e:
            if not self._is_browser_closed(browser_port):
                self._cli.print_error(
                    f"Browser initialization failed ({type(e).__name__})."
                )
            return False

    def _is_browser_closed(self, browser_port: BrowserPort) -> bool:
        if browser_port.is_closed():
            self._cli.print_warn("Browser closed. Stopping provider capture.")
            return True
        return False

    def _capture_providers(
        self,
        tenant: str,
        browser_port: BrowserPort,
        providers: list[Provider],
        output_dir: Path,
    ) -> list[ProviderCapture]:
        provider_captures: list[ProviderCapture] = []
        for idx, provider in enumerate(providers, start=1):
            if self._is_browser_closed(browser_port):
                break
            self._cli.print_status(
                f"[{idx}/{len(providers)}] Capturing {provider.provider_category} - {provider.name}"
            )
            provider_dir = (
                output_dir
                / "screenshots"
                / provider.provider_category.value
                / FileUtil.sanitize_filename(provider.name)
            )
            result = self._provider_capture_service.capture(
                browser_port, provider, provider_dir
            )
            provider_captures.append(result.capture)
            if result.browser_closed:
                self._cli.print_warn("Browser closed. Stopping provider capture.")
                break
            if result.browser_recovery_required and idx < len(providers):
                self._cli.print_warn("Attempting to recover the Providers page.")
                try:
                    self._provider_navigator.recover_provider_page(tenant, browser_port)
                except PlaywrightError as exc:
                    self._cli.print_error(
                        f"Browser recovery failed ({type(exc).__name__}). Stopping provider capture."
                    )
                    break
        return provider_captures
