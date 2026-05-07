# Installation

## Requirements

- **Python 3.10.x** (any patch version — `insightface` and `onnxruntime-gpu` only ship `cp310` wheels; 3.11+ is not supported)
- **OS:** Windows 10/11, macOS 12+ (Intel or Apple Silicon), or Linux (Ubuntu 22.04 / Fedora 38+ tested)
- **GPU (optional, ~5–10× faster):** NVIDIA with CUDA 12.1 (Win/Linux) or Apple Silicon MPS (macOS)
- **~4 GB disk space** for models on first launch

## Setup

```bash
git clone https://github.com/DEINNAME/PhotoSortAI_v3.git
cd PhotoSortAI_v3
```

### Option A: Launcher script

- **Windows:** double-click `start.bat`. It verifies that any Python 3.10.x is on PATH (via the `py` launcher) and launches the app.
- **macOS / Linux:** `chmod +x start.sh && ./start.sh`. Creates a `venv/`, ensures `tkinter` is available, then launches the app.

### Option B: Manual

```bash
py -3.10 photosort_ai.py        # Windows
python3.10 photosort_ai.py      # macOS / Linux
```

## First Launch

On first start, the auto-installer (`core/installer.py`) downloads and installs all dependencies:

| Component | Size | Purpose |
|-----------|------|---------|
| PyTorch 2.5.1 + CUDA 12.1 | ~2 GB | CLIP model inference |
| InsightFace buffalo_l | ~500 MB | Face detection & recognition |
| open-clip-torch 2.24.0 | included | CLIP ViT-B/32 model |
| FAISS CPU 1.8.0 | ~50 MB | Vector similarity search |
| Other deps | ~200 MB | UI, image processing, hashing |

Total first-launch time: **5–15 minutes** depending on connection speed.

All versions are pinned in `requirements.txt`. The installer uses the PyTorch CUDA 12.1 index URL on Windows/Linux and the default PyPI wheels (CPU + MPS) on macOS.

### Boot-loop protection (3.0.2)

The installer compares the installed `__version__` of every required package to its pin. On mismatch (e.g. numpy 2.x sitting in front of `faiss-cpu==1.8.0`) it runs `pip install --force-reinstall --no-deps` on the offender plus any declared ABI partners. A `PSAI_INSTALL_ATTEMPT` counter caps restarts at `MAX_INSTALL_ATTEMPTS=3`, after which the app exits with a clear error instead of looping.

## GPU Support

| Platform | Backend | Notes |
|----------|---------|-------|
| Windows | CUDA 12.1 (NVIDIA) | onnxruntime-gpu + cuda-enabled torch |
| Linux | CUDA 12.1 (NVIDIA) | same as Windows |
| macOS Apple Silicon | MPS | unified memory; `torch.compile` disabled |
| macOS Intel | CPU | no MPS, no CUDA |
| any | CPU fallback | works, just slower |

GPU is auto-detected at startup; toggle on/off at runtime via the top-bar checkbox.

## Python Version Note

Any Python 3.10.x is fine — patch versions are ABI-compatible. 3.11+ is **not** supported because `insightface` and `onnxruntime-gpu` do not ship wheels for cp311+.

- Windows download: https://www.python.org/downloads/windows/
- macOS: `brew install python@3.10` (and `brew install python-tk@3.10` for the installer dialog)
- Linux (Debian/Ubuntu): `sudo apt install python3.10 python3.10-venv python3.10-tk`
- Linux (Fedora/RHEL): `sudo dnf install python3.10 python3.10-tkinter`
