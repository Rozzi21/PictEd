import builtins
import os
import sys
import unittest
from types import ModuleType
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtWidgets import QApplication

from main import RemoveBgThread


class OptionalAiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_missing_ai_reports_install_instructions(self):
        real_import = builtins.__import__

        def import_without_rembg(name, *args, **kwargs):
            if name == "rembg":
                raise ModuleNotFoundError("No module named 'rembg'")
            return real_import(name, *args, **kwargs)

        worker = RemoveBgThread(Image.new("RGB", (2, 2)))
        errors, results = [], []
        worker.error_signal.connect(errors.append)
        worker.finished_signal.connect(results.append)
        with patch.object(builtins, "__import__", side_effect=import_without_rembg), \
             patch.dict(os.environ):
            worker.run()
        self.assertEqual(results, [])
        self.assertEqual(len(errors), 1)
        self.assertIn("requirements-ai.txt", errors[0])

    def test_optional_backend_creates_one_cpu_session_and_reuses_it(self):
        backend = ModuleType("rembg")
        session = object()
        source = Image.new("RGB", (2, 2))
        result = Image.new("RGBA", (2, 2))
        backend.new_session = Mock(return_value=session)
        backend.remove = Mock(return_value=result)
        worker = RemoveBgThread(source)
        errors, results = [], []
        worker.error_signal.connect(errors.append)
        worker.finished_signal.connect(results.append)
        with patch.dict(sys.modules, {"rembg": backend}), \
             patch.dict(os.environ, {"U2NET_HOME": "custom-model-cache"}), \
             patch.object(RemoveBgThread, "_session", None):
            worker.run()
            worker.run()
            self.assertEqual(os.environ["U2NET_HOME"], "custom-model-cache")
        self.assertEqual(errors, [])
        self.assertEqual(results, [result, result])
        backend.new_session.assert_called_once_with("bria-rmbg", providers=["CPUExecutionProvider"])
        self.assertEqual(backend.remove.call_count, 2)
        backend.remove.assert_called_with(source, session=session)


if __name__ == "__main__":
    unittest.main()