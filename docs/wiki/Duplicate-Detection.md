# Duplicate Detection

## Modes

### Exact (SHA256)

Byte-identical files. Two files are duplicates only if their SHA256 hash matches exactly. Fast, no false positives.

### Visual (pHash)

Perceptual hash comparison. Detects visually similar images even if they differ in resolution, compression, or minor edits. Slightly slower, may have rare false positives.

## Reference vs. No-Reference

### Reference Mode

1. Select a **reference folder** (protected — never modified)
2. Select one or more **check folders**
3. Files in check folders whose hash matches any reference file are moved to the output folder

Use case: "Remove from my import anything that already exists in my main library."

### No-Reference Mode

1. Leave reference folder empty
2. Select check folders
3. Within each duplicate group, the **best quality file** is kept (by resolution → file size → oldest mtime), others are moved

Use case: "Deduplicate within these folders, keeping the best copy."

## DB Cache

When enabled, uses already-indexed hashes from the project database instead of re-hashing. Only applies to files within the project's reference folder. Falls back to hashing on cache miss.

## DB Import

Load an external `photos.db` or `videos.db` as hash reference. Files in check folders whose hash appears in the imported DB are treated as duplicates.

## Restore

Every move operation is logged to `restore_logs/duplikate_<timestamp>.json`. To undo:

1. Open the **Restore** section on the Duplicates page
2. Select the log file
3. Click **Restore Selected** — all files are moved back to their original locations

## Multi-Folder Support

You can add multiple check folders. Each folder is scanned independently and checked against the reference (or against all other check folders in no-reference mode).
