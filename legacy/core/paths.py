"""Filesystem locations that work both in development and frozen builds.

Plugin directory rules:
  * macOS, packaged (.app):  ~/Library/Application Support/AutoTyper/plugins
  * Windows, packaged .exe: ./plugins next to AutoTyper.exe (falls back to
    %APPDATA%/AutoTyper/plugins when the executable folder is read-only)
  * Development:            <project root>/plugins

Application data (settings + plugin enabled state) always lives in the user's
app-data folder so it survives rebuilds and moving the executable.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .config import APP_NAME


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / APP_NAME
    elif sys.platform.startswith("win"):
        roaming = os.environ.get("APPDATA")
        base = (Path(roaming) if roaming else Path.home() / "AppData" / "Roaming") / APP_NAME
    else:
        xdg = os.environ.get("XDG_DATA_HOME")
        base = (Path(xdg) if xdg else Path.home() / ".local" / "share") / APP_NAME
    return base


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def resource_path(relative: str) -> Path:
    """Return the path to a bundled asset in both dev and PyInstaller builds."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidate = Path(meipass) / relative
            if candidate.exists():
                return candidate
        return Path(sys.executable).resolve().parent / relative
    return project_root() / relative


def _ensure_writable_dir(path: Path) -> bool:
    """Create *path* if needed and prove we can write a file into it."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / f".write-test-{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def plugins_dir() -> Path:
    """Return the user-editable plugin folder for this build."""
    if not is_frozen():
        return project_root() / "plugins"

    if sys.platform == "darwin":
        return app_data_dir() / "plugins"

    exe_adjacent = Path(sys.executable).resolve().parent / "plugins"
    if _ensure_writable_dir(exe_adjacent):
        return exe_adjacent
    fallback = app_data_dir() / "plugins"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def settings_file() -> Path:
    return app_data_dir() / "settings.ini"


def plugin_state_file() -> Path:
    return app_data_dir() / "plugins_state.json"
