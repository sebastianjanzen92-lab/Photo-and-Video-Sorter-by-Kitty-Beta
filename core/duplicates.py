"""Duplicate detection (SHA256 / pHash) with two modes:

* **Reference mode** – a protected reference folder is hashed first,
  any matching file inside the check folders is moved to the output.
* **No-reference mode** – all check folders are hashed together; in
  every duplicate group the *best* file is kept, the others are moved.

Both modes emit identical move records so the existing restore log
(``core.restore``) handles them interchangeably.
"""

import shutil
import threading
import time
from pathlib import Path
from typing import List, Dict, Callable, Optional, Tuple
import logging

from core.pipeline import (
    IMAGE_EXTS, VIDEO_EXTS,
    compute_sha256, compute_phash_from_path,
)

_logger = logging.getLogger("PhotoSortAI.duplicates")

MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS


def _quality_score(path: Path) -> Tuple[int, int, float]:
    """Return ``(pixels, file_size, -mtime)`` – higher is better.

    Pixel count is the primary criterion (resolution = quality), file
    size breaks ties, and an older mtime wins when both are equal
    (treated as "more original").
    """
    pixels = 0
    try:
        ext = path.suffix.lower()
        if ext in IMAGE_EXTS:
            from PIL import Image
            with Image.open(path) as img:
                w, h = img.size
                pixels = int(w) * int(h)
        elif ext in VIDEO_EXTS:
            import cv2
            cap = cv2.VideoCapture(str(path))
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            cap.release()
            pixels = w * h
    except Exception as e:
        _logger.debug(f"quality probe failed for {path.name}: {e}")
    try:
        st = path.stat()
        return (pixels, int(st.st_size), -st.st_mtime)
    except Exception:
        return (pixels, 0, 0.0)


