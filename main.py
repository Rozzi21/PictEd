import os
import sys
import shutil
import subprocess
import tempfile
import time
import traceback
from contextlib import contextmanager, suppress
from math import sqrt
from threading import Event
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QFileDialog, QLabel, QMessageBox, QScrollArea, QFrame,
    QProgressDialog, QInputDialog, QColorDialog, QSlider, QButtonGroup,
)
from PySide6.QtGui import (
    QPixmap, QImage, QPainter, QPen, QColor, QWheelEvent, QAction
)
from PySide6.QtCore import Qt, QRect, QPoint, QThread, QTimer, Signal, Slot
from PIL import Image, ImageEnhance, ImageFilter, ImageDraw, ImageOps

@contextmanager
def atomic_output(file_path):
    """Stage output beside its destination and replace it only on success."""
    destination = os.path.abspath(file_path)
    fd, staged_path = tempfile.mkstemp(
        prefix=".picted-", suffix=os.path.splitext(destination)[1],
        dir=os.path.dirname(destination),
    )
    try:
        os.close(fd)
        yield staged_path
        os.replace(staged_path, destination)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(staged_path)


def flatten_on_white(image):
    if image.mode != "RGBA":
        return image
    background = Image.new("RGB", image.size, "white")
    background.paste(image, mask=image.getchannel("A"))
    return background


STYLESHEET = """
QMainWindow {
    background-color: #111315;
}

QWidget {
    font-family: 'Segoe UI', sans-serif;
    color: #e6e8e7;
    font-size: 13px;
}

/* ---------- Sidebar ---------- */

QFrame#sidebar {
    background-color: #191c1e;
    border-left: 1px solid #303537;
}

QLabel#app_logo {
    font-size: 22px;
    font-weight: 800;
    color: #f2f4f3;
    letter-spacing: 1px;
}

QLabel#app_subtitle {
    font-size: 11px;
    color: #87918f;
    margin-bottom: 2px;
    letter-spacing: 0.5px;
}

QFrame#divider {
    background-color: #303537;
    max-height: 1px;
    margin: 8px 0px;
}

QLabel#sidebar_header {
    font-size: 10px;
    font-weight: 700;
    color: #8b9694;
    letter-spacing: 2.5px;
    margin-top: 16px;
    margin-bottom: 4px;
}

/* ---------- Buttons ---------- */

QPushButton {
    background-color: #252a2c;
    color: #dfe4e2;
    border: 1px solid #3b4244;
    border-radius: 6px;
    padding: 8px 11px;
    font-size: 12px;
    font-weight: 500;
    text-align: left;
}

QPushButton:hover {
    background-color: #303739;
    border-color: #697573;
}

QPushButton:pressed {
    background-color: #1c2021;
    border-color: #53605d;
}

QPushButton:checked {
    background-color: #2c7774;
    color: #ffffff;
    border-color: #55aaa0;
}

QPushButton:disabled {
    background-color: #131b2c;
    color: #4a5570;
    border-color: #1c2436;
}

QPushButton#btn_primary {
    background-color: #2d7773;
    color: #ffffff;
    border: 1px solid #4da69d;
    border-radius: 6px;
    font-weight: 600;
    padding: 10px 12px;
    text-align: center;
}

QPushButton#btn_primary:hover {
    background-color: #378e88;
}

QPushButton#btn_primary:pressed {
    background-color: #215d5a;
}

QPushButton#btn_accent {
    background-color: #d7a34f;
    color: #21190d;
    border: 1px solid #efc16e;
    border-radius: 6px;
    font-weight: 600;
    padding: 10px 12px;
    text-align: center;
}

QPushButton#btn_accent:hover {
    background-color: #e5b563;
}

QPushButton#btn_accent:pressed {
    background-color: #a6762d;
    color: #ffffff;
}

QPushButton#btn_danger {
    background-color: rgba(239, 68, 68, 0.12);
    color: #fca5a5;
    border: 1px solid rgba(239, 68, 68, 0.45);
    border-radius: 8px;
    padding: 9px 12px;
    text-align: center;
}

QPushButton#btn_danger:hover {
    background-color: rgba(239, 68, 68, 0.28);
    color: #fecaca;
    border-color: #ef4444;
}

QPushButton#btn_danger:pressed {
    background-color: #991b1b;
    color: #ffffff;
}

/* ---------- Menu bar ---------- */

QMenuBar {
    background-color: #191c1e;
    color: #dfe4e2;
    border-bottom: 1px solid #303537;
    font-size: 12px;
    padding: 3px 4px;
}

QMenuBar::item {
    background: transparent;
    padding: 6px 13px;
    border-radius: 6px;
}

QMenuBar::item:selected {
    background-color: #24365a;
}

QMenuBar::item:pressed {
    background-color: #16233a;
}

QMenu {
    background-color: #202426;
    color: #dbe4ff;
    border: 1px solid #3b4244;
    border-radius: 8px;
    padding: 5px;
}

QMenu::item {
    padding: 6px 24px 6px 16px;
    border-radius: 6px;
}

QMenu::item:selected {
    background-color: #24365a;
}

QMenu::item:disabled {
    color: #4a5570;
}

QMenu::separator {
    height: 1px;
    background: #1e2a45;
    margin: 4px 8px;
}

/* ---------- Toolbar (CorelDRAW-like tool column) ---------- */

QFrame#toolbar {
    background-color: #17191a;
    border-right: 1px solid #303537;
}

QFrame#toolbar QPushButton {
    background-color: #222728;
    color: #dbe4ff;
    border: 1px solid #363d3e;
    border-radius: 7px;
    padding: 0px;
    font-size: 11px;
    font-weight: 600;
    min-width: 40px;
    max-width: 40px;
    min-height: 40px;
    max-height: 40px;
    text-align: center;
    margin-bottom: 6px;
}

QFrame#toolbar QPushButton:hover {
    background-color: #24365a;
    border-color: #4260a3;
}

QFrame#toolbar QPushButton:checked {
    background-color: #2d7773;
    color: #ffffff;
    border-color: #55aaa0;
}

QFrame#toolbar QPushButton#btn_danger {
    background-color: rgba(239, 68, 68, 0.12);
    color: #fca5a5;
    border: 1px solid rgba(239, 68, 68, 0.45);
}

QFrame#toolbar QPushButton#btn_danger:hover {
    background-color: rgba(239, 68, 68, 0.28);
    color: #fecaca;
    border-color: #ef4444;
}

QFrame#toolbar QPushButton#tool_text {
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 0.5px;
}

QFrame#toolbar QScrollArea {
    background: transparent;
    border: none;
}

QFrame#toolbar QScrollArea > QWidget > QWidget {
    background: transparent;
}

QFrame#tool_divider {
    background-color: #303537;
    min-height: 1px;
    max-height: 1px;
    margin: 6px 4px;
}

QFrame#context_bar {
    background-color: #191c1e;
    border-bottom: 1px solid #303537;
}

QLabel#workspace_label {
    color: #b8c2bf;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 2px;
}

QLabel#context_hint {
    color: #727d7a;
    font-size: 11px;
}


/* ---------- Canvas area ---------- */

QScrollArea {
    background-color: #0d0f10;
    border: none;
}

QScrollArea > QWidget > QWidget {
    background-color: #0d0f10;
}

QLabel#canvas {
    color: #7b8583;
    font-size: 15px;
}

/* ---------- Scrollbars ---------- */

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 4px 2px;
}

QScrollBar::handle:vertical {
    background: #2a3a5c;
    border-radius: 4px;
    min-height: 30px;
}

QScrollBar::handle:vertical:hover {
    background: #4260a3;
}

QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px 4px;
}

QScrollBar::handle:horizontal {
    background: #2a3a5c;
    border-radius: 4px;
    min-width: 30px;
}

QScrollBar::handle:horizontal:hover {
    background: #4260a3;
}

QScrollBar::add-line, QScrollBar::sub-line {
    height: 0px;
    width: 0px;
}

QScrollBar::add-page, QScrollBar::sub-page {
    background: transparent;
}

/* ---------- Info & status ---------- */

QLabel#info_label {
    font-family: 'JetBrains Mono', 'Consolas', monospace;
    font-size: 11px;
    color: #9da9a5;
    background-color: #141718;
    border: 1px solid #303637;
    border-radius: 10px;
    padding: 12px;
}

QStatusBar {
    background-color: #191c1e;
    color: #87918f;
    border-top: 1px solid #303537;
    font-size: 11px;
    padding: 3px 10px;
}

QStatusBar::item {
    border: none;
}

/* ---------- Dialogs & tooltips ---------- */

QToolTip {
    background-color: #182338;
    color: #dbe4ff;
    border: 1px solid #2d3a5c;
    border-radius: 6px;
    padding: 5px 8px;
}

QProgressDialog {
    background-color: #101828;
    color: #dbe4ff;
}

QProgressBar {
    background-color: #0c1426;
    border: 1px solid #1f2a44;
    border-radius: 6px;
    text-align: center;
    color: #dbe4ff;
}

QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6366f1, stop:1 #22d3ee);
    border-radius: 5px;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #0c1426;
    border: 1px solid #1f2a44;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6366f1, stop:1 #22d3ee);
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #dbe4ff;
    border: 2px solid #6366f1;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}

QSlider::handle:horizontal:hover {
    background: #ffffff;
}

QMessageBox {
    background-color: #101828;
    color: #dbe4ff;
}

QMessageBox QPushButton {
    min-width: 80px;
    text-align: center;
}

QFileDialog {
    background-color: #101828;
    color: #dbe4ff;
}
"""

