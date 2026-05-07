"""Page 1 - Sorting: Reference indexing, unsorted media sorting, progress display."""

import os
import shutil
import threading
import time
import customtkinter as ctk
from tkinter import filedialog, StringVar
from pathlib import Path
from typing import Optional
from collections import Counter
import logging

from ui.tooltip import Tooltip
from core.pipeline import IndexingPipeline, scan_media, compute_sha256, VIDEO_EXTS
from core.faiss_index import FAISSIndex, W_CENTROID, W_VOTING, W_FACE, W_TEXT
from core.tagger import AutoTagger
from core.platform import get_font_family

_FONT = get_font_family()

_logger = logging.getLogger("PhotoSortAI.sort")


class SortPage:
    """Sorting page with reference, unsorted, output panels."""

    def __init__(self, parent, main_window):
        self.parent = parent
        self.mw = main_window
        self._pipeline: Optional[IndexingPipeline] = None
        self._sort_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()
        self._suppress_suggestions = False
        self._build_ui()

    def _build_ui(self):
        t = self.mw.t

        # Panel 1: Reference
        ref_frame = ctk.CTkFrame(self.parent)
        ref_frame.pack(fill="x", padx=10, pady=(10, 5))
        self.lbl_ref = ctk.CTkLabel(ref_frame, text=t["sort_ref_title"],
                     font=(_FONT, 13, "bold"))
        self.lbl_ref.pack(anchor="w", padx=10, pady=(8, 2))
        row1 = ctk.CTkFrame(ref_frame, fg_color="transparent")
        row1.pack(fill="x", padx=10, pady=2)
        self.ref_var = StringVar(value="")
        ctk.CTkEntry(row1, textvariable=self.ref_var, width=600).pack(side="left", fill="x", expand=True)
        self.btn_browse_ref = ctk.CTkButton(row1, text=t["sort_btn_browse"], width=80,
                                             command=self._browse_ref)
        self.btn_browse_ref.pack(side="left", padx=5)
        self.btn_idx = ctk.CTkButton(row1, text=t["sort_btn_index"], width=80,
                                      command=self._start_index)
        self.btn_idx.pack(side="left")
        self._tt_idx = Tooltip(self.btn_idx, t["sort_tooltip_index"])
        self.ref_info = ctk.CTkLabel(ref_frame, text="", font=(_FONT, 10),
                                      text_color="#4ecca3")
        self.ref_info.pack(anchor="w", padx=10, pady=(0, 8))

        # Panel 2: Unsorted
        uns_frame = ctk.CTkFrame(self.parent)
        uns_frame.pack(fill="x", padx=10, pady=5)
        self.lbl_uns = ctk.CTkLabel(uns_frame, text=t["sort_unsorted_title"],
                     font=(_FONT, 13, "bold"))
        self.lbl_uns.pack(anchor="w", padx=10, pady=(8, 2))
        row2 = ctk.CTkFrame(uns_frame, fg_color="transparent")
        row2.pack(fill="x", padx=10, pady=2)
        self.uns_var = StringVar(value="")
        ctk.CTkEntry(row2, textvariable=self.uns_var, width=600).pack(side="left", fill="x", expand=True)
        self.btn_browse_uns = ctk.CTkButton(row2, text=t["sort_btn_browse"], width=80,
                                             command=self._browse_unsorted)
        self.btn_browse_uns.pack(side="left", padx=5)
        self.uns_info = ctk.CTkLabel(uns_frame, text="", font=(_FONT, 10),
                                      text_color="#4ecca3")
        self.uns_info.pack(anchor="w", padx=10, pady=(0, 8))

        # Panel 3: Output
        out_frame = ctk.CTkFrame(self.parent)
        out_frame.pack(fill="x", padx=10, pady=5)
        self.lbl_out = ctk.CTkLabel(out_frame, text=t["sort_output_title"],
                     font=(_FONT, 13, "bold"))
        self.lbl_out.pack(anchor="w", padx=10, pady=(8, 2))
        row3 = ctk.CTkFrame(out_frame, fg_color="transparent")
        row3.pack(fill="x", padx=10, pady=2)
        self.out_var = StringVar(value="")
        ctk.CTkEntry(row3, textvariable=self.out_var, width=600).pack(side="left", fill="x", expand=True)
        self.btn_browse_out = ctk.CTkButton(row3, text=t["sort_btn_browse"], width=80,
                                             command=self._browse_output)
        self.btn_browse_out.pack(side="left", padx=5)

        # Threshold slider
        thr_frame = ctk.CTkFrame(self.parent, fg_color="transparent")
        thr_frame.pack(fill="x", padx=10, pady=2)
        self.lbl_threshold = ctk.CTkLabel(thr_frame, text=t["sort_threshold"],
                                           font=(_FONT, 11))
        self.lbl_threshold.pack(side="left")
        self.threshold_var = ctk.IntVar(value=75)
        self.threshold_slider = ctk.CTkSlider(thr_frame, from_=50, to=99,
                                               variable=self.threshold_var, width=200)
        self.threshold_slider.pack(side="left", padx=5)
        self.thr_label = ctk.CTkLabel(thr_frame, text="75%", font=(_FONT, 11))
        self.thr_label.pack(side="left")
        self.threshold_slider.configure(command=lambda v: self.thr_label.configure(text=f"{int(v)}%"))
        self._tt_threshold = Tooltip(self.threshold_slider, t["sort_tooltip_threshold"])
        self.btn_per_folder = ctk.CTkButton(thr_frame, text=t["sort_btn_per_folder"],
                                             width=160, command=self._open_per_folder_dialog)
        self.btn_per_folder.pack(side="left", padx=10)

        # Buttons: Start / Pause / Stop
        btn_frame = ctk.CTkFrame(self.parent, fg_color="transparent")
        btn_frame.pack(fill="x", padx=10, pady=5)
        self.btn_sort = ctk.CTkButton(btn_frame, text=t["sort_btn_start"], height=40,
                                       font=(_FONT, 14), command=self._start_sort)
        self.btn_sort.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.btn_pause = ctk.CTkButton(btn_frame, text=t["sort_btn_pause"], width=80, height=40,
                                        fg_color="#cc9900", hover_color="#bb8800",
                                        command=self._toggle_pause)
        self.btn_pause.pack(side="left", padx=5)
        self.btn_stop = ctk.CTkButton(btn_frame, text=t["sort_btn_stop"], width=80, height=40,
                                       fg_color="#aa3333", hover_color="#cc4444",
                                       command=self._stop)
        self.btn_stop.pack(side="left")

        # Progress
        self.progress = ctk.CTkProgressBar(self.parent, width=600)
        self.progress.pack(fill="x", padx=10, pady=(5, 2))
        self.progress.set(0)
        self.progress_label = ctk.CTkLabel(self.parent, text="", font=(_FONT, 10))
        self.progress_label.pack(anchor="e", padx=10)

        # Export buttons
        export_row = ctk.CTkFrame(self.parent, fg_color="transparent")
        export_row.pack(fill="x", padx=10, pady=(5, 0))
        self.btn_sort_export_csv = ctk.CTkButton(export_row, text=t["btn_export_csv"],
                                                  width=120, state="disabled",
                                                  command=lambda: self._export_sort("csv"))
        self.btn_sort_export_csv.pack(side="left", padx=(0, 5))
        self.btn_sort_export_xlsx = ctk.CTkButton(export_row, text=t["btn_export_xlsx"],
                                                   width=120, state="disabled",
                                                   command=lambda: self._export_sort("xlsx"))
        self.btn_sort_export_xlsx.pack(side="left")

        # Log panel
        self.log_box = ctk.CTkTextbox(self.parent, height=180, font=("Consolas", 10))
        self.log_box.pack(fill="both", expand=True, padx=10, pady=(5, 10))

        # Track per-file results for CSV/XLSX export
        self._last_sort_rows = []

    def log(self, text: str):
        ts = time.strftime("%H:%M:%S")
        msg = f"[{ts}] {text}"
        _logger.info(text)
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
            self.progress_label.configure(
                text=f"{done}/{total} ({pct}%)  {text}")
        except Exception:
            pass

    def load_config(self, config: dict):
        if config.get("ref_base"):
            self.ref_var.set(config["ref_base"])
            self._scan_ref()
        if config.get("threshold"):
            self.threshold_var.set(config["threshold"])
            self.thr_label.configure(text=f"{config['threshold']}%")

    # --- Browse ----------------------------------------------------------

    def _browse_ref(self):
        d = filedialog.askdirectory(title="Select Reference Folder")
        if d:
            self.ref_var.set(d)
            self._scan_ref()
            config = {"ref_base": d, "threshold": self.threshold_var.get()}
            self.mw.save_project_config(config)

    def _browse_unsorted(self):
        d = filedialog.askdirectory(title="Select Unsorted Media Folder")
        if d:
            self.uns_var.set(d)
            self._scan_unsorted()

    def _browse_output(self):
        d = filedialog.askdirectory(title="Select Output Folder")
        if d:
            self.out_var.set(d)

    def _scan_ref(self):
        d = Path(self.ref_var.get())
        if not d.exists():
            return
        images, videos = scan_media(d)
        folders = len(set(f.parent for f in images + videos))
        stats = self.mw.photo_db.get_stats() if self.mw.photo_db else {"with_clip": 0}
        vstats = self.mw.video_db.get_stats() if self.mw.video_db else {"with_clip": 0}
        self.ref_info.configure(
            text=f"{folders} folders, {len(images)+len(videos)} media  |  "
                 f"Indexed: {stats['with_clip']} photos, {vstats['with_clip']} videos")

    def _scan_unsorted(self):
        d = Path(self.uns_var.get())
        if not d.exists():
            return
        images, videos = scan_media(d)
        self.uns_info.configure(text=f"{len(images)} images, {len(videos)} videos to sort")

    # --- Index -----------------------------------------------------------

    def _start_index(self):
        if not self.mw.photo_db or not self.ref_var.get():
            self.log("Select a project and reference folder first.")
            return
        self.mw.ai.set_gpu(self.mw.gpu_var.get())

        def run():
            self.mw.ai.load()
            ref = Path(self.ref_var.get())
            images, videos = scan_media(ref)
            total = len(images) + len(videos)
            batch_size = self.mw.get_batch_size()
            workers = self.mw.get_num_workers()
            prefetch_qsize = self.mw.monitor.prefetch_qsize

            self.log(f"Indexing: {len(images)} images, {len(videos)} videos "
                     f"(batch={batch_size}, workers={workers}, prefetch={prefetch_qsize}, "
                     f"{self.mw.ai.device})")

            # Photo indexing
            indexed = self.mw.photo_db.get_indexed_paths()
            self._pipeline = IndexingPipeline(
                self.mw.ai, self.mw.photo_db, ref,
                batch_size=batch_size, num_cpu_workers=workers,
                prefetch_qsize=prefetch_qsize,
                progress_fn=self._update_progress, log_fn=self.log,
                resource_monitor=self.mw.monitor)
            self._pipeline.total = total
            self._pipeline.run_images(images, indexed)

            # Video indexing
            vindexed = self.mw.video_db.get_indexed_paths()
            vid_pipeline = IndexingPipeline(
                self.mw.ai, self.mw.video_db, ref,
                batch_size=batch_size, num_cpu_workers=workers,
                prefetch_qsize=prefetch_qsize,
                progress_fn=self._update_progress, log_fn=self.log,
                resource_monitor=self.mw.monitor)
            vid_pipeline.total = total
            vid_pipeline.done = self._pipeline.done
            vid_pipeline.start_time = self._pipeline.start_time
            vid_pipeline.run_videos(videos, vindexed)

            self.mw.photo_db.flush_to_disk()
            self.mw.video_db.flush_to_disk()
            self.log("Indexing complete.")

            # Face Clustering mit DBSCAN
            self._run_face_clustering()

            # CLIP Auto-Tagging
            self._run_auto_tagging()

            self._scan_ref()

        t = threading.Thread(target=run, daemon=True)
        t.start()

    def _run_face_clustering(self):
        """Run DBSCAN face clustering on all indexed face embeddings."""
        self.log("Running face clustering (DBSCAN)...")

        photo_faces = self.mw.photo_db.get_all_face_embeddings_with_info()
        video_faces = self.mw.video_db.get_all_face_embeddings_with_info()
        all_faces = photo_faces + video_faces

        if len(all_faces) < 3:
            self.log(f"  Only {len(all_faces)} faces - skipping clustering.")
            return

        embeddings = [emb for _, _, emb in all_faces]

        from core.ai_models import AIModels
        labels = AIModels.cluster_faces_dbscan(embeddings, eps=0.55, min_samples=3)

        photo_count = len(photo_faces)
        photo_assignments = {}
        video_assignments = {}

        for i, (fp, _, _) in enumerate(all_faces):
            if i < photo_count:
                photo_assignments[fp] = labels[i]
            else:
                video_assignments[fp] = labels[i]

        self.mw.photo_db.update_face_clusters(photo_assignments)
        self.mw.video_db.update_face_clusters(video_assignments)

        # Face-Thumbnails (Top 5 pro Cluster) extrahieren und cachen
        self._save_face_thumbnails(all_faces, labels, photo_count)

        self.mw.photo_db.flush_to_disk()
        self.mw.video_db.flush_to_disk()

        n_clusters = len(set(labels) - {-1})
        n_noise = labels.count(-1)
        self.log(f"Face clustering done: {n_clusters} clusters, "
                 f"{n_noise} noise, {len(all_faces)} total faces")

    def _save_face_thumbnails(self, all_faces: list, labels: list, photo_count: int):
        """Für jeden Cluster die 5 besten Face-Crops als JPEG speichern."""
        import cv2
        import numpy as np
        from PIL import Image

        ref_base = self.mw.get_ref_base()
        if not ref_base:
            self.log("  Face thumbnails: kein ref_base – übersprungen.")
            return

        proj_dir = self.mw.get_project_dir()
        thumb_dir = proj_dir / "face_thumbs"
        thumb_dir.mkdir(exist_ok=True)

        # Cluster → Liste von file_paths aufbauen (max. 5, noise=-1 skip)
        from collections import defaultdict
        cluster_files: dict = defaultdict(list)
        for i, (fp, _, _) in enumerate(all_faces):
            lbl = labels[i]
            if lbl < 0:
                continue
            if len(cluster_files[lbl]) < 5:
                db = self.mw.photo_db if i < photo_count else self.mw.video_db
                cluster_files[lbl].append((fp, db))

        CROP_SIZE = 120

        for cluster_id, entries in cluster_files.items():
            saved_paths = []
            for idx, (rel_path, db) in enumerate(entries):
                # Absoluten Pfad aufbauen
                p = ref_base / rel_path
                if not p.exists():
                    p2 = ref_base.parent / rel_path
                    if not p2.exists():
                        continue
                    p = p2

                try:
                    try:
                        from PIL import Image as _PIL
                        import numpy as _np
                        img_bgr = cv2.cvtColor(_np.array(_PIL.open(str(p)).convert("RGB")), cv2.COLOR_RGB2BGR)
                    except Exception:
                        continue
                    faces = self.mw.ai.face_app.get(img_bgr)
                    if not faces:
                        continue
                    # Größtes Gesicht nehmen
                    face = max(faces,
                               key=lambda f: (f.bbox[2]-f.bbox[0]) * (f.bbox[3]-f.bbox[1]))
                    x1, y1, x2, y2 = [int(v) for v in face.bbox]
                    # Etwas Padding
                    pad = int(max(x2-x1, y2-y1) * 0.2)
                    h, w = img_bgr.shape[:2]
                    x1 = max(0, x1 - pad)
                    y1 = max(0, y1 - pad)
                    x2 = min(w, x2 + pad)
                    y2 = min(h, y2 + pad)
                    crop = img_bgr[y1:y2, x1:x2]
                    crop = cv2.resize(crop, (CROP_SIZE, CROP_SIZE), interpolation=cv2.INTER_LANCZOS4)
                    out_path = thumb_dir / f"cluster_{cluster_id}_{idx}.jpg"
                    cv2.imwrite(str(out_path), crop, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    saved_paths.append(str(out_path))
                except Exception as e:
                    _logger.debug(f"Face crop failed ({rel_path}): {e}")

            if saved_paths:
                self.mw.photo_db.save_cluster_thumbnails(cluster_id, saved_paths)
                self.mw.video_db.save_cluster_thumbnails(cluster_id, saved_paths)

        self.log(f"  Face thumbnails saved: {len(cluster_files)} clusters → {thumb_dir.name}/")

    def _run_auto_tagging(self, write_xmp: bool = False):
        """CLIP Zero-Shot Tagging für alle indizierten Medien."""
        self.log("Running CLIP auto-tagging...")
        try:
            tagger = AutoTagger(self.mw.ai, log_fn=self.log)
            count = tagger.run_batch(
                self.mw.photo_db, self.mw.video_db, write_xmp=write_xmp)
            self.mw.photo_db.flush_to_disk()
            self.mw.video_db.flush_to_disk()
            self.log(f"Auto-tagging done: {count} media tagged.")
        except Exception as e:
            self.log(f"  Auto-tagging error: {e}")
            _logger.exception("Auto-tagging failed")

    def _build_face_cluster_map(self) -> dict:
        """Build cluster_id -> top-level folder mapping by majority vote."""
        rows = self.mw.photo_db.get_face_cluster_assignments()
        rows += self.mw.video_db.get_face_cluster_assignments()

        cluster_folders = {}
        for cluster_id, rel_folder in rows:
            if cluster_id is None or cluster_id < 0:
                continue
            top = rel_folder.replace("\\", "/").strip("/").split("/")[0]
            if cluster_id not in cluster_folders:
                cluster_folders[cluster_id] = Counter()
            cluster_folders[cluster_id][top] += 1

        result = {}
        for cid, counts in cluster_folders.items():
            result[cid] = counts.most_common(1)[0][0]

        return result

    # --- Sort ------------------------------------------------------------

    @staticmethod
    def _safe_move(src: Path, target_dir: Path) -> Path:
        """Move file with collision-safe numeric suffix (_1, _2, ...)."""
        target_dir.mkdir(parents=True, exist_ok=True)
        dest = target_dir / src.name
        if not dest.exists():
            shutil.move(str(src), str(dest))
            return dest
        stem = src.stem
        suffix = src.suffix
        counter = 1
        while dest.exists():
            dest = target_dir / f"{stem}_{counter}{suffix}"
            counter += 1
        shutil.move(str(src), str(dest))
        return dest

    def _start_sort(self):
        if not all([self.mw.photo_db, self.ref_var.get(), self.uns_var.get(), self.out_var.get()]):
            self.log("Please select project, reference, unsorted, and output folders.")
            return
        self._stop_event.clear()
        self._pause_event.set()

        def run():
            self.mw.ai.set_gpu(self.mw.gpu_var.get())
            self.mw.ai.load()
            ref_base = Path(self.ref_var.get())
            unsorted_dir = Path(self.uns_var.get())
            output_dir = Path(self.out_var.get())
            threshold = self.threshold_var.get() / 100.0

            # 1. Embeddings aus DB laden
            self.log("Building search index...")
            ref_embs = self.mw.photo_db.get_all_embeddings()
            vid_embs = self.mw.video_db.get_all_embeddings()
            all_embs = ref_embs + vid_embs

            # 2. Top-Level Folder ermitteln
            top_folders = set()
            for entry in all_embs:
                folder = entry[0]
                top = folder.replace("\\", "/").strip("/").split("/")[0]
                if top:
                    top_folders.add(top)

            # 3. Text Embeddings fuer Folder generieren
            self.log(f"Generating text embeddings for {len(top_folders)} folders...")
            text_embs = self.mw.ai.generate_folder_text_embeddings(list(top_folders))

            # 4. Face Cluster Map bauen
            face_cluster_map = self._build_face_cluster_map()
            if face_cluster_map:
                self.log(f"Face cluster map: {len(face_cluster_map)} clusters -> folders")

            # 5. Enhanced FAISS Index bauen
            faiss_idx = FAISSIndex()
            faiss_idx.build(all_embs,
                            text_embeddings=text_embs,
                            face_cluster_map=face_cluster_map)

            # 6. Unsorted Files scannen
            images, videos = scan_media(unsorted_dir)
            all_files = images + videos
            total = len(all_files)
            self.log(f"Sorting {total} files (threshold={int(threshold*100)}%, "
                     f"score = centroid*{W_CENTROID} + voting*{W_VOTING} "
                     f"+ face*{W_FACE} + text*{W_TEXT})")

            matched = 0
            nach = 0
            errors = 0
            start = time.time()
            sort_rows = []

            # Cache per-folder thresholds once before the loop
            _cfg = self.mw.load_project_config()
            _folder_thresholds = _cfg.get("folder_thresholds", {})

            for i, f in enumerate(all_files):
                if self._stop_event.is_set():
                    break
                self._pause_event.wait()

                is_video = f.suffix.lower() in VIDEO_EXTS
                row = {"file": f.name, "target_folder": "", "score": 0.0,
                       "matched": False, "status": "OK", "error": ""}
                try:
                    if is_video:
                        clip_emb, face_emb = self.mw.ai.process_video(str(f))
                    else:
                        clip_emb, face_emb = self.mw.ai.process_image(str(f))

                    # Combined Search
                    score, folder, detail_scores = faiss_idx.search_combined(
                        clip_emb, face_emb, k=10)

                    # Per-folder threshold override (cached, falls back to global)
                    eff_threshold = _folder_thresholds.get(folder, threshold) if folder else threshold
                    if score >= eff_threshold and folder:
                        target_dir = output_dir / folder
                        matched += 1
                        row["matched"] = True
                    else:
                        target_dir = output_dir / "Nachsortieren"
                        folder = "Nachsortieren"
                        nach += 1
                    row["target_folder"] = folder
                    row["score"] = round(float(score), 4)

                    # Hash + verify only for cross-device moves (same-device = atomic rename)
                    src_stat = f.stat()
                    target_dir.mkdir(parents=True, exist_ok=True)
                    cross_device = src_stat.st_dev != target_dir.stat().st_dev
                    src_hash = compute_sha256(str(f)) if cross_device else ""

                    dest = self._safe_move(f, target_dir)

                    if cross_device and src_hash:
                        dst_hash = compute_sha256(str(dest))
                        if dst_hash != src_hash:
                            self.log(f"  VERIFY FAILED: {f.name} -> hash mismatch!")
                            errors += 1
                            row["status"] = "VERIFY_FAILED"

                except Exception as e:
                    self.log(f"  Error: {f.name}: {e}")
                    errors += 1
                    row["status"] = "ERROR"
                    row["error"] = str(e)
                sort_rows.append(row)

                elapsed = time.time() - start
                rate = (i + 1) / elapsed if elapsed > 0 else 0
                remaining = (total - i - 1) / rate if rate > 0 else 0
                eta = time.strftime("%H:%M:%S", time.gmtime(remaining))
                self._update_progress(
                    i + 1, total,
                    f"{f.name} -> {folder} ({int(score*100)}%) | ETA {eta}")

            duration = time.strftime("%H:%M:%S", time.gmtime(time.time() - start))
            self.log(f"Sorting complete: {matched} matched, {nach} Nachsortieren, "
                     f"{errors} errors, duration {duration}")

            self._last_sort_rows = sort_rows
            self.mw.tk_call(self.btn_sort_export_csv.configure, state="normal")
            self.mw.tk_call(self.btn_sort_export_xlsx.configure, state="normal")

            self._export_sort_report(matched, nach, errors, duration, total)

            if nach > 20 and not self._suppress_suggestions:
                self.parent.after(500, lambda: self._suggest_folders(output_dir / "Nachsortieren"))

        self._sort_thread = threading.Thread(target=run, daemon=True)
        self._sort_thread.start()

    def apply_lang(self, t: dict):
        """Update all translatable labels/buttons to current language."""
        self.lbl_ref.configure(text=t["sort_ref_title"])
        self.lbl_uns.configure(text=t["sort_unsorted_title"])
        self.lbl_out.configure(text=t["sort_output_title"])
        self.lbl_threshold.configure(text=t["sort_threshold"])
        self.btn_sort.configure(text=t["sort_btn_start"])
        self.btn_stop.configure(text=t["sort_btn_stop"])
        self.btn_browse_ref.configure(text=t["sort_btn_browse"])
        self.btn_browse_uns.configure(text=t["sort_btn_browse"])
        self.btn_browse_out.configure(text=t["sort_btn_browse"])
        self.btn_idx.configure(text=t["sort_btn_index"])
        self._tt_idx.update_text(t["sort_tooltip_index"])
        self._tt_threshold.update_text(t["sort_tooltip_threshold"])
        self.btn_per_folder.configure(text=t["sort_btn_per_folder"])
        # Pause/Resume: keep correct label depending on state
        if self._pause_event.is_set():
            self.btn_pause.configure(text=t["sort_btn_pause"])
        else:
            self.btn_pause.configure(text=t["sort_btn_resume"])

    def _toggle_pause(self):
        t = self.mw.t
        if self._pause_event.is_set():
            self._pause_event.clear()
            if self._pipeline:
                self._pipeline.pause()
            self.btn_pause.configure(text=t["sort_btn_resume"])
            self.log(t["sort_log_paused"])
        else:
            self._pause_event.set()
            if self._pipeline:
                self._pipeline.resume()
            self.btn_pause.configure(text=t["sort_btn_pause"])
            self.log(t["sort_log_resumed"])

    def _stop(self):
        self._stop_event.set()
        if self._pipeline:
            self._pipeline.stop()
        self.log(self.mw.t["sort_log_stopping"])

    def _suggest_folders(self, nachsort_dir: Path):
        """Show folder suggestion dialog for Nachsortieren files."""
        if not nachsort_dir.exists():
            return
        dialog = ctk.CTkToplevel(self.parent)
        dialog.title("Folder Suggestions")
        dialog.geometry("400x200")
        dialog.transient(self.mw.root)
        files = list(nachsort_dir.iterdir())
        ctk.CTkLabel(dialog, text=f"{len(files)} files in Nachsortieren.\n"
                     "Would you like to organize them into subfolders?").pack(pady=10)

        suppress_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(dialog, text="Don't show again this session",
                        variable=suppress_var).pack(pady=5)

        def close():
            if suppress_var.get():
                self._suppress_suggestions = True
            dialog.destroy()

        ctk.CTkButton(dialog, text="Later", command=close).pack(pady=10)

    def _list_top_folders(self) -> list:
        """Top-level folders from reference (DB-backed, fallback to filesystem)."""
        folders = set()
        try:
            for src in (self.mw.photo_db, self.mw.video_db):
                if not src:
                    continue
                for entry in src.get_all_embeddings():
                    rel = entry[0]
                    top = rel.replace("\\", "/").strip("/").split("/")[0]
                    if top:
                        folders.add(top)
        except Exception:
            pass
        if not folders and self.ref_var.get():
            ref = Path(self.ref_var.get())
            if ref.exists():
                folders = {p.name for p in ref.iterdir() if p.is_dir()}
        return sorted(folders)

    def _open_per_folder_dialog(self):
        """Modal: edit per-folder threshold overrides."""
        t = self.mw.t
        folders = self._list_top_folders()
        if not folders:
            self.log("No reference folders available. Index first.")
            return

        cfg = self.mw.load_project_config()
        per = cfg.get("folder_thresholds", {}) if isinstance(cfg, dict) else {}

        dlg = ctk.CTkToplevel(self.parent)
        dlg.title(t["sort_per_folder_title"])
        dlg.geometry("520x520")
        dlg.transient(self.mw.root)

        ctk.CTkLabel(dlg, text=t["sort_per_folder_hint"],
                     wraplength=480).pack(padx=10, pady=(10, 5))

        scroll = ctk.CTkScrollableFrame(dlg, width=480, height=340)
        scroll.pack(padx=10, pady=5, fill="both", expand=True)

        entries: dict = {}
        for folder in folders:
            row = ctk.CTkFrame(scroll)
            row.pack(fill="x", padx=5, pady=2)
            ctk.CTkLabel(row, text=folder, width=260, anchor="w").pack(side="left", padx=5)
            var = ctk.StringVar(value=str(per.get(folder, "")))
            ent = ctk.CTkEntry(row, textvariable=var, width=100,
                               placeholder_text="global")
            ent.pack(side="right", padx=5)
            entries[folder] = var

        def save():
            result = {}
            for folder, var in entries.items():
                val = var.get().strip()
                if val:
                    try:
                        result[folder] = float(val)
                    except ValueError:
                        pass
            cfg["folder_thresholds"] = result
            self.mw.save_project_config(cfg)
            self.log(f"Per-folder thresholds saved: {len(result)} overrides")
            dlg.destroy()

        ctk.CTkButton(dlg, text=t.get("sort_per_folder_save", "Save"),
                       command=save).pack(pady=10)

    def _effective_threshold(self, folder: str, global_threshold: float) -> float:
        """Return per-folder threshold override or global fallback."""
        if not folder:
            return global_threshold
        cfg = self.mw.load_project_config()
        per = cfg.get("folder_thresholds", {})
        return per.get(folder, global_threshold)

    def _export_sort(self, fmt: str):
        """Export per-file sort log as CSV or XLSX."""
        if not self._last_sort_rows:
            self.log("No sort data to export.")
            return
        from core.exporters import export_sort
        proj = self.mw.get_project_dir()
        ts = time.strftime('%Y-%m-%d_%H-%M')
        base = (proj / f"sort_log_{ts}") if proj else None
        if base is None:
            path = filedialog.asksaveasfilename(
                defaultextension=f".{fmt}",
                filetypes=[(fmt.upper(), f"*.{fmt}")],
                initialfile=f"sort_log_{ts}.{fmt}")
            if not path:
                return
            base = Path(path).with_suffix("")
        try:
            out = export_sort(self._last_sort_rows, base, fmt=fmt)
            self.log(f"Sort log exported: {out}")
        except Exception as e:
            self.log(f"Export failed: {e}")

    def _export_sort_report(self, matched: int, nach: int, errors: int,
                            duration: str, total: int):
        """Write a human-readable sort summary to the project folder."""
        proj = self.mw.get_project_dir()
        if not proj:
            return
        from datetime import datetime
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = proj / f"sort_report_{ts}.txt"
        try:
            with open(str(path), "w", encoding="utf-8") as f:
                f.write("PhotoSort AI - Sort Report\n")
                f.write(f"{'=' * 40}\n")
                f.write(f"Date: {datetime.now().isoformat()}\n")
                f.write(f"Total files: {total}\n")
                f.write(f"Matched: {matched}\n")
                f.write(f"Moved to Nachsortieren: {nach}\n")
                f.write(f"Errors: {errors}\n")
                f.write(f"Duration: {duration}\n")
            self.log(f"Sort report saved: {path.name}")
        except Exception as e:
            self.log(f"Failed to write sort report: {e}")
