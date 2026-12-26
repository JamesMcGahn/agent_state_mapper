from dataclasses import dataclass
from ...enums import INTRAVERSION


@dataclass
class AuthValidationResponse:
    provider: INTRAVERSION
    cookies_valid: bool = False
    token_valid: bool = False
