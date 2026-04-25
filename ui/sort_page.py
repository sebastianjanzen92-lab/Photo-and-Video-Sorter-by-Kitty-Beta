"""Page 1 – Sorting: Reference indexing, unsorted media sorting, progress display."""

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
                     font=("Segoe UI", 13, "bold"))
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
        self.ref_info = ctk.CTkLabel(ref_frame, text="", font=("Segoe UI", 10),
                                      text_color="#4ecca3")
        self.ref_info.pack(anchor="w", padx=10, pady=(0, 8))

        # Panel 2: Unsorted
        uns_frame = ctk.CTkFrame(self.parent)
        uns_frame.pack(fill="x", padx=10, pady=5)
        self.lbl_uns = ctk.CTkLabel(uns_frame, text=t["sort_unsorted_title"],
                     font=("Segoe UI", 13, "bold"))
        self.lbl_uns.pack(anchor="w", padx=10, pady=(8, 2))
        row2 = ctk.CTkFrame(uns_frame, fg_color="transparent")
        row2.pack(fill="x", padx=10, pady=2)
        self.uns_var = StringVar(value="")
        ctk.CTkEntry(row2, textvariable=self.uns_var, width=600).pack(side="left", fill="x", expand=True)
        self.btn_browse_uns = ctk.CTkButton(row2, text=t["sort_btn_browse"], width=80,
                                             command=self._browse_unsorted)
        self.btn_browse_uns.pack(side="left", padx=5)
        self.uns_info = ctk.CTkLabel(uns_frame, text="", font=("Segoe UI", 10),
                                      text_color="#4ecca3")
        self.uns_info.pack(anchor="w", padx=10, pady=(0, 8))

        # Panel 3: Output
        out_frame = ctk.CTkFrame(self.parent)
        out_frame.pack(fill="x", padx=10, pady=5)
        self.lbl_out = ctk.CTkLabel(out_frame, text=t["sort_output_title"],
                     font=("Segoe UI", 13, "bold"))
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
                                           font=("Segoe UI", 11))
        self.lbl_threshold.pack(side="left")
        self.threshold_var = ctk.IntVar(value=75)
        self.threshold_slider = ctk.CTkSlider(thr_frame, from_=50, to=99,
                                               variable=self.threshold_var, width=200)
        self.threshold_slider.pack(side="left", padx=5)
        self.thr_label = ctk.CTkLabel(thr_frame, text="75%", font=("Segoe UI", 11))
        self.thr_label.pack(side="left")
        self.threshold_slider.configure(command=lambda v: self.thr_label.configure(text=f"{int(v)}%"))
        self._tt_threshold = Tooltip(self.threshold_slider, t["sort_tooltip_threshold"])

        # Buttons: Start / Pause / Stop
        btn_frame = ctk.CTkFrame(self.parent, fg_color="transparent")
        btn_frame.pack(fill="x", padx=10, pady=5)
        self.btn_sort = ctk.CTkButton(btn_frame, text=t["sort_btn_start"], height=40,
                                       font=("Segoe UI", 14), command=self._start_sort)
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
        self.progress_label = ctk.CTkLabel(self.parent, text="", font=("Segoe UI", 10))
        self.progress_label.pack(anchor="e", padx=10)

        # Log panel
        self.log_box = ctk.CTkTextbox(self.parent, height=180, font=("Consolas", 10))
        self.log_box.pack(fill="both", expand=True, padx=10, pady=(5, 10))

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

    # ─── Browse ──────────────────────────────────────────────────────────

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

    # ─── Index ───────────────────────────────────────────────────────────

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
            self.log(f"  Only {len(all_faces)} faces – skipping clustering.")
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
        self.mw.photo_db.flush_to_disk()
        self.mw.video_db.flush_to_disk()

        n_clusters = len(set(labels) - {-1})
        n_noise = labels.count(-1)
        self.log(f"Face clustering done: {n_clusters} clusters, "
                 f"{n_noise} noise, {len(all_faces)} total faces")

    def _build_face_cluster_map(self) -> dict:
        """Build cluster_id → top-level folder mapping by majority vote."""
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

    # ─── Sort ────────────────────────────────────────────────────────────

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
            for folder, _, _ in all_embs:
                top = folder.replace("\\", "/").strip("/").split("/")[0]
                if top:
                    top_folders.add(top)

            # 3. Text Embeddings für Folder generieren
            self.log(f"Generating text embeddings for {len(top_folders)} folders...")
            text_embs = self.mw.ai.generate_folder_text_embeddings(list(top_folders))

            # 4. Face Cluster Map bauen
            face_cluster_map = self._build_face_cluster_map()
            if face_cluster_map:
                self.log(f"Face cluster map: {len(face_cluster_map)} clusters → folders")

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
                     f"score = centroid×{W_CENTROID} + voting×{W_VOTING} "
                     f"+ face×{W_FACE} + text×{W_TEXT})")

            matched = 0
            nach = 0
            errors = 0
            start = time.time()

            for i, f in enumerate(all_files):
                if self._stop_event.is_set():
                    break
                self._pause_event.wait()

                is_video = f.suffix.lower() in VIDEO_EXTS
                try:
                    if is_video:
                        clip_emb, face_emb = self.mw.ai.process_video(str(f))
                    else:
                        clip_emb, face_emb = self.mw.ai.process_image(str(f))

                    # Combined Search
                    score, folder, detail_scores = faiss_idx.search_combined(
                        clip_emb, face_emb, k=10)

                    if score >= threshold and folder:
                        target_dir = output_dir / folder
                        matched += 1
                    else:
                        target_dir = output_dir / "Nachsortieren"
                        folder = "Nachsortieren"
                        nach += 1

                    # Compute SHA256 before move
                    src_hash = compute_sha256(str(f))

                    # Safe move with collision handling
                    dest = self._safe_move(f, target_dir)

                    # Verify after move
                    dst_hash = compute_sha256(str(dest))
                    if src_hash and dst_hash and src_hash != dst_hash:
                        self.log(f"  VERIFY FAILED: {f.name} → hash mismatch!")
                        errors += 1

                except Exception as e:
                    self.log(f"  Error: {f.name}: {e}")
                    errors += 1

                elapsed = time.time() - start
                rate = (i + 1) / elapsed if elapsed > 0 else 0
                remaining = (total - i - 1) / rate if rate > 0 else 0
                eta = time.strftime("%H:%M:%S", time.gmtime(remaining))
                self._update_progress(
                    i + 1, total,
                    f"{f.name} → {folder} ({int(score*100)}%) | ETA {eta}")

            duration = time.strftime("%H:%M:%S", time.gmtime(time.time() - start))
            self.log(f"Sorting complete: {matched} matched, {nach} Nachsortieren, "
                     f"{errors} errors, duration {duration}")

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

    def _export_sort_report(self, matched: int, nach: int, errors: int,
                            duration: str, total: int):
        """Save sort report to project folder."""
        proj = self.mw.get_project_dir()
        if not proj:
            return
        # Import weights from faiss_index to avoid duplication
        report = (f"PhotoSort AI - Sort Report\n{'='*40}\n"
                  f"Date: {time.strftime('%Y-%m-%d %H:%M')}\n"
                  f"Total: {total}\nMatched: {matched}\n"
                  f"Nachsortieren: {nach}\nErrors: {errors}\n"
                  f"Duration: {duration}\n"
                  f"Threshold: {self.threshold_var.get()}%\n"
                  f"Score: centroid×{W_CENTROID} + voting×{W_VOTING} "
                  f"+ face×{W_FACE} + text×{W_TEXT}\n")
        path = proj / f"sort_report_{time.strftime('%Y-%m-%d_%H-%M')}.txt"
        path.write_text(report, encoding="utf-8")
        self.log(f"Sort report saved: {path.name}")
