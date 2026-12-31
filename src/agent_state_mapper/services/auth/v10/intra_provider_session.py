from ....enums import INTRAVERSION

# Import needs to be direct import to avoid circular import
from ..session.base_provider_session import BaseProviderSession


class IntraProviderSession(BaseProviderSession):

    class Config(BaseProviderSession.Config):
        provider_name = INTRAVERSION.V10
        has_cookies = True
        domains = {"intradiem.com"}
