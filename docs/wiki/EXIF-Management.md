# EXIF Management

## Overview

The EXIF page allows selective, permanent erasure of metadata from image files. This is useful for privacy (removing GPS data before sharing) or anonymization.

## Supported Formats

JPG, JPEG, TIFF, WebP, PNG

## Erasable Categories

| Category | What's removed |
|----------|---------------|
| **GPS / Geolocation** | Latitude, longitude, altitude, all GPS tags |
| **Device Info** | Make, Model, Software, HostComputer, serial numbers |
| **Date / Time** | DateTime, DateTimeOriginal, DateTimeDigitized, timezone offsets |
| **Camera Settings** | FNumber, ExposureTime, ISO, FocalLength, Flash, WhiteBalance, etc. |

You can select any combination of categories.

## Safety

- **Double confirmation** required before erasure starts
- The operation is **permanent** — original EXIF bytes are overwritten with null padding
- No backup is created (by design — the point is secure erasure)

## Warning About Dates

Erasing Date/Time metadata removes creation timestamps. If you plan to sort files by date later, keep this category unchecked.

## Processing

Files are processed recursively within the selected folder. Each file's EXIF is loaded via `piexif`, the selected tag groups are removed, and the file is re-saved with the cleaned EXIF block.
