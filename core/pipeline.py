"""Multi-threaded pipeline: IO prefetch → GPU CLIP batch → CPU face detection → DB write.

Architecture:
    io_reader (Thread)  →  prefetch_q  →  gpu_processor (Thread)  →  result_q  →  cpu_processor

Resource caps and queue depth are read live from ``ResourceMonitor`` so
the pipeline can adapt to system pressure during a long run.  Per-batch
cleanup (``del`` + ``gc.collect()`` + ``release_gpu_cache()``)
keeps RAM/VRAM bounded; BGR views are derived on demand in the CPU
stage to avoid duplicating decoded image memory in the prefetch queue.

Cross-platform: Uses core.platform for GPU cache release and worker tuning.
"""

import threading
import queue
import os
import time
import gc
import hashlib
import numpy as np
import cv2
from PIL import Image
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from typing import List, Callable, Optional
import logging

_logger = logging.getLogger("PhotoSortAI.pipeline")

from core.mixins import PausableWorker
from core.magic_bytes import validate_image
from core.platform import release_gpu_cache, get_multiprocessing_context, IS_LINUX

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tiff", ".webp"}
VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".wmv", ".flv", ".webm"}

CHUNK_SIZE = 65536
THROTTLE_SLEEP_SEC = 0.5
HEARTBEAT_SEC = 1.0
VIDEO_WORKERS_FLOOR = 1
VIDEO_WORKERS_CEIL = 4


def scan_media(folder: Path):
    """Recursively scan folder for images and videos."""
    images, videos = [], []
    for f in folder.rglob("*"):
        if not f.is_file():
            continue
        ext = f.suffix.lower()
        if ext in IMAGE_EXTS:
            images.append(f)
        elif ext in VIDEO_EXTS:
            videos.append(f)
    return images, videos


def compute_sha256(file_path: str) -> str:
    """Canonical SHA256 with 64KB buffer. Returns empty string on error."""
    h = hashlib.sha256()
    try:
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception as e:
        _logger.debug(f"sha256 failed for {file_path}: {e}")
        return ""


def compute_phash_from_pil(img_pil: Image.Image) -> str:
    """Canonical perceptual hash from an already-loaded PIL image."""
    try:
        import imagehash
        return str(imagehash.phash(img_pil))
    except Exception as e:
        _logger.debug(f"phash failed: {e}")
        return ""


def compute_phash_from_path(file_path: str) -> str:
    """Canonical perceptual hash from a file path (loads image)."""
    try:
        img = Image.open(file_path).convert("RGB")
        return compute_phash_from_pil(img)
    except Exception as e:
        _logger.debug(f"phash path failed for {file_path}: {e}")
        return ""


