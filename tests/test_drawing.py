import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication

from main import PhotoEditor


class EraserDrawingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.editor = PhotoEditor()
        self.editor.pil_image = Image.new("RGB", (20, 20), "white")
        self.editor.zoom_factor = 1.5
        self.editor.brush_size = 4
        self.editor.tool = "eraser"
        self.editor.update_display()

    def tearDown(self):
        self.editor.deleteLater()

    def test_eraser_clears_alpha_at_zoomed_canvas_coordinate(self):
        self.editor._handle_draw(QPoint(15, 15), QPoint(15, 15))

        self.assertEqual(self.editor.pil_image.mode, "RGBA")
        self.assertEqual(self.editor.pil_image.getpixel((10, 10))[3], 0)
        self.assertEqual(self.editor.pil_image.getpixel((0, 0))[3], 255)
        self.assertTrue(self.editor.isWindowModified())


if __name__ == "__main__":
    unittest.main()