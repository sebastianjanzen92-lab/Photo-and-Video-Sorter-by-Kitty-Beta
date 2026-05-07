"""Page 2 – Duplicate Finder: Reference folder, check folders, SHA256/pHash modes."""

import threading
import time
import customtkinter as ctk
from tkinter import filedialog, StringVar, BooleanVar
from pathlib import Path
from typing import List
import logging

from ui.tooltip import Tooltip
from core.duplicates import DuplicateFinder
from core.restore import save_move_log, list_restore_logs, restore_moves
from core.platform import get_font_family

_FONT = get_font_family()

_logger = logging.getLogger("PhotoSortAI.dup_page")


class DuplicatePage:
    """Duplicate detection page with multi-folder support."""

    def __init__(self, parent, main_window):
        self.parent = parent
        self.mw = main_window
        self._finder: DuplicateFinder = None
        self._thread = None
        self.check_folders: List[str] = []
        # Imported DB rows: list of (file_path, sha256, phash) triples.
        # Hash map is built per-run from these depending on the active mode.
        self.imported_db_rows: List = []
        self._is_paused = False
        self._build_ui()

    def _build_ui(self):
        t = self.mw.t

        # Reference folder (optional; protected)
        ref_frame = ctk.CTkFrame(self.parent)
        ref_frame.pack(fill="x", padx=10, pady=(10, 5))
        self.lbl_ref = ctk.CTkLabel(ref_frame, text=t["dup_ref_title"],
                                     font=(_FONT, 13, "bold"))
        self.lbl_ref.pack(anchor="w", padx=10, pady=(8, 2))
        self.lbl_ref_hint = ctk.CTkLabel(ref_frame, text=t["dup_ref_hint"],
                                          font=(_FONT, 9), text_color="#808090")
        self.lbl_ref_hint.pack(anchor="w", padx=10, pady=(0, 2))
        row1 = ctk.CTkFrame(ref_frame, fg_color="transparent")
        row1.pack(fill="x", padx=10, pady=(2, 4))
        self.ref_var = StringVar(value="")
        ctk.CTkEntry(row1, textvariable=self.ref_var, width=600).pack(side="left", fill="x", expand=True)
        self.btn_browse_ref = ctk.CTkButton(row1, text=t["dup_btn_browse"], width=80,
                                             command=self._browse_ref)
        self.btn_browse_ref.pack(side="left", padx=5)
        ctk.CTkButton(row1, text="✕", width=35, fg_color="#aa3333",
                       hover_color="#cc4444",
                       command=lambda: self.ref_var.set("")).pack(side="left", padx=2)

        # Check folders list
        chk_frame = ctk.CTkFrame(self.parent)
        chk_frame.pack(fill="x", padx=10, pady=5)
        row_header = ctk.CTkFrame(chk_frame, fg_color="transparent")
        row_header.pack(fill="x", padx=10, pady=(8, 2))
        self.lbl_check = ctk.CTkLabel(row_header, text=t["dup_check_title"],
                                       font=(_FONT, 13, "bold"))
        self.lbl_check.pack(side="left")
        self.btn_add_folder = ctk.CTkButton(row_header, text=t["dup_add_folder"], width=130,
                                             command=self._add_check_folder)
        self.btn_add_folder.pack(side="right")

        self.folder_listbox = ctk.CTkTextbox(chk_frame, height=100, font=("Consolas", 10))
        self.folder_listbox.pack(fill="x", padx=10, pady=(2, 4))
        self.folder_listbox.configure(state="disabled")

        self.lbl_hint = ctk.CTkLabel(chk_frame, text=t["dup_hint"],
                                      font=(_FONT, 9), text_color="#808090")
        self.lbl_hint.pack(anchor="w", padx=10, pady=(0, 4))

        self.btn_clear_folders = ctk.CTkButton(chk_frame, text=t["dup_clear_all"], width=100,
                                                fg_color="#aa3333", hover_color="#cc4444",
                                                command=self._clear_folders)
        self.btn_clear_folders.pack(anchor="e", padx=10, pady=(0, 8))

        # Output folder
        out_frame = ctk.CTkFrame(self.parent)
        out_frame.pack(fill="x", padx=10, pady=5)
        self.lbl_out = ctk.CTkLabel(out_frame, text=t["dup_output_title"],
                                     font=(_FONT, 13, "bold"))
        self.lbl_out.pack(anchor="w", padx=10, pady=(8, 2))
        row_out = ctk.CTkFrame(out_frame, fg_color="transparent")
        row_out.pack(fill="x", padx=10, pady=(2, 8))
        self.out_var = StringVar(value="")
        ctk.CTkEntry(row_out, textvariable=self.out_var, width=600).pack(side="left", fill="x", expand=True)
        self.btn_browse_out = ctk.CTkButton(row_out, text=t["dup_btn_browse"], width=80,
                                             command=self._browse_output)
        self.btn_browse_out.pack(side="left", padx=5)

        # Mode selector
        mode_frame = ctk.CTkFrame(self.parent, fg_color="transparent")
        mode_frame.pack(fill="x", padx=10, pady=5)
        self.lbl_mode = ctk.CTkLabel(mode_frame, text=t["dup_mode_label"],
                                      font=(_FONT, 12))
        self.lbl_mode.pack(side="left", padx=(0, 10))
        self.mode_var = StringVar(value="sha256")
        self.rb_exact = ctk.CTkRadioButton(mode_frame, text=t["dup_mode_exact"],
                                            variable=self.mode_var, value="sha256")
        self.rb_exact.pack(side="left", padx=10)
        self.rb_visual = ctk.CTkRadioButton(mode_frame, text=t["dup_mode_visual"],
                                             variable=self.mode_var, value="phash")
        self.rb_visual.pack(side="left", padx=10)

        self.use_cache_var = BooleanVar(value=True)
        self.cb_cache = ctk.CTkCheckBox(mode_frame, text=t["dup_cache_label"],
                                         variable=self.use_cache_var)
        self.cb_cache.pack(side="left", padx=(30, 5))
        self._tt_cache = Tooltip(self.cb_cache, t["dup_cache_tooltip"])

        self.btn_import = ctk.CTkButton(mode_frame, text=t["dup_import_db"],
                                         width=140, command=self._import_db)
        self.btn_import.pack(side="left", padx=(15, 2))
        self._tt_import = Tooltip(self.btn_import, t["dup_import_tooltip"])
        btn_clear_db = ctk.CTkButton(mode_frame, text="✕", width=35,
                                      fg_color="#aa3333", hover_color="#cc4444",
                                      command=self._clear_imported_db)
        btn_clear_db.pack(side="left", padx=2)

        self.import_info_var = StringVar(value="")
        ctk.CTkLabel(mode_frame, textvariable=self.import_info_var,
                     font=(_FONT, 9), text_color="#4ecca3"
                     ).pack(side="left", padx=10)

        # Buttons
        btn_frame = ctk.CTkFrame(self.parent, fg_color="transparent")
        btn_frame.pack(fill="x", padx=10, pady=5)
        self.btn_start = ctk.CTkButton(btn_frame, text=t["dup_btn_start"], height=40,
                                        font=(_FONT, 14), command=self._start)
        self.btn_start.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.btn_pause = ctk.CTkButton(btn_frame, text=t["dup_btn_pause"], width=80, height=40,
                                        fg_color="#cc9900", hover_color="#bb8800",
                                        command=self._toggle_pause)
        self.btn_pause.pack(side="left", padx=5)
        self.btn_stop = ctk.CTkButton(btn_frame, text=t["dup_btn_stop"], width=80, height=40,
                                       fg_color="#aa3333", hover_color="#cc4444",
                                       command=self._stop)
        self.btn_stop.pack(side="left")

        # Progress
        self.progress = ctk.CTkProgressBar(self.parent)
        self.progress.pack(fill="x", padx=10, pady=(5, 2))
        self.progress.set(0)
        self.progress_label = ctk.CTkLabel(self.parent, text="", font=(_FONT, 10))
        self.progress_label.pack(anchor="e", padx=10)

        # Restore section
        restore_frame = ctk.CTkFrame(self.parent)
        restore_frame.pack(fill="x", padx=10, pady=(10, 5))
        self.lbl_restore = ctk.CTkLabel(restore_frame, text=t["dup_restore_title"],
                                         font=(_FONT, 13, "bold"))
        self.lbl_restore.pack(anchor="w", padx=10, pady=(8, 2))
        self.restore_menu_var = StringVar(value=t["dup_restore_select"])
        self.restore_menu = ctk.CTkOptionMenu(restore_frame, variable=self.restore_menu_var,
                                               values=[t["dup_restore_no_logs"]], width=300)
        self.restore_menu.pack(anchor="w", padx=10, pady=2)
        self.btn_restore = ctk.CTkButton(restore_frame, text=t["dup_restore_btn"], width=160,
                                          command=self._restore)
        self.btn_restore.pack(anchor="w", padx=10, pady=(2, 8))
        self._tt_restore = Tooltip(self.btn_restore, t["dup_restore_tooltip"])
        self._refresh_restore_logs()

        # Export buttons
        export_row = ctk.CTkFrame(self.parent, fg_color="transparent")
        export_row.pack(fill="x", padx=10, pady=(5, 0))
        self.btn_dup_export_csv = ctk.CTkButton(export_row, text=t["btn_export_csv"],
                                                 width=120, state="disabled",
                                                 command=lambda: self._export_dup("csv"))
        self.btn_dup_export_csv.pack(side="left", padx=(0, 5))
        self.btn_dup_export_xlsx = ctk.CTkButton(export_row, text=t["btn_export_xlsx"],
                                                  width=120, state="disabled",
                                                  command=lambda: self._export_dup("xlsx"))
        self.btn_dup_export_xlsx.pack(side="left")

        # Log
        self.log_box = ctk.CTkTextbox(self.parent, height=120, font=("Consolas", 10))
        self.log_box.pack(fill="both", expand=True, padx=10, pady=(5, 10))

        self._last_dup_moves = []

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

    # ─── Folder management ───────────────────────────────────────────────

    def _browse_ref(self):
        d = filedialog.askdirectory(title="Select Reference Folder")
        if d:
            self.ref_var.set(d)

    def _add_check_folder(self):
        d = filedialog.askdirectory(title="Add Check Folder")
        if d and d not in self.check_folders:
            self.check_folders.append(d)
            self._update_folder_list()

    def _clear_folders(self):
        self.check_folders.clear()
        self._update_folder_list()

    def _update_folder_list(self):
        self.folder_listbox.configure(state="normal")
        self.folder_listbox.delete("1.0", "end")
        for f in self.check_folders:
            self.folder_listbox.insert("end", f + "\n")
        self.folder_listbox.configure(state="disabled")

    def _browse_output(self):
        d = filedialog.askdirectory(title="Select Output Folder for Duplicates")
        if d:
            self.out_var.set(d)

    # ─── DB import ───────────────────────────────────────────────────────

    def _import_db(self):
        path = filedialog.askopenfilename(
            title="Referenz-DB auswählen (photos.db / videos.db)",
            filetypes=[("SQLite DB", "*.db"), ("Alle Dateien", "*.*")])
        if not path:
            return
        try:
            import sqlite3
            conn = sqlite3.connect(path)
            cur = conn.execute(
                "SELECT file_path, sha256_hash, phash FROM media")
            rows = cur.fetchall()
            conn.close()
        except Exception as e:
            self.log(f"DB-Import fehlgeschlagen: {e}")
            self.import_info_var.set("Import fehlgeschlagen")
            return

        # Append-Modus: mehrere DBs nacheinander importierbar
        self.imported_db_rows.extend(rows)
        sha_count = sum(1 for _, s, _ in self.imported_db_rows if s)
        ph_count = sum(1 for _, _, p in self.imported_db_rows if p)
        info = (f"Importiert: {len(self.imported_db_rows)} Eintraege "
                f"(SHA: {sha_count}, pHash: {ph_count})")
        self.import_info_var.set(info)
        self.log(f"DB importiert: {Path(path).name} – +{len(rows)} rows")

    def _clear_imported_db(self):
        self.imported_db_rows = []
        self.import_info_var.set("")
        self.log(self.mw.t["dup_db_cleared"])

    # ─── Run ─────────────────────────────────────────────────────────────

    def _start(self):
        if not self.check_folders or not self.out_var.get():
            self.log("Please select check folders and output folder.")
            return

        ref = self.ref_var.get().strip() or None
        mode = self.mode_var.get()

        # Imported-DB has priority over folder reference and no-ref mode.
        reference_hash_map = None
        if self.imported_db_rows:
            reference_hash_map = {}
            for fp, sha, ph in self.imported_db_rows:
                h = sha if mode == "sha256" else ph
                if h:
                    reference_hash_map[h] = fp
            self.log(f"Mode: imported DB ({len(reference_hash_map)} {mode}-Hashes)")
        elif ref:
            self.log(f"Mode: reference folder = {ref}")
        else:
            self.log("Mode: no reference – beste Auflösung wird behalten.")

        index_cache = None
        cache_ref_base = None
        if self.use_cache_var.get():
            cache_ref_base = self.mw.get_ref_base()
            if cache_ref_base and self.mw.photo_db and self.mw.video_db:
                index_cache = {}
                index_cache.update(self.mw.photo_db.get_indexed_hash_map())
                index_cache.update(self.mw.video_db.get_indexed_hash_map())
                self.log(f"DB-Cache: {len(index_cache)} Eintraege "
                         f"unter {cache_ref_base}")
            else:
                self.log("DB-Cache aktiv, aber kein Projekt/ref_base – "
                         "fallback: hashen.")
                cache_ref_base = None

        def run():
            self._finder = DuplicateFinder(
                ref, self.check_folders, self.out_var.get(),
                mode=mode,
                progress_fn=self._update_progress, log_fn=self.log,
                index_cache=index_cache, cache_ref_base=cache_ref_base,
                reference_hash_map=reference_hash_map)
            moves = self._finder.run()
            if moves:
                save_move_log(moves, self.mode_var.get(), self.mw.restore_dir)
                self.mw.tk_call(self._refresh_restore_logs)
            self._last_dup_moves = moves
            if moves:
                self.mw.tk_call(self.btn_dup_export_csv.configure, state="normal")
                self.mw.tk_call(self.btn_dup_export_xlsx.configure, state="normal")
            self.log(f"Done. {len(moves)} duplicates found and moved.")

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def apply_lang(self, t: dict):
        self.lbl_ref.configure(text=t["dup_ref_title"])
        self.lbl_ref_hint.configure(text=t["dup_ref_hint"])
        self.lbl_check.configure(text=t["dup_check_title"])
        self.btn_add_folder.configure(text=t["dup_add_folder"])
        self.lbl_hint.configure(text=t["dup_hint"])
        self.btn_clear_folders.configure(text=t["dup_clear_all"])
        self.lbl_out.configure(text=t["dup_output_title"])
        self.btn_browse_ref.configure(text=t["dup_btn_browse"])
        self.btn_browse_out.configure(text=t["dup_btn_browse"])
        self.lbl_mode.configure(text=t["dup_mode_label"])
        self.rb_exact.configure(text=t["dup_mode_exact"])
        self.rb_visual.configure(text=t["dup_mode_visual"])
        self.cb_cache.configure(text=t["dup_cache_label"])
        self._tt_cache.update_text(t["dup_cache_tooltip"])
        self.btn_import.configure(text=t["dup_import_db"])
        self._tt_import.update_text(t["dup_import_tooltip"])
        self.btn_start.configure(text=t["dup_btn_start"])
        self.btn_stop.configure(text=t["dup_btn_stop"])
        self.lbl_restore.configure(text=t["dup_restore_title"])
        self.btn_restore.configure(text=t["dup_restore_btn"])
        self._tt_restore.update_text(t["dup_restore_tooltip"])
        # Pause/Resume state – use internal flag, not button text
        if not self._is_paused:
            self.btn_pause.configure(text=t["dup_btn_pause"])
        else:
            self.btn_pause.configure(text=t["dup_btn_resume"])

    def _toggle_pause(self):
        t = self.mw.t
        if self._finder:
            if not self._is_paused:
                self._finder.pause()
                self._is_paused = True
                self.btn_pause.configure(text=t["dup_btn_resume"])
            else:
                self._finder.resume()
                self._is_paused = False
                self.btn_pause.configure(text=t["dup_btn_pause"])

    def _stop(self):
        if self._finder:
            self._finder.stop()
            self.log(self.mw.t["dup_log_stopping"])

    # ─── Restore ─────────────────────────────────────────────────────────

    def _export_dup(self, fmt: str):
        """Export duplicate-detection log as CSV or XLSX."""
        if not self._last_dup_moves:
            self.log("No duplicate data to export.")
            return
        from core.exporters import export_duplicates
        rows = []
        for m in self._last_dup_moves:
            rows.append({
                "src_path": m.get("original_path", ""),
                "dst_path": m.get("moved_to", ""),
                "hash":     m.get("hash", ""),
                "action":   "moved",
                "ref_path": m.get("matched_reference", ""),
            })
        proj = self.mw.get_project_dir()
        ts = time.strftime('%Y-%m-%d_%H-%M')
        base = (proj / f"duplicates_{ts}") if proj else None
        if base is None:
            path = filedialog.asksaveasfilename(
                defaultextension=f".{fmt}",
                filetypes=[(fmt.upper(), f"*.{fmt}")],
                initialfile=f"duplicates_{ts}.{fmt}")
            if not path:
                return
            base = Path(path).with_suffix("")
        try:
            out = export_duplicates(rows, base, fmt=fmt)
            self.log(f"Duplicate report exported: {out}")
        except Exception as e:
            self.log(f"Export failed: {e}")

    def _refresh_restore_logs(self):
        logs = list_restore_logs(self.mw.restore_dir)
        if logs:
            names = [f"{l['filename']} ({l['total_moves']} files)" for l in logs]
            self.restore_menu.configure(values=names)
            self._restore_logs = logs
        else:
            self.restore_menu.configure(values=["– No logs –"])
            self._restore_logs = []

    def _restore(self):
        sel = self.restore_menu_var.get()
        if sel.startswith("–"):
            return
        idx = 0
        for i, name in enumerate(self.restore_menu.cget("values")):
            if name == sel:
                idx = i
                break
        if idx >= len(self._restore_logs):
            return
        log_path = Path(self._restore_logs[idx]["path"])

        def drive_dialog(original_path: str) -> str:
            """Show drive-not-found dialog on the main thread (thread-safe)."""
            result = {"path": ""}
            event = threading.Event()

            def _show_dialog():
                dialog = ctk.CTkToplevel(self.parent)
                dialog.title("Drive Not Found")
                dialog.geometry("450x150")
                dialog.transient(self.mw.root)
                dialog.grab_set()
                ctk.CTkLabel(dialog, text=f"Drive not found for:\n{original_path}\n\nChoose alternative location:").pack(pady=10)

                def browse():
                    d = filedialog.askdirectory(parent=dialog, title="Select Alternative Location")
                    if d:
                        result["path"] = d
                    dialog.destroy()

                def skip():
                    dialog.destroy()

                def on_close():
                    dialog.destroy()

                dialog.protocol("WM_DELETE_WINDOW", on_close)
                ctk.CTkButton(dialog, text="Browse", command=browse).pack(side="left", padx=20, pady=10)
                ctk.CTkButton(dialog, text="Skip", command=skip).pack(side="right", padx=20, pady=10)
                dialog.wait_window()
                event.set()

            self.parent.after(0, _show_dialog)
            event.wait()
            return result["path"]

        def run():
            summary = restore_moves(log_path, progress_fn=self._update_progress,
                                     log_fn=self.log, drive_dialog_fn=drive_dialog)
            self.log(f"Restore: {summary['restored']} restored, {summary['failed']} failed, "
                     f"{summary['skipped']} skipped")

        threading.Thread(target=run, daemon=True).start()
