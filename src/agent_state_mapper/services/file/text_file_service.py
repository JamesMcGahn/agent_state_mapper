from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agent_state_mapper.cli import CLI


from pathlib import Path
from .base_file import BaseFile


class TextFileService(BaseFile):

    def __init__(self, cli: CLI):
        super().__init__(cli)

    def write(self, data: str, output_path: str | Path) -> Path:

        try:
            output_path = self.get_output_path(output_path, file_ext=".txt")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(data, encoding="utf-8")
            self._cli.print_status(f"File Successfully saved {output_path}")
            return output_path
        except OSError:
            message = f"Could not save the file {output_path}"
            self._cli.print_error(message)
            raise

        except Exception:
            message = f"Unexpected error saving the file {output_path}"
            self._cli.print_error(message)
            raise
