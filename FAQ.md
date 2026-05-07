# FAQ — PhotoSort AI v3

## General

**What does PhotoSort AI do?**

It analyses your photos and videos using AI (CLIP + face recognition) and automatically sorts them into your existing folder structure. No manual rules, no cloud — everything runs locally.

**Is my data sent anywhere?**

No. All AI models run locally on your machine. No internet connection is needed after the initial setup.

**What operating systems are supported?**

Windows 10/11 only. macOS support is planned.

---

## Installation

**Why exactly Python 3.10.11?**

The `insightface` and `onnxruntime-gpu` packages have binary compatibility issues with Python 3.11+. Version 3.10.11 is the last tested stable combination.

**How much disk space do I need?**

About 4 GB for models (downloaded on first launch) plus your project databases (typically 10–100 MB per project depending on library size).

**Can I use it without a GPU?**

Yes. Everything works on CPU, just slower. Indexing 10,000 photos takes ~2 hours on CPU vs. ~15 minutes with a mid-range NVIDIA GPU.

---

## Sorting

**How does the matching work?**

Each file is compared to your reference folders using four signals: visual similarity (CLIP embeddings), nearest-neighbor voting, face recognition, and folder-name text matching. The scores are blended with fixed weights (50/30/15/5%).

**What's a good threshold?**

The default of 75% works well for most libraries. Lower it to 60–70% if you want more matches (at the cost of some incorrect placements). Raise it to 80–85% for high precision.

**Can I set different thresholds per folder?**

Yes. Click "Per-Folder Threshold" on the Sort page. Useful when some folders have very distinct content and others are easily confused.

**What happens to files below the threshold?**

They are skipped — not moved anywhere. You can re-sort them later with a lower threshold.

**Are original files modified?**

Sorting moves (not copies) files to the output folder. The originals in the unsorted folder are moved, not the reference folder. The reference folder is never modified.

**Can I export the sort results?**

Yes. After sorting, the "Export CSV" and "Export XLSX" buttons become active. They export the per-file sort log (filename, target folder, score, status) to the project folder.

**Which file formats are supported?**

Images: JPG, JPEG, PNG, BMP, GIF, TIFF, WebP. Videos: MP4, AVI, MOV, MKV, WMV, FLV, WebM.

---

## Duplicates

**What's the difference between Exact and Visual mode?**

Exact (SHA256) finds byte-identical files only. Visual (pHash) finds visually similar files even if resolution, compression, or minor edits differ.

**Which file is kept in no-reference mode?**

The highest quality file: first by pixel count (resolution), then by file size, then by oldest modification time.

**Can I undo duplicate removal?**

Yes. Every move is logged. Go to the Restore section on the Duplicates page, select the log, and click Restore.

---

## EXIF

**Is EXIF erasure reversible?**

No. It's designed to be permanent — the original bytes are overwritten with null padding. This is intentional for privacy use cases.

**Does it work on RAW files?**

No. Only JPG, JPEG, TIFF, WebP, and PNG are supported.

---

## Integrity

**What counts as a "failed" file?**

A file that can't be opened by PIL (images) or OpenCV (videos), has a mismatched magic-byte header, or is truncated/corrupted.

**Can failed files be repaired?**

Images: yes, via PIL with truncation tolerance + piexif cleanup. Videos: yes, via ffmpeg stream-copy (requires ffmpeg on PATH). Repaired files are saved to `_repaired/` — originals are untouched.

---

## Performance

**How long does indexing take?**

Depends on library size and hardware. Rough estimates for 10,000 photos:

| Hardware | Time |
|----------|------|
| NVIDIA RTX 3060 | ~15 min |
| NVIDIA GTX 1060 | ~30 min |
| CPU only (i7) | ~2 hours |

**The app uses too much RAM/CPU.**

The resource monitor self-regulates and now shuts down cleanly when the app closes. You can also pause the operation or close other applications. Processing pauses automatically when available RAM drops below 8%.

**Can I process files on a network drive?**

Yes, but it will be significantly slower due to I/O latency. For best results, copy files to a local drive first.
