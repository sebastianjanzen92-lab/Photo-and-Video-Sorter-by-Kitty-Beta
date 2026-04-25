# PhotoSort AI v3

**AI-powered photo and video sorting for Windows.**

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
    <td></td>
  </tr>
</table>

---

## Why it's useful

- **No more manual sorting** — show the app your reference folders once, it learns your structure
- **Local & private** — all AI models run on your machine, no data leaves the device
- **Photos & videos** — including duplicate detection, EXIF management, and integrity checks

---

## Requirements

- Python 3.10+
- Windows 10/11
- NVIDIA GPU optional (speeds up indexing significantly)

---

## Installation

```bash
git clone https://github.com/DEINNAME/PhotoSortAI_v3.git
cd PhotoSortAI_v3
```

**Windows (recommended):**
```
Double-click start.bat
```

**Manual:**
```bash
python photosort_ai.py
```

On first launch, all dependencies are installed automatically (PyTorch ~2 GB, InsightFace ~500 MB). Takes ~5–15 min depending on your connection.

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

- **AI Sorting** — CLIP ViT-B/32 + FAISS vector search + face recognition (InsightFace buffalo_l)
- **Duplicate Detection** — SHA256 + pHash, with restore option
- **EXIF Management** — read, edit, and erase metadata (GPS, device info, timestamps)
- **Integrity Check** — detects corrupted files via checksums
- **Statistics** — overview of sorted files, match rates, distribution + HTML export

---

## Roadmap / TODO

Feedback and ideas are explicitly welcome!

- [ ] macOS support
- [ ] Batch export report as CSV/Excel
- [ ] Drag & drop for reference folders
- [ ] Configurable similarity threshold per folder
- [ ] One-click installer / EXE

---

## Contributing

Bugs, ideas, criticism — all welcome. No PR needed, even a short issue helps a lot.

→ [CONTRIBUTING.md](CONTRIBUTING.md)

---

## License

MIT — see [LICENSE](LICENSE)

---

*[Deutsche Version](README.de.md)*
