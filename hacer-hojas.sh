#!/usr/bin/env bash
# ---------------------------------------------------------------------------
#  Version sin ventana. Ejemplos:
#      ./hacer-hojas.sh Pictures.pdf
#      ./hacer-hojas.sh Pictures.pdf --cols 3 --rows 2 --landscape
#      ./hacer-hojas.sh ~/fotos --page a4 --margin 0.3
#      ./hacer-hojas.sh Pictures.pdf --rotate @rotations.txt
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

exec "$PY" -m photo_sheets "$@"