class DuplicateFinder:
    """Finds duplicates via SHA256 (exact) or pHash (visual).

    Args:
        reference_folder: Path string or ``None``. ``None`` enables
            no-reference mode where the best file in every duplicate
            group inside ``check_folders`` is preserved.
    """

    def __init__(self, reference_folder: Optional[str],
                 check_folders: List[str],
                 output_folder: str,
                 mode: str = "sha256",
                 progress_fn: Optional[Callable] = None,
                 log_fn: Optional[Callable] = None,
                 index_cache: Optional[Dict[str, Tuple[Optional[str], Optional[str]]]] = None,
                 cache_ref_base: Optional[Path] = None,
                 reference_hash_map: Optional[Dict[str, str]] = None):
        self.reference: Optional[Path] = (
            Path(reference_folder) if reference_folder else None
        )
        self.check_folders = [Path(f) for f in check_folders]
        self.output = Path(output_folder) / "Duplikate"
        self.mode = mode
        self.progress_fn = progress_fn or (lambda *a: None)
        self.log_fn = log_fn or _logger.info
        self.index_cache = index_cache or {}
        self.cache_ref_base = cache_ref_base
        self.reference_hash_map: Dict[str, str] = reference_hash_map or {}
        self._cache_hits = 0
        self._cache_misses = 0
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()
        self.moves: List[Dict] = []

    def stop(self):
        self._stop_event.set()

    def pause(self):
        self._pause_event.clear()

    def resume(self):
        self._pause_event.set()

    # ── helpers ─────────────────────────────────────────────────────────

    def _scan_files(self, folder: Path) -> List[Path]:
        return [f for f in folder.rglob("*")
                if f.is_file() and f.suffix.lower() in MEDIA_EXTS]

    def _safe_move(self, src: Path, target_dir: Path) -> Path:
        target_dir.mkdir(parents=True, exist_ok=True)
        dest = target_dir / src.name
        counter = 1
        while dest.exists():
            dest = target_dir / f"{src.stem}_{counter}{src.suffix}"
            counter += 1
        shutil.move(str(src), str(dest))
        return dest

    def _lookup_cache(self, file_path: str) -> Optional[str]:
        """Return cached hash for ``file_path`` if it matches the active mode."""
        if not (self.index_cache and self.cache_ref_base):
            return None
        try:
            rel = str(Path(file_path).relative_to(self.cache_ref_base))
        except ValueError:
            return None
        cached = self.index_cache.get(rel)
        if not cached:
            return None
        sha, ph = cached
        val = sha if self.mode == "sha256" else ph
        return val or None

    def _compute_hash(self, file_path: str) -> str:
        cached = self._lookup_cache(file_path)
        if cached:
            self._cache_hits += 1
            return cached
        self._cache_misses += 1
        if self.mode == "sha256":
            return compute_sha256(file_path)
        return compute_phash_from_path(file_path)

    def _log_cache_summary(self):
        if not self.index_cache:
            return
        total = self._cache_hits + self._cache_misses
        if total:
            pct = self._cache_hits / total * 100
            self.log_fn(
                f"Cache: {self._cache_hits} hits / {self._cache_misses} misses "
                f"({pct:.0f}% hit rate)"
            )

    def _record_move(self, src: Path, kept_reference: str, h: str) -> Path:
        dest = self._safe_move(src, self.output)
        self.moves.append({
            "original_path": str(src),
            "moved_to": str(dest),
            "matched_reference": kept_reference,
            "match_type": self.mode,
            "file_size": dest.stat().st_size,
            "hash": h,
        })
        return dest

    # ── dispatcher ──────────────────────────────────────────────────────

    def run(self) -> List[Dict]:
        """Execute duplicate detection. Returns list of move records.

        Priority: imported DB hash map > reference folder > no-reference.
        """
        self.moves = []
        if self.reference_hash_map:
            return self._run_with_db_reference()
        if self.reference is not None:
            return self._run_with_reference()
        return self._run_without_reference()

    # ── DB reference mode ───────────────────────────────────────────────

    def _run_with_db_reference(self) -> List[Dict]:
        start_time = time.time()
        self.log_fn(f"DB reference: {len(self.reference_hash_map)} hashes loaded")

        # Scan once, reuse lists
        folder_file_map = {f: self._scan_files(f) for f in self.check_folders}
        total_check = sum(len(v) for v in folder_file_map.values())
        done = 0

        for folder in self.check_folders:
            if self._stop_event.is_set():
                break
            check_files = folder_file_map[folder]
            self.log_fn(f"Checking: {folder} ({len(check_files)} files)")

            for cf in check_files:
                if self._stop_event.is_set():
                    break
                self._pause_event.wait()
                h = self._compute_hash(str(cf))
                done += 1

                if h and h in self.reference_hash_map:
                    self._record_move(cf, self.reference_hash_map[h], h)
                    self.log_fn(f"  DUPLICATE: {cf.name} → Duplikate/")

                self._emit_eta(done, total_check, cf.name, start_time)

        self._log_cache_summary()
        self.log_fn(f"Done. {len(self.moves)} duplicates moved.")
        return self.moves

    # ── reference mode ──────────────────────────────────────────────────

    def _run_with_reference(self) -> List[Dict]:
        start_time = time.time()

        self.log_fn("Scanning reference folder...")
        ref_files = self._scan_files(self.reference)
        ref_hashes: Dict[str, str] = {}

        for i, rf in enumerate(ref_files):
            if self._stop_event.is_set():
                return self.moves
            self._pause_event.wait()
            h = self._compute_hash(str(rf))
            if h:
                ref_hashes[h] = str(rf)
            self.progress_fn(i + 1, len(ref_files),
                             f"Ref: {rf.name} | {i+1}/{len(ref_files)}")

        self.log_fn(f"Reference: {len(ref_hashes)} unique hashes from {len(ref_files)} files")

        folder_file_map = {f: self._scan_files(f) for f in self.check_folders}
        total_check = sum(len(v) for v in folder_file_map.values())
        done = 0

        for folder in self.check_folders:
            if self._stop_event.is_set():
                break
            check_files = folder_file_map[folder]
            self.log_fn(f"Checking: {folder} ({len(check_files)} files)")

            for cf in check_files:
                if self._stop_event.is_set():
                    break
                self._pause_event.wait()
                h = self._compute_hash(str(cf))
                done += 1

                if h and h in ref_hashes:
                    self._record_move(cf, ref_hashes[h], h)
                    self.log_fn(f"  DUPLICATE: {cf.name} → Duplikate/")

                self._emit_eta(done, total_check, cf.name, start_time)

        self._log_cache_summary()
        self.log_fn(f"Done. {len(self.moves)} duplicates moved.")
        return self.moves

    # ── no-reference mode ───────────────────────────────────────────────

    def _run_without_reference(self) -> List[Dict]:
        start_time = time.time()

        self.log_fn("No reference – scanning check folders...")
        all_files: List[Path] = []
        for folder in self.check_folders:
            all_files.extend(self._scan_files(folder))
        total = len(all_files)
        self.log_fn(f"Total files to hash: {total}")

        hash_to_paths: Dict[str, List[Path]] = {}
        for i, f in enumerate(all_files):
            if self._stop_event.is_set():
                return self.moves
            self._pause_event.wait()
            h = self._compute_hash(str(f))
            if h:
                hash_to_paths.setdefault(h, []).append(f)
            self._emit_eta(i + 1, total, f.name, start_time)

        groups = {h: paths for h, paths in hash_to_paths.items() if len(paths) > 1}
        self.log_fn(f"Hashing complete. {len(groups)} duplicate groups found.")

        # Move all but the best file in every group
        moved_count = 0
        for gi, (h, paths) in enumerate(groups.items()):
            if self._stop_event.is_set():
                break
            self._pause_event.wait()

            ranked = sorted(paths, key=_quality_score, reverse=True)
            keeper = ranked[0]
            losers = ranked[1:]

            self.log_fn(
                f"  Group {gi+1}/{len(groups)} ({len(paths)} files) "
                f"keep: {keeper.name}"
            )
            for loser in losers:
                if self._stop_event.is_set():
                    break
                try:
                    self._record_move(loser, str(keeper), h)
                    moved_count += 1
                    self.log_fn(f"    → moved {loser.name}")
                except Exception as e:
                    self.log_fn(f"    FAILED move {loser.name}: {e}")

            self.progress_fn(gi + 1, len(groups),
                             f"Group {gi+1}/{len(groups)} (moved {moved_count})")

        self._log_cache_summary()
        self.log_fn(f"Done. {moved_count} duplicates moved across "
                    f"{len(groups)} groups.")
        return self.moves

    # ── progress helper ────────────────────────────────────────────────

    def _emit_eta(self, done: int, total: int, name: str, start: float):
        elapsed = time.time() - start
        rate = done / elapsed if elapsed > 0 else 0
        remaining = (total - done) / rate if rate > 0 else 0
        eta = time.strftime("%H:%M:%S", time.gmtime(remaining))
        self.progress_fn(done, total, f"{name} | ETA {eta}")
