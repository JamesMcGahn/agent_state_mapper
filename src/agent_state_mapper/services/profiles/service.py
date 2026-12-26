from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...cli import CLI
    from .profile_registry import ProfileRegistry
    from .profile_serializer import ProfileSerializer
    from .profile_builder import ProfileBuilder
    from .profile_config import ProfileConfig
    from ..file import JSONFileService

from datetime import datetime
from ...enums import INTRAVERSION
from ...errors import ConfigError


class ProfileService:

    def __init__(
        self,
        cli: CLI,
        profile_config: ProfileConfig,
        profile_registry: ProfileRegistry,
        profile_serializer: ProfileSerializer,
        profile_builder: ProfileBuilder,
        json_file_service: JSONFileService,
    ):
        self._cli = cli
        self._profile_registry = profile_registry
        self._profile_serializer = profile_serializer
        self._profile_builder = profile_builder
        self._json_file_service = json_file_service
        self._profile_config = profile_config

    def load_profile(self, version: INTRAVERSION):
        path = self._profile_config.get_profile_path(version)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        problem_path = path.with_name(f"problem_{timestamp}_{path.name}")

        if not path.is_file():
            self._profile_registry.set_profile_to_default(version)
            self.save_profile(version)
            return

        try:
            raw_json = self._json_file_service.read(path)
            self._profile_config.validate_raw_profile_version(version, raw_json)
            profile = self._profile_builder.build_profile(raw_json)
            self._profile_registry.set_profile(profile)
        except ConfigError, ValueError, UnicodeDecodeError:
            self._cli.print_warn("Error Loading profile, reverting to default profile.")
            self._profile_registry.set_profile_to_default(version)
            if path.is_file():
                path.rename(problem_path)

    def save_profile(self, version: INTRAVERSION):
        profile_json = self._profile_serializer.to_schema_dict(
            self._profile_registry.get_profile(version)
        )
        path = self._profile_config.get_profile_path(version)

        self._json_file_service.write(profile_json, path)

    def load_profiles(self) -> None:
        self.load_profile(INTRAVERSION.V10)
        self.load_profile(INTRAVERSION.V11)

    def save_profiles(self) -> None:
        self.save_profile(INTRAVERSION.V10)
        self.save_profile(INTRAVERSION.V11)

    def pre_check(self) -> None:
        self.load_profiles()
