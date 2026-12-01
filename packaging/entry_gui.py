"""Punto de entrada del ejecutable con ventana (lo usa PyInstaller)."""

import sys

from photo_sheets.gui import main

if __name__ == "__main__":
    sys.exit(main())
