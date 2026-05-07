# PhotoSort AI v3

**AI-powered photo and video sorting for Windows, macOS, and Linux.**

PhotoSort AI analyses your photos and videos using CLIP + face recognition and automatically sorts them into your existing folder structure — no manual rules, no cloud.

## Screenshots

<table>
  <tr>
    <td align="center">
      <img src="docs/screenshot_sort.png" width="380"/><br/>
      <sub><b>Sort</b> — AI sorting into reference structure</sub>
    </td>
    <td align="center">
      <img src="docs/screenshot_duplicates.png" width="380"/><br/>
      <sub><b>Duplicates</b> — SHA256 + pHash detection</sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/screenshot_exif.png" width="380"/><br/>
      <sub><b>EXIF</b> — Metadata cleanup</sub>
    </td>
    <td align="center">
      <img src="docs/screenshot_integrity.png" width="380"/><br/>
      <sub><b>Integrity</b> — File checksum verification</sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/screenshot_statistics.png" width="380"/><br/>
      <sub><b>Statistics</b> — Project overview & HTML report</sub>
    </td>
    <td align="center">
      <img src="docs/screenshot_persons.png" width="380"/><br/>
      <sub><b>Persons</b> — Face cluster naming</sub>
    </td>
  </tr>
</table>

---

## Why it's useful

- **No more manual sorting** — show the app your reference folders once, it learns your structure
- **Local & private** — all AI models run on your machine, no data leaves the device
- **Photos & videos** — including duplicate detection, EXIF management, integrity checks, and face recognition

---

## Requirements

- Python **3.10.x** (any patch version — `insightface` / `onnxruntime-gpu` only ship cp310 wheels, 3.11+ is **not** supported)
- Windows 10/11, macOS 12+ (Intel or Apple Silicon), or Linux (Ubuntu 22.04 / Fedora 38+ tested)
- GPU optional: NVIDIA (CUDA 12.1) on Win/Linux, Apple Silicon MPS on macOS — speeds up indexing ~5–10×

---

## Installation

```bash
git clone https://github.com/DEINNAME/PhotoSortAI_v3.git
cd PhotoSortAI_v3
```

**Windows:**
```
Double-click start.bat
```

**macOS / Linux:**
```bash
chmod +x start.sh && ./start.sh
```

**Manual (any OS):**
```bash
py -3.10 photosort_ai.py        # Windows
python3.10 photosort_ai.py      # macOS / Linux
```

On first launch, all dependencies are installed automatically (PyTorch ~2 GB, InsightFace ~500 MB). Takes ~5–15 min depending on your connection. The installer validates pinned versions and force-reinstalls ABI-incompatible packages (e.g. numpy 2.x ⇆ faiss-cpu 1.8.0) to avoid boot-loops.

---

## Quickstart

1. Launch the app → `start.bat`
2. Create a new project
3. **Select reference folder** — e.g. `D:\Photos\` with subfolders like `Vacation 2023`, `Family`, `Work`
4. **Index reference** — the app learns your structure (one-time)
5. **Select unsorted media** — e.g. `D:\Camera Import\`
6. **Start sorting** — files are automatically placed in the matching subfolder

---

## Features

### AI Sorting
CLIP ViT-B/32 + FAISS vector search + InsightFace face recognition. Composite scoring: centroid similarity (50%), top-k voting (30%), face matching (15%), text prompts (5%). Per-folder threshold overrides.

### Duplicate Detection
SHA256 (exact) and pHash (visual) modes. Reference-based or quality-based deduplication. Full restore from JSON logs.

### EXIF Management
Selective erasure of GPS, device info, timestamps, and camera settings. Double-confirmation safety. Permanent and secure.

### Integrity Check
SHA256 + readability + magic-byte validation. Checksum export (`sha256sum`-compatible). Automatic repair via PIL/ffmpeg.

### Statistics & Export
Project overview with per-folder file counts. Standalone HTML report. CSV and XLSX export for sort results, duplicate logs, and integrity checks.

### Persons
Face cluster grid UI. Name recognized persons. Face embeddings contribute to sorting accuracy.

### Auto-Tagging
CLIP zero-shot classification across 50+ tags (scenes, people, animals, events, food, objects). XMP sidecar output.

### Adaptive Resource Monitor
Real-time CPU/RAM/VRAM monitoring. Automatic scaling of workers, batch size, and queue depth. Critical-event cooldown. Clean shutdown with thread join.

---

## Architecture

```
io_reader (Thread)  →  prefetch_q  →  gpu_processor (Thread)  →  result_q  →  cpu_processor
```

Multi-threaded pipeline with adaptive resource management. RAM-first SQLite database. See [Architecture Wiki](docs/wiki/Architecture.md) for details.

---

## Roadmap

- [x] Batch export report as CSV/Excel
- [x] macOS / Linux support (3.0.2)
- [ ] Drag & drop for reference folders
- [ ] One-click installer / EXE
- [ ] Apple Notarized DMG / Linux AppImage

---

## Documentation

- [FAQ](FAQ.md)
- [Changelog](CHANGELOG.md)
- [Wiki](docs/wiki/Home.md)
- [Contributing](CONTRIBUTING.md)

---

## Contributing

Bugs, ideas, criticism — all welcome. No PR needed, even a short issue helps a lot.

→ [CONTRIBUTING.md](CONTRIBUTING.md)

---

## License

MIT — see [LICENSE](LICENSE)

---

*[Deutsche Version](README.de.md)*
