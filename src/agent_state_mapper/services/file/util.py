import sys
from pathlib import Path
import os
import platform


class FileUtil:
    @staticmethod
    def get_app_directory() -> Path:
        if getattr(sys, "frozen", False):

            return Path(sys.executable).resolve().parent

        return Path.cwd()

    @staticmethod
    def create_folder_in_app_data(folder_name: str) -> Path:
        app_name = "v11_tools"

        system = platform.system()
        if system == "Darwin":
            base = Path("~/Library/Application Support").expanduser()
        elif system == "Windows":
            base = Path(os.environ["LOCALAPPDATA"])
        else:
            base = Path("~/.local/share").expanduser()

        cache_dir = base / app_name / folder_name
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir
