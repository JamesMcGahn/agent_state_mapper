from dataclasses import dataclass

from .login_selectors import LoginSelectors
from .provider_instance_selectors import ProviderInstanceSelectors
from .providers_selectors import ProviderSelectors


@dataclass(frozen=True)
class ExecutorSelectors:
    login: LoginSelectors
    providers: ProviderSelectors
    provider_instance: ProviderInstanceSelectors
