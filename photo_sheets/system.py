"""Per-platform helpers so the same code runs on Windows, macOS and Linux."""

from __future__ import annotations

import os
import subprocess
import sys


def is_windows() -> bool:
    return os.name == "nt"


def is_macos() -> bool:
    return sys.platform == "darwin"


def open_path(path: str) -> bool:
    """Open a file or folder with the desktop's default handler."""
    try:
        if is_windows():
            os.startfile(path)  # type: ignore[attr-defined]
        elif is_macos():
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except Exception:
        return False


def ui_font(root=None, size: int = 10, bold: bool = False) -> tuple:
    """Pick a UI font that actually exists on this system."""
    family = None
    try:
        from tkinter import font as tkfont
        available = set(tkfont.families(root))
        for candidate in (
            "Segoe UI",          # Windows
            "Inter",
            "Ubuntu",            # Ubuntu
            "Noto Sans",         # most Linux distros
            "DejaVu Sans",       # ships with X / most Linux
            "Cantarell",         # GNOME
            "Helvetica Neue",    # macOS
            "Helvetica",
            "Arial",
        ):
            if candidate in available:
                family = candidate
                break
    except Exception:
        family = None
    if family is None:
        family = "TkDefaultFont"
    return (family, size, "bold") if bold else (family, size)


def config_dir() -> str:
    """Where to keep per-user settings, following each OS convention."""
    if is_windows():
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif is_macos():
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
            os.path.expanduser("~"), ".config")
    return os.path.join(base, "photo-sheets")
