"""Deprecated. Auto-updates were removed because pip-upgrades break
insightface / onnxruntime above Python 3.10.11. The Updates button in
``main_window`` no longer references this module. Kept only as a stub
to avoid breaking external imports.
"""

import logging

_logger = logging.getLogger("PhotoSortAI.update")


class UpdateWindow:  # pragma: no cover - retained for backward compatibility
    def __init__(self, *_args, **_kwargs):
        _logger.warning(
            "UpdateWindow is deprecated and intentionally a no-op. "
            "Auto-updates would break insightface/onnxruntime."
        )
