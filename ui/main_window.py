"""Main application window with tab navigation, project management, GPU toggle,
and adaptive resource monitoring."""

import os
import sys
import json
import shutil
import threading
import customtkinter as ctk
from pathlib import Path
from typing import Optional
import logging

from ui.tooltip import Tooltip
from ui.sort_page import SortPage
from ui.duplicate_page import DuplicatePage
from ui.exif_page import ExifPage
from ui.integrity_page import IntegrityPage
from ui.statistics_page import StatisticsPage
from ui.persons_page import PersonsPage
from core.platform import (
    get_font_family, get_gpu_name, get_vram_gb, get_device,
    IS_MACOS, IS_WINDOWS, IS_LINUX, log_platform_info,
)
from ui.lang import LANG
from core.ai_models import AIModels
from core.database import DatabaseManager
from core.resource_monitor import ResourceMonitor

_logger = logging.getLogger("PhotoSortAI.ui")

SETTINGS_FILE = "settings.json"


class MainWindow:
    """Main application window with 5-page tab interface."""

    def __init__(self, app_dir: Path):
        self.app_dir = app_dir
        self.projects_dir = app_dir / "projects"
        self.models_dir = app_dir / "models"
        self.backup_dir = app_dir / "backup_config"
        self.restore_dir = app_dir / "restore_logs"
        self.projects_dir.mkdir(exist_ok=True)
        self.models_dir.mkdir(exist_ok=True)

        self.current_project: Optional[str] = None
        self.photo_db: Optional[DatabaseManager] = None
        self.video_db: Optional[DatabaseManager] = None
        self.ai: Optional[AIModels] = None

        # Language state
        self._lang = "en"

        # Platform-native font
        self._font = get_font_family()

        # Hardware info
        self._detect_hardware()

        # Adaptive resource monitor
        self.monitor = ResourceMonitor(
            gpu_available=self.gpu_available,
            vram_total_gb=self.vram_gb)
        self.monitor.start()

        self._build_ui()

    @property
    def t(self):
        """Shortcut: current language dict."""
        return LANG[self._lang]

    def _detect_hardware(self):
        """Detect CPU, RAM, GPU capabilities (cross-platform)."""
        self.cpu_count = os.cpu_count() or 4
        try:
            import psutil
            self.ram_gb = round(psutil.virtual_memory().total / (1024**3), 1)
        except ImportError:
            self.ram_gb = 8.0
        self.gpu_available = get_device() != "cpu"
        self.gpu_name = get_gpu_name()
        self.vram_gb = round(get_vram_gb(), 1)
        log_platform_info()

    def _build_ui(self):
        """Build the main application UI."""
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.root = ctk.CTk()
        self.root.title("PhotoSort AI v3")
        self.root.geometry("1000x800")
        self.root.minsize(900, 750)

        # Top bar: Project selector + GPU + Live stats + Language toggle
        top_frame = ctk.CTkFrame(self.root, height=50)
        top_frame.pack(fill="x", padx=10, pady=(10, 0))
        top_frame.pack_propagate(False)

        # Project selector
        self.lbl_project = ctk.CTkLabel(top_frame, text=self.t["project_label"],
                                         font=(self._font, 12))
        self.lbl_project.pack(side="left", padx=(10, 5))

        self.project_var = ctk.StringVar(value="– Select –")
        self.project_menu = ctk.CTkOptionMenu(top_frame, variable=self.project_var,
                                               values=self._list_projects(),
                                               command=self._on_project_change,
                                               width=200)
        self.project_menu.pack(side="left", padx=2)

        self.btn_new = ctk.CTkButton(top_frame, text="+", width=35, command=self._new_project)
        self.btn_new.pack(side="left", padx=2)
        self._tt_new = Tooltip(self.btn_new, self.t["tooltip_new_project"])

        self.btn_del = ctk.CTkButton(top_frame, text="✕", width=35, fg_color="#aa3333",
                                 hover_color="#cc4444", command=self._delete_project)
        self.btn_del.pack(side="left", padx=2)
        self._tt_del = Tooltip(self.btn_del, self.t["tooltip_del_project"])

        self.btn_export = ctk.CTkButton(top_frame, text="📦", width=35, command=self._export_project)
        self.btn_export.pack(side="left", padx=2)
        self._tt_export = Tooltip(self.btn_export, self.t["tooltip_export_project"])

        # GPU Checkbox (adapts label per platform)
        _gpu_label = "Apple GPU (MPS)" if IS_MACOS else "NVIDIA GPU"
        self.gpu_var = ctk.BooleanVar(value=self.gpu_available)
        self.gpu_cb = ctk.CTkCheckBox(top_frame, text=_gpu_label,
                                       variable=self.gpu_var,
                                       command=self._on_gpu_toggle)
        self.gpu_cb.pack(side="left", padx=(20, 5))
        if not self.gpu_available:
            self.gpu_cb.configure(state="disabled")
            self._tt_gpu = Tooltip(self.gpu_cb, self.t["tooltip_no_gpu"])
        else:
            self._tt_gpu = Tooltip(self.gpu_cb, f"{self.gpu_name} ({self.vram_gb} GB)")

        # Live resource label
        self.hw_label = ctk.CTkLabel(top_frame, text="", font=(self._font, 9),
                                      text_color="#808090")
        self.hw_label.pack(side="left", padx=(20, 5))
        self._update_hw_label()
        self._schedule_hw_update()

        # Language toggle button (far right)
        self.btn_lang = ctk.CTkButton(
            top_frame, text="🇩🇪 DE", width=65,
            fg_color="#2a4a6a", hover_color="#3a5a7a",
            command=self._toggle_lang)
        self.btn_lang.pack(side="right", padx=(5, 10))
        Tooltip(self.btn_lang, "Switch language / Sprache wechseln")

        # Tab view (5 pages)
        self.tabview = ctk.CTkTabview(self.root, anchor="nw")
        self.tabview.pack(fill="both", expand=True, padx=10, pady=10)

        tab_sort = self.tabview.add(self.t["tab_sort"])
        tab_dup = self.tabview.add(self.t["tab_duplicates"])
        tab_exif = self.tabview.add(self.t["tab_exif"])
        tab_integ = self.tabview.add(self.t["tab_integrity"])
        tab_stats = self.tabview.add(self.t["tab_statistics"])
        tab_persons = self.tabview.add(self.t["tab_persons"])

        # Initialize pages
        self.sort_page = SortPage(tab_sort, self)
        self.dup_page = DuplicatePage(tab_dup, self)
        self.exif_page = ExifPage(tab_exif, self)
        self.integrity_page = IntegrityPage(tab_integ, self)
        self.stats_page = StatisticsPage(tab_stats, self)
        self.persons_page = PersonsPage(tab_persons, self)

    # ─── Language ────────────────────────────────────────────────────────

    def _toggle_lang(self):
        self._lang = "de" if self._lang == "en" else "en"
        if self._lang == "de":
            self.btn_lang.configure(text="🇬🇧 EN")
        else:
            self.btn_lang.configure(text="🇩🇪 DE")
        self._apply_lang_all()

    def _apply_lang_all(self):
        """Push current language to all widgets."""
        t = self.t
        # Top bar
        self.lbl_project.configure(text=t["project_label"])
        self._tt_new.update_text(t["tooltip_new_project"])
        self._tt_del.update_text(t["tooltip_del_project"])
        self._tt_export.update_text(t["tooltip_export_project"])
        if not self.gpu_available:
            self._tt_gpu.update_text(t["tooltip_no_gpu"])

        # Tabs — CTkTabview doesn't support renaming tabs after creation,
        # so we store tab name references and rebuild is not feasible without
        # destroying the whole tabview. We use a known-order approach instead:
        # rename via internal _tab_dict if available (implementation detail).
        try:
            tabs = list(self.tabview._tab_dict.keys())
            new_names = [
                t["tab_sort"], t["tab_duplicates"], t["tab_exif"],
                t["tab_integrity"], t["tab_statistics"], t["tab_persons"]
            ]
            for old, new in zip(tabs, new_names):
                if old != new:
                    # Rename the segmented button label
                    self.tabview._segmented_button.rename(old, new)
                    self.tabview._tab_dict[new] = self.tabview._tab_dict.pop(old)
        except Exception:
            pass  # Tab renaming failed silently — labels stay as-is

        # Pages
        self.sort_page.apply_lang(t)
        self.dup_page.apply_lang(t)
        self.exif_page.apply_lang(t)
        self.integrity_page.apply_lang(t)
        self.stats_page.apply_lang(t)
        self.persons_page.apply_lang(t)

    # ─── HW Monitor ──────────────────────────────────────────────────────

    def _schedule_hw_update(self):
        """Refresh the HW label every 2 seconds from monitor snapshot."""
        self._update_hw_label()
        self.root.after(2000, self._schedule_hw_update)

    def _update_hw_label(self):
        if not hasattr(self, "hw_label"):
            return
        snap = self.monitor.get_snapshot()
        cpu_t = snap.get("cpu_target", 80)
        ram_t = snap.get("ram_target", 80)
        vram_t = snap.get("vram_target", 80)
        parts = [
            f"CPU {snap['cpu_pct']:.0f}%/{cpu_t}%",
            f"RAM {snap['ram_avail_gb']}GB ({snap['ram_used_pct']:.0f}%/{ram_t}%)",
        ]
        if self.gpu_available:
            parts.append(f"VRAM {snap['vram_used_pct']:.0f}%/{vram_t}%")
        parts.append(f"Batch {snap['batch_size']}")
        parts.append(f"{snap['num_workers']}W")
        parts.append(f"PF{snap['prefetch_qsize']}")

        color = "#808090"
        if snap.get("should_pause"):
            parts.append("THROTTLE(RAM!)")
            color = "#ff5555"
        elif snap.get("throttle_reason", "").startswith(("CPU_HIGH",
                                                          "VRAM_HIGH",
                                                          "RAM_LOW")):
            parts.append(snap["throttle_reason"])
            color = "#ffaa55"

        self.hw_label.configure(text=" | ".join(parts), text_color=color)

    def tk_call(self, func, *args, **kwargs):
        """Schedule a callable on the Tk main loop (thread-safe)."""
        try:
            self.root.after(0, lambda: func(*args, **kwargs))
        except Exception:
            pass

    def get_num_workers(self) -> int:
        return self.monitor.num_workers

    def get_batch_size(self) -> int:
        return self.monitor.batch_size

    def _on_gpu_toggle(self):
        if self.ai:
            self.ai.set_gpu(self.gpu_var.get())
        self._update_hw_label()

    # ─── Project Management ─────────────────────────────────────────────

    def _list_projects(self):
        if not self.projects_dir.exists():
            return []
        return sorted([d.name for d in self.projects_dir.iterdir() if d.is_dir()])

    def _refresh_project_menu(self):
        projects = self._list_projects()
        self.project_menu.configure(values=projects if projects else ["– No Projects –"])

    def _new_project(self):
        dialog = ctk.CTkInputDialog(text="Project name:", title="New Project")
        name = dialog.get_input()
        if not name or not name.strip():
            return
        name = name.strip()
        proj_dir = self.projects_dir / name
        if proj_dir.exists():
            self._show_error(f"Project '{name}' already exists.")
            return
        proj_dir.mkdir(parents=True)
        config = {"name": name, "ref_base": "", "threshold": 75}
        (proj_dir / "config.json").write_text(
            json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
        _logger.info(f"Created project: {name}")
        self._refresh_project_menu()
        self.project_var.set(name)
        self._on_project_change(name)

    def _delete_project(self):
        name = self.project_var.get()
        if name in ("– Select –", "– No Projects –"):
            return
        confirm = ctk.CTkInputDialog(
            text=f"Type '{name}' to confirm deletion:",
            title="Delete Project")
        if confirm.get_input() != name:
            return
        # BUG-FIX: close DBs BEFORE deleting directory
        self._close_dbs()
        shutil.rmtree(self.projects_dir / name, ignore_errors=True)
        self.current_project = None
        self.project_var.set("– Select –")
        self._refresh_project_menu()

    def _export_project(self):
        name = self.project_var.get()
        if name in ("– Select –", "– No Projects –"):
            return
        from tkinter import filedialog
        dest = filedialog.asksaveasfilename(
            defaultextension=".zip",
            filetypes=[("ZIP", "*.zip")],
            initialfile=f"{name}_export.zip")
        if dest:
            proj_dir = self.projects_dir / name
            shutil.make_archive(dest.replace(".zip", ""), "zip", str(proj_dir))
            self.sort_page.log(f"Project exported: {dest}")

    def _on_project_change(self, name: str):
        if name in ("– Select –", "– No Projects –"):
            return
        self._close_dbs()
        proj_dir = self.projects_dir / name
        if not proj_dir.exists():
            self._show_error(f"Project folder not found: {name}")
            return
        self.current_project = name
        self.photo_db = DatabaseManager(proj_dir / "photos.db")
        self.video_db = DatabaseManager(proj_dir / "videos.db")

        # Load config
        config_path = proj_dir / "config.json"
        if config_path.exists():
            config = json.loads(config_path.read_text(encoding="utf-8"))
            self.sort_page.load_config(config)

        # Init AI models
        self.ai = AIModels(self.models_dir, log_fn=self.sort_page.log,
                           use_gpu=self.gpu_var.get())
        self._save_settings()
        _logger.info(f"Project '{name}' loaded.")
        self.sort_page.log(f"Project '{name}' loaded.")

    def _close_dbs(self):
        if self.photo_db:
            self.photo_db.close()
            self.photo_db = None
        if self.video_db:
            self.video_db.close()
            self.video_db = None

    def save_project_config(self, config: dict):
        """Merge config with existing config.json (empty values don't overwrite)."""
        if not self.current_project:
            return
        path = self.projects_dir / self.current_project / "config.json"
        existing = {}
        if path.exists():
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass
        for key, val in config.items():
            # Replace dicts/lists wholesale; keep empty-skip only for primitives.
            if isinstance(val, (dict, list)):
                existing[key] = val
            elif val or val == 0:
                existing[key] = val
        path.write_text(
            json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")

    def load_project_config(self) -> dict:
        """Return current project's config.json contents (or empty dict)."""
        if not self.current_project:
            return {}
        path = self.projects_dir / self.current_project / "config.json"
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def get_project_dir(self) -> Optional[Path]:
        if self.current_project:
            return self.projects_dir / self.current_project
        return None

    def get_ref_base(self) -> Optional[Path]:
        """Return the reference root from the active project's config, if any."""
        proj = self.get_project_dir()
        if not proj:
            return None
        cfg = proj / "config.json"
        if not cfg.exists():
            return None
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            ref = data.get("ref_base")
            return Path(ref) if ref else None
        except Exception:
            return None

    # ─── Settings ────────────────────────────────────────────────────────

    def _load_settings(self):
        path = self.app_dir / SETTINGS_FILE
        if path.exists():
            try:
                settings = json.loads(path.read_text(encoding="utf-8"))
                last = settings.get("last_project", "")
                if last and (self.projects_dir / last).exists():
                    self.project_var.set(last)
                    self._on_project_change(last)
                    return
            except Exception:
                pass
        if not self._list_projects():
            self.root.after(500, self._new_project)

    def _save_settings(self):
        path = self.app_dir / SETTINGS_FILE
        settings = {"last_project": self.current_project or ""}
        path.write_text(
            json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")

    # ─── Helpers ─────────────────────────────────────────────────────────

    def _show_error(self, msg: str):
        dialog = ctk.CTkToplevel(self.root)
        dialog.title("Error")
        dialog.geometry("400x120")
        dialog.transient(self.root)
        dialog.grab_set()
        ctk.CTkLabel(dialog, text=msg, wraplength=360).pack(pady=20)
        ctk.CTkButton(dialog, text="OK", command=dialog.destroy).pack()

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._load_settings()
        self.root.mainloop()

    def _on_close(self):
        self.monitor.stop()
        self._close_dbs()
        self._save_settings()
        self.root.destroy()
