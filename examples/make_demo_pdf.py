"""Genera un PDF de ejemplo, sin fotos personales, para probar la herramienta.

    python examples/make_demo_pdf.py            -> examples/demo-fotos.pdf
    python examples/make_demo_pdf.py 12 salida.pdf

Cada pagina es una "foto" vertical de 4x5.5 pulgadas con un numero grande, asi
se ve enseguida el orden y los giros.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw  # noqa: E402

W, H = 800, 1100  # 4 x 5.5 pulgadas a 200 dpi

PALETTE = [
    ((232, 244, 255), (120, 170, 220)),
    ((255, 240, 232), (220, 150, 110)),
    ((236, 250, 238), (110, 180, 130)),
    ((250, 236, 250), (180, 120, 200)),
    ((255, 250, 224), (215, 185, 90)),
    ((238, 238, 245), (130, 130, 170)),
]


def make_card(index: int, total: int) -> Image.Image:
    top, bottom = PALETTE[(index - 1) % len(PALETTE)]
    card = Image.new("RGB", (W, H), top)
    draw = ImageDraw.Draw(card)

    # degradado vertical suave
    for y in range(H):
        t = y / max(1, H - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (W, y)], fill=color)

    # marco interior
    draw.rectangle([24, 24, W - 24, H - 24], outline=(255, 255, 255), width=6)

    # numero grande
    draw.text((W // 2, H // 2 - 40), str(index), fill=(255, 255, 255),
              anchor="mm", font=_font(220))
    draw.text((W // 2, H // 2 + 110), f"foto {index} de {total}", fill=(255, 255, 255),
              anchor="mm", font=_font(46))

    # marcas de orientacion para notar los giros
    draw.text((W // 2, 100), "ARRIBA", fill=(255, 255, 255), anchor="mm", font=_font(40))
    draw.text((40, H - 60), "demo", fill=(255, 255, 255), anchor="lm", font=_font(36))
    return card


def _font(size: int):
    """Una fuente decente sin depender de tkinter (esto corre tambien sin pantalla)."""
    from PIL import ImageFont
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf",
                 "Helvetica-Bold.ttf", "LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size)  # Pillow >= 10: fuente escalable
    except Exception:
        return ImageFont.load_default()


def main(argv: list[str]) -> int:
    count = int(argv[1]) if len(argv) > 1 else 8
    out = argv[2] if len(argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "demo-fotos.pdf")
    cards = [make_card(i, count) for i in range(1, count + 1)]
    cards[0].save(out, "PDF", resolution=200, save_all=True,
                  append_images=cards[1:], quality=90)
    print(f"Escrito {out}  ({count} paginas)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
