"""Where the ``rotations.txt`` for an album lives.

Rotation data belongs to a specific set of photos, so the file lives next to the
input (``<folder of the PDF>/rotations.txt``). Older versions kept a single file
next to the program; that location is still honoured as a fallback so nothing
breaks, and a per-user config folder is the last resort.
"""

from __future__ import annotations

import os

from .system import config_dir

FILENAME = "rotations.txt"


def app_dir() -> str:
    """The folder that holds the program (the checkout or the install root)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def candidates(inputs: list[str]) -> list[str]:
    """Every place we look for rotations, most specific first."""
    found: list[str] = []
    for item in inputs:
        item = item.rstrip("\\/") or item
        folder = item if os.path.isdir(item) else os.path.dirname(os.path.abspath(item))
        path = os.path.join(folder, FILENAME)
        if path not in found:
            found.append(path)
    found.append(os.path.join(app_dir(), FILENAME))          # legacy location
    found.append(os.path.join(config_dir(), FILENAME))       # per-user fallback
    return found


def find_rotations_file(inputs: list[str]) -> str | None:
    """The first rotations file that exists, or None."""
    for path in candidates(inputs):
        if os.path.isfile(path):
            return path
    return None


def default_rotations_file(inputs: list[str]) -> str:
    """Where to write rotations when there is nothing to overwrite yet."""
    existing = find_rotations_file(inputs)
    if existing:
        return existing
    if inputs:
        item = inputs[0].rstrip("\\/") or inputs[0]
        folder = item if os.path.isdir(item) else os.path.dirname(os.path.abspath(item))
        return os.path.join(folder, FILENAME)
    return os.path.join(config_dir(), FILENAME)


def ensure_parent(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
