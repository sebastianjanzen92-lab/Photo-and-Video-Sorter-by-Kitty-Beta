"""Base class for UI pages with common log/progress helpers."""

import time
import logging

_logger = logging.getLogger("PhotoSortAI.ui")


class BasePage:
    """Common parent for pages with a ``log_box``, ``progress`` bar,
    and ``progress_label``.

    Subclasses must implement ``_build_ui()`` and ensure these widgets exist
    on ``self`` after it returns. ``log()`` and ``_update_progress()`` then
    work uniformly across pages.
    """

    def __init__(self, parent, main_window):
        self.parent = parent
        self.mw = main_window
        self._build_ui()

    def _build_ui(self):
        raise NotImplementedError

    def log(self, text: str):
        """Append a timestamped line to ``self.log_box`` and the file logger."""
        ts = time.strftime("%H:%M:%S")
        msg = f"[{ts}] {text}"
        _logger.info(text)
        if hasattr(self, "log_box") and self.log_box is not None:
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")

    def _update_progress(self, done: int, total: int, text: str = ""):
        """Update progress bar + label. No-op if widgets are missing."""
        if hasattr(self, "progress") and self.progress is not None and total > 0:
            self.progress.set(done / total)
        if hasattr(self, "progress_label") and self.progress_label is not None:
            pct = int(done / total * 100) if total else 0
            self.progress_label.configure(text=f"{done}/{total} ({pct}%)  {text}")