class RemoveBgThread(QThread):
    finished_signal = Signal(object)
    error_signal = Signal(str)
    status_signal = Signal(str)

    _session = None

    def __init__(self, pil_image):
        super().__init__()
        self.pil_image = pil_image

    def run(self):
        self.status_signal.emit("Loading AI support...")
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        models_dir = os.path.join(base_dir, "models")
        if os.path.isdir(models_dir):
            os.environ.setdefault("U2NET_HOME", models_dir)
        try:
            from rembg import new_session, remove
        except (ImportError, OSError) as exc:
            self.error_signal.emit(
                "Optional AI support is unavailable. Install requirements-ai.txt "
                "in the same Python environment, then restart PictEd.\n\n"
                f"Details: {exc}"
            )
            return
        except Exception:
            self.error_signal.emit(traceback.format_exc())
            return
        try:
            if RemoveBgThread._session is None:
                self.status_signal.emit("Loading AI model...")
                RemoveBgThread._session = new_session(
                    "bria-rmbg",
                    providers=["CPUExecutionProvider"],
                )

            self.status_signal.emit("Removing background...")
            result = remove(self.pil_image, session=RemoveBgThread._session)
            self.finished_signal.emit(result)
        except Exception:
            self.error_signal.emit(traceback.format_exc())


class WebMExportCancelled(Exception):
    pass


class WebMExportThread(QThread):
    TIMEOUT_SECONDS = 300
    POLL_SECONDS = 0.1

    def __init__(self, image, ffmpeg_path, destination, duration):
        super().__init__()
        self.image = image
        self.ffmpeg_path = ffmpeg_path
        self.destination = os.path.abspath(destination)
        self.duration = duration
        self.cancel_requested = Event()
        self.cancelled = False
        self.error = None
        self.output_size = None

    def _check_cancelled(self):
        if self.cancel_requested.is_set():
            raise WebMExportCancelled

    def _encode(self, frame_path, staged_path):
        cmd = [
            self.ffmpeg_path, "-nostdin", "-loglevel", "error", "-y", "-loop", "1", "-i", frame_path,
            "-t", str(self.duration), "-r", "30",
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2:0:0:white",
            "-c:v", "libvpx-vp9", "-threads", "4", "-pix_fmt", "yuv420p",
            "-b:v", "0", "-crf", "32", "-an", staged_path,
        ]
        deadline = time.monotonic() + self.TIMEOUT_SECONDS
        with tempfile.TemporaryFile() as errors:
            with subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=errors) as process:
                try:
                    while True:
                        self._check_cancelled()
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise TimeoutError(f"FFmpeg exceeded the {self.TIMEOUT_SECONDS} second limit")
                        try:
                            returncode = process.wait(timeout=min(self.POLL_SECONDS, remaining))
                            break
                        except subprocess.TimeoutExpired:
                            continue
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait()
            if returncode != 0 or not os.path.getsize(staged_path):
                end = errors.seek(0, os.SEEK_END)
                errors.seek(max(0, end - 4096))
                lines = errors.read().decode(errors="replace").strip().splitlines()
                raise RuntimeError(lines[-1] if lines else "FFmpeg produced no usable output")

    def run(self):
        try:
            self._check_cancelled()
            with atomic_output(self.destination) as staged_path:
                with tempfile.TemporaryDirectory(prefix="picted_webm_") as temp_dir:
                    frame_path = os.path.join(temp_dir, "frame.png")
                    flatten_on_white(self.image).save(frame_path, format="PNG", compress_level=1)
                    self._check_cancelled()
                    self._encode(frame_path, staged_path)
                size = os.path.getsize(staged_path)
                self._check_cancelled()
            self.output_size = size
        except WebMExportCancelled:
            self.cancelled = True
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__
        finally:
            self.image = None


