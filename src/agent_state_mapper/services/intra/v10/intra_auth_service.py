from __future__ import annotations

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from ...auth.session.session_registry import SessionRegistry
    from ....enums import INTRAVERSION
    from ....cli import CLI
    from ...browser.ports import BrowserPort
    from ....models.auth import IntraLogin
    from ...profiles import ProfileRegistry
    from ....models.profile import LoginSelectors

import time

from playwright.sync_api import (
    Error as PlaywrightError,
    TimeoutError as PlaywrightTimeoutError,
)

from ...auth.base_auth_service import BaseAuthService
from ....enums import AUTHSTATUS
from ....models.auth import AuthResult, AuthValidationResponse


class IntraAuthService(BaseAuthService):

    def __init__(
        self,
        cli: CLI,
        session_registry: SessionRegistry,
        profile_registry: ProfileRegistry,
        provider: INTRAVERSION,
        get_login_timeout: Callable[[], int],
    ):
        super().__init__(cli, session_registry, profile_registry, provider)
        self._get_login_timeout = get_login_timeout

    def validate(self, tenant: str) -> AuthValidationResponse:
        self._cli.print_info("Validating auth session credentials...")
        session = self.get_session(tenant)
        has_valid_cookies = session.has_valid_auth_cookies()

        return AuthValidationResponse(
            provider=self._provider,
            cookies_valid=has_valid_cookies,
            token_valid=False,
        )

    def ensure_auth(
        self, creds: IntraLogin, browser_port: BrowserPort, force_login=True
    ) -> AuthResult:

        result = self.validate(creds.tenant)
        if not force_login and result.cookies_valid:
            return AuthResult(
                success=True,
                status=AUTHSTATUS.ALREADY_AUTHENTICATED,
                message=f"{self._provider} is authenticated.",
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
        self,
        creds: IntraLogin,
        browser_port: BrowserPort,
        selectors: LoginSelectors,
    ) -> AuthResult:
        result = self._perform_login(creds, browser_port, selectors)
        self.get_session(creds.tenant).last_login_attempt = time.time()

        return result

    def _perform_login(
        self,
        creds: IntraLogin,
        browser_port: BrowserPort,
        selectors: LoginSelectors,
    ) -> AuthResult:
        login_timeout = self._get_login_timeout() * 1000
        try:
            browser_port.goto(
                f"https://{creds.tenant}.intradiem.com/?loginoverride=manual"
            )
            browser_port.wait_for_page_ready(timeout=login_timeout)
            self._enter_login_info(creds, browser_port, selectors)
            browser_port.wait_for_page_ready(timeout=login_timeout)
            return self._wait_for_success(browser_port, selectors)
        except PlaywrightTimeoutError as e:
            msg = f"Error Occurred while logging in. {e}"
            self._cli.print_error(msg)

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

        alert = browser_port.click_and_accept_alert_if_appears(
            selectors.submit_button, timeout=5000
        )
        if alert:
            self._cli.print_info(
                "Session open elsewhere alert was present. Accepted alert to proceed with this session.",
            )
        else:
            self._cli.print_info("No session alert was present.")

    def _wait_for_success(
        self, browser_port: BrowserPort, selectors: LoginSelectors
    ) -> AuthResult:
        """
        Waits for the login success by checking for any error messages.
        """

        error_toast = browser_port.is_visible(selectors.error_container, 3000)
        duplicate_session = browser_port.is_visible(selectors.logged_out_session, 3000)
        if error_toast:
            msg = "Error during login. Couldnt log in."
            self._cli.print_error(msg)
            return AuthResult(
                success=False, status=AUTHSTATUS.INVALID_CREDENTIALS, message=msg
            )
        if duplicate_session:
            msg = "You have logged out or have been logged out due to logging in from another session."
            self._cli.print_error(msg)
            return AuthResult(
                success=False, status=AUTHSTATUS.DUPLICATE_SESSION, message=msg
            )

        self._cli.print_info("Login error toast not found. Verifying page loaded.")
        main_page_content = browser_port.is_visible(selectors.main_page_container, 5000)
        if main_page_content:
            msg = "Found main content on page. Login Successful."
            self._cli.print_info(msg)
            return AuthResult(success=True, status=AUTHSTATUS.SUCCESS, message=msg)
        else:
            msg = "Failure to find main content on page. Login Error."
            self._cli.print_error(msg)
            return AuthResult(
                success=False, status=AUTHSTATUS.BROWSER_ERROR, message=msg
            )
