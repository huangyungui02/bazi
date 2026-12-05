"""Print the user's archive directory without creating it."""

import os
import sys
from pathlib import Path


def archive_directory():
    if sys.platform == "win32":
        configured = Path(os.environ.get("LOCALAPPDATA", ""))
        base = configured if configured.is_absolute() else Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        configured = Path(os.environ.get("XDG_DATA_HOME", ""))
        base = configured if configured.is_absolute() else Path.home() / ".local" / "share"
    return base / "bazi"


if __name__ == "__main__":
    print(archive_directory())
