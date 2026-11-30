"""La GUI tiene que importarse sin errores donde exista tkinter.

En Linux sin python3-tk los tests de engine igual corren; este se saltea.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@unittest.skipIf(importlib.util.find_spec("tkinter") is None,
                 "tkinter no esta instalado (en Debian/Ubuntu: python3-tk)")
class TestGuiModule(unittest.TestCase):
    def test_imports(self):
        from photo_sheets import gui

        self.assertTrue(hasattr(gui, "App"))
        self.assertTrue(callable(gui.main))

    def test_page_choices_match_engine(self):
        from photo_sheets import engine, gui

        for _label, key in gui.PAGE_CHOICES:
            if key == "__custom__":
                continue
            self.assertIn(key, engine.PAGE_SIZES)


if __name__ == "__main__":
    unittest.main()
