# Integrity Check

## What It Does

Scans a folder recursively and verifies every image and video file:

1. **SHA256 hash** — computed for every file
2. **Readability test** — images are opened with PIL, videos with OpenCV
3. **Magic-byte validation** — file header is checked against declared extension

Files that fail any check are flagged as corrupted.

## Results

After a scan, each file is listed with its status:

- **OK** — file is intact and readable
- **FAILED** — file is corrupted, truncated, or has a mismatched header

A summary report is saved to `projects/<name>/integrity_<timestamp>.summary.txt`.

## Checksum Export

Click **Export Checksums** to generate a `sha256sum`-compatible checksum file. This file can be used for:

- Long-term archival verification (M-Disc, cold storage)
- Comparing against future integrity checks
- External tooling (`sha256sum -c checksums.txt`)

## File Repair

For files that fail the integrity check:

- **Images** — re-saved with PIL's `LOAD_TRUNCATED_IMAGES` tolerance, broken EXIF is stripped via piexif
- **Videos** — ffmpeg stream-copy with error tolerance; auto-selects a healthy reference file from the same folder (matched by codec via ffprobe and closest file size)

Repaired files are saved to `<folder>/_repaired/` — originals are not modified.

Requirements for video repair: `ffmpeg` and `ffprobe` must be on PATH.

## Controls

- **Pause / Resume / Stop** — interrupt long scans without losing progress
- **Export CSV / XLSX** — export full results table