class IndexingPipeline(PausableWorker):
    """Pipeline that parallelizes I/O, GPU inference, and CPU tasks.

    Live knobs (``batch_size``, ``num_cpu_workers``, ``prefetch_qsize``)
    are pulled from ``resource_monitor`` on every batch boundary, so a
    running indexing job can scale with system pressure.
    """

    def __init__(self, ai_models, database, ref_base: Path,
                 batch_size: int = 32, num_cpu_workers: int = 4,
                 prefetch_qsize: int = 2,
                 flush_interval: int = 1000,
                 progress_fn: Optional[Callable] = None,
                 log_fn: Optional[Callable] = None,
                 resource_monitor=None):
        PausableWorker.__init__(self)
        self.ai = ai_models
        self.db = database
        self.ref_base = ref_base
        self._initial_batch = max(4, batch_size)
        self._initial_workers = max(1, num_cpu_workers)
        self._initial_prefetch = max(1, prefetch_qsize)
        self.flush_interval = flush_interval
        self.progress_fn = progress_fn or (lambda *a: None)
        self.log_fn = log_fn or _logger.info
        self.monitor = resource_monitor

        self._counter_lock = threading.Lock()
        self.done = 0
        self.total = 0
        self.start_time = 0.0
        self.processed_since_flush = 0
        self._last_progress_emit = 0.0
        self._current_label = ""

    # ── live monitor accessors ──

    def _live_batch(self) -> int:
        return self.monitor.batch_size if self.monitor else self._initial_batch

    def _live_workers(self) -> int:
        return self.monitor.num_workers if self.monitor else self._initial_workers

    def _live_prefetch(self) -> int:
        return self.monitor.prefetch_qsize if self.monitor else self._initial_prefetch

    # ── progress ──

    def _emit_progress(self, force: bool = False):
        now = time.time()
        if not force and (now - self._last_progress_emit) < HEARTBEAT_SEC:
            return
        self._last_progress_emit = now
        with self._counter_lock:
            done, total = self.done, self.total
            label = self._current_label
        elapsed = now - self.start_time
        rate = done / elapsed if elapsed > 0 else 0
        remaining = (total - done) / rate if rate > 0 else 0
        eta = time.strftime("%H:%M:%S", time.gmtime(remaining))
        self.progress_fn(done, total, f"{label} | ETA {eta}")

    def _set_label(self, text: str):
        with self._counter_lock:
            self._current_label = text

    def _bump_done(self, n: int = 1):
        with self._counter_lock:
            self.done += n
            self.processed_since_flush += n

    def _bump_skipped(self, n: int = 1):
        with self._counter_lock:
            self.done += n

    def _maybe_flush(self):
        if self.processed_since_flush >= self.flush_interval:
            self.log_fn(f"  Flushing DB to disk at {self.done}/{self.total}...")
            self.db.commit()
            self.db.flush_to_disk()
            self.processed_since_flush = 0

    def _throttle(self):
        if not self.monitor:
            return
        while self.monitor.should_pause() and not self._stop_event.is_set():
            self._set_label("THROTTLE (RAM)")
            self._emit_progress(force=True)
            time.sleep(THROTTLE_SLEEP_SEC)

    # ── images ──

    def run_images(self, images: List[Path], indexed_paths: dict):
        """Process images through the pipeline with batching."""
        prefetch_q: queue.Queue = queue.Queue(maxsize=max(1, self._live_prefetch()))
        result_q: queue.Queue = queue.Queue(maxsize=max(1, self._live_prefetch()))
        heartbeat_stop = threading.Event()

        def heartbeat():
            while not heartbeat_stop.is_set():
                self._emit_progress()
                time.sleep(HEARTBEAT_SEC)

        def io_reader():
            batch_pil, batch_meta = [], []
            for img_path in images:
                if self._stop_event.is_set():
                    break
                self._wait_if_paused()
                self._throttle()
                key = str(img_path.relative_to(self.ref_base))
                try:
                    mt = img_path.stat().st_mtime
                except OSError:
                    self._bump_skipped()
                    continue
                if key in indexed_paths and indexed_paths[key] == mt:
                    self._bump_skipped()
                    continue
                try:
                    # Read header once, reuse for magic-byte check
                    with open(img_path, "rb") as fh:
                        header = fh.read(16)
                    ok, declared, actual = validate_image(img_path, header=header)
                    if not ok:
                        _logger.warning(
                            f"io_reader skip {img_path.name}: magic mismatch "
                            f"(declared={declared}, actual={actual or 'unknown'})"
                        )
                        self._bump_skipped()
                        continue
                    pil_img = Image.open(img_path).convert("RGB")
                    rel = str(img_path.parent.relative_to(self.ref_base))
                    batch_pil.append(pil_img)
                    batch_meta.append((key, rel, mt, str(img_path)))
                    target = max(4, self._live_batch())
                    if len(batch_pil) >= target:
                        prefetch_q.put((batch_pil, batch_meta))
                        batch_pil, batch_meta = [], []
                except Exception as e:
                    _logger.debug(f"io_reader skip {img_path.name}: {e}")
                    self._bump_skipped()
                    continue
            if batch_pil:
                prefetch_q.put((batch_pil, batch_meta))
            prefetch_q.put(None)

        def gpu_processor():
            while True:
                batch = prefetch_q.get()
                if batch is None:
                    result_q.put(None)
                    break
                if self._stop_event.is_set():
                    result_q.put(None)
                    break
                self._wait_if_paused()
                pil_imgs, metas = batch
                self._set_label(f"GPU batch ({len(pil_imgs)})")
                try:
                    clip_embs = self.ai.clip_embedding_batch(pil_imgs)
                except Exception as e:
                    _logger.error(f"CLIP batch error: {e}")
                    clip_embs = [None] * len(pil_imgs)
                result_q.put((clip_embs, pil_imgs, metas))

        def cpu_processor():
            current_pool_size = max(1, self._live_workers())
            pool = ThreadPoolExecutor(max_workers=current_pool_size,
                                      thread_name_prefix="cpu_proc")
            try:
                while True:
                    item = result_q.get()
                    if item is None:
                        break
                    if self._stop_event.is_set():
                        break
                    self._wait_if_paused()
                    self._throttle()

                    desired_workers = max(1, self._live_workers())
                    if abs(desired_workers - current_pool_size) >= 2:
                        pool.shutdown(wait=True)
                        pool = ThreadPoolExecutor(max_workers=desired_workers,
                                                  thread_name_prefix="cpu_proc")
                        current_pool_size = desired_workers

                    clip_embs, pil_imgs, metas = item
                    entries: List[tuple] = []

                    def process_single(idx):
                        pil = pil_imgs[idx]
                        bgr = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
                        face_emb = self.ai.face_embedding(bgr)
                        sha = compute_sha256(metas[idx][3])
                        ph = compute_phash_from_pil(pil)
                        cb = clip_embs[idx].tobytes() if clip_embs[idx] is not None else None
                        fb = face_emb.tobytes() if face_emb is not None else None
                        return (metas[idx][0], metas[idx][1], metas[idx][2],
                                cb, fb, sha, ph)

                    futures = [pool.submit(process_single, i) for i in range(len(metas))]
                    for f in futures:
                        try:
                            entries.append(f.result())
                        except Exception as e:
                            _logger.error(f"CPU process error: {e}")
                        self._bump_done()

                    if entries:
                        self.db.upsert_batch(entries)
                    last_name = metas[-1][0].replace("\\", "/").split("/")[-1] if metas else ""
                    self._set_label(last_name)
                    self._emit_progress(force=True)
                    self._maybe_flush()

                    del clip_embs, pil_imgs, metas, entries, futures
                    gc.collect()
                    self.ai.release_cache()
            finally:
                pool.shutdown(wait=False)

        self.start_time = time.time()
        hb_thread = threading.Thread(target=heartbeat, daemon=True,
                                     name="pipeline_hb")
        io_thread = threading.Thread(target=io_reader, daemon=True,
                                     name="pipeline_io")
        gpu_thread = threading.Thread(target=gpu_processor, daemon=True,
                                      name="pipeline_gpu")
        hb_thread.start()
        io_thread.start()
        gpu_thread.start()
        try:
            cpu_processor()
        finally:
            heartbeat_stop.set()
            io_thread.join()
            gpu_thread.join()
            hb_thread.join(timeout=2.0)
            self._emit_progress(force=True)

    # ── videos ──

    def run_videos(self, videos: List[Path], indexed_paths: dict):
        """Process videos in parallel; worker count comes from ResourceMonitor.

        ``ai_models.process_video`` is sequential per-video, so the only
        parallelism level is at the video level here.
        """
        self.start_time = self.start_time or time.time()
        heartbeat_stop = threading.Event()

        def heartbeat():
            while not heartbeat_stop.is_set():
                self._emit_progress()
                time.sleep(HEARTBEAT_SEC)

        def process_one(vid_path: Path):
            if self._stop_event.is_set():
                return
            self._wait_if_paused()
            self._throttle()
            key = str(vid_path.relative_to(self.ref_base))
            mt = vid_path.stat().st_mtime
            if key in indexed_paths and indexed_paths[key] == mt:
                self._bump_skipped()
                return
            rel = str(vid_path.parent.relative_to(self.ref_base))
            try:
                ce, fe = self.ai.process_video(str(vid_path))
                sha = compute_sha256(str(vid_path))
                cb = ce.tobytes() if ce is not None else None
                fb = fe.tobytes() if fe is not None else None
                self.db.upsert(key, rel, mt, cb, fb, sha, None,
                               auto_commit=False)
                self._bump_done()
            except Exception as e:
                _logger.error(f"Video error {vid_path.name}: {e}")
                self._bump_skipped()
            finally:
                self._set_label(f"Video: {vid_path.name}")
                self._emit_progress()
                self._maybe_flush()
                gc.collect()
                self.ai.release_cache()

        workers = max(VIDEO_WORKERS_FLOOR,
                      min(VIDEO_WORKERS_CEIL, self._live_workers()))
        hb_thread = threading.Thread(target=heartbeat, daemon=True,
                                     name="pipeline_video_hb")
        hb_thread.start()
        try:
            with ThreadPoolExecutor(max_workers=workers,
                                    thread_name_prefix="video_proc") as pool:
                for _ in pool.map(process_one, videos):
                    if self._stop_event.is_set():
                        break
        finally:
            heartbeat_stop.set()
            hb_thread.join(timeout=2.0)
            self._emit_progress(force=True)
