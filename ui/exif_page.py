"""Page 3 – EXIF Erase: Selective metadata removal with double confirmation."""

import threading
import time
import customtkinter as ctk
from tkinter import filedialog, StringVar, BooleanVar
from pathlib import Path
import logging

from ui.tooltip import Tooltip
from core.exif_manager import ExifManager
from core.platform import get_font_family

_FONT = get_font_family()

_logger = logging.getLogger("PhotoSortAI.exif_page")


class ExifPage:
    """EXIF metadata erasure page with selective options."""

    def __init__(self, parent, main_window):
        self.parent = parent
        self.mw = main_window
        self._manager: ExifManager = None
        self._thread = None
        self._build_ui()

    def _build_ui(self):
        t = self.mw.t

        # Folder selector
        folder_frame = ctk.CTkFrame(self.parent)
        folder_frame.pack(fill="x", padx=10, pady=(10, 5))
        self.lbl_folder = ctk.CTkLabel(folder_frame, text=t["exif_folder_title"],
                                        font=(_FONT, 13, "bold"))
        self.lbl_folder.pack(anchor="w", padx=10, pady=(8, 2))
        row = ctk.CTkFrame(folder_frame, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(2, 8))
        self.folder_var = StringVar(value="")
        ctk.CTkEntry(row, textvariable=self.folder_var, width=600).pack(side="left", fill="x", expand=True)
        self.btn_browse = ctk.CTkButton(row, text=t["exif_btn_browse"], width=80,
                                         command=self._browse)
        self.btn_browse.pack(side="left", padx=5)

        # EXIF options
        opt_frame = ctk.CTkFrame(self.parent)
        opt_frame.pack(fill="x", padx=10, pady=5)
        self.lbl_options = ctk.CTkLabel(opt_frame, text=t["exif_options_title"],
                                         font=(_FONT, 13, "bold"))
        self.lbl_options.pack(anchor="w", padx=10, pady=(8, 2))

        self.gps_var = BooleanVar(value=True)
        self.device_var = BooleanVar(value=True)
        self.date_var = BooleanVar(value=False)
        self.camera_var = BooleanVar(value=False)

        cb_frame = ctk.CTkFrame(opt_frame, fg_color="transparent")
        cb_frame.pack(anchor="w", padx=20, pady=5)

        self.cb_gps = ctk.CTkCheckBox(cb_frame, text=t["exif_gps"], variable=self.gps_var)
        self.cb_gps.pack(anchor="w", pady=3)
        self._tt_gps = Tooltip(self.cb_gps, t["exif_gps_tooltip"])

        self.cb_dev = ctk.CTkCheckBox(cb_frame, text=t["exif_device"], variable=self.device_var)
        self.cb_dev.pack(anchor="w", pady=3)
        self._tt_dev = Tooltip(self.cb_dev, t["exif_device_tooltip"])

        self.cb_date = ctk.CTkCheckBox(cb_frame, text=t["exif_date"], variable=self.date_var)
        self.cb_date.pack(anchor="w", pady=3)
        self._tt_date = Tooltip(self.cb_date, t["exif_date_tooltip"])

        self.cb_cam = ctk.CTkCheckBox(cb_frame, text=t["exif_camera"], variable=self.camera_var)
        self.cb_cam.pack(anchor="w", pady=3)
        self._tt_cam = Tooltip(self.cb_cam, t["exif_camera_tooltip"])

        ctk.CTkLabel(opt_frame, text="", font=(_FONT, 1)).pack(pady=4)

        # Warning
        warn_frame = ctk.CTkFrame(self.parent, fg_color="#332200")
        warn_frame.pack(fill="x", padx=10, pady=5)
        self.lbl_warning = ctk.CTkLabel(
            warn_frame, text=t["exif_warning"],
            font=(_FONT, 11), text_color="#ffcc00", wraplength=700)
        self.lbl_warning.pack(padx=10, pady=10)

        # Buttons
        btn_frame = ctk.CTkFrame(self.parent, fg_color="transparent")
        btn_frame.pack(fill="x", padx=10, pady=5)
        self.btn_erase = ctk.CTkButton(
            btn_frame, text=t["exif_btn_erase"], height=40,
            font=(_FONT, 14), fg_color="#cc6600",
            hover_color="#bb5500", command=self._confirm_erase)
        self.btn_erase.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.btn_stop = ctk.CTkButton(
            btn_frame, text=t["exif_btn_stop"], width=80, height=40,
            fg_color="#aa3333", hover_color="#cc4444", command=self._stop)
        self.btn_stop.pack(side="left")

        # Progress
        self.progress = ctk.CTkProgressBar(self.parent)
        self.progress.pack(fill="x", padx=10, pady=(5, 2))
        self.progress.set(0)
        self.progress_label = ctk.CTkLabel(self.parent, text="", font=(_FONT, 10))
        self.progress_label.pack(anchor="e", padx=10)

        # Log
        self.log_box = ctk.CTkTextbox(self.parent, height=150, font=("Consolas", 10))
        self.log_box.pack(fill="both", expand=True, padx=10, pady=(5, 10))

    def log(self, text: str):
        ts = time.strftime("%H:%M:%S")
        msg = f"[{ts}] {text}"
        self.mw.tk_call(self._append_log, msg)

    def _append_log(self, msg: str):
        try:
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
        except Exception:
            pass

    def _update_progress(self, done: int, total: int, text: str = ""):
        self.mw.tk_call(self._apply_progress, done, total, text)

    def _apply_progress(self, done: int, total: int, text: str):
        try:
            if total > 0:
                self.progress.set(done / total)
            pct = int(done / total * 100) if total else 0
            self.progress_label.configure(text=f"{done}/{total} ({pct}%)  {text}")
        except Exception:
            pass

    def _browse(self):
        d = filedialog.askdirectory(title="Select Folder for EXIF Erasure")
        if d:
            self.folder_var.set(d)
            manager = ExifManager()
            files = manager.scan_files(d)
            self.log(f"Found {len(files)} image files in folder.")

    def _confirm_erase(self):
        """Double confirmation before EXIF erasure."""
        t = self.mw.t
        if not self.folder_var.get():
            self.log(t["exif_log_select"])
            return

        categories = []
        if self.gps_var.get():
            categories.append("GPS/Geolocation")
        if self.device_var.get():
            categories.append("Device Info")
        if self.date_var.get():
            categories.append("Date/Time")
        if self.camera_var.get():
            categories.append("Camera Settings")
        if not categories:
            self.log(t["exif_log_select_category"])
            return

        # First confirmation
        dialog1 = ctk.CTkToplevel(self.parent)
        dialog1.title(t["exif_confirm1_title"])
        dialog1.geometry("450x200")
        dialog1.transient(self.mw.root)
        dialog1.grab_set()
        ctk.CTkLabel(
            dialog1,
            text=f"Are you sure you want to erase:\n\n"
                 f"• {chr(10).join(categories)}\n\n"
                 f"from all images in:\n{self.folder_var.get()}",
            wraplength=400, justify="left").pack(pady=15)
        btn_row = ctk.CTkFrame(dialog1, fg_color="transparent")
        btn_row.pack(pady=5)

        def second_confirm():
            dialog1.destroy()
            manager = ExifManager()
            count = len(manager.scan_files(self.folder_var.get()))
            dialog2 = ctk.CTkToplevel(self.parent)
            dialog2.title(t["exif_confirm2_title"])
            dialog2.geometry("450x150")
            dialog2.transient(self.mw.root)
            dialog2.grab_set()
            ctk.CTkLabel(
                dialog2,
                text=f"FINAL WARNING:\n{count} files will be modified permanently.\n"
                     f"This CANNOT be undone!",
                font=(_FONT, 12, "bold"),
                text_color="#ff4444", wraplength=400).pack(pady=15)
            btn_row2 = ctk.CTkFrame(dialog2, fg_color="transparent")
            btn_row2.pack(pady=5)
            ctk.CTkButton(
                btn_row2, text=t["exif_confirm2_yes"],
                fg_color="#cc3300", hover_color="#aa2200",
                command=lambda: (dialog2.destroy(), self._run_erase())
            ).pack(side="left", padx=10)
            ctk.CTkButton(
                btn_row2, text=t["exif_confirm2_cancel"],
                command=dialog2.destroy).pack(side="left", padx=10)

        ctk.CTkButton(btn_row, text=t["exif_confirm1_yes"], fg_color="#cc6600",
                       command=second_confirm).pack(side="left", padx=10)
        ctk.CTkButton(btn_row, text=t["exif_confirm1_cancel"],
                       command=dialog1.destroy).pack(side="left", padx=10)

    def _run_erase(self):
        def run():
            self._manager = ExifManager(progress_fn=self._update_progress, log_fn=self.log)
            modified = self._manager.erase_exif(
                self.folder_var.get(),
                remove_gps=self.gps_var.get(),
                remove_device=self.device_var.get(),
                remove_date=self.date_var.get(),
                remove_camera=self.camera_var.get())
            self.log(f"EXIF erasure complete: {modified} files modified.")

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def apply_lang(self, t: dict):
        self.lbl_folder.configure(text=t["exif_folder_title"])
        self.btn_browse.configure(text=t["exif_btn_browse"])
        self.lbl_options.configure(text=t["exif_options_title"])
        self.cb_gps.configure(text=t["exif_gps"])
        self._tt_gps.update_text(t["exif_gps_tooltip"])
        self.cb_dev.configure(text=t["exif_device"])
        self._tt_dev.update_text(t["exif_device_tooltip"])
        self.cb_date.configure(text=t["exif_date"])
        self._tt_date.update_text(t["exif_date_tooltip"])
        self.cb_cam.configure(text=t["exif_camera"])
        self._tt_cam.update_text(t["exif_camera_tooltip"])
        self.lbl_warning.configure(text=t["exif_warning"])
        self.btn_erase.configure(text=t["exif_btn_erase"])
        self.btn_stop.configure(text=t["exif_btn_stop"])

    def _stop(self):
        if self._manager:
            self._manager.stop()
            self.log(self.mw.t["exif_log_stopping"])
