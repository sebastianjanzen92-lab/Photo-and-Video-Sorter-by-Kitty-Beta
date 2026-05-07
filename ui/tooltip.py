"""Tooltip widget for CustomTkinter with 2-second delay and proper cleanup."""

import tkinter as tk
from typing import Optional
from core.platform import get_font_family

_FONT = get_font_family()


class Tooltip:
    """Hover tooltip that appears after 2 seconds and disappears on leave/click/minimize."""

    def __init__(self, widget, text: str, delay: int = 2000):
        self.widget = widget
        self.text = text
        self.delay = delay
        self._tip: Optional[tk.Toplevel] = None
        self._after_id: Optional[str] = None
        widget.bind("<Enter>", self._on_enter)
        widget.bind("<Leave>", self._on_leave)
        widget.bind("<ButtonPress>", self._on_leave)
        widget.bind("<Unmap>", self._on_leave)
        widget.bind("<FocusOut>", self._on_leave)

    def _on_enter(self, event=None):
        self._cancel()
        self._after_id = self.widget.after(self.delay, self._show)

    def _on_leave(self, event=None):
        self._cancel()
        self._hide()

    def _show(self):
        if self._tip:
            return
        x = self.widget.winfo_rootx() + self.widget.winfo_width() // 2
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self._tip = tk.Toplevel(self.widget)
        self._tip.wm_overrideredirect(True)
        self._tip.wm_geometry(f"+{x}+{y}")
        self._tip.attributes("-topmost", True)
        label = tk.Label(self._tip, text=self.text, font=(_FONT, 9),
                         bg="#2d2d4a", fg="#d0d0e0", padx=8, pady=4,
                         relief="solid", borderwidth=1)
        label.pack()

    def _hide(self):
        if self._tip:
            self._tip.destroy()
            self._tip = None

    def _cancel(self):
        if self._after_id:
            self.widget.after_cancel(self._after_id)
            self._after_id = None

    def update_text(self, new_text: str):
        self.text = new_text
        if self._tip:
            self._hide()
