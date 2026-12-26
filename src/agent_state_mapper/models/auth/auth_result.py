from dataclasses import dataclass
from ...enums import AUTHSTATUS


@dataclass
class AuthResult:
    success: bool
    status: AUTHSTATUS
    message: str = ""