class ImageCanvas(QLabel):
    draw_started = Signal(QPoint)
    draw_moved = Signal(QPoint, QPoint)
    draw_finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMouseTracking(True)
        self.start_point = QPoint()
        self.end_point = QPoint()
        self.is_selecting = False
        self.crop_rect = QRect()
        self.tool = "select"
        self.is_drawing = False
        self.last_draw_point = QPoint()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or not self.pixmap() or self.pixmap().isNull():
            return

        if self.tool in ("brush", "eraser"):
            self.is_drawing = True
            self.last_draw_point = event.position().toPoint()
            self.draw_started.emit(self.last_draw_point)
            return

        self.start_point = event.position().toPoint()
        self.end_point = self.start_point
        self.is_selecting = True
        self.crop_rect = QRect()
        self.update()

    def mouseMoveEvent(self, event):
        if self.is_drawing:
            current = event.position().toPoint()
            self.draw_moved.emit(self.last_draw_point, current)
            self.last_draw_point = current
            return

        if self.is_selecting:
            self.end_point = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.is_drawing:
            self.is_drawing = False
            self.draw_finished.emit()
            return

        if event.button() == Qt.LeftButton and self.is_selecting:
            self.end_point = event.position().toPoint()
            self.is_selecting = False
            self.crop_rect = self._selection_rect() if self.start_point != self.end_point else QRect()
            self.update()

    def _selection_rect(self):
        x1, y1 = self.start_point.x(), self.start_point.y()
        x2, y2 = self.end_point.x(), self.end_point.y()
        return QRect(min(x1, x2), min(y1, y2), abs(x2 - x1) + 1, abs(y2 - y1) + 1)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.pixmap() or self.pixmap().isNull():
            return

        painter = QPainter(self)
        if self.is_selecting or not self.crop_rect.isEmpty():
            current_rect = self._selection_rect() if self.is_selecting else self.crop_rect
            pen = QPen(QColor("#c3c0ff"), 2, Qt.DashLine)
            painter.setPen(pen)
            painter.drawRect(current_rect)
            painter.fillRect(current_rect, QColor(195, 192, 255, 40))

    def reset_selection(self):
        self.is_selecting = False
        self.crop_rect = QRect()
        self.start_point = QPoint()
        self.end_point = QPoint()
        self.update()

