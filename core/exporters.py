"""Report exporters: CSV (stdlib) and XLSX (openpyxl).

Three report kinds:
- integrity: per-file SHA256 + status
- sort:      per-file source -> target folder + score
- duplicate: pairs/groups of duplicates with action
"""

import csv
from pathlib import Path
from typing import List, Dict, Optional
import logging

_logger = logging.getLogger("PhotoSortAI.export")


def _xlsx_available() -> bool:
    try:
        import openpyxl  # noqa: F401
        return True
    except ImportError:
        return False


def _write_xlsx(rows: List[Dict], headers: List[str], out_path: Path,
                title: str = "Report"):
    """Write a list of dict rows to xlsx via openpyxl."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]  # Excel sheet title limit

    # Header
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4A7A9A", end_color="4A7A9A",
                              fill_type="solid")
    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    # Data
    for row_idx, row in enumerate(rows, start=2):
        for col_idx, h in enumerate(headers, start=1):
            ws.cell(row=row_idx, column=col_idx, value=row.get(h, ""))

    # Auto-width
    for col_idx, h in enumerate(headers, start=1):
        max_len = len(str(h))
        for row in rows:
            v = str(row.get(h, ""))
            if len(v) > max_len:
                max_len = len(v)
        ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = \
            min(max_len + 2, 80)

    ws.freeze_panes = "A2"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))


def _write_csv(rows: List[Dict], headers: List[str], out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=headers, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


# ─── Integrity Report ────────────────────────────────────────────────────

INTEGRITY_HEADERS = ["path", "size", "sha256", "status", "error"]


def export_integrity(summary: Dict, out_path: Path,
                     fmt: str = "csv") -> Path:
    """Export integrity report. fmt: 'csv' or 'xlsx'."""
    rows = summary.get("files", [])
    if fmt == "xlsx":
        if not _xlsx_available():
            raise RuntimeError("openpyxl not installed")
        out = out_path.with_suffix(".xlsx")
        _write_xlsx(rows, INTEGRITY_HEADERS, out, title="Integrity")
    else:
        out = out_path.with_suffix(".csv")
        _write_csv(rows, INTEGRITY_HEADERS, out)
    return out


# ─── Sort Report ─────────────────────────────────────────────────────────

SORT_HEADERS = ["file", "target_folder", "score", "matched", "status", "error"]


def export_sort(rows: List[Dict], out_path: Path, fmt: str = "csv") -> Path:
    """Export per-file sort log."""
    if fmt == "xlsx":
        if not _xlsx_available():
            raise RuntimeError("openpyxl not installed")
        out = out_path.with_suffix(".xlsx")
        _write_xlsx(rows, SORT_HEADERS, out, title="Sort")
    else:
        out = out_path.with_suffix(".csv")
        _write_csv(rows, SORT_HEADERS, out)
    return out


# ─── Duplicate Report ────────────────────────────────────────────────────

DUP_HEADERS = ["src_path", "dst_path", "hash", "action", "ref_path"]


def export_duplicates(rows: List[Dict], out_path: Path,
                      fmt: str = "csv") -> Path:
    """Export duplicate-detection log."""
    if fmt == "xlsx":
        if not _xlsx_available():
            raise RuntimeError("openpyxl not installed")
        out = out_path.with_suffix(".xlsx")
        _write_xlsx(rows, DUP_HEADERS, out, title="Duplicates")
    else:
        out = out_path.with_suffix(".csv")
        _write_csv(rows, DUP_HEADERS, out)
    return out
