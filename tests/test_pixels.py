import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from main import PhotoEditor


class PixelPreservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.editor = PhotoEditor()
        self.addCleanup(self.editor.deleteLater)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def _open(self, path):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            self.editor.open_image()

    def _save(self, path):
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "PNG (*.png)")), \
             patch.object(QMessageBox, "information"):
            self.assertTrue(self.editor.save_image())

    def _display(self, image, zoom=1.0):
        self.editor.pil_image = image
        self.editor.zoom_factor = zoom
        self.editor.update_display()

    def test_grayscale_alpha_survives_png_round_trip(self):
        source = self.directory / "source.png"
        output = self.directory / "edited.png"
        image = Image.new("RGBA", (8, 8), (190, 80, 20, 255))
        image.putpixel((0, 0), (250, 50, 100, 0))
        image.putpixel((1, 0), (30, 100, 200, 128))
        image.save(source)

        self._open(source)
        expected_alpha = image.getchannel("A").tobytes()
        self.assertEqual(self.editor.pil_image.tobytes(), image.tobytes())
        self.editor.to_grayscale()
        self.assertEqual(self.editor.pil_image.getchannel("A").tobytes(), expected_alpha)
        red, green, blue, _ = self.editor.pil_image.getpixel((1, 0))
        self.assertEqual(red, green)
        self.assertEqual(green, blue)
        edited = self.editor.pil_image.tobytes()
        self._save(output)
        self._open(output)
        self.assertEqual(self.editor.pil_image.tobytes(), edited)

    def test_png_color_key_and_palette_transparency_become_explicit_alpha(self):
        palette = Image.new("P", (2, 1))
        palette.putpalette([255, 0, 0, 0, 255, 0] + [0] * (768 - 6))
        palette.putdata([0, 1])
        rgb = Image.new("RGB", (2, 1), (255, 0, 0))
        rgb.putpixel((1, 0), (0, 255, 0))
        for image, transparency, expected in (
            (palette, bytes([0, 128]), [0, 128]),
            (rgb, (255, 0, 0), [0, 255]),
        ):
            with self.subTest(mode=image.mode):
                path = self.directory / f"{image.mode}.png"
                image.save(path, transparency=transparency)
                self._open(path)
                opened = self.editor.pil_image
                self.assertEqual(opened.mode, "RGBA")
                self.assertEqual(list(opened.getchannel("A").tobytes()), expected)
                self.assertNotIn("transparency", opened.info)

    def test_exif_orientation_applies_to_pixels_and_is_not_reapplied(self):
        source = self.directory / "rotated.png"
        output = self.directory / "upright.png"
        image = Image.new("RGB", (3, 2), "black")
        image.putpixel((0, 0), (255, 0, 0))
        exif = Image.Exif()
        exif[274] = 6  # Rotate 90 degrees clockwise.
        image.save(source, exif=exif)

        self._open(source)
        self.assertEqual(self.editor.pil_image.size, (2, 3))
        self.assertEqual(self.editor.pil_image.getpixel((1, 0)), (255, 0, 0))
        self._save(output)
        self._open(output)
        self.assertEqual(self.editor.pil_image.size, (2, 3))
        self.assertEqual(self.editor.pil_image.getpixel((1, 0)), (255, 0, 0))

    def test_enhance_preserves_alpha(self):
        image = Image.new("RGBA", (10, 10), (70, 80, 90, 128))
        image.putpixel((0, 0), (255, 255, 255, 0))
        self._display(image)
        with patch.object(QMessageBox, "information"):
            self.editor.enhance_quality()
        self.assertEqual(self.editor.pil_image.getchannel("A").tobytes(), image.getchannel("A").tobytes())

    def test_formats_without_alpha_composite_onto_white(self):
        self.editor.pil_image = Image.new("RGBA", (1, 1), (255, 0, 0, 128))
        for fmt in ("JPEG", "WEBM"):
            with self.subTest(format=fmt):
                self.assertEqual(self.editor._prepare_for_save(fmt).getpixel((0, 0)), (255, 127, 127))
        for fmt in ("PNG", "WEBP", "AVIF"):
            with self.subTest(format=fmt):
                self.assertEqual(self.editor._prepare_for_save(fmt).getpixel((0, 0)), (255, 0, 0, 128))

    def test_reverse_drag_includes_last_selected_row_and_column(self):
        image = Image.new("RGBA", (9, 7), (1, 2, 3, 255))
        image.putpixel((8, 6), (4, 5, 6, 128))
        self._display(image)
        canvas = self.editor.canvas
        QTest.mousePress(canvas, Qt.LeftButton, pos=QPoint(8, 6))
        QTest.mouseRelease(canvas, Qt.LeftButton, pos=QPoint(3, 2))
        self.assertEqual(canvas.crop_rect, QRect(3, 2, 6, 5))
        self.editor.crop_image()
        self.assertEqual(self.editor.pil_image.size, (6, 5))
        self.assertEqual(self.editor.pil_image.getpixel((5, 4)), (4, 5, 6, 128))

    def test_fractional_zoom_crop_clips_to_image_edges(self):
        image = Image.new("RGB", (11, 7), "green")
        self._display(image, zoom=0.5)  # Preview is 5 x 3.
        self.editor.canvas.crop_rect = QRect(2, 1, 20, 20)
        self.editor.crop_image()
        self.assertEqual(self.editor.pil_image.size, (7, 5))
        self.assertEqual(self.editor.pil_image.tobytes(), image.crop((4, 2, 11, 7)).tobytes())

    def test_crop_fully_outside_canvas_does_not_change_image(self):
        image = Image.new("RGB", (8, 8), "blue")
        self._display(image)
        self.editor.canvas.crop_rect = QRect(8, 8, 10, 10)
        with patch.object(QMessageBox, "warning") as warning:
            self.editor.crop_image()
        warning.assert_called_once()
        self.assertIs(self.editor.pil_image, image)
        self.assertFalse(self.editor.isWindowModified())

    def test_one_pixel_brush_uses_same_coordinates_as_crop(self):
        self._display(Image.new("RGBA", (9, 5)), zoom=1.5)
        self.editor.set_tool("brush")
        self.editor.set_brush_size(1)
        position = QPoint(5, 3)
        self.editor._handle_draw(position, position)
        alpha = self.editor.pil_image.getchannel("A")
        self.assertEqual(alpha.getbbox(), (3, 2, 4, 3))
        self.editor.canvas.crop_rect = QRect(5, 3, 1, 1)
        self.editor.crop_image()
        self.assertEqual(self.editor.pil_image.size, (2, 1))
        self.assertEqual(self.editor.pil_image.getchannel("A").tobytes(), bytes([255, 0]))


if __name__ == "__main__":
    unittest.main()