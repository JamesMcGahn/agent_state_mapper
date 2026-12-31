from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent_state_mapper.cli import CLI
    from ...models.tenant import Tenant


from pathlib import Path


from .util import FileUtil
from datetime import datetime
from shutil import copyfile


class BaseFile:
    def __init__(self, cli: CLI):
        self._cli = cli

    def write(self):
        raise NotImplementedError(
            f"{self.__class__.__name__}: has not implemented write method"
        )

    def read(self):
        raise NotImplementedError(
            f"{self.__class__.__name__}: has not implemented write method"
        )

    def get_output_path(
        self,
        output_path: str | Path | None = None,
        file_name: str = "",
        file_ext: str = ".xlsx",
        tenant: Tenant | None = None,
    ) -> Path:
        if output_path is not None:
            return Path(output_path)
        now = datetime.now()
        timestamp_str = now.strftime("%Y%m%d-%H%M%S-%f")

        if tenant is not None:
            return (
                FileUtil.get_app_directory()
                / "reports"
                / FileUtil.sanitize_filename(tenant.name)
                / f"report_{file_name}_{timestamp_str}{file_ext}"
            )

        return (
            FileUtil.get_app_directory()
            / "reports"
            / timestamp_str
            / f"report_{file_name}_{timestamp_str}{file_ext}"
        )

    def get_output_directory(
        self, tenant: Tenant, captured_at: datetime, prefix: str
    ) -> Path:
        timestamp_str = captured_at.strftime("%Y%m%d-%H%M%S-%f")
        return (
            FileUtil.get_app_directory()
            / "reports"
            / FileUtil.sanitize_filename(tenant.name)
            / f"{prefix}_{timestamp_str}"
        )

    def copy(self, source: Path, destination: Path) -> Path:
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            copyfile(source, destination)
        except OSError:
            self._cli.print_error(f"Could not copy {source} to {destination}")
            raise

        self._cli.print_status(f"File Successfully saved {destination}")
        return destination
