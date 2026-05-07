"""EXIF metadata management: selective reading and secure erasure."""

import threading
import time
from pathlib import Path
from typing import List, Callable, Optional, Set
from PIL import Image
import logging

_logger = logging.getLogger("PhotoSortAI.exif")

# Distinct from the broader pipeline IMAGE_EXTS: only formats whose
# EXIF block we can rewrite are listed here.
EXIF_IMAGE_EXTS = {".jpg", ".jpeg", ".tiff", ".webp", ".png"}

GPS_TAGS = {
    0x0000, 0x0001, 0x0002, 0x0003, 0x0004, 0x0005, 0x0006, 0x0007,
    0x0008, 0x0009, 0x000A, 0x000B, 0x000C, 0x000D, 0x000E, 0x000F,
    0x0010, 0x0011, 0x0012, 0x0013, 0x0014, 0x001B, 0x001C, 0x001D, 0x001E
}

DEVICE_TAGS = {
    "Make", "Model", "Software", "HostComputer",
    "CameraSerialNumber", "LensMake", "LensModel", "LensSerialNumber",
    "BodySerialNumber", "ImageUniqueID"
}

DATE_TAGS = {
    "DateTime", "DateTimeOriginal", "DateTimeDigitized",
    "OffsetTime", "OffsetTimeOriginal", "OffsetTimeDigitized"
}

CAMERA_TAGS = {
    "FNumber", "ExposureTime", "ISOSpeedRatings", "FocalLength",
    "FocalLengthIn35mmFilm", "ApertureValue", "ShutterSpeedValue",
    "ExposureBiasValue", "MeteringMode", "Flash", "WhiteBalance"
}

NULL_PADDING = b"\x00" * 8


class ExifManager:
    """Manages EXIF data reading and selective secure erasure."""

    def __init__(self, progress_fn: Optional[Callable] = None,
                 log_fn: Optional[Callable] = None):
        self.progress_fn = progress_fn or (lambda *a: None)
        self.log_fn = log_fn or _logger.info
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()

    def stop(self):
        self._stop_event.set()

    def pause(self):
        self._pause_event.clear()

    def resume(self):
        self._pause_event.set()

    def scan_files(self, folder: str) -> List[Path]:
        """Find all supported image files in folder."""
        files: List[Path] = []
        for f in Path(folder).rglob("*"):
            if f.is_file() and f.suffix.lower() in EXIF_IMAGE_EXTS:
                files.append(f)
        return sorted(files)

    def erase_exif(self, folder: str, remove_gps: bool = True,
                   remove_device: bool = True, remove_date: bool = False,
                   remove_camera: bool = False) -> int:
        try:
            import piexif  # noqa: F401
            return self._erase_with_piexif(folder, remove_gps, remove_device,
                                           remove_date, remove_camera)
        except ImportError:
            return self._erase_with_pillow(folder, remove_gps, remove_device,
                                           remove_date, remove_camera)

    def _erase_with_pillow(self, folder: str, remove_gps: bool,
                           remove_device: bool, remove_date: bool,
                           remove_camera: bool) -> int:
        """Fallback: strip all EXIF by re-saving without metadata."""
        files = self.scan_files(folder)
        modified = 0
        start_time = time.time()

        for i, f in enumerate(files):
            if self._stop_event.is_set():
                break
            self._pause_event.wait()
            try:
                with Image.open(f) as img:
                    data = list(img.getdata())
                    clean = Image.new(img.mode, img.size)
                    clean.putdata(data)
                    ext = f.suffix.lower()
                    if ext in (".jpg", ".jpeg"):
                        clean.save(str(f), "JPEG", quality=95, subsampling=0)
                    elif ext == ".png":
                        clean.save(str(f), "PNG")
                    elif ext == ".webp":
                        clean.save(str(f), "WEBP", quality=95)
                    else:
                        clean.save(str(f))
                modified += 1
            except Exception as e:
                self.log_fn(f"  Error: {f.name}: {e}")

            self._emit_progress(i, len(files), f.name, start_time)

        self.log_fn(f"EXIF erase complete: {modified}/{len(files)} files modified")
        return modified

    def _erase_with_piexif(self, folder: str, remove_gps: bool,
                           remove_device: bool, remove_date: bool,
                           remove_camera: bool) -> int:
        """Selective EXIF removal using piexif library."""
        import piexif
        files = self.scan_files(folder)
        modified = 0
        start_time = time.time()

        for i, f in enumerate(files):
            if self._stop_event.is_set():
                break
            self._pause_event.wait()
            if f.suffix.lower() not in (".jpg", ".jpeg"):
                continue
            try:
                exif_dict = piexif.load(str(f))
                changed = False

                if remove_gps and "GPS" in exif_dict:
                    exif_dict["GPS"] = {}
                    changed = True

                if remove_device:
                    changed |= self._remove_tags_from_ifds(
                        exif_dict, ("0th", "Exif", "1st"), DEVICE_TAGS, piexif)
                if remove_date:
                    changed |= self._remove_tags_from_ifds(
                        exif_dict, ("0th", "Exif"), DATE_TAGS, piexif)
                if remove_camera:
                    changed |= self._remove_tags_from_ifds(
                        exif_dict, ("0th", "Exif"), CAMERA_TAGS, piexif)

                if changed:
                    exif_bytes = piexif.dump(exif_dict)
                    piexif.insert(exif_bytes, str(f))
                    modified += 1
            except Exception as e:
                self.log_fn(f"  Error: {f.name}: {e}")

            self._emit_progress(i, len(files), f.name, start_time)

        self.log_fn(f"EXIF erase complete: {modified}/{len(files)} files modified")
        return modified

    @staticmethod
    def _remove_tags_from_ifds(exif_dict: dict, ifds: tuple,
                               tag_names: Set[str], piexif_mod) -> bool:
        """Overwrite then drop matching tags across given IFDs.

        Returns True if any tag was removed.
        """
        changed = False
        for ifd in ifds:
            ifd_dict = exif_dict.get(ifd)
            if not ifd_dict:
                continue
            for tag in list(ifd_dict.keys()):
                tag_name = piexif_mod.TAGS.get(ifd, {}).get(tag, {}).get("name", "")
                if tag_name in tag_names:
                    ifd_dict[tag] = NULL_PADDING
                    del ifd_dict[tag]
                    changed = True
        return changed

    def _emit_progress(self, idx: int, total: int, name: str, start: float):
        elapsed = time.time() - start
        done = idx + 1
        rate = done / elapsed if elapsed > 0 else 0
        remaining = (total - done) / rate if rate > 0 else 0
        eta = time.strftime("%H:%M:%S", time.gmtime(remaining))
        self.progress_fn(done, total, f"{name} | ETA {eta}")
