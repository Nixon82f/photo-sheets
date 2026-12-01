"""Arma los ejecutables con PyInstaller: uno con ventana y uno de consola.

    python packaging/build_binaries.py

Los deja en dist/ con el sufijo del sistema, para que los assets del release no
se pisen entre si:

    photo-sheets-gui-windows.exe    photo-sheets-windows.exe
    photo-sheets-gui-linux          photo-sheets-linux
    photo-sheets-gui-macos          photo-sheets-macos

Requiere:  pip install Pillow pyinstaller
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
BUILD = os.path.join(ROOT, "build")

if sys.platform.startswith("win"):
    SUFFIX = "windows"
    EXT = ".exe"
elif sys.platform == "darwin":
    SUFFIX = "macos"
    EXT = ""
else:
    SUFFIX = "linux"
    EXT = ""

TARGETS = [
    # (script, nombre base, con ventana)
    ("packaging/entry_gui.py", "photo-sheets-gui", True),
    ("packaging/entry_cli.py", "photo-sheets", False),
]


def build(entry: str, name: str, windowed: bool) -> str:
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile",
        "--paths", ROOT,
        "--name", name,
        "--distpath", DIST,
        "--workpath", BUILD,
        "--specpath", BUILD,
    ]
    # --windowed evita la consola negra; en Linux no aplica.
    if windowed and not sys.platform.startswith("linux"):
        cmd.append("--windowed")
    cmd.append(os.path.join(ROOT, entry))

    print("+ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT)

    built = os.path.join(DIST, name + EXT)
    final = os.path.join(DIST, f"{name}-{SUFFIX}{EXT}")
    if os.path.exists(final):
        os.remove(final)
    shutil.move(built, final)
    print(f"  -> {final}", flush=True)
    return final


def main() -> int:
    os.makedirs(DIST, exist_ok=True)
    made = [build(entry, name, windowed) for entry, name, windowed in TARGETS]

    print("\nListo:")
    for path in made:
        size = os.path.getsize(path) / (1024 * 1024)
        print(f"  {os.path.basename(path):32s} {size:5.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
