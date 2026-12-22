import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from main import PhotoEditor


class DocumentProtectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.editor = PhotoEditor()
        self.addCleanup(self.editor.deleteLater)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.source = self._make_image("source.png", "white")
        self.other = self._make_image("other.png", "blue")
        self._open(self.source)

    def _make_image(self, name, color):
        path = self.directory / name
        Image.new("RGB", (20, 20), color).save(path)
        return path

    def _open(self, path):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            self.editor.open_image()

    def test_background_result_cannot_replace_new_document(self):
        self.editor._remove_bg_revision = self.editor._image_revision
        self._open(self.other)
        self.editor._on_remove_bg_result(Image.new("RGBA", (20, 20)))
        self.assertEqual(self.editor.current_path, str(self.other))
        self.assertEqual(self.editor.pil_image.getpixel((0, 0)), (0, 0, 255))
        self.assertFalse(self.editor.isWindowModified())

    def test_background_result_cannot_replace_later_edit(self):
        self.editor._remove_bg_revision = self.editor._image_revision
        self.editor.flip_horizontal()
        edited = self.editor.pil_image
        self.editor._on_remove_bg_result(Image.new("RGBA", (20, 20)))
        self.assertIs(self.editor.pil_image, edited)
        self.assertTrue(self.editor.isWindowModified())

    def test_current_background_result_is_applied_and_marks_document_dirty(self):
        self.editor._remove_bg_revision = self.editor._image_revision
        self.editor.zoom_in()  # View-only changes do not invalidate the job.
        result = Image.new("RGBA", (20, 20))
        self.editor._on_remove_bg_result(result)
        self.assertIs(self.editor.pil_image, result)
        self.assertTrue(self.editor.isWindowModified())

    def test_cancel_open_and_close_keeps_current_edits(self):
        self.editor.flip_horizontal()
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.Cancel):
            self._open(self.other)
            event = QCloseEvent()
            self.editor.closeEvent(event)
        self.assertEqual(self.editor.current_path, str(self.source))
        self.assertFalse(event.isAccepted())
        self.assertTrue(self.editor.isWindowModified())

    def test_open_is_aborted_if_user_cancels_save_dialog(self):
        self.editor.flip_horizontal()
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.Save), \
             patch.object(QFileDialog, "getSaveFileName", return_value=("", "")):
            self._open(self.other)
        self.assertEqual(self.editor.current_path, str(self.source))
        self.assertTrue(self.editor.isWindowModified())

    def test_successful_save_allows_opening_next_document(self):
        target = self.directory / "saved.png"
        self.editor.flip_horizontal()
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.Save), \
             patch.object(QMessageBox, "information"), \
             patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "PNG (*.png)")):
            self._open(self.other)
        with Image.open(target) as saved:
            self.assertEqual(saved.getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(self.editor.current_path, str(self.other))
        self.assertFalse(self.editor.isWindowModified())

    def test_discard_allows_opening_next_document(self):
        self.editor.flip_horizontal()
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.Discard):
            self._open(self.other)
        self.assertEqual(self.editor.current_path, str(self.other))
        self.assertFalse(self.editor.isWindowModified())

    def test_reset_requires_confirmation_and_invalidates_background_job(self):
        self.editor.flip_horizontal()
        self.editor._remove_bg_revision = self.editor._image_revision
        edited = self.editor.pil_image
        with patch.object(QMessageBox, "question", side_effect=[QMessageBox.No, QMessageBox.Yes]):
            self.editor.reset_image()
            self.assertIs(self.editor.pil_image, edited)
            self.editor.reset_image()
        self.editor._on_remove_bg_result(Image.new("RGBA", (20, 20)))
        self.assertIsNot(self.editor.pil_image, edited)
        self.assertEqual(self.editor.pil_image.tobytes(), self.editor.original_image.tobytes())
        self.assertTrue(self.editor.isWindowModified())

    def test_overwrite_confirmation_uses_final_extension(self):
        self.editor.flip_horizontal()
        base = self.directory / "target"
        target = base.with_suffix(".webp")
        target.write_bytes(b"existing file")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(base), "WebP (*.webp)")), \
             patch.object(QMessageBox, "question", return_value=QMessageBox.No) as confirm:
            self.assertFalse(self.editor.save_image())
        self.assertIn(str(target), confirm.call_args.args[2])
        self.assertEqual(target.read_bytes(), b"existing file")
        self.assertTrue(self.editor.isWindowModified())

    def test_failed_image_save_preserves_existing_file_and_dirty_state(self):
        self.editor.flip_horizontal()
        before = self.source.read_bytes()

        def fail_after_writing(path, **options):
            Path(path).write_bytes(b"partial")
            raise OSError("encoder failed")

        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.source), "PNG (*.png)")), \
             patch.object(QMessageBox, "question", return_value=QMessageBox.Yes), \
             patch.object(QMessageBox, "critical"), \
             patch.object(self.editor, "_prepare_for_save") as prepare:
            prepare.return_value.save.side_effect = fail_after_writing
            self.assertFalse(self.editor.save_image())
        self.assertEqual(self.source.read_bytes(), before)
        self.assertTrue(self.editor.isWindowModified())
        self.assertEqual(list(self.directory.glob(".picted-*")), [])

    def test_export_does_not_clear_dirty_state_or_change_document_path(self):
        self.editor.flip_horizontal()
        target = self.directory / "export.png"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "PNG (*.png)")), \
             patch.object(QMessageBox, "information"):
            self.editor.convert_format("PNG")
        with Image.open(target) as saved:
            self.assertEqual(saved.size, self.editor.pil_image.size)
        self.assertEqual(self.editor.current_path, str(self.source))
        self.assertTrue(self.editor.isWindowModified())

    def test_failed_webm_export_leaves_existing_file_untouched(self):
        target = self.directory / "target.webm"
        target.write_bytes(b"existing video")

        def fail_ffmpeg(frame_path, staged_path):
            self.assertNotEqual(Path(staged_path), target)
            Path(staged_path).write_bytes(b"partial video")
            raise RuntimeError("encoder failed")

        with patch("main.shutil.which", return_value="ffmpeg"), \
             patch("main.QInputDialog.getInt", return_value=(5, True)), \
             patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "WebM video (*.webm)")), \
             patch.object(QMessageBox, "question", return_value=QMessageBox.Yes), \
             patch.object(QMessageBox, "critical") as error, \
             patch("main.WebMExportThread._encode", side_effect=fail_ffmpeg) as encode:
            self.editor.convert_to_webm()
            worker = self.editor.webm_thread
            self.assertIsNotNone(worker)
            self.assertTrue(worker.wait(5000))
            self.app.processEvents()
        encode.assert_called_once()
        self.assertIsNone(self.editor.webm_thread)
        self.assertIn("encoder failed", error.call_args.args[2])
        self.assertEqual(target.read_bytes(), b"existing video")
        self.assertEqual(list(self.directory.glob(".picted-*")), [])

qdfasdfasdf
if __name__ == "__main__":
    unittest.main()