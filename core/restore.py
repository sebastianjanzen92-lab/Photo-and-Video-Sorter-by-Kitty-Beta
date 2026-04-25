"""JSON-based restore system for duplicate move operations."""

import json
import shutil
import os
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Callable
import logging

_logger = logging.getLogger("PhotoSortAI.restore")


def save_move_log(moves: List[Dict], mode: str, restore_dir: Path) -> Path:
    """Save a list of move records to a JSON log file.

    Args:
        moves: List of move dicts from DuplicateFinder.
        mode: 'sha256' or 'phash'.
        restore_dir: Directory for restore logs.

    Returns:
        Path to the created log file.
    """
    restore_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M")
    path = restore_dir / f"duplikate_{ts}.json"
    data = {
        "timestamp": datetime.now().isoformat(),
        "mode": mode,
        "total_moves": len(moves),
        "moves": moves
    }
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    _logger.info(f"Move log saved: {path} ({len(moves)} entries)")
    return path


def load_move_log(log_path: Path) -> Dict:
    """Load a move log from JSON file."""
    return json.loads(log_path.read_text(encoding="utf-8"))


def list_restore_logs(restore_dir: Path) -> List[Dict]:
    """List available restore logs with summary info.

    Returns list of {path, timestamp, mode, total_moves} sorted newest first.
    """
    if not restore_dir.exists():
        return []
    logs = []
    for f in sorted(restore_dir.glob("duplikate_*.json"), reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            logs.append({
                "path": str(f),
                "filename": f.name,
                "timestamp": data.get("timestamp", ""),
                "mode": data.get("mode", ""),
                "total_moves": data.get("total_moves", 0)
            })
        except Exception:
            pass
    return logs


def restore_moves(log_path: Path,
                  progress_fn: Optional[Callable] = None,
                  log_fn: Optional[Callable] = None,
                  drive_dialog_fn: Optional[Callable] = None) -> Dict:
    """Restore all moves from a log file back to original locations.

    Args:
        log_path: Path to the restore JSON log.
        progress_fn: Callback(done, total, text).
        log_fn: Callback for log messages.
        drive_dialog_fn: Callback(original_path) -> str that asks user
                         for alternative path when drive is missing.
                         Should return new base path or empty string to skip.

    Returns:
        Summary dict with restored/failed/skipped counts.
    """
    progress = progress_fn or (lambda *a: None)
    log = log_fn or _logger.info

    data = load_move_log(log_path)
    moves = data.get("moves", [])
    total = len(moves)
    restored = 0
    failed = 0
    skipped = 0

    log(f"Restoring {total} files from {log_path.name}...")

    for i, move in enumerate(moves):
        original = Path(move["original_path"])
        moved_to = Path(move["moved_to"])

        # Check if moved file still exists
        if not moved_to.exists():
            log(f"  SKIP: {moved_to.name} not found (already restored?)")
            skipped += 1
            progress(i + 1, total, f"Skipped: {moved_to.name}")
            continue

        # Check if drive/root exists
        target_dir = original.parent
        drive = Path(original.anchor)

        if not drive.exists():
            # Drive not available (USB removed etc.)
            if drive_dialog_fn:
                new_base = drive_dialog_fn(str(original))
                if new_base:
                    # Reconstruct path with new base
                    rel = original.relative_to(drive)
                    target_dir = Path(new_base) / rel.parent
                    original = Path(new_base) / rel
                else:
                    log(f"  SKIP: {original.name} - drive not available, user cancelled")
                    skipped += 1
                    progress(i + 1, total, f"Skipped: {original.name}")
                    continue
            else:
                log(f"  SKIP: {original.name} - drive {drive} not available")
                skipped += 1
                progress(i + 1, total, f"Skipped: {original.name}")
                continue

        # Create directory if missing
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            log(f"  FAILED: Cannot create {target_dir}: {e}")
            failed += 1
            progress(i + 1, total, f"Failed: {original.name}")
            continue

        # Move file back
        try:
            # Handle case where original already exists
            dest = original
            if dest.exists():
                dest = dest.with_stem(dest.stem + "_restored")
            shutil.move(str(moved_to), str(dest))
            restored += 1
            log(f"  RESTORED: {dest.name}")
        except Exception as e:
            log(f"  FAILED: {original.name}: {e}")
            failed += 1

        progress(i + 1, total, f"Restored: {original.name}")

    summary = {
        "total": total,
        "restored": restored,
        "failed": failed,
        "skipped": skipped
    }
    log(f"Restore complete: {restored} restored, {failed} failed, {skipped} skipped")
    return summary
