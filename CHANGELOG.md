# Changelog

All notable changes to PhotoSort AI v3 are documented here.

Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [3.0.2] – 2026-05-07

### Fixed

- **Boot-loop on numpy 2.x** — installer detected `faiss-cpu==1.8.0` as missing because the C-extension fails to import against numpy 2.x (`AttributeError: _ARRAY_API not found`), then re-installed the same broken version on every restart. Installer now validates the *installed* version against the pinned spec and uses `pip install --force-reinstall --no-deps` on mismatch. ABI partners (faiss ⇄ numpy 1.26.4) are reinstalled together.
- **Version-mismatch loop in general** — every `REQUIRED` entry is now imported AND its `__version__` compared to the pin; mismatches trigger a forced reinstall instead of being silently accepted.
- **Restart loop guard** — installer aborts after `MAX_INSTALL_ATTEMPTS=3` (counter via `PSAI_INSTALL_ATTEMPT` env var) instead of restarting indefinitely.
- **start.bat** — Python 3.10 check no longer pins to the exact patch version `3.10.11`; any `3.10.x` is accepted (ABI compatibility is at minor-version level).
- **JSON config encoding** — project `config.json` and `settings.json` now read/write with explicit `encoding="utf-8"`; previously default codepage on Windows could corrupt non-ASCII project names.
- **Installer UX** — failed installs no longer wait for `input()` (which blocked GUI launchers); error is written to stderr instead.
- **Restart cleanly carries env** — switched from `os.execv` to `os.execve` so the attempt counter survives the restart.

### Changed

- macOS / Linux launcher (`start.sh`) is officially documented and supported (was already functional in 3.0.1).
- Cross-platform note added to README/FAQ/Wiki: the codebase has been audited for Windows / macOS / Linux compatibility (paths via `pathlib`, subprocess without `shell=True`, multiprocessing context per OS, platform-native fonts).

---

## [3.0.1] – 2026-05-07

### Fixed

- **Sort page** — CSV/XLSX export buttons now work (missing `_export_sort` method implemented)
- **Main window** — removed double `_load_settings()` call that leaked DB connections on startup
- **Duplicate restore** — drive-not-found dialog now runs on the Tk main thread (prevents deadlock/crash)
- **EXIF erasure** — PIL image handles now use `with` block to prevent file handle leaks on error
- **Integrity check** — PIL image handles now use `with` block to prevent file handle leaks on error
- **Sort pipeline** — per-folder threshold config is now cached once before the loop instead of reading JSON per file
- **Pipeline** — consistent path separator handling (replaced `os.sep` with cross-platform split)
- **Resource monitor** — `stop()` now joins the monitor thread (clean shutdown, no stale psutil access)
- **Statistics** — folder distribution now shows correct file counts per folder (was counting distinct folder names)
- **Core __init__** — fixed incorrect module comment

---

## [3.0.0] – 2026-05-03

### Added

- **AI Sorting Pipeline** — multi-threaded architecture (HDD prefetch → GPU CLIP batch → CPU face detection → DB write) with adaptive resource monitoring
- **CLIP ViT-B/32** via open_clip for visual similarity matching with FAISS vector index
- **InsightFace buffalo_l** for face detection and recognition with DBSCAN clustering
- **Composite scoring** — weighted blend of centroid similarity (50%), top-k voting (30%), face matching (15%), and CLIP text prompts (5%)
- **Per-folder similarity threshold** — override the global threshold for individual reference folders (0.50–0.99)
- **Duplicate detection** — two modes: exact (SHA256) and visual (pHash), with reference and no-reference workflows
- **Quality-based dedup** — in no-reference mode, the highest-resolution file in each group is kept automatically
- **Duplicate restore** — JSON-logged move operations, fully reversible via restore UI
- **DB import for dedup** — load external `photos.db` / `videos.db` as hash reference
- **EXIF management** — selective erasure of GPS, device info, timestamps, and camera settings with double-confirmation safety dialog
- **Integrity checker** — SHA256 + readability test for images (PIL) and videos (OpenCV), with summary export
- **Checksum export** — `sha256sum`-compatible file for archival (e.g. M-Disc)
- **File repair** — PIL + piexif for images, ffmpeg stream-copy for videos; auto-selects healthy reference file by codec match and size
- **Magic-byte validation** — header-level file type verification before any processing
- **Statistics page** — project overview with match rates, folder distribution, and standalone HTML report export
- **Persons page** — face-cluster grid UI for naming recognized persons; clusters stored in project DB
- **Auto-tagging** — CLIP zero-shot classification across 50+ tags (scenes, people, animals, events, food, objects) with XMP sidecar output
- **Report exporters** — CSV and XLSX export for integrity, sort, and duplicate reports (via openpyxl)
- **Adaptive resource monitor** — real-time CPU/RAM/VRAM tracking with target-based scaling (workers, batch size, prefetch queue), hysteresis, and cooldown after critical events
- **RAM-first SQLite database** — operates in memory with periodic flush to disk; automatic schema migration
- **Bilingual UI** — English and German (switchable at runtime via `ui/lang.py`)
- **Pause / Resume / Stop** — all long-running operations support interruption and continuation
- **GPU toggle** — switch between CUDA and CPU at runtime; auto-detects NVIDIA hardware
- **Auto-installer** — first-run dependency installation (PyTorch ~2 GB with CUDA 12.1 wheels, InsightFace ~500 MB, all pinned versions)
- **Project system** — multiple independent projects with per-project config, databases, and sort reports
- **Project export** — export project as ZIP archive
- **customtkinter UI** — dark-mode desktop interface with tabbed navigation (Sort, Duplicates, EXIF, Integrity, Statistics, Persons)
- **Rotating log** — `errorlog.log` with 5 MB rotation and uncaught exception capture

### Technical Details

- Python 3.10.11 required (higher versions break insightface/onnxruntime compatibility)
- PyTorch 2.5.1 + CUDA 12.1, onnxruntime-gpu 1.17.1
- FAISS CPU index with L2-normalized cosine similarity
- CLIP model: `laion/CLIP-ViT-B-32-laion2B-s34B-b79K`
- Face model: InsightFace `buffalo_l` (det_10g, w600k_r50, genderage, 1k3d68, 2d106det)
- Video frame extraction at 15-second intervals
- SHA256 with 64 KB buffer for all hashing operations
- PausableWorker mixin for consistent pause/resume across all modules

---

## [2.x] – Legacy

Previous version ("Photo and Video Sorter by Kitty Beta") — superseded by full rewrite.

[3.0.0]: https://github.com/DEINNAME/PhotoSortAI_v3/releases/tag/v3.0.0
