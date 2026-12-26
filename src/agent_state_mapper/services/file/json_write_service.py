from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from agent_state_mapper.cli import CLI


from pathlib import Path
import json

from .base_file import BaseFile


class JSONFileService(BaseFile):

    def __init__(self, cli: CLI):
        super().__init__(cli)

    def write(self, data: dict[str, Any] | list[Any], output_path: str | Path) -> Path:

        try:
            output_path = self.get_output_path(output_path, file_ext=".json")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with output_path.open("w", encoding="utf-8") as file:
                json.dump(data, file, indent=4)
            message = f"File Successfully saved {output_path}"
            self._cli.print_status(message)
            return output_path
        except OSError:
            message = f"Could not save the file {output_path}"
            self._cli.print_error(message)
            raise

        except Exception:
            message = f"Unexpected error saving the file {output_path}"
            self._cli.print_error(message)
            raise

    def read(self, file_path: str | Path) -> dict[str, Any] | list[Any]:
        path = Path(file_path)

        try:
            with path.open("r", encoding="utf-8") as file:
                data = json.load(file)
            message = f"File Successfully loaded {path}"
            self._cli.print_status(message)
            return data

        except json.JSONDecodeError:
            message = f"JSON error in the file {path}"
            self._cli.print_error(message)
            raise

        except OSError:
            message = f"Could not read the file {path}"
            self._cli.print_error(message)
            raise

        except Exception:
            message = f"Unexpected error reading the file {path}"
            self._cli.print_error(message)
            raise
