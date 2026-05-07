"""File integrity checking: SHA256 verification, readability test, checksums export."""

import hashlib
import threading
import time
import cv2
from pathlib import Path
from PIL import Image
from typing import List, Dict, Callable, Optional
from datetime import datetime
import logging

from core.pipeline import IMAGE_EXTS, VIDEO_EXTS, CHUNK_SIZE
from core.magic_bytes import validate_image

_logger = logging.getLogger("PhotoSortAI.integrity")


class IntegrityChecker:
    """Checks file integrity and generates checksums for archival."""

    def __init__(self, progress_fn: Optional[Callable] = None,
                 log_fn: Optional[Callable] = None):
        self.progress_fn = progress_fn or (lambda *a: None)
        self.log_fn = log_fn or _logger.info
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()
        self.results: List[Dict] = []
        self.failed: List[Dict] = []

    def stop(self):
        self._stop_event.set()

    def pause(self):
        self._pause_event.clear()

    def resume(self):
        self._pause_event.set()

    def run(self, folder: str) -> Dict:
        """Run integrity check on all files in folder."""
        self.results = []
        self.failed = []
        root = Path(folder)
        start_time = time.time()

        all_files = sorted(f for f in root.rglob("*") if f.is_file())
        total = len(all_files)
        total_size = 0
        passed = 0

        self.log_fn(f"Integrity check: {total} files in {folder}")

        for i, f in enumerate(all_files):
            if self._stop_event.is_set():
                break
            self._pause_event.wait()

            result = {
                "path": str(f.relative_to(root)),
                "size": 0,
                "sha256": "",
                "status": "OK",
                "error": "",
            }

            try:
                h = hashlib.sha256()
                size = 0
                header = b""
                with open(f, "rb") as fh:
                    first = True
                    for chunk in iter(lambda: fh.read(CHUNK_SIZE), b""):
                        if first:
                            header = chunk[:16]
                            first = False
                        h.update(chunk)
                        size += len(chunk)
                result["sha256"] = h.hexdigest()
                result["size"] = size
                total_size += size

                ext = f.suffix.lower()
                if ext in IMAGE_EXTS:
                    # Reuse header from SHA256 pass for magic-byte check
                    ok, declared, actual = validate_image(f, header=header)
                    if not ok:
                        raise ValueError(
                            f"magic mismatch: declared={declared}, actual={actual or 'unknown'}"
                        )
                    with Image.open(f) as img:
                        img.load()
                elif ext in VIDEO_EXTS:
                    cap = cv2.VideoCapture(str(f))
                    ret, _ = cap.read()
                    cap.release()
                    if not ret:
                        raise ValueError("Cannot read first frame")

                passed += 1
            except Exception as e:
                result["status"] = "FAILED"
                result["error"] = str(e)
                self.failed.append(result)
                self.log_fn(f"  FAILED: {f.name}: {e}")

            self.results.append(result)

            elapsed = time.time() - start_time
            rate = (i + 1) / elapsed if elapsed > 0 else 0
            remaining = (total - i - 1) / rate if rate > 0 else 0
            eta = time.strftime("%H:%M:%S", time.gmtime(remaining))
            self.progress_fn(i + 1, total, f"{f.name} | ETA {eta}")

        summary = {
            "folder": folder,
            "timestamp": datetime.now().isoformat(),
            "total_files": total,
            "passed": passed,
            "failed": len(self.failed),
            "total_size_bytes": total_size,
            "total_size_gb": round(total_size / (1024 ** 3), 2),
            "duration_sec": round(time.time() - start_time, 1),
            "files": self.results,
            "failed_files": self.failed,
        }

        self.log_fn(f"Integrity check complete: {passed}/{total} passed, "
                    f"{len(self.failed)} failed, {summary['total_size_gb']} GB")
        return summary

    def export_checksums(self, summary: Dict, output_path: str):
        """Export SHA256 checksums in sha256sum-compatible format."""
        p = Path(output_path)
        p.parent.mkdir(parents=True, exist_ok=True)

        with open(str(p), "w", encoding="utf-8") as f:
            for entry in summary["files"]:
                if entry["sha256"]:
                    f.write(f"{entry['sha256']} *{entry['path']}\n")

        summary_path = p.with_suffix(".summary.txt")
        with open(str(summary_path), "w", encoding="utf-8") as f:
            f.write("PhotoSort AI - Integrity Report\n")
            f.write(f"{'=' * 50}\n")
            f.write(f"Folder: {summary['folder']}\n")
            f.write(f"Date: {summary['timestamp']}\n")
            f.write(f"Total files: {summary['total_files']}\n")
            f.write(f"Passed: {summary['passed']}\n")
            f.write(f"Failed: {summary['failed']}\n")
            f.write(f"Total size: {summary['total_size_gb']} GB\n")
            f.write(f"Duration: {summary['duration_sec']}s\n")
            if summary["failed_files"]:
                f.write("\nFailed files:\n")
                for ff in summary["failed_files"]:
                    f.write(f"  {ff['path']}: {ff['error']}\n")

        self.log_fn(f"Checksums exported to {p}")
        self.log_fn(f"Summary exported to {summary_path}")
