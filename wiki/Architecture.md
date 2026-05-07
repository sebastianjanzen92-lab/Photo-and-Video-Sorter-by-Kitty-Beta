# Architecture

## Project Structure

```
PhotoSortAI_v3/
├── photosort_ai.py          # Entry point, logging setup
├── start.bat                # Windows launcher (any Python 3.10.x)
├── start.sh                 # macOS / Linux launcher (venv + tk hint)
├── requirements.txt         # Pinned dependencies
├── settings.json            # Last-used project name
├── core/
│   ├── platform.py          # OS / GPU / fonts / wheel-spec abstraction
│   ├── ai_models.py         # CLIP + InsightFace model management
│   ├── pipeline.py          # Multi-threaded indexing pipeline
│   ├── faiss_index.py       # FAISS vector search + composite scoring
│   ├── database.py          # RAM-first SQLite with auto-migration
│   ├── duplicates.py        # SHA256 / pHash duplicate detection
│   ├── exif_manager.py      # Selective EXIF erasure
│   ├── integrity.py         # File integrity checking
│   ├── repair.py            # PIL/ffmpeg file repair
│   ├── tagger.py            # CLIP zero-shot auto-tagging + XMP
│   ├── exporters.py         # CSV / XLSX report generation
│   ├── resource_monitor.py  # Adaptive CPU/RAM/VRAM monitor
│   ├── restore.py           # Duplicate restore from JSON logs
│   ├── installer.py         # First-run installer + version-mismatch guard
│   ├── magic_bytes.py       # File header validation
│   └── mixins.py            # PausableWorker base class
├── ui/
│   ├── main_window.py       # Main app window, tabs, project management
│   ├── sort_page.py         # Sort tab UI
│   ├── duplicate_page.py    # Duplicates tab UI
│   ├── exif_page.py         # EXIF tab UI
│   ├── integrity_page.py    # Integrity tab UI
│   ├── statistics_page.py   # Statistics tab UI
│   ├── persons_page.py      # Face cluster naming UI
│   ├── base_page.py         # Common page base class
│   ├── lang.py              # EN/DE language strings
│   ├── tooltip.py           # Tooltip widget
│   └── update_window.py     # Update notification
├── models/                  # Downloaded AI models (auto-created)
├── projects/                # Per-project configs + databases
└── restore_logs/            # Duplicate move logs (JSON)
```

## Indexing Pipeline

The pipeline processes media in three stages, connected by bounded queues:

```
io_reader (Thread)  →  prefetch_q  →  gpu_processor (Thread)  →  result_q  →  cpu_processor
```

1. **IO Reader** — reads files from disk, validates magic bytes, decodes images via PIL
2. **GPU Processor** — runs CLIP embedding (batch) on GPU/CPU, produces 512-dim vectors
3. **CPU Processor** — runs InsightFace detection, extracts face embeddings, computes SHA256/pHash, writes to DB

Resource caps and queue depths adapt in real-time via `ResourceMonitor`.

## Scoring Model

When matching an unsorted file to a reference folder, four components are blended:

| Component | Weight | Method |
|-----------|--------|--------|
| Centroid similarity | 50% | Cosine distance to folder's mean CLIP vector |
| Top-k voting | 30% | k-NN vote frequency (60%) + avg similarity (40%) |
| Face matching | 15% | Face centroid (50%) + face k-NN average (50%) |
| CLIP text prompt | 5% | Similarity to folder-name text embeddings |

A consistency check penalizes ambiguous matches: if the gap between #1 and #2 folder is < 0.05, the score is multiplied by 0.85.

## Database

`DatabaseManager` operates an in-memory SQLite database that loads from disk on startup and flushes periodically. Schema per media record:

- `file_path`, `rel_folder`, `mod_time`
- `clip_embedding` (512-dim float32 blob)
- `face_embedding` (512-dim float32 blob)
- `sha256_hash`, `phash`
- `face_cluster_id`, `auto_tags`

Automatic migration adds missing columns when opening older databases.

## Resource Monitor

Samples CPU, RAM, and VRAM every 2 seconds. Steers pipeline parameters toward 80% target utilization:

- **Scale up** — ×1.25 workers/batch when utilization is below target
- **Scale down** — ×0.5 on overshoot (CPU > 92%, RAM available < 15%)
- **Critical pause** — signals `should_pause()` when available RAM < 8%
- **Cooldown** — holds reduced settings for 30 seconds after a critical event
- **Hysteresis** — minimum 5 seconds between scaling decisions
