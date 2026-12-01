"""Command line interface: ``photo-sheets INPUT [...]`` or ``python -m photo_sheets``."""

from __future__ import annotations

import argparse
import os
import re
import sys

from . import engine, paths

PROG = "photo-sheets"


def parse_page_spec(spec: str) -> tuple[float, float]:
    s = spec.strip().lower()
    if s in engine.PAGE_SIZES:
        return engine.PAGE_SIZES[s]
    m = re.fullmatch(r"([\d.]+)\s*[x×*]\s*([\d.]+)", s)
    if m:
        return (float(m.group(1)), float(m.group(2)))
    raise argparse.ArgumentTypeError(
        f"unknown page size {spec!r}; use one of "
        f"{', '.join(sorted(engine.PAGE_SIZES))} or WIDTHxHEIGHT in inches, "
        "e.g. 8.5x11"
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=PROG,
        description="Lay out photos (from a one-photo-per-page PDF or a folder of "
                    "images) N-up on printable pages, default 6 per page.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  photo-sheets Pictures.pdf\n"
               "  photo-sheets Pictures.pdf --cols 3 --rows 2 --landscape\n"
               "  photo-sheets ./photos --page a4 --margin 0.3 --frame\n"
               "  photo-sheets Pictures.pdf --rotate @rotations.txt\n",
    )
    p.add_argument("inputs", nargs="+",
                   help="PDF file(s), image folders, and/or individual image files; the "
                        "order given is the order in the sheets (folders are sorted "
                        "naturally, so foto2 comes before foto10)")
    p.add_argument("-o", "--output", help="output PDF path (default: <input>_CxR.pdf)")
    p.add_argument("--cols", type=int, default=2, help="columns per page (default 2)")
    p.add_argument("--rows", type=int, default=3, help="rows per page (default 3)")
    p.add_argument("--per-page", type=int, help="alias: choose cols/rows to hit this count")
    p.add_argument("--page", "--page-size", dest="page", default="letter",
                   help="page size: letter, legal, a4, a3, tabloid, a5, 5x7, or WxH "
                        "inches (default letter)")
    p.add_argument("--landscape", action="store_true", help="rotate the sheet to landscape")
    p.add_argument("--portrait", action="store_true", help="force portrait (default)")
    p.add_argument("--margin", type=float, default=0.4,
                   help="page margin in inches (default 0.4)")
    p.add_argument("--gap", type=float, default=0.15,
                   help="gap between photos in inches (default 0.15)")
    p.add_argument("--fit", choices=("contain", "cover"), default="contain",
                   help="contain keeps whole photo (default); cover fills the cell and crops")
    p.add_argument("--frame", action="store_true", help="thin grey border around each photo")
    p.add_argument("--captions", action="store_true",
                   help="small photo numbers under each photo")
    p.add_argument("--dpi", type=int, default=300, help="output resolution (default 300)")
    p.add_argument("--quality", type=int, default=92,
                   help="JPEG quality in the PDF (default 92)")
    p.add_argument("--jpg-dir", help="also write each sheet as a JPG into this folder")
    p.add_argument("--dump-photos", metavar="DIR",
                   help="also write the individual extracted photos into this folder")
    p.add_argument("--no-upscale", action="store_true",
                   help="never enlarge a photo beyond its pixels")
    p.add_argument("--rotate", action="append", metavar="INDEX:DEG",
                   help="straighten one photo, clockwise degrees; repeatable or comma "
                        "separated, e.g. --rotate 6:-90,23:180 (index = order of photos); "
                        "use --rotate @file.txt to read the list from a file")
    p.add_argument("--no-auto-rotate", action="store_true",
                   help="do not pick up a rotations.txt sitting next to the input")
    p.add_argument("-q", "--quiet", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    p = build_parser()
    args = p.parse_args(argv)

    if args.cols < 1 or args.rows < 1:
        p.error("--cols and --rows must be at least 1")
    cols, rows = args.cols, args.rows
    if args.per_page:
        if args.per_page < 1:
            p.error("--per-page must be at least 1")
        options = [(c, args.per_page // c) for c in range(1, args.per_page + 1)
                   if args.per_page % c == 0]
        cols, rows = min(options, key=lambda cr: abs(cr[0] / cr[1] - 0.75))

    page_w, page_h = parse_page_spec(args.page)
    if args.landscape:
        page_w, page_h = max(page_w, page_h), min(page_w, page_h)
    elif page_w > page_h:
        page_w, page_h = page_h, page_w

    if not args.quiet:
        print(f"Reading {len(args.inputs)} input(s)...")
    photos = engine.load_photos(args.inputs, verbose=not args.quiet)
    if not photos:
        print("No photos found - nothing to do.", file=sys.stderr)
        return 1

    if not args.quiet:
        biggest = max(photos, key=lambda t: t[1].width * t[1].height)[1]
        print(f"Found {len(photos)} photo(s); largest {biggest.width}x{biggest.height} px")

    rotate_specs = list(args.rotate or [])
    if not rotate_specs and not args.no_auto_rotate:
        found = paths.find_rotations_file(args.inputs)
        if found:
            rotate_specs = ["@" + found]
            if not args.quiet:
                print(f"Using rotations from {found}")

    rotate_map = engine.parse_rotations(rotate_specs)
    if rotate_map:
        missing = sorted(i for i in rotate_map if i < 1 or i > len(photos))
        if missing:
            print(f"  ! --rotate index out of range: {missing} (1..{len(photos)})",
                  file=sys.stderr)
        photos = engine.apply_rotations(photos, rotate_map)
        if not args.quiet:
            print(f"Straightened {sum(1 for d in rotate_map.values() if d)} photo(s)")

    if args.dump_photos:
        os.makedirs(args.dump_photos, exist_ok=True)
        for i, (name, im) in enumerate(photos, 1):
            stem = os.path.splitext(os.path.basename(name))[0]
            ext = "png" if im.mode == "L" else "jpg"
            im.save(os.path.join(args.dump_photos, f"{i:03d}_{stem}.{ext}"))
        if not args.quiet:
            print(f"Individual photos written to {args.dump_photos}")

    sheets = engine.build_sheets(
        photos,
        cols=cols,
        rows=rows,
        page_size=(page_w, page_h),
        dpi=args.dpi,
        margin_in=args.margin,
        gap_in=args.gap,
        fit=args.fit,
        frame=args.frame,
        captions=args.captions,
        upscale=not args.no_upscale,
    )

    first = args.inputs[0].rstrip("\\/") or args.inputs[0]
    base = os.path.dirname(os.path.abspath(first))
    stem = os.path.splitext(os.path.basename(first))[0]
    out = args.output or os.path.join(base, f"{stem}_{cols}x{rows}.pdf")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)

    sheets[0].save(
        out, "PDF", resolution=args.dpi, save_all=True,
        append_images=sheets[1:], quality=args.quality,
    )
    if not args.quiet:
        print(f"Wrote {out}  ({len(sheets)} page(s), {cols * rows} per page, "
              f"{page_w:g}x{page_h:g} in @ {args.dpi} dpi)")

    if args.jpg_dir:
        os.makedirs(args.jpg_dir, exist_ok=True)
        for i, sheet in enumerate(sheets, 1):
            sheet.save(os.path.join(args.jpg_dir, f"sheet_{i:02d}.jpg"),
                       quality=args.quality)
        if not args.quiet:
            print(f"Sheets as JPG written to {args.jpg_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
