from dataclasses import dataclass, field


@dataclass(frozen=True)
class TokenData:
    tenant: str
    refresh_token: str = field(repr=False)
    access_token: str = field(repr=False)
    access_expires_at: float | None
    refresh_expires_at: float | None
