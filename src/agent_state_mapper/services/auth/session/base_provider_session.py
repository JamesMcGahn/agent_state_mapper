from time import time
import requests
from ....enums import INTRAVERSION
from threading import RLock
from ....models.auth import TokenData


class BaseProviderSession:

    def __init__(self):
        super().__init__()
        self._session_lock = RLock()
        self.cookie_jar = requests.cookies.RequestsCookieJar()
        self._token_data: TokenData | None = None
        self._last_login_attempt: float | None = None

    class Config:
        provider_name = INTRAVERSION.UNKNOWN
        has_token = False
        has_cookies = False
        has_auth_cookies = False
        auth_cookies = set()
        domains = set()
        login_cool_down_secs = 300

    @property
    def last_login_attempt(self) -> float | None:
        return self._last_login_attempt

    @last_login_attempt.setter
    def last_login_attempt(self, time_stamp: float) -> None:
        with self._session_lock:
            self._last_login_attempt = time_stamp

    @property
    def login_cool_down(self) -> int:
        return getattr(self.Config, "login_cool_down_secs", 300)

    @property
    def domains(self) -> set[str]:
        return getattr(self.Config, "domains", set())

    @property
    def has_token(self) -> bool:
        return getattr(self.Config, "has_token", False)

    @property
    def provider_name(self) -> INTRAVERSION:
        return getattr(self.Config, "provider_name", INTRAVERSION.UNKNOWN)

    @property
    def has_auth_cookies(self) -> bool:
        return getattr(self.Config, "has_auth_cookies", False)

    @property
    def has_cookies(self) -> bool:
        return getattr(self.Config, "has_cookies", False)

    @property
    def access_token(self) -> str | None:
        with self._session_lock:
            if self._token_data:
                return self._token_data.access_token
        return None

    @property
    def refresh_token(self) -> str | None:
        with self._session_lock:
            if self._token_data:
                return self._token_data.refresh_token
        return None

    def update_tokens(self, token_data: TokenData | None) -> None:
        with self._session_lock:
            self._token_data = token_data

    def get_tokens(self) -> TokenData | None:
        with self._session_lock:
            return self._token_data

    def update_tokens_if_current(
        self,
        expected: TokenData | None,
        replacement: TokenData | None,
    ) -> bool:
        with self._session_lock:
            if self._token_data is not expected:
                return False

            self._token_data = replacement
            return True

    def _copy_cookie_jar(self, session):
        with self._session_lock:
            for cookie in self.cookie_jar:
                session.cookies.set(
                    cookie.name,
                    cookie.value,
                    domain=cookie.domain,
                    path=cookie.path,
                    secure=cookie.secure,
                    expires=cookie.expires,
                    rest=cookie._rest,
                )
        return session

    def _update_cookie_jar(self, cookies):
        with self._session_lock:
            for cookie in cookies:
                self._delete_cookie_from_jar(cookie)

                self.cookie_jar.set(
                    cookie.name,
                    cookie.value,
                    domain=cookie.domain,
                    path=cookie.path,
                    secure=cookie.secure,
                    expires=cookie.expires,
                    rest=cookie._rest,
                )

    def _is_allowed_domain(self, domain: str | None) -> bool:
        if not domain:
            return False

        if not self.domains:
            return True

        domain = domain.lower().removeprefix(".")

        return any(domain == d or domain.endswith(f".{d}") for d in self.domains)

    def filter_cookies_by_domain(self, cookies: list[dict]) -> list[dict]:
        return [
            cookie
            for cookie in cookies
            if self._is_allowed_domain(cookie.get("domain"))
        ]

    def _delete_cookie_from_jar(self, cookie):
        try:
            self.cookie_jar.clear(
                domain=cookie.domain,
                path=cookie.path,
                name=cookie.name,
            )
        except KeyError:
            pass

    def convert_cookies_to_jar(
        self, cookies: list
    ) -> requests.cookies.RequestsCookieJar:
        jar = requests.cookies.RequestsCookieJar()
        for cookie in cookies:
            jar.set(
                cookie["name"],
                cookie["value"],
                domain=cookie.get("domain"),
                path=cookie.get("path", "/"),
                secure=cookie.get("secure", False),
                expires=None if cookie.get("expires") == -1 else cookie.get("expires"),
                rest={
                    "HttpOnly": cookie.get("httpOnly", False),
                    "SameSite": cookie.get("sameSite"),
                },
            )
        return jar

    def convert_jar_to_cookie_list(self):
        cookies_list = []
        with self._session_lock:
            for c in self.cookie_jar:
                if c.is_expired():
                    continue
                cookie = {
                    "name": c.name,
                    "value": c.value,
                    "domain": c.domain,
                    "path": c.path,
                    "secure": c.secure,
                    "httpOnly": any(
                        key.lower() == "httponly" and value is not False
                        for key, value in c._rest.items()
                    ),
                }
                if same_site := c._rest.get("SameSite"):
                    cookie["sameSite"] = same_site

                if c.expires and c.expires > 0:
                    try:
                        cookie["expires"] = int(c.expires)
                    except TypeError, ValueError:
                        pass
                cookies_list.append(cookie)
            return cookies_list

    def build_session(self):
        session = requests.Session()
        session = self._copy_cookie_jar(session)
        return session

    def update_cookies_from_list(self, cookie_list):
        cookie_list = self.filter_cookies_by_domain(cookie_list)
        jar = self.convert_cookies_to_jar(cookie_list)
        with self._session_lock:
            self.cookie_jar = jar

    def update_cookies_from_res(self, res: requests.Response) -> None:
        cookies = [
            cookie for cookie in res.cookies if self._is_allowed_domain(cookie.domain)
        ]
        self._update_cookie_jar(cookies)

    def get_auth_cookies(self):
        if not self.Config.auth_cookies:
            return []
        with self._session_lock:
            return [
                cookie
                for cookie in self.cookie_jar
                if cookie.name in self.Config.auth_cookies
            ]

    def has_valid_auth_cookies(self):
        auth_cookies = self.get_auth_cookies()
        if not auth_cookies:
            return False

        auth_cookie_names = {cookie.name for cookie in auth_cookies}
        if not self.Config.auth_cookies.issubset(auth_cookie_names):
            return False

        for cookie in auth_cookies:
            if cookie.expires is not None and cookie.expires <= time():
                return False
        return True
