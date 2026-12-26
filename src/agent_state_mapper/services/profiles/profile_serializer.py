from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...cli import CLI
    from ...models.profile import BrowserProfile

from ...constants import PROFILE_SCHEMA_VERSION
from dataclasses import asdict

from enum import Enum


class ProfileSerializer:

    def __init__(self, cli: CLI):
        self._cli = cli

    def to_schema_dict(self, profile: BrowserProfile) -> dict:
        schema_dict = {
            "schema_version": PROFILE_SCHEMA_VERSION,
            "version": profile.version.value,
            "selectors": self.normalize(asdict(profile.selectors)),
        }
        return schema_dict

    def normalize(self, obj):
        if isinstance(obj, Enum):
            return obj.value

        if isinstance(obj, list):
            return [self.normalize(x) for x in obj]

        if isinstance(obj, dict):
            return {self.normalize(k): self.normalize(v) for k, v in obj.items()}

        return obj
