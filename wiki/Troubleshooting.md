# Troubleshooting

## Installation Issues

### "Python 3.10 nicht gefunden"

The launcher needs any Python 3.10.x on PATH. Install from:
- Windows: https://www.python.org/downloads/windows/ (any 3.10.x)
- macOS: `brew install python@3.10 python-tk@3.10`
- Linux (Debian/Ubuntu): `sudo apt install python3.10 python3.10-venv python3.10-tk`
- Linux (Fedora/RHEL): `sudo dnf install python3.10 python3.10-tkinter`

On Windows, make sure the `py` launcher is on PATH (default if you check "Add Python to PATH" during install).

### Python 3.11+ won't work

`insightface` and `onnxruntime-gpu` do not ship cp311+ wheels. Stick with 3.10.x. Patch version is irrelevant — 3.10.11 and 3.10.13 behave identically as far as this project is concerned.

### Endless restart loop ("Installing faiss-cpu... Restarting...")

Symptom: `errorlog.log` shows repeated `_ARRAY_API not found` and `MISSING: faiss` followed by `All dependencies installed. Restarting...` — forever.

Cause: `faiss-cpu==1.8.0` is built against numpy 1.x. A numpy 2.x install (often picked up from `%APPDATA%\Python\Python310\site-packages` on Windows) breaks the C-extension import. The pre-3.0.2 installer reinstalled faiss without touching numpy.

Fix (3.0.2+): the installer detects the version mismatch and force-reinstalls numpy 1.26.4 alongside faiss. The `PSAI_INSTALL_ATTEMPT` counter caps the loop at 3 attempts.

Manual escape:

```bash
pip install --force-reinstall --no-deps numpy==1.26.4
pip install --force-reinstall --no-deps faiss-cpu==1.8.0
# or, broadly:
pip install -r requirements.txt --force-reinstall
```

### PyTorch installation hangs or fails

PyTorch with CUDA wheels is ~2 GB. On slow connections:
- Wait up to 15 minutes
- Check `errorlog.log` for download progress
- If it fails, manually install: `py -3.10 -m pip install torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cu121`

### InsightFace model download fails

The buffalo_l model pack (~500 MB) is downloaded on first use. If it fails:
1. Download manually from https://github.com/deepinsight/insightface/releases
2. Place the `.onnx` files in `models/models/buffalo_l/`

## Runtime Issues

### "No NVIDIA GPU detected"

- Ensure NVIDIA drivers are up to date
- CUDA 12.1 compatible GPU required
- The app works without GPU (CPU mode) but is significantly slower
- Check: `py -3.10 -c "import torch; print(torch.cuda.is_available())"`

### macOS: "Apple GPU (MPS)" greyed out

- Requires macOS 12.3+ on Apple Silicon (M1 or later)
- Intel Macs do not have MPS — falls back to CPU automatically
- Check: `python3.10 -c "import torch; print(torch.backends.mps.is_available())"`

### Linux: "tkinter not found"

The installer dialog needs Tk. Install:

- Debian/Ubuntu: `sudo apt install python3-tk python3.10-tk`
- Fedora/RHEL: `sudo dnf install python3-tkinter python3.10-tkinter`
- Arch: `sudo pacman -S tk`

### Out of memory (RAM)

The resource monitor should prevent this, but if it happens:
- Close other applications
- Reduce the number of files being processed
- The monitor pauses processing when available RAM drops below 8%

### Out of memory (VRAM)

- Switch to CPU mode via the GPU toggle
- Or close other GPU-intensive applications
- The pipeline automatically reduces batch size when VRAM usage exceeds 92%

### Sorting produces few matches

- Lower the threshold (try 0.60–0.70)
- Ensure the reference folder is well-indexed (re-index if you added files)
- Check that reference folders contain enough representative files (at least 5–10 per folder)
- Use per-folder thresholds for problematic folders

### EXIF erasure has no effect

- Only JPG, JPEG, TIFF, WebP, and PNG are supported
- RAW files (CR2, NEF, ARW) are not supported
- Check `errorlog.log` for per-file errors

### Video repair skipped

`ffmpeg` and `ffprobe` must be on PATH. Install from https://ffmpeg.org/download.html and add to system PATH.

## Logs

All errors are written to `errorlog.log` (rotating, 5 MB max, 5 backups). Check this file for detailed error messages and stack traces.
