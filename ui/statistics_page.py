"""Page 5 – Statistics Dashboard: Project stats, HTML report export."""

import time
import customtkinter as ctk
from tkinter import filedialog, StringVar
from pathlib import Path
from typing import Dict
from datetime import datetime
import logging

from ui.tooltip import Tooltip
from core.platform import get_font_family

_FONT = get_font_family()

_logger = logging.getLogger("PhotoSortAI.stats_page")


class StatisticsPage:
    """Statistics dashboard showing project data and export options."""

    def __init__(self, parent, main_window):
        self.parent = parent
        self.mw = main_window
        self._build_ui()

    def _build_ui(self):
        t = self.mw.t

        # Header
        header = ctk.CTkFrame(self.parent)
        header.pack(fill="x", padx=10, pady=(10, 5))
        self.lbl_title = ctk.CTkLabel(header, text=t["stats_title"],
                                       font=(_FONT, 16, "bold"))
        self.lbl_title.pack(side="left", padx=10, pady=10)
        self.btn_refresh = ctk.CTkButton(header, text=t["stats_btn_refresh"], width=100,
                                          command=self._refresh)
        self.btn_refresh.pack(side="right", padx=10)
        self._tt_refresh = Tooltip(self.btn_refresh, t["stats_refresh_tooltip"])

        # Stats display
        self.stats_frame = ctk.CTkFrame(self.parent)
        self.stats_frame.pack(fill="both", expand=True, padx=10, pady=5)

        self.stats_text = ctk.CTkTextbox(self.stats_frame, font=("Consolas", 11))
        self.stats_text.pack(fill="both", expand=True, padx=10, pady=10)
        self.stats_text.insert("end", t["stats_placeholder"])

        # Export buttons
        export_frame = ctk.CTkFrame(self.parent, fg_color="transparent")
        export_frame.pack(fill="x", padx=10, pady=(5, 10))

        self.btn_html = ctk.CTkButton(export_frame, text=t["stats_btn_export_html"], width=180,
                                       command=self._export_html)
        self.btn_html.pack(side="left", padx=5)
        self._tt_html = Tooltip(self.btn_html, t["stats_export_tooltip"])

        # Sort reports list
        ctk.CTkLabel(export_frame, text="", width=20).pack(side="left")
        self.report_info = ctk.CTkLabel(export_frame, text="", font=(_FONT, 9),
                                         text_color="#808090")
        self.report_info.pack(side="left")

    def apply_lang(self, t: dict):
        self.lbl_title.configure(text=t["stats_title"])
        self.btn_refresh.configure(text=t["stats_btn_refresh"])
        self._tt_refresh.update_text(t["stats_refresh_tooltip"])
        self.btn_html.configure(text=t["stats_btn_export_html"])
        self._tt_html.update_text(t["stats_export_tooltip"])

    def _refresh(self):
        """Load stats from current project databases."""
        if not self.mw.photo_db or not self.mw.video_db:
            self.stats_text.delete("1.0", "end")
            self.stats_text.insert("end", self.mw.t["stats_no_project"])
            return

        photo_stats = self.mw.photo_db.get_stats()
        video_stats = self.mw.video_db.get_stats()

        # Folder distribution (files per folder)
        folder_counts: Dict[str, int] = {}
        for folder, count in photo_stats.get("folder_counts", {}).items():
            folder_counts[folder] = folder_counts.get(folder, 0) + count
        for folder, count in video_stats.get("folder_counts", {}).items():
            folder_counts[folder] = folder_counts.get(folder, 0) + count

        text = []
        text.append(f"{'='*50}")
        text.append(f"  PhotoSort AI – Project: {self.mw.current_project}")
        text.append(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        text.append(f"{'='*50}")
        text.append("")
        text.append(f"  Photos:          {photo_stats['total']}")
        text.append(f"    with CLIP:     {photo_stats['with_clip']}")
        text.append(f"    with Face:     {photo_stats['with_face']}")
        text.append(f"    with SHA256:   {photo_stats['with_sha256']}")
        text.append("")
        text.append(f"  Videos:          {video_stats['total']}")
        text.append(f"    with CLIP:     {video_stats['with_clip']}")
        text.append(f"    with Face:     {video_stats['with_face']}")
        text.append(f"    with SHA256:   {video_stats['with_sha256']}")
        text.append("")
        text.append(f"  Total Media:     {photo_stats['total'] + video_stats['total']}")
        text.append(f"  Unique Folders:  {len(folder_counts)}")
        text.append("")

        if folder_counts:
            text.append(f"  {'─'*40}")
            text.append(f"  Files per Folder:")
            for folder, count in sorted(folder_counts.items(), key=lambda x: -x[1])[:20]:
                bar = "█" * min(count, 30)
                text.append(f"    {folder:<30} {count:>5}  {bar}")

        # Check for sort reports
        proj = self.mw.get_project_dir()
        if proj:
            reports = list(proj.glob("sort_report_*.txt"))
            if reports:
                text.append("")
                text.append(f"  {'─'*40}")
                text.append(f"  Sort Reports: {len(reports)}")
                for r in sorted(reports, reverse=True)[:5]:
                    text.append(f"    {r.name}")
                self.report_info.configure(text=f"{len(reports)} sort reports available")

        self.stats_text.delete("1.0", "end")
        self.stats_text.insert("end", "\n".join(text))

    def _export_html(self):
        """Export statistics as standalone HTML file."""
        if not self.mw.photo_db:
            return

        # Get current stats text
        content = self.stats_text.get("1.0", "end").strip()
        if not content or content == "No project loaded.":
            return

        proj = self.mw.get_project_dir()
        if proj:
            default_path = str(proj / f"stats_{time.strftime('%Y-%m-%d')}.html")
        else:
            default_path = f"stats_{time.strftime('%Y-%m-%d')}.html"

        path = filedialog.asksaveasfilename(
            defaultextension=".html",
            filetypes=[("HTML", "*.html")],
            initialfile=Path(default_path).name)
        if not path:
            return

        photo_stats = self.mw.photo_db.get_stats()
        video_stats = self.mw.video_db.get_stats()

        html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>PhotoSort AI – Statistics</title>
<style>
body {{ font-family: 'Segoe UI', sans-serif; background: #1a1a2e; color: #e0e0e0;
       max-width: 800px; margin: 40px auto; padding: 20px; }}
h1 {{ color: #4ecca3; border-bottom: 2px solid #4ecca3; padding-bottom: 10px; }}
h2 {{ color: #3b8ed0; margin-top: 30px; }}
.stat {{ display: flex; justify-content: space-between; padding: 8px 0;
         border-bottom: 1px solid #2a2a4a; }}
.stat-label {{ color: #a0a0c0; }}
.stat-value {{ color: #4ecca3; font-weight: bold; }}
.bar {{ background: #4ecca3; height: 18px; border-radius: 3px; margin-top: 2px; }}
.folder-row {{ display: flex; align-items: center; padding: 4px 0; }}
.folder-name {{ width: 250px; color: #a0a0c0; }}
.folder-count {{ width: 50px; text-align: right; color: #4ecca3; margin-right: 10px; }}
footer {{ margin-top: 40px; text-align: center; color: #606080; font-size: 12px; }}
</style>
</head>
<body>
<h1>PhotoSort AI – Statistics Report</h1>
<p>Project: <strong>{self.mw.current_project}</strong> | Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>

<h2>Overview</h2>
<div class="stat"><span class="stat-label">Photos</span><span class="stat-value">{photo_stats['total']}</span></div>
<div class="stat"><span class="stat-label">Videos</span><span class="stat-value">{video_stats['total']}</span></div>
<div class="stat"><span class="stat-label">Total Media</span><span class="stat-value">{photo_stats['total']+video_stats['total']}</span></div>
<div class="stat"><span class="stat-label">Photos with CLIP</span><span class="stat-value">{photo_stats['with_clip']}</span></div>
<div class="stat"><span class="stat-label">Photos with Face</span><span class="stat-value">{photo_stats['with_face']}</span></div>
<div class="stat"><span class="stat-label">Files with SHA256</span><span class="stat-value">{photo_stats['with_sha256']}</span></div>

<h2>Folders</h2>
"""
        folder_counts: Dict[str, int] = {}
        for f in photo_stats["folders"] + video_stats["folders"]:
            folder_counts[f] = folder_counts.get(f, 0) + 1
        max_count = max(folder_counts.values()) if folder_counts else 1

        for folder, count in sorted(folder_counts.items(), key=lambda x: -x[1]):
            pct = int(count / max_count * 100)
            html += f"""<div class="folder-row">
  <span class="folder-name">{folder}</span>
  <span class="folder-count">{count}</span>
  <div style="flex:1"><div class="bar" style="width:{pct}%"></div></div>
</div>\n"""

        html += f"""
<footer>PhotoSort AI v3 – Report generated {datetime.now().strftime('%Y-%m-%d %H:%M')}</footer>
</body>
</html>"""

        Path(path).write_text(html, encoding="utf-8")
        _logger.info(f"HTML report exported: {path}")
