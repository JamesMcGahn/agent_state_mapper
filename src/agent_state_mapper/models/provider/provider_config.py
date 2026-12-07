from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .provider import Provider

from dataclasses import dataclass


@dataclass
class ProviderConfiguration:
    provider: Provider
    config: dict[str, Any]
