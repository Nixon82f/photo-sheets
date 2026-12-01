"""Punto de entrada del ejecutable de consola (lo usa PyInstaller)."""

import sys

from photo_sheets.cli import main

if __name__ == "__main__":
    sys.exit(main())
