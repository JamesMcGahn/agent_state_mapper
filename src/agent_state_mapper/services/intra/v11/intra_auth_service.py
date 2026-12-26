from __future__ import annotations

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from ....cli import CLI
    from ...auth.session import SessionRegistry
    from ...browser.ports import BrowserPort
    from ....models.auth import IntraLogin
    from ...profiles import ProfileRegistry
    from ....models.profile import LoginSelectors
    from .intra_token_manager import IntraTokenManager
    from .intra_token_service import IntraTokenService
import time

from playwright.sync_api import Error as PlaywrightError, TimeoutError
from ....models.auth import AuthValidationResponse, AuthResult
from ....enums import AUTHSTATUS, INTRAVERSION

from ...auth.base_auth_service import BaseAuthService


class IntraAuthService(BaseAuthService):

    def __init__(
        self,
        cli: CLI,
        session_registry: SessionRegistry,
        profile_registry: ProfileRegistry,
        provider: INTRAVERSION,
        get_login_timeout: Callable[[], int],
        token_manager: IntraTokenManager,
        token_service: IntraTokenService,
    ):
        super().__init__(cli, session_registry, profile_registry, provider)
        self._token_manager = token_manager
        self._token_service = token_service
        self._get_login_timeout = get_login_timeout

    def validate(self, tenant: str) -> AuthValidationResponse:
        session = self.get_session(tenant)
        token_data = session.get_tokens()

        return AuthValidationResponse(
            provider=self._provider,
            cookies_valid=session.has_valid_auth_cookies(),
            token_valid=self._token_manager.is_token_usable(token_data),
        )

    def ensure_auth(
        self, creds: IntraLogin, browser_port: BrowserPort, force_login: bool = True
    ) -> AuthResult:
        if creds.platform_version != INTRAVERSION.V11:
            raise ValueError("Passed credentials must be for V11")

        result = self.validate(creds.tenant)

        if not force_login and result.cookies_valid and result.token_valid:
            self._token_service.start_service(creds.tenant)
            return AuthResult(
                success=True,
                status=AUTHSTATUS.ALREADY_AUTHENTICATED,
                message=f"{creds.tenant} is authenticated.",
            )

        if not force_login and not self.can_attempt_login(creds.tenant):
            self._cli.print_warn("Login cooldown active")
            return AuthResult(
                success=False,
                status=AUTHSTATUS.COOLDOWN,
                message="Login cooldown active",
            )
        profile = self._profile_registry.get_profile(creds.platform_version)
        log_selectors = profile.selectors.login
        return self.login(creds, browser_port, log_selectors)

    def login(
        self, creds: IntraLogin, browser_port: BrowserPort, selectors: LoginSelectors
    ) -> AuthResult:

        result = self._perform_login(creds, browser_port, selectors)
        self.get_session(creds.tenant).last_login_attempt = time.time()

        if result.success:
            self._token_service.start_service(creds.tenant)
        return result

    def _perform_login(
        self, creds: IntraLogin, browser_port: BrowserPort, selectors: LoginSelectors
    ) -> AuthResult:
        if browser_port is None:
            msg = "Browser port is required for V11 login."
            raise ValueError(msg)

        try:
            log_in_timeout = self._get_login_timeout() * 1000
            browser_port.goto(
                f"https://{creds.tenant}.intradiem.com/?loginoverride=manual"
            )

            browser_port.wait_for_page_ready(log_in_timeout)

            payload = browser_port.capture_response_json(
                url_contains="openid-connect/token",
                action=lambda: self._enter_login_info(creds, browser_port, selectors),
                method="POST",
                timeout=log_in_timeout,
            )

            new_token = self._token_manager.build_token_data(creds.tenant, payload)
            if not self._token_manager.is_token_usable(new_token):
                return AuthResult(
                    success=False,
                    status=AUTHSTATUS.UNKNOWN_ERROR,
                    message="Token Failed check. Auth Validation Failed",
                )
            browser_port.wait_for_page_ready(log_in_timeout)
            session = self.get_session(creds.tenant)
            session.update_tokens(new_token)
            msg = "Found Session Token. Login Successful."
            self._cli.print_status(msg)
            return AuthResult(success=True, status=AUTHSTATUS.SUCCESS, message=msg)
        except ValueError as e:
            return AuthResult(
                success=False,
                status=AUTHSTATUS.UNKNOWN_ERROR,
                message=f"Token malformed: {e}",
            )

        except TimeoutError as _:
            msg = "Error during login. Couldnt log in. Login timed out."
            self._cli.print_error(msg)

            error_toast = browser_port.is_visible(selectors.error_container, 3000)
            if error_toast:
                msg = (
                    "Invalid User Credentials, Please check your Username or Password."
                )
                self._cli.print_error(msg)
                return AuthResult(
                    success=False,
                    status=AUTHSTATUS.INVALID_CREDENTIALS,
                    message=msg,
                )
            return AuthResult(
                success=False, status=AUTHSTATUS.BROWSER_ERROR, message=msg
            )

        except PlaywrightError:
            msg = "Error Occurred while logging in. The browser was closed"
            self._cli.print_error(msg)
            return AuthResult(
                success=False, status=AUTHSTATUS.BROWSER_ERROR, message=msg
            )

        except Exception as e:
            self._cli.print_error(f"Error: {str(e)}")

            return AuthResult(
                success=False,
                status=AUTHSTATUS.UNKNOWN_ERROR,
                message="Error Occurred while logging in.",
            )

    def _enter_login_info(
        self, creds: IntraLogin, browser_port: BrowserPort, selectors: LoginSelectors
    ) -> None:
        """
        Enters the username and password into the login fields and clicks the login button.
        """

        browser_port.fill(selectors.user_name_input, creds.user_name)
        browser_port.fill(selectors.password_input, creds.password)
        browser_port.click(selectors.submit_button, timeout=5000)
