"""Tests de engine: no necesitan tkinter ni red, solo Pillow.

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image  # noqa: E402

from photo_sheets import (  # noqa: E402
    PAGE_SIZES,
    apply_rotations,
    build_sheets,
    images_from_pdf,
    load_photos,
    parse_rotations,
)
from photo_sheets.engine import natural_key  # noqa: E402


def solid(size, color):
    return Image.new("RGB", size, color)


def write_pdf(images, path, dpi=100):
    """Guarda varias imagenes en un PDF de una pagina por imagen."""
    images[0].save(path, "PDF", resolution=dpi, save_all=True,
                   append_images=images[1:], quality=95)
    return path


def is_color(pixel, rgb, tol=60):
    return all(abs(p - c) <= tol for p, c in zip(pixel[:3], rgb))


class TempDirCase(unittest.TestCase):
    """Cada test corre en su propia carpeta.

    Nota: no usamos tempfile.mkdtemp() porque en Windows crea la carpeta con
    permisos 0o700, que rompen la herencia de permisos del proceso (y en
    entornos con sandbox, cualquier escritura posterior falla).
    """

    def setUp(self):
        base = os.environ.get("PHOTO_SHEETS_TMP") or tempfile.gettempdir()
        os.makedirs(base, exist_ok=True)
        name = "photo-sheets-test-" + self.id().split(".")[-1]
        self.tmp = os.path.join(base, name)
        os.makedirs(self.tmp, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestRotationSpecs(TempDirCase):
    def test_inline(self):
        self.assertEqual(parse_rotations(["4:-90,6:90,23:180"]),
                         {4: -90, 6: 90, 23: 180})

    def test_repeated_flags(self):
        self.assertEqual(parse_rotations(["4:-90", "6:90"]), {4: -90, 6: 90})

    def test_normalises_to_plus_minus_180(self):
        self.assertEqual(parse_rotations(["5:270"]), {5: -90})
        self.assertEqual(parse_rotations(["5:540"]), {5: 180})
        self.assertEqual(parse_rotations(["5:-270"]), {5: 90})

    def test_reads_file_with_comments_and_spaces(self):
        content = (
            "# un comentario\n"
            "\n"
            "4   -90\n"
            "37  90\n"
            "23   180   # al reves\n"
            "\n"
        )
        path = os.path.join(self.tmp, "rotations.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        self.assertEqual(parse_rotations(["@" + path]),
                         {4: -90, 37: 90, 23: 180})

    def test_empty(self):
        self.assertEqual(parse_rotations(None), {})
        self.assertEqual(parse_rotations([]), {})

    def test_bad_value_raises(self):
        with self.assertRaises(SystemExit):
            parse_rotations(["no-es-un-numero"])

    def test_bad_file_line_raises(self):
        path = os.path.join(self.tmp, "rotations.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("solo-una-palabra\n")
        with self.assertRaises(SystemExit):
            parse_rotations(["@" + path])


class TestApplyRotations(unittest.TestCase):
    def test_90_swaps_dimensions(self):
        photos = [("a", solid((200, 100), "red"))]
        out = apply_rotations(photos, {1: 90})
        self.assertEqual(out[0][1].size, (100, 200))

    def test_180_keeps_dimensions(self):
        photos = [("a", solid((200, 100), "red"))]
        out = apply_rotations(photos, {1: 180})
        self.assertEqual(out[0][1].size, (200, 100))

    def test_untouched_photos_are_identical_objects(self):
        photo = solid((10, 10), "white")
        out = apply_rotations([("a", photo)], {2: 90})
        self.assertIs(out[0][1], photo)


class TestBuildSheets(unittest.TestCase):
    def test_six_up_counts_and_page_size(self):
        photos = [(f"p{i}", solid((100, 140), "gray")) for i in range(8)]
        sheets = build_sheets(photos, cols=2, rows=3, page_size=PAGE_SIZES["letter"],
                              dpi=100, margin_in=0.4, gap_in=0.15)
        self.assertEqual(len(sheets), 2)          # 8 fotos -> 2 hojas
        self.assertEqual(sheets[0].size, (850, 1100))

    def test_landscape_page(self):
        sheets = build_sheets([("a", solid((100, 100), "gray"))], cols=3, rows=2,
                              page_size=(11.0, 8.5), dpi=100,
                              margin_in=0.25, gap_in=0.1)
        self.assertEqual(sheets[0].size, (1100, 850))

    def test_photo_keeps_its_aspect_ratio(self):
        """Una foto 2:1 metida en una celda cuadrada no debe deformarse."""
        photo = solid((400, 200), "blue")
        sheet = build_sheets([("a", photo)], cols=1, rows=1,
                             page_size=(4.0, 4.0), dpi=100,
                             margin_in=0.25, gap_in=0.0)[0]
        self.assertEqual(sheet.getpixel((5, 5)), (255, 255, 255))  # margen blanco

        blue = (0, 0, 255)
        cols = [x for x in range(sheet.width)
                if is_color(sheet.getpixel((x, sheet.height // 2)), blue)]
        rows = [y for y in range(sheet.height)
                if is_color(sheet.getpixel((sheet.width // 2, y)), blue)]
        self.assertTrue(cols and rows)
        width = max(cols) - min(cols) + 1
        height = max(rows) - min(rows) + 1
        self.assertAlmostEqual(width / height, 2.0, delta=0.08)
        self.assertLessEqual(width, 350)  # no se sale de la celda

    def test_cover_fills_the_cell(self):
        photo = solid((400, 200), "blue")
        sheet = build_sheets([("a", photo)], cols=1, rows=1,
                             page_size=(4.0, 4.0), dpi=100,
                             margin_in=0.25, gap_in=0.0, fit="cover")[0]
        # con cover la foto toca los bordes de la celda: el centro es azul
        self.assertTrue(is_color(sheet.getpixel((200, 200)), (0, 0, 255)))
        # y llega hasta el borde inferior de la celda (375 px)
        self.assertTrue(is_color(sheet.getpixel((200, 370)), (0, 0, 255)))

    def test_frame_and_captions_do_not_break(self):
        sheets = build_sheets([("a", solid((100, 140), "gray"))], cols=2, rows=2,
                              page_size=PAGE_SIZES["a4"], dpi=72,
                              margin_in=0.3, gap_in=0.1, frame=True, captions=True)
        self.assertEqual(len(sheets), 1)

    def test_no_upscale_keeps_small_photo_small(self):
        small = solid((60, 80), "red")
        sheet = build_sheets([("a", small)], cols=1, rows=1,
                             page_size=(8.0, 10.0), dpi=100,
                             margin_in=0.5, gap_in=0.0, upscale=False)[0]
        red = (255, 0, 0)
        xs = [x for x in range(sheet.width)
              if is_color(sheet.getpixel((x, sheet.height // 2)), red)]
        self.assertTrue(xs)
        self.assertLessEqual(max(xs) - min(xs) + 1, 62)

    def test_empty_photo_list_gives_no_sheets(self):
        self.assertEqual(build_sheets([], cols=2, rows=3,
                                      page_size=PAGE_SIZES["letter"], dpi=100,
                                      margin_in=0.4, gap_in=0.1), [])


class TestPdfRoundTrip(TempDirCase):
    """El PDF que generamos lo tiene que poder leer nuestro propio extractor."""

    def test_images_come_back_in_page_order(self):
        colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
        images = [solid((200, 300), c) for c in colors]
        path = write_pdf(images, os.path.join(self.tmp, "scan.pdf"))
        found = images_from_pdf(path)
        self.assertEqual(len(found), 3)
        for (_name, im), expected in zip(found, colors):
            self.assertEqual(im.size, (200, 300))
            px = im.convert("RGB").getpixel((100, 150))
            self.assertEqual(px.index(max(px)), expected.index(max(expected)))

    def test_load_photos_from_pdf_and_folder(self):
        pdf = write_pdf([solid((100, 140), "red"), solid((100, 140), "green")],
                        os.path.join(self.tmp, "album.pdf"))
        self.assertEqual(len(load_photos([pdf], verbose=False)), 2)

        subdir = os.path.join(self.tmp, "pics")
        os.makedirs(subdir)
        solid((80, 80), "blue").save(os.path.join(subdir, "a.jpg"))
        solid((80, 80), "white").save(os.path.join(subdir, "b.png"))
        self.assertEqual(len(load_photos([subdir], verbose=False)), 2)

    def test_output_pdf_is_readable_again(self):
        photos = [(f"p{i}", solid((100, 140), "gray")) for i in range(4)]
        sheets = build_sheets(photos, cols=2, rows=2, page_size=PAGE_SIZES["letter"],
                              dpi=100, margin_in=0.4, gap_in=0.15)
        out = os.path.join(self.tmp, "out.pdf")
        sheets[0].save(out, "PDF", resolution=100, save_all=True,
                       append_images=sheets[1:], quality=90)
        back = images_from_pdf(out)
        self.assertEqual(len(back), len(sheets))
        self.assertEqual(back[0][1].size, (850, 1100))


class TestPageSizes(unittest.TestCase):
    def test_known_sizes(self):
        self.assertEqual(PAGE_SIZES["letter"], (8.5, 11.0))
        self.assertEqual(PAGE_SIZES["a4"], (8.27, 11.69))

    def test_all_are_portrait_pairs(self):
        for name, (w, h) in PAGE_SIZES.items():
            self.assertGreater(w, 0, name)
            self.assertGreater(h, 0, name)


class TestPhotoLooseFiles(TempDirCase):
    """Sumar fotos sueltas, no solo un PDF."""

    def test_natural_order_inside_a_folder(self):
        for index, name in enumerate(
                ["foto1.jpg", "foto2.jpg", "foto10.jpg", "foto11.jpg", "foto3.jpg"]):
            path = os.path.join(self.tmp, name)
            solid((40, 50), "gray").save(path)
            os.utime(path, (1000 + index, 1000 + index))  # orden de fecha distinto

        loaded = load_photos([self.tmp], verbose=False)
        self.assertEqual([n for n, _im in loaded],
                         ["foto1.jpg", "foto2.jpg", "foto3.jpg",
                          "foto10.jpg", "foto11.jpg"])

    def test_individual_files_keep_the_given_order(self):
        first = os.path.join(self.tmp, "b.jpg")
        second = os.path.join(self.tmp, "a.jpg")
        solid((40, 50), "red").save(first)
        solid((40, 50), "blue").save(second)

        loaded = load_photos([first, second], verbose=False)
        self.assertEqual([n for n, _im in loaded], ["b.jpg", "a.jpg"])

    def test_mix_pdf_files_and_folders(self):
        pdf = write_pdf([solid((60, 80), "red"), solid((60, 80), "green")],
                        os.path.join(self.tmp, "album.pdf"))
        subdir = os.path.join(self.tmp, "sueltas")
        os.makedirs(subdir)
        solid((60, 80), "blue").save(os.path.join(subdir, "uno.png"))

        loaded = load_photos([pdf, os.path.join(subdir, "uno.png")], verbose=False)
        self.assertEqual(len(loaded), 3)

    def test_unreadable_file_is_skipped_not_fatal(self):
        broken = os.path.join(self.tmp, "roto.jpg")
        with open(broken, "wb") as fh:
            fh.write(b"no soy una imagen")
        good = os.path.join(self.tmp, "buena.jpg")
        solid((40, 50), "blue").save(good)

        loaded = load_photos([broken, good], verbose=False)
        self.assertEqual([n for n, _im in loaded], ["buena.jpg"])

    def test_natural_key_helper(self):
        names = ["img10.png", "img9.png", "IMG2.png", "img1.png"]
        self.assertEqual(sorted(names, key=natural_key),
                         ["img1.png", "IMG2.png", "img9.png", "img10.png"])


if __name__ == "__main__":
    unittest.main()
