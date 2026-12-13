import os
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageOps
from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from main import PhotoEditor, WebMExportThread


class ResponsiveEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.editor = PhotoEditor()
        self.addCleanup(self.editor.deleteLater)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.editor.pil_image = Image.new("RGB", (20, 20), "blue")
        self.editor.update_display()

    def test_open_validates_size_before_loading_pixels(self):
        source = self.directory / "large.png"
        Image.new("RGB", (21, 20), "red").save(source)
        previous = self.editor.pil_image
        with patch.object(PhotoEditor, "MAX_IMAGE_PIXELS", 400), \
             patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")), \
             patch.object(ImageOps, "exif_transpose") as decode, \
             patch.object(QMessageBox, "critical") as error:
            self.editor.open_image()
        decode.assert_not_called()
        self.assertIn("exceeds the editor limits", error.call_args.args[2])
        self.assertIs(self.editor.pil_image, previous)

    def test_upscale_rejects_over_budget_before_resize(self):
        image = self.editor.pil_image
        with patch.object(PhotoEditor, "MAX_IMAGE_PIXELS", 1200), \
             patch.object(image, "resize") as resize, \
             patch.object(QMessageBox, "warning") as warning:
            self.editor.upscale_2x()
        resize.assert_not_called()
        warning.assert_called_once()
        self.assertIs(self.editor.pil_image, image)
        self.assertFalse(self.editor.isWindowModified())

    def test_preview_budget_preserves_mapping_to_full_size_image(self):
        with patch.object(PhotoEditor, "MAX_PREVIEW_PIXELS", 100):
            self.editor.update_display()
            self.assertEqual(self.editor.canvas.pixmap().width(), 10)
            self.assertEqual(self.editor.canvas.pixmap().height(), 10)
            self.assertEqual(self.editor._image_box_for_canvas_rect(QRect(9, 9, 1, 1)), (18, 18, 20, 20))
            self.editor.zoom_out()
            self.assertLess(self.editor.canvas.pixmap().width(), 10)
        self.assertEqual(self.editor.pil_image.size, (20, 20))

    def test_thin_preview_keeps_a_visible_side(self):
        self.editor.pil_image = Image.new("RGB", (1, 20))
        with patch.object(PhotoEditor, "MAX_PREVIEW_SIDE", 10):
            self.editor.update_display()
        preview = self.editor.canvas.pixmap()
        self.assertEqual((preview.width(), preview.height()), (1, 10))

    def test_strokes_update_pixels_immediately_and_render_once_on_release(self):
        self.editor.set_tool("eraser")
        self.editor.set_brush_size(1)
        with patch.object(self.editor, "_render_image_on_canvas", wraps=self.editor._render_image_on_canvas) as render:
            self.editor.on_draw_started(QPoint(3, 4))
            self.editor.on_draw_moved(QPoint(3, 4), QPoint(5, 4))
            self.assertEqual(self.editor.pil_image.getpixel((5, 4))[3], 0)
            self.assertTrue(self.editor._draw_preview_timer.isActive())
            render.assert_not_called()
            self.editor.on_draw_finished()
            render.assert_called_once_with(reset_selection=True)
        self.assertFalse(self.editor._draw_preview_timer.isActive())

    def test_webm_export_snapshots_pixels_and_can_be_cancelled(self):
        entered, release = Event(), Event()
        target = self.directory / "video.webm"
        target.write_bytes(b"original")

        def encode(frame_path, staged_path):
            with Image.open(frame_path) as frame:
                captured.append(frame.getpixel((0, 0)))
            Path(staged_path).write_bytes(b"partial")
            entered.set()
            release.wait(5)

        captured = []
        with patch("main.shutil.which", return_value="ffmpeg"), \
             patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "")), \
             patch.object(QInputDialog, "getInt", return_value=(5, True)), \
             patch.object(QMessageBox, "question", return_value=QMessageBox.Yes), \
             patch.object(QMessageBox, "warning"), \
             patch.object(WebMExportThread, "_encode", side_effect=encode):
            self.editor.convert_to_webm()
            worker = self.editor.webm_thread
            try:
                self.assertTrue(entered.wait(5))
                self.assertTrue(worker.isRunning())
                event = QCloseEvent()
                self.editor.closeEvent(event)
                self.assertFalse(event.isAccepted())
                self.editor.pil_image.putpixel((0, 0), (255, 0, 0))
                self.editor._cancel_webm_export()
            finally:
                release.set()
                self.assertTrue(worker.wait(5000))
                self.app.processEvents()
        self.assertEqual(captured, [(0, 0, 255)])
        self.assertIsNone(self.editor.webm_thread)
        self.assertEqual(target.read_bytes(), b"original")
        self.assertEqual(list(self.directory.glob(".picted-*")), [])

    def test_webm_timeout_kills_encoder_and_preserves_destination(self):
        target = self.directory / "video.webm"
        target.write_bytes(b"original")
        worker = WebMExportThread(Image.new("RGB", (1, 3)), "ffmpeg", str(target), 5)
        with patch.object(worker, "TIMEOUT_SECONDS", 0), patch("main.subprocess.Popen") as spawn:
            process = spawn.return_value.__enter__.return_value
            process.poll.return_value = None
            worker.run()
        process.kill.assert_called_once()
        process.wait.assert_called_once()
        self.assertIn("second limit", worker.error)
        command = spawn.call_args.args[0]
        self.assertIn("pad=ceil(iw/2)*2:ceil(ih/2)*2:0:0:white", command)
        self.assertEqual(target.read_bytes(), b"original")
        self.assertEqual(list(self.directory.glob(".picted-*")), [])

    def test_webm_success_replaces_destination_only_after_encoding(self):
        target = self.directory / "video.webm"
        target.write_bytes(b"original")
        worker = WebMExportThread(Image.new("RGBA", (2, 2)), "ffmpeg", str(target), 5)

        def encode(frame_path, staged_path):
            with Image.open(frame_path) as frame:
                self.assertEqual(frame.getpixel((0, 0)), (255, 255, 255))
            Path(staged_path).write_bytes(b"video")
            self.assertEqual(target.read_bytes(), b"original")

        with patch.object(worker, "_encode", side_effect=encode):
            worker.run()
        self.assertIsNone(worker.error)
        self.assertEqual(worker.output_size, 5)
        self.assertEqual(target.read_bytes(), b"video")
        self.assertEqual(list(self.directory.glob(".picted-*")), [])


if __name__ == "__main__":
    unittest.main()