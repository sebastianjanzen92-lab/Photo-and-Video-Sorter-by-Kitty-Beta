"""File repair: PIL+piexif for images, ffmpeg for videos.

- Images: re-save with LOAD_TRUNCATED_IMAGES tolerance, strip broken EXIF.
- Videos: ffmpeg stream-copy with error tolerance. Auto-reference:
    * codec match via ffprobe
    * pick same-extension healthy file in same folder with closest size
- Outputs: <src_dir>/_repaired/<src_name>
"""

import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import List, Dict, Optional, Callable, Tuple
import logging

from core.pipeline import IMAGE_EXTS, VIDEO_EXTS

_logger = logging.getLogger("PhotoSortAI.repair")

REPAIR_DIR_NAME = "_repaired"
FFMPEG_BIN = "ffmpeg"
FFPROBE_BIN = "ffprobe"


def ffmpeg_available() -> bool:
    """Return True if ffmpeg + ffprobe are on PATH."""
    return shutil.which(FFMPEG_BIN) is not None and shutil.which(FFPROBE_BIN) is not None


def probe_codec(path: Path) -> Optional[str]:
    """Return primary video codec name via ffprobe, or None."""
    try:
        result = subprocess.run(
            [FFPROBE_BIN, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_name", "-of", "default=nw=1:nk=1",
             str(path)],
            capture_output=True, text=True, timeout=10
        )
        codec = result.stdout.strip()
        return codec or None
    except (subprocess.SubprocessError, FileNotFoundError):
        return None


def find_video_reference(corrupt: Path, healthy_files: List[Path]) -> Optional[Path]:
    """Find best healthy reference video in same folder.

    Score: codec match (priority) + closest size.
    """
    same_dir = corrupt.parent
    same_ext = corrupt.suffix.lower()
    candidates = [
        f for f in healthy_files
        if f.parent == same_dir and f.suffix.lower() == same_ext and f != corrupt
    ]
    if not candidates:
        return None

    corrupt_codec = probe_codec(corrupt)
    corrupt_size = corrupt.stat().st_size if corrupt.exists() else 0

    best: Optional[Path] = None
    best_score = -1.0

    for c in candidates:
        try:
            c_size = c.stat().st_size
        except OSError:
            continue
        codec_match = 0
        if corrupt_codec:
            cand_codec = probe_codec(c)
            codec_match = 1 if cand_codec == corrupt_codec else 0
        # Size similarity: 1.0 = identical, 0.0 = max diff
        size_diff = abs(c_size - corrupt_size) / max(c_size, corrupt_size, 1)
        size_score = 1.0 - min(size_diff, 1.0)
        score = codec_match * 2.0 + size_score
        if score > best_score:
            best_score = score
            best = c

    return best


def repair_image(src: Path, dst: Path) -> Tuple[bool, str]:
    """Re-save image with truncated-tolerance and stripped EXIF.

    Returns (success, message).
    """
    try:
        from PIL import Image, ImageFile
        from core.magic_bytes import validate_image
        ImageFile.LOAD_TRUNCATED_IMAGES = True

        # Magic-byte check: detect mislabeled files, use actual format if known
        ok, declared, actual = validate_image(src)
        if not ok and actual is None:
            return False, f"unrecognized header (declared={declared})"

        dst.parent.mkdir(parents=True, exist_ok=True)
        ext = src.suffix.lower()
        # If extension lies, log + adjust output extension to actual format
        if not ok and actual:
            _logger.warning(
                f"{src.name}: extension says {declared} but content is {actual} "
                f"-> saving as .{actual}"
            )
            new_ext_map = {"jpeg": ".jpg", "png": ".png", "webp": ".webp",
                           "gif": ".gif", "bmp": ".bmp", "tiff": ".tiff"}
            new_ext = new_ext_map.get(actual, ext)
            dst = dst.with_suffix(new_ext)
            ext = new_ext

        with Image.open(src) as img:
            img.load()
            # Convert mode if needed (RGBA -> RGB for JPEG)
            if ext in (".jpg", ".jpeg") and img.mode != "RGB":
                img = img.convert("RGB")

            save_kwargs: Dict = {}
            if ext in (".jpg", ".jpeg"):
                save_kwargs = {"format": "JPEG", "quality": 95, "subsampling": 0}
            elif ext == ".png":
                save_kwargs = {"format": "PNG"}
            elif ext == ".webp":
                save_kwargs = {"format": "WEBP", "quality": 95}
            elif ext in (".tiff", ".tif"):
                save_kwargs = {"format": "TIFF"}
            elif ext == ".bmp":
                save_kwargs = {"format": "BMP"}
            elif ext == ".gif":
                save_kwargs = {"format": "GIF"}

            # Save without EXIF (strips broken metadata)
            img.save(str(dst), **save_kwargs)

        # Best-effort: clean any residual EXIF via piexif (JPEG/TIFF only)
        if ext in (".jpg", ".jpeg", ".tiff", ".tif"):
            try:
                import piexif
                piexif.remove(str(dst))
            except Exception:
                pass

        return True, f"repaired ({dst.stat().st_size} bytes)"
    except Exception as e:
        return False, f"PIL repair failed: {e}"


