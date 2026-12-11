import ctypes
import os
import sys
from pathlib import Path

_dll_handles = []
_loaded_dlls = []


def configure_mssql_runtime() -> None:
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return

    base_dir = Path(sys._MEIPASS)

    dll_dir = base_dir / "mssql_python_odbc" / "libs" / "windows" / "x64"

    for directory in (
        base_dir,
        dll_dir,
        dll_dir / "vcredist",
    ):
        if directory.is_dir():
            _dll_handles.append(os.add_dll_directory(str(directory)))

            os.environ["PATH"] = (
                str(directory) + os.pathsep + os.environ.get("PATH", "")
            )

    for name in (
        "msodbcdiag18.dll",
        "msodbcsql18.dll",
        "mssql-auth.dll",
    ):
        dll_path = dll_dir / name

        try:
            _loaded_dlls.append(ctypes.WinDLL(str(dll_path)))
        except OSError as exc:
            print(f"[MSSQL] Failed to load {name}: {exc}")


configure_mssql_runtime()
