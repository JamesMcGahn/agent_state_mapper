from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent_state_mapper.cli import CLI


from pathlib import Path

from .base_file import BaseFile


class BinaryFileService(BaseFile):
    def __init__(self, cli: CLI):
        super().__init__(cli)

    def write(
        self, data: bytes, output_path: str | Path, print_error: bool = True
    ) -> Path:
        try:
            file_path = Path(output_path)
            output_path = self.get_output_path(file_path, file_ext=file_path.suffix)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(data)
            message = f"File Successfully saved {output_path}"
            self._cli.print_status(message)
            return output_path
        except OSError:
            if print_error:
                message = f"Could not save the file {output_path}"
                self._cli.print_error(message)
            raise

        except Exception:
            if print_error:
                message = f"Unexpected error saving the file {output_path}"
                self._cli.print_error(message)
            raise
