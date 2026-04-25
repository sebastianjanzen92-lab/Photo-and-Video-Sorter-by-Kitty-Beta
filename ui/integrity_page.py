"""Page 4 – Integrity Check: SHA256 verification and checksums export for M-Disc."""

import threading
import time
import customtkinter as ctk
from tkinter import filedialog, StringVar
from pathlib import Path
import logging

from ui.tooltip import Tooltip
from core.integrity import IntegrityChecker

_logger = logging.getLogger("PhotoSortAI.integ_page")


class IntegrityPage:
    """File integrity verification page with checksum export."""

    def __init__(self, parent, main_window):
        self.parent = parent
        self.mw = main_window
        self._checker: IntegrityChecker = None
        self._thread = None
        self._last_summary = None
        self._build_ui()

    def _build_ui(self):
        t = self.mw.t

        # Folder selector
        folder_frame = ctk.CTkFrame(self.parent)
        folder_frame.pack(fill="x", padx=10, pady=(10, 5))
        self.lbl_folder = ctk.CTkLabel(folder_frame, text=t["integ_folder_title"],
                                        font=("Segoe UI", 13, "bold"))
        self.lbl_folder.pack(anchor="w", padx=10, pady=(8, 2))
        row = ctk.CTkFrame(folder_frame, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(2, 8))
        self.folder_var = StringVar(value="")
        ctk.CTkEntry(row, textvariable=self.folder_var, width=600).pack(
            side="left", fill="x", expand=True)
        self.btn_browse = ctk.CTkButton(row, text=t["integ_btn_browse"], width=80,
                                         command=self._browse)
        self.btn_browse.pack(side="left", padx=5)

        # Buttons
        btn_frame = ctk.CTkFrame(self.parent, fg_color="transparent")
        btn_frame.pack(fill="x", padx=10, pady=5)
        self.btn_start = ctk.CTkButton(btn_frame, text=t["integ_btn_start"], height=40,
                                        font=("Segoe UI", 14), command=self._start)
        self.btn_start.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.btn_pause = ctk.CTkButton(btn_frame, text=t["integ_btn_pause"], width=80, height=40,
                                        fg_color="#cc9900", hover_color="#bb8800",
                                        command=self._toggle_pause)
        self.btn_pause.pack(side="left", padx=5)
        self.btn_stop = ctk.CTkButton(btn_frame, text=t["integ_btn_stop"], width=80, height=40,
                                       fg_color="#aa3333", hover_color="#cc4444",
                                       command=self._stop)
        self.btn_stop.pack(side="left")

        # Progress
        self.progress = ctk.CTkProgressBar(self.parent)
        self.progress.pack(fill="x", padx=10, pady=(5, 2))
        self.progress.set(0)
        self.progress_label = ctk.CTkLabel(self.parent, text="", font=("Segoe UI", 10))
        self.progress_label.pack(anchor="e", padx=10)

        # Results display
        results_frame = ctk.CTkFrame(self.parent)
        results_frame.pack(fill="x", padx=10, pady=5)
        self.lbl_results_title = ctk.CTkLabel(results_frame, text=t["integ_results_title"],
                                               font=("Segoe UI", 13, "bold"))
        self.lbl_results_title.pack(anchor="w", padx=10, pady=(8, 2))
        self.results_label = ctk.CTkLabel(results_frame, text=t["integ_no_check"],
                                           font=("Segoe UI", 11), justify="left")
        self.results_label.pack(anchor="w", padx=10, pady=(2, 4))

        # Export button
        self.btn_export = ctk.CTkButton(results_frame, text=t["integ_btn_export"], width=160,
                                         state="disabled", command=self._export)
        self.btn_export.pack(anchor="w", padx=10, pady=(2, 8))
        self._tt_export = Tooltip(self.btn_export, t["integ_export_tooltip"])

        # Log
        self.log_box = ctk.CTkTextbox(self.parent, height=180, font=("Consolas", 10))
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
        d = filedialog.askdirectory(title="Select Folder for Integrity Check")
        if d:
            self.folder_var.set(d)

    def _start(self):
        if not self.folder_var.get():
            self.log(self.mw.t["integ_log_select"])
            return

        def run():
            self._checker = IntegrityChecker(
                progress_fn=self._update_progress, log_fn=self.log)
            summary = self._checker.run(self.folder_var.get())
            self._last_summary = summary
            text = (f"Total: {summary['total_files']}  |  "
                    f"Passed: {summary['passed']}  |  "
                    f"Failed: {summary['failed']}  |  "
                    f"Size: {summary['total_size_gb']} GB  |  "
                    f"Duration: {summary['duration_sec']}s")
            self.mw.tk_call(self.results_label.configure, text=text)
            self.mw.tk_call(self.btn_export.configure, state="normal")

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def apply_lang(self, t: dict):
        self.lbl_folder.configure(text=t["integ_folder_title"])
        self.btn_browse.configure(text=t["integ_btn_browse"])
        self.btn_start.configure(text=t["integ_btn_start"])
        self.btn_stop.configure(text=t["integ_btn_stop"])
        self.lbl_results_title.configure(text=t["integ_results_title"])
        self.btn_export.configure(text=t["integ_btn_export"])
        self._tt_export.update_text(t["integ_export_tooltip"])
        # Pause/Resume: detect state by checking against known pause-text values
        pause_texts = ("Pause", "Pause")
        if self.btn_pause.cget("text") in pause_texts:
            self.btn_pause.configure(text=t["integ_btn_pause"])
        else:
            self.btn_pause.configure(text=t["integ_btn_resume"])

    def _toggle_pause(self):
        t = self.mw.t
        if self._checker:
            pause_texts = ("Pause", "Pause")
            if self.btn_pause.cget("text") in pause_texts:
                self._checker.pause()
                self.btn_pause.configure(text=t["integ_btn_resume"])
            else:
                self._checker.resume()
                self.btn_pause.configure(text=t["integ_btn_pause"])

    def _stop(self):
        if self._checker:
            self._checker.stop()
            self.log(self.mw.t["integ_log_stopping"])

    def _export(self):
        if not self._last_summary:
            return
        proj = self.mw.get_project_dir()
        if proj:
            out = proj / f"integrity_{time.strftime('%Y-%m-%d_%H-%M')}.sha256"
        else:
            path = filedialog.asksaveasfilename(
                defaultextension=".sha256",
                filetypes=[("SHA256 Checksums", "*.sha256")],
                initialfile=f"integrity_{time.strftime('%Y-%m-%d')}.sha256")
            if not path:
                return
            out = Path(path)

        checker = IntegrityChecker()
        checker.export_checksums(self._last_summary, str(out))
        self.log(f"Checksums exported: {out}")
