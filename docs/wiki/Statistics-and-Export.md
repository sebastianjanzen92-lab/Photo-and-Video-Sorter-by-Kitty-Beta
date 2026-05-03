# Statistics & Export

## Project Statistics

The Statistics page shows an overview of the current project:

- Total indexed files (photos + videos)
- Files per reference folder
- Match rate distribution
- Face clusters found
- Sort history

Click **Refresh** to reload from the project database.

## HTML Report

Click **Export HTML Report** to generate a standalone HTML file with:

- Project summary
- Folder distribution charts
- Sort statistics

The HTML file is self-contained (no external dependencies) and can be opened in any browser.

## Report Exports

All long-running operations support CSV and XLSX export:

| Report Type | Contents |
|-------------|----------|
| **Sort** | Source path → target folder + similarity score |
| **Integrity** | File path + SHA256 + status (OK/FAILED) |
| **Duplicates** | Duplicate groups with hash, paths, and action taken |

XLSX reports include formatted headers and auto-sized columns (via openpyxl).