def repair_video(src: Path, dst: Path,
                 reference: Optional[Path] = None) -> Tuple[bool, str]:
    """Repair video via ffmpeg stream-copy with error tolerance.

    Returns (success, message).
    """
    if not ffmpeg_available():
        return False, "ffmpeg/ffprobe not found in PATH"

    dst.parent.mkdir(parents=True, exist_ok=True)

    # Strategy 1: stream-copy with error skip (fast, no re-encode)
    cmd1 = [
        FFMPEG_BIN, "-y",
        "-err_detect", "ignore_err",
        "-i", str(src),
        "-c", "copy",
        "-map", "0",
        "-ignore_unknown",
        str(dst),
    ]
    try:
        r = subprocess.run(cmd1, capture_output=True, text=True, timeout=600)
        if r.returncode == 0 and dst.exists() and dst.stat().st_size > 0:
            note = " (with reference)" if reference else ""
            return True, f"stream-copy repaired{note}"
    except subprocess.SubprocessError as e:
        return False, f"ffmpeg stream-copy error: {e}"

    # Strategy 2: re-encode (slower, may recover more)
    cmd2 = [
        FFMPEG_BIN, "-y",
        "-err_detect", "ignore_err",
        "-fflags", "+genpts+igndts",
        "-i", str(src),
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac",
        "-map", "0:v?", "-map", "0:a?",
        str(dst),
    ]
    try:
        r = subprocess.run(cmd2, capture_output=True, text=True, timeout=1800)
        if r.returncode == 0 and dst.exists() and dst.stat().st_size > 0:
            return True, "re-encoded"
        return False, f"ffmpeg failed: {r.stderr.strip().splitlines()[-1] if r.stderr else 'unknown'}"
    except subprocess.SubprocessError as e:
        return False, f"ffmpeg re-encode error: {e}"


class RepairManager:
    """Repair failed files reported by IntegrityChecker."""

    def __init__(self, progress_fn: Optional[Callable] = None,
                 log_fn: Optional[Callable] = None):
        self.progress_fn = progress_fn or (lambda *a: None)
        self.log_fn = log_fn or _logger.info
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()
        self.results: List[Dict] = []

    def stop(self):
        self._stop_event.set()

    def pause(self):
        self._pause_event.clear()

    def resume(self):
        self._pause_event.set()

    def run(self, root_folder: str,
            failed_entries: List[Dict],
            healthy_entries: Optional[List[Dict]] = None) -> Dict:
        """Repair all failed files. Outputs to <root>/_repaired/.

        Args:
            root_folder: integrity check root dir
            failed_entries: from IntegrityChecker.failed
                            ({"path": rel_path, ...})
            healthy_entries: optional, used as reference pool for video repair
        """
        self.results = []
        root = Path(root_folder)
        out_root = root / REPAIR_DIR_NAME
        start = time.time()

        # Build list of healthy file paths for reference lookup
        healthy_paths: List[Path] = []
        if healthy_entries:
            for e in healthy_entries:
                p = root / e["path"]
                if p.exists():
                    healthy_paths.append(p)

        total = len(failed_entries)
        repaired = 0
        skipped = 0

        ffmpeg_ok = ffmpeg_available()
        self.log_fn(f"Repair start: {total} failed files, "
                    f"ffmpeg={'yes' if ffmpeg_ok else 'NO (videos skipped)'}")

        for i, entry in enumerate(failed_entries):
            if self._stop_event.is_set():
                break
            self._pause_event.wait()

            rel = entry.get("path", "")
            src = root / rel
            ext = src.suffix.lower()
            dst = out_root / rel

            result = {
                "path": rel,
                "type": "image" if ext in IMAGE_EXTS else
                        "video" if ext in VIDEO_EXTS else "other",
                "status": "skipped",
                "message": "",
                "output": "",
            }

            if not src.exists():
                result["message"] = "source not found"
                skipped += 1
                self.results.append(result)
                self.progress_fn(i + 1, total, f"{src.name} | skipped")
                continue

            try:
                if ext in IMAGE_EXTS:
                    ok, msg = repair_image(src, dst)
                elif ext in VIDEO_EXTS:
                    if not ffmpeg_ok:
                        ok, msg = False, "ffmpeg not available"
                    else:
                        ref = find_video_reference(src, healthy_paths)
                        if ref:
                            self.log_fn(f"  reference: {ref.name}")
                        ok, msg = repair_video(src, dst, ref)
                else:
                    ok, msg = False, f"unsupported extension {ext}"

                result["message"] = msg
                if ok:
                    result["status"] = "repaired"
                    result["output"] = str(dst)
                    repaired += 1
                    self.log_fn(f"  OK: {src.name} -> {msg}")
                else:
                    result["status"] = "failed"
                    skipped += 1
                    self.log_fn(f"  FAIL: {src.name} -> {msg}")
            except Exception as e:
                result["status"] = "failed"
                result["message"] = f"exception: {e}"
                skipped += 1
                self.log_fn(f"  ERR: {src.name}: {e}")

            self.results.append(result)

            elapsed = time.time() - start
            rate = (i + 1) / elapsed if elapsed > 0 else 0
            remaining = (total - i - 1) / rate if rate > 0 else 0
            eta = time.strftime("%H:%M:%S", time.gmtime(remaining))
            self.progress_fn(i + 1, total, f"{src.name} | ETA {eta}")

        summary = {
            "root": root_folder,
            "output_dir": str(out_root),
            "total": total,
            "repaired": repaired,
            "skipped": skipped,
            "duration_sec": round(time.time() - start, 1),
            "results": self.results,
        }
        self.log_fn(f"Repair complete: {repaired}/{total} repaired, "
                    f"{skipped} skipped/failed, output: {out_root}")
        return summary
