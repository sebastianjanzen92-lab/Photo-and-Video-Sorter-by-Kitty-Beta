# Sort Page

The Sort page is the primary feature of PhotoSort AI. It matches unsorted photos and videos to your existing folder structure using AI.

## Workflow

### 1. Create a Project

Projects store all indexing data, configs, and sort reports independently. Create a new project via the `+` button in the top bar.

### 2. Select Reference Folder

Point to your already-organized photo library, e.g. `D:\Photos\` with subfolders like:

```
D:\Photos\
├── Vacation 2023/
├── Family/
├── Work Events/
└── Pets/
```

The app learns what each folder "looks like" by analyzing its contents.

### 3. Index Reference

Click **Index** to process all media in the reference folder. This:

- Extracts CLIP embeddings (visual features) for every image/video
- Detects faces and computes face embeddings
- Computes SHA256 and pHash for each file
- Stores everything in a per-project SQLite database

Indexing is a one-time operation per project (unless you add new files to the reference).

### 4. Select Unsorted Media

Choose the folder containing files to be sorted, e.g. `D:\Camera Import\`.

### 5. Select Output Folder

Where sorted files will be placed. The app recreates the reference folder structure here.

### 6. Start Sorting

Each unsorted file is:

1. Embedded via CLIP
2. Compared to all reference folder centroids (50% weight)
3. Matched via top-k nearest neighbors with voting (30% weight)
4. Face-matched against reference face clusters (15% weight)
5. Compared to folder-name text embeddings (5% weight)
6. Placed into the best-matching folder if the score exceeds the threshold

## Threshold

Default: **75%** (0.75). Adjustable via the slider.

Files below the threshold are skipped (not moved). Higher threshold = more precise but fewer matches.

### Per-Folder Threshold

Click **Per-Folder Threshold** to override the global value for specific folders. Useful when:

- Some folders contain very distinct content (lower threshold OK)
- Some folders are easily confused with others (raise threshold)

Range: 0.50–0.99. Empty = use global threshold.

## Supported Formats

**Images:** JPG, JPEG, PNG, BMP, GIF, TIFF, WebP

**Videos:** MP4, AVI, MOV, MKV, WMV, FLV, WebM (frames extracted every 15 seconds)

## Sort Report

After each sort run, a text report is saved to `projects/<name>/sort_report_<timestamp>.txt`.

## Controls

- **Pause / Resume** — temporarily halt sorting without losing progress
- **Stop** — cancel the current run
- GPU toggle in the top bar switches between CUDA and CPU processing
