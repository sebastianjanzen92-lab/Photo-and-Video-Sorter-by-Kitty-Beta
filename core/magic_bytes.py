"""Magic-byte validation for image files (no external deps).

Reads first bytes and verifies declared extension matches actual content.
Catches misnamed/corrupt-header files before PIL/cv2 try to open them.
"""

from pathlib import Path
from typing import Optional, Tuple
import logging

_logger = logging.getLogger("PhotoSortAI.magic")

# (magic_offset, magic_bytes, type_name)
_SIGNATURES = [
    (0,  b"\xFF\xD8\xFF",                 "jpeg"),
    (0,  b"\x89PNG\r\n\x1a\n",            "png"),
    (0,  b"GIF87a",                       "gif"),
    (0,  b"GIF89a",                       "gif"),
    (0,  b"BM",                           "bmp"),
    (0,  b"II*\x00",                      "tiff"),  # little-endian
    (0,  b"MM\x00*",                      "tiff"),  # big-endian
    (0,  b"\x00\x00\x01\x00",             "ico"),
    (0,  b"\x00\x00\x02\x00",             "cur"),
    # WEBP: RIFF....WEBP (offset 8)
    (8,  b"WEBP",                         "webp"),
    # HEIC/HEIF: ....ftypheic/heix/mif1 etc. (offset 4)
    (4,  b"ftypheic",                     "heic"),
    (4,  b"ftypheix",                     "heic"),
    (4,  b"ftypmif1",                     "heif"),
    (4,  b"ftypmsf1",                     "heif"),
    (4,  b"ftypavif",                     "avif"),
]

# Map common extensions to expected types (set: ext may be one of these)
_EXT_TO_TYPE = {
    ".jpg":  {"jpeg"},
    ".jpeg": {"jpeg"},
    ".jpe":  {"jpeg"},
    ".png":  {"png"},
    ".gif":  {"gif"},
    ".bmp":  {"bmp"},
    ".tif":  {"tiff"},
    ".tiff": {"tiff"},
    ".webp": {"webp"},
    ".heic": {"heic", "heif"},
    ".heif": {"heic", "heif"},
    ".avif": {"avif"},
    ".ico":  {"ico"},
}

# How many bytes to read for detection (max signature offset + length)
_HEADER_READ = 16


def detect_image_type_from_header(head: bytes) -> Optional[str]:
    """Return detected image type from pre-read header bytes, or None."""
    if not head:
        return None
    for offset, sig, name in _SIGNATURES:
        if head[offset:offset + len(sig)] == sig:
            return name
    return None


def detect_image_type(path: Path) -> Optional[str]:
    """Return detected image type name (e.g. 'jpeg') or None if unknown.

    Reads first ``_HEADER_READ`` bytes only. Returns None on I/O error.
    """
    try:
        with open(path, "rb") as fh:
            head = fh.read(_HEADER_READ)
    except (OSError, IOError):
        return None
    return detect_image_type_from_header(head)


def validate_image(path: Path, header: Optional[bytes] = None
                   ) -> Tuple[bool, Optional[str], Optional[str]]:
    """Validate that a file's magic bytes match its extension.

    Returns:
        (matches, declared_type, actual_type)
        - matches: True if extension matches detected type, OR detected type
          is None (cannot decide → don't block).
        - declared_type: expected type from extension (e.g. 'jpeg'), or None
          if extension not in known map.
        - actual_type: detected type from magic bytes, or None.
    """
    ext = path.suffix.lower()
    expected = _EXT_TO_TYPE.get(ext)
    if header is not None:
        actual = detect_image_type_from_header(header)
    else:
        actual = detect_image_type(path)

    if actual is None:
        # Unknown header → don't block, let PIL try
        return True, (next(iter(expected)) if expected else None), None


    if expected is None:
        # Unknown extension → can't validate, assume OK
        return True, None, actual

    if actual in expected:
        return True, actual, actual

    return False, (next(iter(expected)) if expected else None), actual


def is_valid_image(path: Path) -> bool:
    """Convenience: True if extension matches magic bytes (or unknown header)."""
    ok, _, _ = validate_image(path)
    return ok
