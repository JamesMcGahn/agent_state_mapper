from ....enums import INTRAVERSION

from ....services.auth.session.base_provider_session import BaseProviderSession


class IntraProviderSession(BaseProviderSession):

    class Config(BaseProviderSession.Config):
        provider_name = INTRAVERSION.V10
        has_cookies = True
        domains = {"intradiem.com"}