class PhotoEditor(QMainWindow):
    MAX_IMAGE_PIXELS = 32_000_000
    MAX_IMAGE_SIDE = 16_384
    MAX_PREVIEW_PIXELS = 2_000_000
    MAX_PREVIEW_SIDE = 2_048
    DRAW_REFRESH_MS = 33

    SAVE_OPTIONS = {
        "PNG": {"optimize": True},
        "JPEG": {"quality": 95, "optimize": True},
        "WEBP": {"quality": 92, "method": 6},
        "AVIF": {"quality": 75},
    }

    def __init__(self):
        super().__init__()
        self.setWindowTitle("PictEd — Photo Editor[*]")
        self.resize(1200, 800)
        self.setMinimumSize(900, 600)

        self.pil_image = None
        self.original_image = None
        self.current_path = None
        self.last_dir = None
        # Never reused, including when opening another document.
        self._image_revision = 0
        self._at_original = True
        self.zoom_factor = 1.0
        self.tool = "select"
        self.brush_color = QColor("#ff3b30")
        self.brush_size = 20
        self.remove_bg_thread = None
        self.remove_bg_progress = None
        self._remove_bg_revision = None
        self.webm_thread = None
        self.webm_progress = None
        self._draw_preview_timer = QTimer(self)
        self._draw_preview_timer.setSingleShot(True)
        self._draw_preview_timer.setInterval(self.DRAW_REFRESH_MS)
        self._draw_preview_timer.timeout.connect(self._refresh_draw_preview)

        self.init_ui()

    def _make_tool_button(self, text, tooltip, callback=None, checkable=False, object_name=None):
        btn = QPushButton(text)
        btn.setToolTip(tooltip)
        btn.setCheckable(checkable)
        if object_name:
            btn.setObjectName(object_name)
        if callback:
            btn.clicked.connect(callback)
        return btn

    def _tool_divider(self):
        d = QFrame()
        d.setObjectName("tool_divider")
        return d

    def init_ui(self):
        self._create_menu_bar()

        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ---- Icon tool column (left) ----
        toolbar = QFrame()
        toolbar.setObjectName("toolbar")
        toolbar.setFixedWidth(56)
        toolbar_outer = QVBoxLayout(toolbar)
        toolbar_outer.setContentsMargins(0, 0, 0, 0)
        toolbar_outer.setSpacing(0)

        tool_scroll = QScrollArea()
        tool_scroll.setWidgetResizable(True)
        tool_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tool_scroll.setFrameShape(QFrame.NoFrame)

        tool_inner = QWidget()
        toolbar_layout = QVBoxLayout(tool_inner)
        toolbar_layout.setAlignment(Qt.AlignTop)
        toolbar_layout.setContentsMargins(8, 10, 8, 10)
        toolbar_layout.setSpacing(0)
        tool_scroll.setWidget(tool_inner)
        toolbar_outer.addWidget(tool_scroll)

        # Selection / paint tools (exclusive group)
        self.btn_select_tool = self._make_tool_button(
            "↖", "Select / Crop — drag on the image to select an area",
            lambda: self.set_tool("select"), checkable=True)
        self.btn_select_tool.setChecked(True)
        self.btn_brush = self._make_tool_button(
            "✎", "Brush — paint with the selected color and size",
            lambda: self.set_tool("brush"), checkable=True)
        self.btn_eraser = self._make_tool_button(
            "⌫", "Eraser — erase parts of the image (becomes transparent)",
            lambda: self.set_tool("eraser"), checkable=True)

        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        for tool_btn in (self.btn_select_tool, self.btn_brush, self.btn_eraser):
            self.tool_group.addButton(tool_btn)
            toolbar_layout.addWidget(tool_btn)

        toolbar_layout.addWidget(self._tool_divider())

        # Transform / edit tools
        btn_crop = self._make_tool_button("◲", "Crop the selected area", self.crop_image)
        btn_flip_h = self._make_tool_button("↔", "Flip Horizontal", self.flip_horizontal)
        btn_flip_v = self._make_tool_button("↕", "Flip Vertical", self.flip_vertical)
        btn_upscale_2x = self._make_tool_button("2×", "Upscale image 2x", self.upscale_2x)
        btn_upscale_4x = self._make_tool_button("4×", "Upscale image 4x", self.upscale_4x)
        btn_enhance = self._make_tool_button("✦", "Enhance sharpness, contrast, and detail", self.enhance_quality)
        btn_grayscale = self._make_tool_button("◐", "Grayscale", self.to_grayscale)
        self.btn_remove_bg = self._make_tool_button("✂", "AI background removal (bria-rmbg)", self.remove_background)
        for b in (btn_crop, btn_flip_h, btn_flip_v, btn_upscale_2x,
                  btn_upscale_4x, btn_enhance, btn_grayscale, self.btn_remove_bg):
            toolbar_layout.addWidget(b)

        toolbar_layout.addWidget(self._tool_divider())

        # Convert format tools
        btn_convert_png = self._make_tool_button("PNG", "Export as PNG (lossless, keeps alpha)",
                                                 lambda: self.convert_format("PNG"), object_name="tool_text")
        btn_convert_webp = self._make_tool_button("WEBP", "Export as WebP (quality 92, keeps alpha)",
                                                  lambda: self.convert_format("WEBP"), object_name="tool_text")
        btn_convert_avif = self._make_tool_button("AVIF", "Export as AVIF (quality 75, keeps alpha)",
                                                  lambda: self.convert_format("AVIF"), object_name="tool_text")
        btn_convert_webm = self._make_tool_button("WEBM", "Render as short VP9 WebM video (requires ffmpeg)",
                                                  self.convert_to_webm, object_name="tool_text")
        for b in (btn_convert_png, btn_convert_webp, btn_convert_avif, btn_convert_webm):
            toolbar_layout.addWidget(b)

        toolbar_layout.addWidget(self._tool_divider())

        # View tools
        btn_zoom_in = self._make_tool_button("＋", "Zoom in", self.zoom_in)
        btn_zoom_out = self._make_tool_button("－", "Zoom out", self.zoom_out)
        btn_zoom_reset = self._make_tool_button("⊙", "Reset zoom to 100%", self.reset_zoom)
        for b in (btn_zoom_in, btn_zoom_out, btn_zoom_reset):
            toolbar_layout.addWidget(b)

        toolbar_layout.addWidget(self._tool_divider())

        # Reset
        btn_reset = self._make_tool_button("↺", "Reset to original — discard all edits",
                                           self.reset_image, object_name="btn_danger")
        toolbar_layout.addWidget(btn_reset)

        # ---- Properties sidebar (right): file + pen only ----
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(252)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setAlignment(Qt.AlignTop)
        sidebar_layout.setContentsMargins(16, 14, 16, 14)
        sidebar_layout.setSpacing(7)

        app_logo = QLabel("PictEd")
        app_logo.setObjectName("app_logo")

        app_subtitle = QLabel("Properties")
        app_subtitle.setObjectName("app_subtitle")

        logo_divider = QFrame()
        logo_divider.setObjectName("divider")

        lbl_file = QLabel("FILE")
        lbl_file.setObjectName("sidebar_header")

        btn_open = QPushButton("Open Image")
        btn_open.setObjectName("btn_primary")
        btn_open.setToolTip("Open an image file (PNG, JPG, BMP, WebP, AVIF)")
        btn_open.clicked.connect(self.open_image)

        btn_save = QPushButton("Save Image")
        btn_save.setObjectName("btn_accent")
        btn_save.setToolTip("Save the edited image")
        btn_save.clicked.connect(self.save_image)

        lbl_paint = QLabel("PEN PROPERTIES")
        lbl_paint.setObjectName("sidebar_header")

        self.btn_brush_color = QPushButton()
        self.btn_brush_color.setToolTip("Pick the brush color")
        self.btn_brush_color.clicked.connect(self.set_brush_color)

        self.brush_size_slider = QSlider(Qt.Horizontal)
        self.brush_size_slider.setRange(1, 200)
        self.brush_size_slider.setValue(self.brush_size)
        self.brush_size_slider.setToolTip("Brush / eraser size in image pixels")
        self.brush_size_slider.valueChanged.connect(self.set_brush_size)

        self.size_label = QLabel(f"Brush size: {self.brush_size} px")
        self.size_label.setObjectName("info_label")

        self.info_label = QLabel("Dimension: -\nZoom: 100%")
        self.info_label.setObjectName("info_label")

        sidebar_layout.addWidget(app_logo)
        sidebar_layout.addWidget(app_subtitle)
        sidebar_layout.addWidget(logo_divider)

        sidebar_layout.addWidget(lbl_file)
        sidebar_layout.addWidget(btn_open)
        sidebar_layout.addWidget(btn_save)

        sidebar_layout.addWidget(lbl_paint)
        sidebar_layout.addWidget(self.btn_brush_color)
        sidebar_layout.addWidget(self.brush_size_slider)
        sidebar_layout.addWidget(self.size_label)

        sidebar_layout.addSpacing(12)
        sidebar_layout.addWidget(self.info_label)

        self.canvas = ImageCanvas()
        self.canvas.setObjectName("canvas")
        self.canvas.setText("OPEN AN IMAGE TO START\n\nOpen Image  ·  Ctrl+O")
        self.canvas.draw_started.connect(self.on_draw_started)
        self.canvas.draw_moved.connect(self.on_draw_moved)
        self.canvas.draw_finished.connect(self.on_draw_finished)
        self._refresh_brush_color_button()
        self.btn_brush_color.setFixedHeight(30)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(False)
        self.scroll_area.setAlignment(Qt.AlignCenter)
        self.scroll_area.setWidget(self.canvas)

        workspace = QWidget()
        workspace_layout = QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)
        context_bar = QFrame()
        context_bar.setObjectName("context_bar")
        context_layout = QHBoxLayout(context_bar)
        context_layout.setContentsMargins(16, 9, 16, 9)
        context_layout.setSpacing(10)
        workspace_label = QLabel("WORKSPACE")
        workspace_label.setObjectName("workspace_label")
        context_layout.addWidget(workspace_label)
        context_layout.addStretch()
        hint = QLabel("Drag to select a crop area  ·  Use the zoom buttons or scrollbars")
        hint.setObjectName("context_hint")
        context_layout.addWidget(hint)
        workspace_layout.addWidget(context_bar)
        workspace_layout.addWidget(self.scroll_area)

        main_layout.addWidget(toolbar)
        main_layout.addWidget(workspace)
        main_layout.addWidget(sidebar)

        self.statusBar().showMessage("Ready — no image loaded")

    def _create_menu_bar(self):
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("File")
        act_open = QAction("Open Image...", self)
        act_open.setShortcut("Ctrl+O")
        act_open.triggered.connect(self.open_image)
        act_save = QAction("Save Image...", self)
        act_save.setShortcut("Ctrl+S")
        act_save.triggered.connect(self.save_image)
        file_menu.addAction(act_open)
        file_menu.addAction(act_save)
        file_menu.addSeparator()

        convert_menu = file_menu.addMenu("Convert To")
        for label, fmt in (("PNG", "PNG"), ("WebP", "WEBP"), ("AVIF", "AVIF")):
            act = QAction(label, self)
            act.triggered.connect(lambda checked=False, f=fmt: self.convert_format(f))
            convert_menu.addAction(act)
        act_webm = QAction("WebM (video)", self)
        act_webm.triggered.connect(self.convert_to_webm)
        convert_menu.addAction(act_webm)

        file_menu.addSeparator()
        act_quit = QAction("Quit", self)
        act_quit.setShortcut("Ctrl+Q")
        act_quit.triggered.connect(self.close)
        file_menu.addAction(act_quit)

        edit_menu = menu_bar.addMenu("Edit")
        act_crop = QAction("Crop Selection", self)
        act_crop.triggered.connect(self.crop_image)
        act_flip_h = QAction("Flip Horizontal", self)
        act_flip_h.triggered.connect(self.flip_horizontal)
        act_flip_v = QAction("Flip Vertical", self)
        act_flip_v.triggered.connect(self.flip_vertical)
        act_gray = QAction("Grayscale", self)
        act_gray.triggered.connect(self.to_grayscale)
        act_enhance = QAction("Enhance Quality", self)
        act_enhance.triggered.connect(self.enhance_quality)
        act_rembg = QAction("Remove Background", self)
        act_rembg.triggered.connect(self.remove_background)
        for act in (act_crop, act_flip_h, act_flip_v):
            edit_menu.addAction(act)
        edit_menu.addSeparator()
        edit_menu.addAction(act_enhance)
        edit_menu.addAction(act_gray)
        edit_menu.addAction(act_rembg)
        edit_menu.addSeparator()
        act_up2 = QAction("Upscale 2x", self)
        act_up2.triggered.connect(self.upscale_2x)
        act_up4 = QAction("Upscale 4x", self)
        act_up4.triggered.connect(self.upscale_4x)
        edit_menu.addAction(act_up2)
        edit_menu.addAction(act_up4)
        edit_menu.addSeparator()
        act_reset = QAction("Reset to Original", self)
        act_reset.triggered.connect(self.reset_image)
        edit_menu.addAction(act_reset)

        view_menu = menu_bar.addMenu("View")
        act_zin = QAction("Zoom In", self)
        act_zin.setShortcut("Ctrl++")
        act_zin.triggered.connect(self.zoom_in)
        act_zout = QAction("Zoom Out", self)
        act_zout.setShortcut("Ctrl+-")
        act_zout.triggered.connect(self.zoom_out)
        act_zreset = QAction("Reset Zoom (100%)", self)
        act_zreset.setShortcut("Ctrl+0")
        act_zreset.triggered.connect(self.reset_zoom)
        view_menu.addAction(act_zin)
        view_menu.addAction(act_zout)
        view_menu.addAction(act_zreset)

    def wheelEvent(self, event: QWheelEvent):
        if self.pil_image:
            angle = event.angleDelta().y()
            if angle > 0:
                self.zoom_in()
            elif angle < 0:
                self.zoom_out()

    def update_display(self):
        self._draw_preview_timer.stop()
        self._render_image_on_canvas(reset_selection=True)

    @Slot()
    def _refresh_draw_preview(self):
        self._render_image_on_canvas(reset_selection=False, fast=True)

    @classmethod
    def _validate_image_size(cls, size):
        w, h = size
        if not (0 < w <= cls.MAX_IMAGE_SIDE and 0 < h <= cls.MAX_IMAGE_SIDE and w * h <= cls.MAX_IMAGE_PIXELS):
            raise ValueError(
                f"Image size {w:,} × {h:,} exceeds the editor limits "
                f"({cls.MAX_IMAGE_PIXELS:,} pixels and {cls.MAX_IMAGE_SIDE:,} px per side)."
            )

    def _preview_scale_limit(self):
        w, h = self.pil_image.size
        return min(self.MAX_PREVIEW_SIDE / max(w, h), sqrt(self.MAX_PREVIEW_PIXELS / (w * h)))

    def _render_image_on_canvas(self, reset_selection: bool, *, fast=False):
        """Render the source image onto the canvas without losing alpha data."""
        if self.pil_image is None:
            return

        w, h = self.pil_image.size
        scale = min(self.zoom_factor, self._preview_scale_limit())
        disp_w = max(1, int(w * scale))
        disp_h = max(1, int(h * scale))
        if reset_selection:
            label = " (preview limit)" if scale < self.zoom_factor else ""
            self.info_label.setText(f"Dimension:\n{w} x {h} px\nZoom: {scale:.0%}{label}")

        img = self.pil_image
        if img.size != (disp_w, disp_h):
            resample = Image.Resampling.NEAREST if fast else Image.Resampling.BILINEAR
            img = img.resize((disp_w, disp_h), resample)
        if img.mode != "RGBA":
            img = img.convert("RGBA")
        data = img.tobytes("raw", "RGBA")
        qimage = QImage(data, disp_w, disp_h, QImage.Format_RGBA8888)
        self.canvas.setPixmap(QPixmap.fromImage(qimage))
        self.canvas.setFixedSize(disp_w, disp_h)
        if reset_selection:
            self.canvas.reset_selection()

    def _image_box_for_canvas_rect(self, rect: QRect):
        """Map a clipped canvas rectangle to a half-open box in image pixels."""
        pixmap = self.canvas.pixmap()
        if self.pil_image is None or pixmap is None or pixmap.isNull():
            return None
        display_w, display_h = pixmap.width(), pixmap.height()
        visible = rect.intersected(QRect(0, 0, display_w, display_h))
        if visible.isEmpty():
            return None

        image_w, image_h = self.pil_image.size
        # Round outward so partially selected image pixels are included.
        return (
            visible.left() * image_w // display_w,
            visible.top() * image_h // display_h,
            ((visible.right() + 1) * image_w + display_w - 1) // display_w,
            ((visible.bottom() + 1) * image_h + display_h - 1) // display_h,
        )

    def _default_save_path(self, ext: str) -> str:
        """Default save location: same directory the image was opened from."""
        stem = os.path.splitext(os.path.basename(self.current_path))[0] if self.current_path else "output"
        directory = self.last_dir or os.getcwd()
        return os.path.join(directory, f"{stem}.{ext}")

    def _record_edit(self, *, at_original=False):
        self._image_revision += 1
        self._at_original = at_original
        self.setWindowModified(True)

    def _confirm_unsaved_changes(self):
        if not self.isWindowModified():
            return True
        choice = QMessageBox.warning(
            self, "Unsaved Changes", "Save your changes before continuing?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if choice == QMessageBox.Save:
            return self.save_image()
        return choice == QMessageBox.Discard

    def open_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Open Image", self.last_dir or "", "Images (*.png *.jpg *.jpeg *.bmp *.webp *.avif)"
        )
        if not file_path or not self._confirm_unsaved_changes():
            return
        try:
            with Image.open(file_path) as image:
                self._validate_image_size(image.size)
                ImageOps.exif_transpose(image, in_place=True)
                original = self._editable_image(image)
                working_image = original.copy()
                if original is image:
                    original = working_image.copy()
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Failed to open image:\n{exc}")
            return
        self.original_image = original
        self.pil_image = working_image
        self.current_path = os.path.abspath(file_path)
        self.last_dir = os.path.dirname(self.current_path)
        self.zoom_factor = 1.0
        self._image_revision += 1
        self._at_original = True
        self.setWindowModified(False)
        self.update_display()
        self.statusBar().showMessage(f"Opened: {os.path.basename(file_path)}")

    def crop_image(self):
        if not self.pil_image:
            QMessageBox.warning(self, "Warning", "No image loaded!")
            return

        box = self._image_box_for_canvas_rect(self.canvas.crop_rect)
        if box is None:
            QMessageBox.warning(self, "Warning", "Please click and drag to select crop area first!")
            return

        self.pil_image = self.pil_image.crop(box)
        self._record_edit()
        self.update_display()

    def flip_horizontal(self):
        if not self.pil_image:
            QMessageBox.warning(self, "Warning", "No image loaded!")
            return
        self.pil_image = self.pil_image.transpose(Image.FLIP_LEFT_RIGHT)
        self._record_edit()
        self.update_display()

    def flip_vertical(self):
        if not self.pil_image:
            QMessageBox.warning(self, "Warning", "No image loaded!")
            return
        self.pil_image = self.pil_image.transpose(Image.FLIP_TOP_BOTTOM)
        self._record_edit()
        self.update_display()

    def upscale_image(self, factor: float):
        if not self.pil_image:
            QMessageBox.warning(self, "Warning", "No image loaded!")
            return

        w, h = self.pil_image.size
        if w == 0 or h == 0:
            return

        target_width = int(w * factor)
        target_height = int(h * factor)
        try:
            self._validate_image_size((target_width, target_height))
            resized = self.pil_image.resize((target_width, target_height), Image.Resampling.LANCZOS)
        except (ValueError, MemoryError) as exc:
            QMessageBox.warning(self, "Cannot Upscale", str(exc) or "Not enough memory for this upscale.")
            return
        self.pil_image = resized
        self._record_edit()
        self.update_display()
        QMessageBox.information(self, f"Upscale {factor:g}x", f"Resized to {target_width}x{target_height}")

    def upscale_2x(self):
        self.upscale_image(2.0)

    def upscale_4x(self):
        self.upscale_image(4.0)

    def enhance_quality(self):
        if not self.pil_image:
            QMessageBox.warning(self, "Warning", "No image loaded!")
            return

        image = self.pil_image
        alpha = image.getchannel("A") if image.mode == "RGBA" else None
        enhancer = ImageEnhance.Sharpness(image.convert("RGB") if alpha is not None else image)
        img_sharp = enhancer.enhance(1.5)

        enhancer = ImageEnhance.Contrast(img_sharp)
        img_contrast = enhancer.enhance(1.15)

        enhancer = ImageEnhance.Color(img_contrast)
        img_enhanced = enhancer.enhance(1.1)

        enhanced = img_enhanced.filter(ImageFilter.DETAIL)
        if alpha is not None:
            enhanced.putalpha(alpha)
        self.pil_image = enhanced
        self._record_edit()
        self.update_display()
        QMessageBox.information(self, "Enhance Quality", "Image sharpness, contrast, and detail enhanced!")

    def zoom_in(self):
        if not self.pil_image:
            return
        limit = min(5.0, self._preview_scale_limit())
        if self.zoom_factor < limit:
            self.zoom_factor = min(limit, round(self.zoom_factor + 0.15, 2))
            self.update_display()

    def zoom_out(self):
        if not self.pil_image:
            return
        effective_zoom = min(self.zoom_factor, self._preview_scale_limit())
        if effective_zoom > 0.15:
            self.zoom_factor = max(0.15, round(effective_zoom - 0.15, 2))
            self.update_display()

    def reset_zoom(self):
        if not self.pil_image:
            return
        self.zoom_factor = 1.0
        self.update_display()

    def to_grayscale(self):
        if not self.pil_image:
            QMessageBox.warning(self, "Warning", "No image loaded!")
            return

        image = self.pil_image
        gray = image.convert("L").convert("RGB")
        if image.mode == "RGBA":
            gray.putalpha(image.getchannel("A"))
        self.pil_image = gray
        self._record_edit()
        self.update_display()

    def set_tool(self, tool: str):
        self.tool = tool
        self.canvas.tool = tool
        if tool == "select":
            self.canvas.setCursor(Qt.ArrowCursor)
            self.statusBar().showMessage("Tool: select / crop")
        else:
            self.canvas.setCursor(Qt.CrossCursor)
            self.statusBar().showMessage(f"Tool: {tool} — {self.brush_size} px — drag on the image")

    def _refresh_brush_color_button(self):
        text_color = "#06121f" if self.brush_color.lightness() > 128 else "#ffffff"
        self.btn_brush_color.setStyleSheet(
            f"QPushButton {{ background-color: {self.brush_color.name()}; "
            f"color: {text_color}; border: 1px solid #3d5a99; }}"
        )
        self.btn_brush_color.setText(f"Color {self.brush_color.name().upper()}")

    def set_brush_color(self):
        color = QColorDialog.getColor(self.brush_color, self, "Brush Color")
        if not color.isValid():
            return
        self.brush_color = color
        self._refresh_brush_color_button()

    def set_brush_size(self, value):
        self.brush_size = int(value)
        self.size_label.setText(f"Brush size: {self.brush_size} px")

    def _handle_draw(self, start: QPoint, end: QPoint):
        pixmap = self.canvas.pixmap()
        if not self.pil_image or not pixmap or pixmap.isNull():
            return

        def image_point(point: QPoint):
            x = max(0, min(point.x(), pixmap.width() - 1))
            y = max(0, min(point.y(), pixmap.height() - 1))
            return self._image_box_for_canvas_rect(QRect(x, y, 1, 1))[:2]

        p1 = image_point(start)
        p2 = image_point(end)
        width = max(1, int(self.brush_size))

        if self.tool == "eraser":
            if self.pil_image.mode != "RGBA":
                self.pil_image = self.pil_image.convert("RGBA")
            color = (0, 0, 0, 0)
        else:
            rgb = self.brush_color.getRgb()[:3]
            color = (*rgb, 255) if self.pil_image.mode == "RGBA" else rgb

        draw = ImageDraw.Draw(self.pil_image)
        if p1 != p2:
            draw.line((p1, p2), fill=color, width=width, joint="curve")
        low, high = width // 2, (width - 1) // 2
        for x, y in (p1,) if p1 == p2 else (p1, p2):
            if width == 1:
                draw.point((x, y), fill=color)
            else:
                draw.ellipse((x - low, y - low, x + high, y + high), fill=color)

        self._record_edit()
        # Keep every stroke in the full-resolution image, but batch preview updates.
        if not self._draw_preview_timer.isActive():
            self._draw_preview_timer.start()

    def on_draw_started(self, point: QPoint):
        if not self.pil_image:
            return
        self._handle_draw(point, point)

    def on_draw_moved(self, start: QPoint, end: QPoint):
        if not self.pil_image:
            return
        self._handle_draw(start, end)

    def on_draw_finished(self):
        if not self.pil_image:
            return
        self.update_display()
        if self.tool == "eraser":
            self.statusBar().showMessage(f"Erased ({self.brush_size} px) — area is now transparent")
        else:
            self.statusBar().showMessage(f"Painted with brush ({self.brush_size} px)")

    def remove_background(self):
        if not self.pil_image:
            QMessageBox.warning(self, "Warning", "No image loaded!")
            return

        if self.remove_bg_thread is not None:
            return

        self.btn_remove_bg.setEnabled(False)
        self.remove_bg_progress = QProgressDialog(
            "Preparing background removal...", None, 0, 0, self
        )
        self.remove_bg_progress.setWindowTitle("PictEd")
        self.remove_bg_progress.setWindowModality(Qt.NonModal)
        self.remove_bg_progress.setCancelButton(None)
        self.remove_bg_progress.setMinimumDuration(0)
        self.remove_bg_progress.show()
        self.statusBar().showMessage("Removing background…")

        self._remove_bg_revision = self._image_revision
        self.remove_bg_thread = RemoveBgThread(self.pil_image.copy())
        self.remove_bg_thread.status_signal.connect(self.remove_bg_progress.setLabelText)
        self.remove_bg_thread.finished_signal.connect(self._on_remove_bg_result)
        self.remove_bg_thread.error_signal.connect(self._on_remove_bg_error)
        self.remove_bg_thread.finished.connect(self._on_remove_bg_finished)
        self.remove_bg_thread.start()

    @Slot(object)
    def _on_remove_bg_result(self, result_img):
        if self._remove_bg_revision != self._image_revision:
            self.statusBar().showMessage("Background removal result discarded: image changed", 5000)
            return
        self.pil_image = self._editable_image(result_img)
        self._record_edit()
        self.update_display()
        self.statusBar().showMessage("Background removed ✓")

    @Slot(str)
    def _on_remove_bg_error(self, err_msg):
        if self._remove_bg_revision == self._image_revision:
            self.remove_bg_progress.hide()
            self.statusBar().showMessage("Background removal failed")
            QMessageBox.critical(self, "Error", f"Failed to remove background: {err_msg}")

    @Slot()
    def _on_remove_bg_finished(self):
        self.remove_bg_progress.hide()
        self.remove_bg_progress.deleteLater()
        self.remove_bg_thread.deleteLater()
        self.remove_bg_progress = None
        self.remove_bg_thread = None
        self._remove_bg_revision = None
        self.btn_remove_bg.setEnabled(True)

    def closeEvent(self, event):
        if self.webm_thread is not None:
            QMessageBox.warning(self, "WebM Export in Progress", "Finish or cancel the export before closing PictEd.")
            event.ignore()
            return
        if self.remove_bg_thread is not None:
            QMessageBox.warning(
                self,
                "Background Removal in Progress",
                "Wait until background removal finishes before closing PictEd.",
            )
            event.ignore()
            return
        if self._confirm_unsaved_changes():
            event.accept()
        else:
            event.ignore()

    def reset_image(self):
        if self.original_image is None or self._at_original:
            return
        choice = QMessageBox.question(
            self, "Reset to Original", "Discard the current edits and restore the opened image?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if choice != QMessageBox.Yes:
            return
        self.pil_image = self.original_image.copy()
        self._record_edit(at_original=True)
        self.update_display()

    @staticmethod
    def _editable_image(image: Image.Image) -> Image.Image:
        """Normalize decoded pixels to RGB or RGBA with explicit alpha."""
        if image.mode in ("RGB", "RGBA") and "transparency" not in image.info:
            return image
        normalized = image.convert("RGBA" if image.has_transparency_data else "RGB")
        normalized.info.pop("transparency", None)
        return normalized

    def _prepare_for_save(self, fmt: str) -> Image.Image:
        """Return an image with a mode suitable for the target format."""
        img = self._editable_image(self.pil_image)
        if fmt in ("PNG", "WEBP", "AVIF"):
            return img
        return flatten_on_white(img)

    @staticmethod
    def _resolve_save_format(file_path: str, selected_filter: str = ""):
        """Pick a Pillow format from the file extension, or the dialog filter."""
        mapping = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP", ".avif": "AVIF"}
        fmt = mapping.get(os.path.splitext(file_path)[1].lower())
        if fmt is None:
            default_extensions = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp", "AVIF": ".avif"}
            filter_format = selected_filter.partition(" ")[0].upper()
            fmt = filter_format if filter_format in default_extensions else "PNG"
            file_path += default_extensions[fmt]
        return fmt, file_path

    def _confirm_overwrite(self, file_path):
        if not os.path.lexists(file_path):
            return True
        return QMessageBox.question(
            self, "Replace File?", f"Replace the existing file?\n{file_path}",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) == QMessageBox.Yes

    def _write_image(self, fmt, file_path):
        img = self._prepare_for_save(fmt)
        with atomic_output(file_path) as staged_path:
            img.save(staged_path, format=fmt, **self.SAVE_OPTIONS.get(fmt, {}))

    def convert_format(self, fmt: str):
        if not self.pil_image:
            QMessageBox.warning(self, "Warning", "No image loaded!")
            return

        fmt = fmt.upper()
        ext = {"PNG": "png", "WEBP": "webp", "AVIF": "avif"}.get(fmt, fmt.lower())

        file_path, _ = QFileDialog.getSaveFileName(
            self, f"Convert to {fmt}", self._default_save_path(ext), f"{fmt} (*.{ext})",
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not file_path:
            return
        if not file_path.lower().endswith(f".{ext}"):
            file_path = f"{file_path}.{ext}"
        if not self._confirm_overwrite(file_path):
            return

        try:
            self._write_image(fmt, file_path)
        except Exception as exc:
            QMessageBox.critical(self, "Conversion Failed", f"Cannot convert to {fmt}:\n{exc}")
            self.statusBar().showMessage(f"{fmt} conversion failed")
            return

        size_kb = os.path.getsize(file_path) / 1024
        self.statusBar().showMessage(f"Converted to {fmt}: {file_path}")
        QMessageBox.information(self, "Converted", f"Saved {fmt} ({size_kb:.1f} KB)\n{file_path}")

    def convert_to_webm(self):
        if self.webm_thread is not None:
            self.webm_progress.show()
            return
        if not self.pil_image:
            QMessageBox.warning(self, "Warning", "No image loaded!")
            return

        ffmpeg_path = shutil.which("ffmpeg")
        if not ffmpeg_path:
            QMessageBox.critical(
                self, "ffmpeg Not Found",
                "ffmpeg is required to create WebM videos.\n"
                "Install an FFmpeg build with libvpx-vp9, add it to PATH, and restart PictEd."
            )
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "Convert to WebM", self._default_save_path("webm"), "WebM video (*.webm)",
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not file_path:
            return
        if not file_path.lower().endswith(".webm"):
            file_path = f"{file_path}.webm"

        duration, ok = QInputDialog.getInt(
            self, "WebM Duration", "Video length (seconds):", 5, 1, 60, 1
        )
        if not ok or not self._confirm_overwrite(file_path):
            return

        try:
            snapshot = self.pil_image.copy()
        except MemoryError:
            QMessageBox.critical(self, "Conversion Failed", "Not enough memory to prepare the WebM export.")
            return
        self.webm_thread = WebMExportThread(snapshot, ffmpeg_path, file_path, duration)
        self.webm_progress = QProgressDialog("Rendering WebM video…", "Cancel", 0, 0, self)
        self.webm_progress.setWindowTitle("Export WebM")
        self.webm_progress.setWindowModality(Qt.NonModal)
        self.webm_progress.setMinimumDuration(0)
        self.webm_progress.canceled.connect(self._cancel_webm_export)
        self.webm_thread.finished.connect(self._on_webm_finished)
        self.webm_progress.show()
        self.statusBar().showMessage("Rendering WebM video…")
        self.webm_thread.start()

    @Slot()
    def _cancel_webm_export(self):
        if self.webm_thread is not None:
            self.webm_thread.cancel_requested.set()
            self.statusBar().showMessage("Cancelling WebM export…")

    @Slot()
    def _on_webm_finished(self):
        worker = self.webm_thread
        self.webm_progress.hide()
        self.webm_progress.deleteLater()
        self.webm_progress = None
        self.webm_thread = None
        worker.deleteLater()
        if worker.cancelled:
            self.statusBar().showMessage("WebM export cancelled", 5000)
            return
        if worker.error is not None:
            self.statusBar().showMessage("WebM conversion failed")
            QMessageBox.critical(self, "Conversion Failed", f"Cannot create WebM:\n{worker.error}")
            return
        size_mb = worker.output_size / (1024 * 1024)
        self.statusBar().showMessage(f"Saved WebM ({worker.duration}s, {size_mb:.2f} MB): {worker.destination}")

    def save_image(self) -> bool:
        if not self.pil_image:
            QMessageBox.warning(self, "Warning", "No image loaded!")
            return False

        file_path, selected_filter = QFileDialog.getSaveFileName(
            self, "Save Image", self._default_save_path("png"),
            "PNG (*.png);;JPEG (*.jpg *.jpeg);;WebP (*.webp);;AVIF (*.avif)",
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not file_path:
            return False

        fmt, file_path = self._resolve_save_format(file_path, selected_filter)
        if not self._confirm_overwrite(file_path):
            return False
        try:
            self._write_image(fmt, file_path)
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Failed to save image:\n{exc}")
            self.statusBar().showMessage("Save failed")
            return False

        self.current_path = os.path.abspath(file_path)
        self.last_dir = os.path.dirname(self.current_path)
        self.setWindowModified(False)
        self.statusBar().showMessage(f"Saved: {file_path}")
        QMessageBox.information(self, "Saved", f"Saved to {file_path}")
        return not self.isWindowModified()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("PictEd")
    app.setStyleSheet(STYLESHEET)
    window = PhotoEditor()
    window.show()
    sys.exit(app.exec())

