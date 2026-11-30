"""photo-sheets — put several photos on one printed page.

Takes a PDF whose pages hold one photo each (a phone "scan" of loose pictures) or
a folder of images, and lays the photos out N-up on printable pages.

Public API
----------
``load_photos(paths)``      read photos from PDFs and/or folders
``parse_rotations(specs)``  parse ``"6:-90,23:180"`` or ``"@rotations.txt"``
``apply_rotations(photos, mapping)``  straighten photos, clockwise degrees
``build_sheets(photos, ...)``  compose printable PIL pages
``images_from_pdf(path)``   low-level: every embedded image, in page order
``PAGE_SIZES``              named page sizes in inches
"""

from .engine import (
    PAGE_SIZES,
    apply_rotations,
    build_sheets,
    images_from_pdf,
    load_photos,
    parse_rotations,
)

__version__ = "1.0.0"

__all__ = [
    "PAGE_SIZES",
    "apply_rotations",
    "build_sheets",
    "images_from_pdf",
    "load_photos",
    "parse_rotations",
    "__version__",
]
