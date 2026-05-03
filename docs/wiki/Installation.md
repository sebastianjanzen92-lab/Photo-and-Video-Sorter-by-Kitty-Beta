# Installation

## Requirements

- **Python 3.10.11** (exactly this version — higher versions break insightface/onnxruntime)
- **Windows 10/11**
- **NVIDIA GPU** (optional, but speeds up indexing ~5–10×)
- **~4 GB disk space** for models on first launch

## Setup

```bash
git clone https://github.com/DEINNAME/PhotoSortAI_v3.git
cd PhotoSortAI_v3
```

### Option A: start.bat (recommended)

Double-click `start.bat`. It verifies Python 3.10.11 is installed and launches the app.

### Option B: Manual

```bash
py -3.10 photosort_ai.py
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

All versions are pinned in `requirements.txt`. The installer uses the PyTorch CUDA 12.1 index URL for GPU wheels.

## GPU Support

- CUDA is auto-detected at startup
- Toggle GPU on/off at runtime via the GPU switch in the top bar
- Without GPU: everything works, but indexing and sorting are slower
- Supported: NVIDIA GPUs with CUDA 12.1 compute capability

## Python Version Note

Python 3.10.11 is strictly required. The `insightface` and `onnxruntime-gpu` packages have binary compatibility issues with Python 3.11+. The `start.bat` script enforces this check.

Download: https://www.python.org/downloads/release/python-31011/
