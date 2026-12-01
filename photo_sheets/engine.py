#!/usr/bin/env python3
r"""
engine.py - put N photos on one printable page.

Takes a PDF whose pages are one-photo-each (e.g. a phone scan of loose photos)
or a folder of image files, and lays the photos out N-up on print sheets.
Defaults to 6-up (2 columns x 3 rows) on US Letter portrait.

The photos are pulled straight out of the PDF as the original embedded JPEGs,
so there is no re-scanning and no resampling loss beyond the layout itself.

Only dependency: Pillow  (pip install Pillow)
No PDF library is used: extraction, filters and predictors are implemented here.

This module holds the pure logic (no argparse, no tkinter). The command line
lives in cli.py and the window in gui.py.
"""

from __future__ import annotations

import base64
import io
import os
import re
import sys
import zlib

try:
    from PIL import Image, ImageDraw, ImageOps
except ImportError:  # pragma: no cover
    sys.exit("This tool needs Pillow.  Install it with:  pip install Pillow")

IMAGE_EXTS = {".jpg", ".jpeg", ".jpe", ".png", ".tif", ".tiff", ".bmp",
              ".webp", ".gif", ".heic", ".heif"}

# Los iPhone guardan en HEIC: si pillow-heif esta instalado, Pillow lo entiende.
HEIF_OK = False
try:  # pragma: no cover - depende de un extra opcional
    import pillow_heif

    pillow_heif.register_heif_opener()
    HEIF_OK = True
except Exception:
    pass

# inches, portrait orientation
PAGE_SIZES = {
    "letter": (8.5, 11.0),
    "legal": (8.5, 14.0),
    "tabloid": (11.0, 17.0),
    "ledger": (11.0, 17.0),
    "a3": (8.27, 11.69),
    "a4": (8.27, 11.69),
    "a5": (5.83, 8.27),
    "a6": (4.13, 5.83),
    "4x6": (4.0, 6.0),
    "5x7": (5.0, 7.0),
}


def natural_key(name: str):
    """Ordena como una persona: foto2 antes que foto10."""
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", name)]


# --------------------------------------------------------------------------
# Minimal, dependency-free PDF reader: just enough to recover embedded images
# --------------------------------------------------------------------------

_OBJ_RE = re.compile(rb"(?m)^[ \t]*(\d+)[ \t]+(\d+)[ \t]+obj\b")


def _parse_objects(data: bytes) -> dict[int, bytes]:
    """Map object number -> the raw bytes of that object body."""
    hits = [(int(m.group(1)), m.end()) for m in _OBJ_RE.finditer(data)]
    objs: dict[int, bytes] = {}
    for i, (num, end) in enumerate(hits):
        stop = hits[i + 1][1] if i + 1 < len(hits) else len(data)
        objs[num] = data[end:stop]
    return objs


def _balanced(seg: bytes, start: int) -> bytes:
    """Bytes between the '<<' at `start` and its matching '>>'."""
    depth = 0
    i = start
    while i < len(seg) - 1:
        pair = seg[i:i + 2]
        if pair == b"<<":
            depth += 1
            i += 2
        elif pair == b">>":
            depth -= 1
            i += 2
            if depth == 0:
                return seg[start + 2:i - 2]
        else:
            i += 1
    return seg[start + 2:]


def _content(objs: dict[int, bytes], seg: bytes, key: bytes) -> bytes:
    """Contents of /Key, following one indirect reference if needed."""
    m = re.search(rb"/" + key + rb"\s*<<", seg)
    if m:
        return _balanced(seg, m.end() - 2)
    m = re.search(rb"/" + key + rb"\s+(\d+)\s+\d+\s+R", seg)
    if m:
        return objs.get(int(m.group(1)), b"")
    return b""


