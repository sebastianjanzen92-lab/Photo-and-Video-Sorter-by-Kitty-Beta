# Troubleshooting

## Installation Issues

### "Python 3.10 nicht gefunden"

`start.bat` requires exactly Python 3.10.11. Install it from:
https://www.python.org/downloads/release/python-31011/

Make sure the `py` launcher is on PATH (default if you check "Add Python to PATH" during install).

### "Andere Versionen brechen insightface/onnxruntime"

Python 3.11+ is not supported. The `insightface` and `onnxruntime-gpu` packages have binary incompatibilities with newer Python versions. Stick with 3.10.11.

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
