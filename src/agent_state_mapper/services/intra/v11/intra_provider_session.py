from ....enums import INTRAVERSION

from ....services.auth.session.base_provider_session import BaseProviderSession


class IntraProviderSession(BaseProviderSession):

    class Config(BaseProviderSession.Config):
        provider_name = INTRAVERSION.V11
        has_token = True
        has_cookies = True
        has_auth_cookies = True
        auth_cookies = {"KEYCLOAK_SESSION", "KEYCLOAK_SESSION_LEGACY"}
        domains = {"intradiem.com"}
