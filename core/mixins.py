"""Reusable mixins for worker classes."""

import threading


class PausableWorker:
    """Mixin providing stop/pause/resume primitives.

    Subclasses must call ``PausableWorker.__init__(self)`` from their own
    ``__init__``. Use ``_wait_if_paused()`` inside loops to block while paused
    and ``self._stop_event.is_set()`` (or ``is_stopped``) to break out.
    """

    def __init__(self):
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()  # not paused initially

    def stop(self):
        """Signal worker to stop at next checkpoint."""
        self._stop_event.set()

    def pause(self):
        """Block worker at next ``_wait_if_paused()`` call."""
        self._pause_event.clear()

    def resume(self):
        """Resume from paused state."""
        self._pause_event.set()

    def _wait_if_paused(self):
        """Block until resumed (no-op if not paused)."""
        self._pause_event.wait()

    @property
    def is_stopped(self) -> bool:
        return self._stop_event.is_set()

    @property
    def is_paused(self) -> bool:
        return not self._pause_event.is_set()
