# PictEd

PictEd is a desktop photo editor built with PySide6 and Pillow. It supports brush and eraser, crop, flip, grayscale, enhance, upscale, and export to PNG, JPEG, WebP, and AVIF. AI background removal and WebM export are optional.

## Run locally

Use 64-bit Python **3.11 or 3.12**. From the repository root:

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

If `py` is not available, install Python from [python.org](https://www.python.org/downloads/), then retry. If you installed Python 3.11, use `py -3.11` instead.

**Linux**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

Substitute `python3.11` if needed. On Debian/Ubuntu, Qt may require `libegl1` and `libgl1`; desktop sessions using X11 may also need `libxcb-cursor0`.

Use **Open Image** (`Ctrl+O`) to load a file, the **Select / Crop** tool to drag a selection, and **Save Image** (`Ctrl+S`) to save edits. The editor accepts images up to 32 megapixels and 16,384 pixels per side. Preview resolution is capped independently; saving uses the full edited resolution.

## Optional features

- **Remove Background:** install `requirements-ai.txt` instead of `requirements.txt` (or install it into an existing editor environment). For example, on Windows run `.\.venv\Scripts\python.exe -m pip install -r requirements-ai.txt`. The CPU stack is loaded only when the feature is used. `rembg` downloads the `bria-rmbg` model on first use if it is not cached. To use a preloaded model, set `U2NET_HOME` to its directory or place the model in a `models/` directory beside `main.py`. Follow the [BRIA model terms](https://huggingface.co/briaai/RMBG-1.4) for your intended use.
- **WebM:** install [FFmpeg](https://ffmpeg.org/download.html) with the `libvpx-vp9` encoder and make sure `ffmpeg -version` works from your terminal. Relaunch PictEd afterwards. FFmpeg is not a Python dependency.

`output.png` is a local default export filename, not a required project asset or test fixture.

## Tests and CI

Run from the repository root in the same environment, using the virtual environment's Python:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On Linux, use `.venv/bin/python` instead. Tests use Qt's offscreen platform and do not require an AI model or a real FFmpeg process. GitHub Actions runs the test suite on Windows and Linux with Python 3.11 and 3.12, and checks the resolved **base** dependencies for known advisories. The optional AI stack and the system FFmpeg binary are not covered by that audit.