def _page_ids(objs: dict[int, bytes]) -> list[int]:
    """Leaf page object numbers, in document order."""
    root = None
    for num, seg in objs.items():
        if re.search(rb"/Type\s*/Pages", seg) and re.search(rb"/Kids\s*\[", seg):
            root = num
            break

    def walk(num: int, depth: int = 0) -> list[int]:
        seg = objs.get(num, b"")
        if depth < 24 and re.search(rb"/Type\s*/Pages", seg):
            m = re.search(rb"/Kids\s*\[(.*?)\]", seg, re.S)
            if m:
                kids = [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", m.group(1))]
                out: list[int] = []
                for k in kids:
                    out.extend(walk(k, depth + 1))
                return out
        return [num]

    if root is not None:
        pages = walk(root)
        if pages:
            return pages
    # Fallback: file order of page objects.
    return [n for n, s in sorted(objs.items()) if re.search(rb"/Type\s*/Page[^s]", s)]


def _inherited(objs: dict[int, bytes], pnum: int, key: bytes) -> bytes:
    """Look /Key up on the page, then up the /Parent chain (PDF inheritance)."""
    seen: set[int] = set()
    cur: int | None = pnum
    while cur is not None and cur not in seen:
        seen.add(cur)
        seg = objs.get(cur, b"")
        found = _content(objs, seg, key)
        if found:
            return found
        m = re.search(rb"/Parent\s+(\d+)\s+\d+\s+R", seg)
        cur = int(m.group(1)) if m else None
    return b""


def _stream(objs: dict[int, bytes], seg: bytes) -> bytes | None:
    i = seg.find(b"stream")
    if i < 0:
        return None
    j = i + 6
    if seg[j:j + 2] == b"\r\n":
        j += 2
    elif seg[j:j + 1] in (b"\r", b"\n"):
        j += 1
    e = seg.rfind(b"endstream")
    if e < 0 or e < j:
        e = len(seg)
    buf = seg[j:e]

    # /Length may be indirect; trust it so trailing padding is dropped.
    m = re.search(rb"/Length\s+(\d+)\s*>>", seg)
    length = int(m.group(1)) if m else None
    if length is None:
        m = re.search(rb"/Length\s+(\d+)\s+\d+\s+R", seg)
        if m:
            numseg = objs.get(int(m.group(1)), b"")
            lm = re.search(rb"(\d+)", numseg)
            if lm:
                length = int(lm.group(1))
    if length is not None and 0 <= length <= len(buf):
        return buf[:length]
    return buf


def _filters(seg: bytes) -> list[str]:
    m = re.search(rb"/Filter\s*\[(.*?)\]", seg, re.S)
    if m:
        return [f.decode("latin-1") for f in re.findall(rb"/(\w+)", m.group(1))]
    m = re.search(rb"/Filter\s*/(\w+)", seg)
    return [m.group(1).decode("latin-1")] if m else []


def _int_key(seg: bytes, key: bytes, default: int | None = None) -> int | None:
    m = re.search(rb"/" + key + rb"\s+(\d+)", seg)
    return int(m.group(1)) if m else default


def _colors(seg: bytes) -> int:
    m = re.search(rb"/ColorSpace\s*/(\w+)", seg)
    if not m:
        return 3
    name = m.group(1)
    if name in (b"DeviceGray", b"CalGray", b"G"):
        return 1
    if name == b"DeviceCMYK":
        return 4
    return 3


def _unpredict(buf: bytes, parms: bytes, colors: int, columns: int, bpc: int) -> bytes:
    """Undo a PNG/TIFF predictor (best effort; rarely needed for photos)."""
    pred = 1
    m = re.search(rb"/Predictor\s+(\d+)", parms)
    if m:
        pred = int(m.group(1))
    if pred <= 1:
        return buf
    if pred == 2:  # TIFF predictor, 8 bit only
        out = bytearray(buf)
        bpp = max(1, colors * bpc // 8)
        for i in range(bpp, len(out)):
            out[i] = (out[i] + out[i - bpp]) & 0xFF
        return bytes(out)

    bpp = max(1, (colors * bpc + 7) // 8)
    row_len = (colors * bpc * columns + 7) // 8
    out = bytearray()
    prev = bytearray(row_len)
    pos = 0
    while pos + 1 + row_len <= len(buf):
        ft = buf[pos]
        row = bytearray(buf[pos + 1:pos + 1 + row_len])
        pos += 1 + row_len
        if ft == 1:
            for i in range(bpp, row_len):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ft == 2:
            for i in range(row_len):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ft == 3:
            for i in range(row_len):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ft == 4:
            for i in range(row_len):
                a = row[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 0xFF
        out += row
        prev = row
    return bytes(out)


def _image_from_object(objs: dict[int, bytes], num: int) -> Image.Image | None:
    seg = objs.get(num)
    if not seg or not re.search(rb"/Subtype\s*/Image", seg):
        return None
    buf = _stream(objs, seg)
    if buf is None:
        return None

    filters = _filters(seg)
    for name in filters:
        if name in ("FlateDecode", "Fl"):
            d = zlib.decompressobj()
            buf = d.decompress(buf) + d.flush()
        elif name in ("DCTDecode", "DCT", "JPXDecode"):
            im = Image.open(io.BytesIO(buf))
            im.load()
            return im
        elif name in ("ASCII85Decode", "A85"):
            body = buf.strip()
            if body.startswith(b"<~"):
                body = body[2:]
            if not body.endswith(b"~>"):
                body += b"~>"
            buf = base64.a85decode(body, adobe=True)
        elif name in ("ASCIIHexDecode", "AHx"):
            body = re.sub(rb"[^0-9A-Fa-f]", b"", buf.split(b">")[0])
            if len(body) % 2:
                body += b"0"
            buf = bytes.fromhex(body.decode("ascii"))
        elif name in ("RunLengthDecode", "RL"):
            out, i = bytearray(), 0
            while i < len(buf):
                n = buf[i]
                i += 1
                if n == 128:
                    break
                if n < 128:
                    out += buf[i:i + n + 1]
                    i += n + 1
                else:
                    out += bytes([buf[i]]) * (257 - n)
                    i += 1
            buf = bytes(out)
        elif name in ("CCITTFaxDecode", "JBIG2Decode"):
            return None  # bilevel fax data - not a photo we can hand to Pillow
        else:
            return None

    # Raw samples: rebuild the bitmap ourselves.
    w = _int_key(seg, b"Width")
    h = _int_key(seg, b"Height")
    bpc = _int_key(seg, b"BitsPerComponent", 8)
    if not w or not h:
        return None
    ncomp = _colors(seg)
    if bpc != 8:
        return None
    expected = w * h * ncomp
    if len(buf) < expected:
        return None
    parms = _content(objs, seg, b"DecodeParms")
    if parms and re.search(rb"/Predictor\s+(\d+)", parms):
        pred = int(re.search(rb"/Predictor\s+(\d+)", parms).group(1))
        if pred > 1:
            columns = _int_key(parms, b"Columns", w) or w
            colors = _int_key(parms, b"Colors", ncomp) or ncomp
            buf = _unpredict(buf[:], parms, colors, columns, bpc)
    buf = buf[:expected]
    mode = {1: "L", 3: "RGB", 4: "CMYK"}.get(ncomp)
    if mode is None:
        return None
    im = Image.frombytes(mode, (w, h), buf)
    if mode == "CMYK":
        im = im.convert("RGB")
    return im


def images_from_pdf(path: str) -> list[tuple[str, Image.Image]]:
    """Every embedded image in the PDF, in page order."""
    with open(path, "rb") as fh:
        data = fh.read()
    if not data.startswith(b"%PDF"):
        raise ValueError(f"{path} does not look like a PDF file")
    objs = _parse_objects(data)
    out: list[tuple[str, Image.Image]] = []
    for page_index, pnum in enumerate(_page_ids(objs), 1):
        seg = objs.get(pnum, b"")
        resources = _inherited(objs, pnum, b"Resources")
        xobjects = _content(objs, resources, b"XObject") if resources else b""
        refs = [int(n) for _name, n in re.findall(rb"/(\w+)\s+(\d+)\s+\d+\s+R", xobjects)]
        got = False
        for ref in refs:
            im = _image_from_object(objs, ref)
            if im is not None:
                out.append((f"page-{page_index:03d}", im))
                got = True
                break
        if not got and re.search(rb"/Subtype\s*/Image", seg):
            im = _image_from_object(objs, pnum)
            if im is not None:
                out.append((f"page-{page_index:03d}", im))
    return out


# --------------------------------------------------------------------------
# Input loading
# --------------------------------------------------------------------------

def _prepare(im: Image.Image) -> Image.Image:
    """Normalise orientation / colour mode without throwing pixels away."""
    try:
        im = ImageOps.exif_transpose(im)
    except Exception:
        pass
    if im.mode == "P":
        im = im.convert("RGBA")
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGB")
    elif im.mode == "CMYK":
        im = im.convert("RGB")
    elif im.mode == "1":
        im = im.convert("L")
    elif im.mode == "I;16":
        im = im.convert("L")
    elif im.mode not in ("L", "RGB"):
        im = im.convert("RGB")
    return im


def apply_rotations(
    photos: list[tuple[str, Image.Image]], rotate_map: dict[int, int]
) -> list[tuple[str, Image.Image]]:
    """Straighten individual photos. Degrees are clockwise; index is 1-based."""
    out: list[tuple[str, Image.Image]] = []
    for i, (name, im) in enumerate(photos, 1):
        deg = rotate_map.get(i, 0)
        if deg % 360:
            im = im.rotate(-deg, expand=True)  # deg is clockwise; PIL is CCW
        out.append((name, im))
    return out


def parse_rotations(specs: list[str] | None) -> dict[int, int]:
    """Turn ['4:-90,6:90', '23:180'] into {4: -90, 6: 90, 23: 180}.

    A spec of the form '@file.txt' reads angles from a file, one per line,
    where blank lines and '#' comments are ignored.
    """
    mapping: dict[int, int] = {}
    if not specs:
        return mapping
    expanded: list[str] = []
    for spec in specs:
        if spec.startswith("@"):
            with open(spec[1:], "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.split("#", 1)[0].strip()
                    if not line:
                        continue
                    if ":" in line:
                        expanded.append(line.replace(" ", ""))
                        continue
                    parts = line.split()
                    if len(parts) < 2:
                        raise SystemExit(
                            f"Bad line in {spec[1:]}: {line!r}; "
                            "expected '<photo number> <degrees>'"
                        )
                    expanded.append(f"{parts[0]}:{parts[1]}")
        else:
            expanded.append(spec)
    for spec in expanded:
        for part in spec.replace(" ", "").split(","):
            if not part:
                continue
            try:
                idx, deg = part.split(":")
                value = int(float(deg)) % 360
                if value > 180:
                    value -= 360
                mapping[int(idx)] = value
            except ValueError:
                raise SystemExit(
                    f"Bad --rotate value {part!r}; expected INDEX:DEGREES, e.g. 6:-90"
                )
    return mapping


def load_photos(paths: list[str], verbose: bool = True) -> list[tuple[str, Image.Image]]:
    """Carga fotos de PDFs, carpetas y/o archivos sueltos, en ese orden.

    El orden de la lista manda: dentro de una carpeta se ordena natural
    (foto2 antes que foto10); los archivos sueltos quedan en el orden dado.
    """
    photos: list[tuple[str, Image.Image]] = []
    for path in paths:
        if os.path.isdir(path):
            names = sorted(
                (n for n in os.listdir(path)
                 if os.path.splitext(n)[1].lower() in IMAGE_EXTS
                 and not n.startswith(".")),
                key=natural_key,
            )
            if verbose:
                print(f"  {path}: {len(names)} image file(s)")
            for name in names:
                fp = os.path.join(path, name)
                try:
                    with Image.open(fp) as im:
                        im.load()
                        photos.append((name, _prepare(im)))
                except Exception as exc:
                    print(f"  ! skipped {name}: {_hint(name, exc)}", file=sys.stderr)
        elif path.lower().endswith(".pdf"):
            found = images_from_pdf(path)
            if verbose:
                print(f"  {os.path.basename(path)}: {len(found)} photo(s) recovered")
            if not found:
                print(f"  ! no embedded images found in {path}", file=sys.stderr)
            for name, im in found:
                photos.append((name, _prepare(im)))
        else:
            try:
                with Image.open(path) as im:
                    im.load()
                    photos.append((os.path.basename(path), _prepare(im)))
            except Exception as exc:
                print(f"  ! skipped {path}: {_hint(path, exc)}", file=sys.stderr)
    return photos


def _hint(name: str, exc: Exception) -> str:
    """Mensaje de error con una pista cuando el formato necesita un extra."""
    if os.path.splitext(name)[1].lower() in (".heic", ".heif") and not HEIF_OK:
        return (f"formato HEIC sin soporte; instalá el extra: "
                f"pip install pillow-heif  ({exc})")
    return str(exc)


# --------------------------------------------------------------------------
# Sheet composition
# --------------------------------------------------------------------------

def build_sheets(
    photos: list[tuple[str, Image.Image]],
    *,
    cols: int,
    rows: int,
    page_size: tuple[float, float],
    dpi: int,
    margin_in: float,
    gap_in: float,
    fit: str = "contain",
    frame: bool = False,
    captions: bool = False,
    background: str = "white",
    upscale: bool = True,
) -> list[Image.Image]:
    per_page = cols * rows
    page_w = max(1, round(page_size[0] * dpi))
    page_h = max(1, round(page_size[1] * dpi))
    margin = round(margin_in * dpi)
    gap = round(gap_in * dpi)

    inner_w = max(1, page_w - 2 * margin)
    inner_h = max(1, page_h - 2 * margin)
    cell_w = max(1, (inner_w - gap * (cols - 1)) // cols)
    cell_h = max(1, (inner_h - gap * (rows - 1)) // rows)
    caption_px = round(0.18 * dpi) if captions else 0

    sheets: list[Image.Image] = []
    for start in range(0, len(photos), per_page):
        chunk = photos[start:start + per_page]
        sheet = Image.new("RGB", (page_w, page_h), background)
        for slot, (_name, im) in enumerate(chunk):
            row, col = divmod(slot, cols)
            x0 = margin + col * (cell_w + gap)
            y0 = margin + row * (cell_h + gap)
            box_h = cell_h - caption_px

            if fit == "cover":
                # Fill the whole cell, trimming the overflow evenly on both sides.
                ratio = max(cell_w / im.width, box_h / im.height)
                new_w = max(1, int(round(im.width * ratio)))
                new_h = max(1, int(round(im.height * ratio)))
                rendered = im if (new_w, new_h) == im.size else im.resize(
                    (new_w, new_h), Image.LANCZOS
                )
                left = max(0, (new_w - cell_w) // 2)
                top = max(0, (new_h - box_h) // 2)
                rendered = rendered.crop((left, top, left + cell_w, top + box_h))
                px, py = x0, y0
                new_w, new_h = cell_w, box_h
            else:
                # contain: whole photo, scaled to fit, centred in its cell
                ratio = min(cell_w / im.width, box_h / im.height)
                if not upscale:
                    ratio = min(ratio, 1.0)
                new_w = max(1, int(round(im.width * ratio)))
                new_h = max(1, int(round(im.height * ratio)))
                rendered = im if (new_w, new_h) == im.size else im.resize(
                    (new_w, new_h), Image.LANCZOS
                )
                px = x0 + (cell_w - new_w) // 2
                py = y0 + (box_h - new_h) // 2

            sheet.paste(rendered, (px, py))
            if frame:
                ImageDraw.Draw(sheet).rectangle(
                    [px - 1, py - 1, px + new_w, py + new_h],
                    outline=(150, 150, 150), width=max(1, dpi // 300),
                )
        if captions:
            draw = ImageDraw.Draw(sheet)
            for slot, (name, _im) in enumerate(chunk):
                row, col = divmod(slot, cols)
                x0 = margin + col * (cell_w + gap)
                y0 = margin + row * (cell_h + gap)
                text = f"{start + slot + 1}"
                draw.text((x0 + 4, y0 + cell_h - caption_px + 2), text, fill=(90, 90, 90))
        sheets.append(sheet)
    return sheets
