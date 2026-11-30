#!/usr/bin/env bash
# ---------------------------------------------------------------------------
#  Abre la ventana de "Hojas de fotos".
#  Tambien podes pasarle un PDF y se abre ya cargado:
#      ./abrir-hojas-de-fotos.sh ~/fotos/Pictures.pdf
#
#  En Debian/Ubuntu, si tkinter no esta:  sudo apt install python3-tk
#  Si tenes varias versiones de Python:   PHOTOSHEETS_PYTHON=python3.12 ./abrir-hojas-de-fotos.sh
# ---------------------------------------------------------------------------
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

PY="${PHOTOSHEETS_PYTHON:-python3}"

if ! command -v "$PY" >/dev/null 2>&1; then
    echo "No se encontro $PY. Instala Python 3 y volve a intentar." >&2
    exit 1
fi

if ! "$PY" -c "import PIL" >/dev/null 2>&1; then
    echo "Falta Pillow. Instalalo con:" >&2
    echo "    $PY -m pip install Pillow" >&2
    exit 1
fi

if ! "$PY" -c "import tkinter" >/dev/null 2>&1; then
    echo "Falta tkinter (la ventana). En Debian/Ubuntu:" >&2
    echo "    sudo apt install python3-tk" >&2
    exit 1
fi

if [ -z "${DISPLAY:-}" ] && [ -z "${WAYLAND_DISPLAY:-}" ]; then
    echo "No hay entorno grafico (DISPLAY/WAYLAND_DISPLAY vacios)." >&2
    echo "Usa la version sin ventana:  ./hacer-hojas.sh archivo.pdf" >&2
    exit 1
fi

exec "$PY" -m photo_sheets.gui "$@"
