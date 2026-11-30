#!/usr/bin/env bash
# ---------------------------------------------------------------------------
#  Instala el acceso "Hojas de fotos" en el menu de aplicaciones de Linux
#  (y, si queres, un icono en el escritorio). No usa sudo: todo va al perfil.
# ---------------------------------------------------------------------------
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAUNCHER="$ROOT/abrir-hojas-de-fotos.sh"
APPS_DIR="$HOME/.local/share/applications"
ENTRY="$APPS_DIR/photo-sheets.desktop"

chmod +x "$LAUNCHER" "$ROOT/hacer-hojas.sh" 2>/dev/null || true

if [ ! -f "$LAUNCHER" ]; then
    echo "No encuentro $LAUNCHER" >&2
    exit 1
fi

mkdir -p "$APPS_DIR"
cat > "$ENTRY" <<EOF
[Desktop Entry]
Type=Application
Name=Hojas de fotos
Name[en]=Photo Sheets
Comment=Varias fotos por pagina a partir de un PDF
Comment[en]=Several photos per page from a PDF
Exec="$LAUNCHER" %f
Path=$ROOT
Icon=x-office-document
Terminal=false
Categories=Graphics;Office;
MimeType=application/pdf;
EOF

chmod +x "$ENTRY"
echo "Listo: $ENTRY"
echo "Ya aparece en el menu de aplicaciones como \"Hojas de fotos\"."

if [ -d "$HOME/Desktop" ] && [ "${1:-}" = "--escritorio" ]; then
    cp "$ENTRY" "$HOME/Desktop/photo-sheets.desktop"
    chmod +x "$HOME/Desktop/photo-sheets.desktop"
    gio set "$HOME/Desktop/photo-sheets.desktop" metadata::trusted true 2>/dev/null || true
    echo "Tambien deje el icono en $HOME/Desktop"
fi

update-desktop-database "$APPS_DIR" 2>/dev/null || true
