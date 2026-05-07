"""Adaptive resource monitor: CPU, RAM, VRAM tracking with target-based scaling.

The monitor steers ``num_workers``, ``batch_size`` and ``prefetch_qsize``
toward target utilisation values (default 80 %).  Decisions are taken
at most once every ``HYSTERESIS_SEC`` to avoid oscillation; after a
critical RAM event the previous floor is held for ``COOLDOWN_SEC`` to
prevent immediate re-spike.
"""

import os
import threading
import time
import logging
from typing import Dict, Optional

_logger = logging.getLogger("PhotoSortAI.monitor")

# ── Sampling ────────────────────────────────────────────────────────────
SAMPLE_INTERVAL_SEC = 2.0
HYSTERESIS_SEC = 5.0       # min seconds between scaling changes
COOLDOWN_SEC = 30.0        # after a critical event, hold the floor

# ── Targets / thresholds ────────────────────────────────────────────────
CPU_TARGET_PCT = 80
RAM_USED_TARGET_PCT = 80
VRAM_TARGET_PCT = 80

CPU_HIGH_PCT = 92          # above → scale workers down
RAM_LOW_AVAIL_PCT = 15     # below → scale batch/workers down
RAM_CRITICAL_AVAIL_PCT = 8 # below → should_pause()
VRAM_HIGH_PCT = 92         # above → scale batch down

SCALE_UP_STEP = 1.25       # multiplicative scale-up factor
SCALE_DOWN_STEP = 0.5      # halving on overshoot

# ── Caps & floors ───────────────────────────────────────────────────────
WORKERS_FLOOR = 2
PREFETCH_FLOOR = 2
PREFETCH_CEIL = 6

GPU_BATCH_LARGE_CEIL = 256   # VRAM >= 8 GB
GPU_BATCH_MEDIUM_CEIL = 128  # VRAM >= 4 GB
CPU_BATCH_CEIL = 32

GPU_BATCH_LARGE_INIT = 64
GPU_BATCH_MEDIUM_INIT = 32
CPU_BATCH_INIT = 8


class ResourceMonitor:
    """Periodically samples CPU / RAM / VRAM and adapts pipeline knobs."""

    def __init__(self, gpu_available: bool = False, vram_total_gb: float = 0.0):
        self._gpu = gpu_available
        self._vram_total_gb = vram_total_gb
        self._cpu_count = os.cpu_count() or 4

        self._workers_ceil = max(WORKERS_FLOOR, self._cpu_count - 1)
        self._batch_init, self._batch_ceil = self._batch_bounds()
        self._prefetch_ceil = PREFETCH_CEIL

        self._lock = threading.Lock()
        self._last_change_ts = 0.0
        self._cooldown_until = 0.0

        self._snapshot: Dict = {
            "cpu_pct": 0.0,
            "ram_used_pct": 0.0,
            "ram_avail_gb": 0.0,
            "ram_total_gb": 0.0,
            "ram_avail_pct": 100.0,
            "vram_used_pct": 0.0,
            "batch_size": self._batch_init,
            "num_workers": max(WORKERS_FLOOR, min(4, self._workers_ceil)),
            "prefetch_qsize": min(2, self._prefetch_ceil),
            "should_pause": False,
            "cpu_target": CPU_TARGET_PCT,
            "ram_target": RAM_USED_TARGET_PCT,
            "vram_target": VRAM_TARGET_PCT,
            "throttle_reason": "",
        }

        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _batch_bounds(self):
        from core.platform import IS_MACOS
        if self._gpu and IS_MACOS:
            # MPS: unified memory, be conservative – compete with system RAM
            # Apple Silicon typically 8-36 GB shared, use medium tier
            if self._vram_total_gb >= 16:
                return GPU_BATCH_MEDIUM_INIT, GPU_BATCH_MEDIUM_CEIL
            return CPU_BATCH_INIT, GPU_BATCH_MEDIUM_CEIL
        if self._gpu and self._vram_total_gb >= 8:
            return GPU_BATCH_LARGE_INIT, GPU_BATCH_LARGE_CEIL
        if self._gpu and self._vram_total_gb >= 4:
            return GPU_BATCH_MEDIUM_INIT, GPU_BATCH_MEDIUM_CEIL
        return CPU_BATCH_INIT, CPU_BATCH_CEIL

    # ── public API ──────────────────────────────────────────────────────

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True,
                                        name="ResourceMonitor")
        self._thread.start()
        _logger.info(
            f"ResourceMonitor started  workers_ceil={self._workers_ceil}  "
            f"batch_init={self._batch_init}  batch_ceil={self._batch_ceil}  "
            f"prefetch_ceil={self._prefetch_ceil}"
        )

    def stop(self):
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)

    def get_snapshot(self) -> Dict:
        with self._lock:
            return dict(self._snapshot)

    @property
    def batch_size(self) -> int:
        with self._lock:
            return self._snapshot["batch_size"]

    @property
    def num_workers(self) -> int:
        with self._lock:
            return self._snapshot["num_workers"]

    @property
    def prefetch_qsize(self) -> int:
        with self._lock:
            return self._snapshot["prefetch_qsize"]

    def should_pause(self) -> bool:
        with self._lock:
            return self._snapshot["should_pause"]

    # ── internal ────────────────────────────────────────────────────────

    def _loop(self):
        while not self._stop.is_set():
            try:
                self._sample()
            except Exception as e:
                _logger.debug(f"Monitor sample error: {e}")
            self._stop.wait(SAMPLE_INTERVAL_SEC)

    def _sample(self):
        import psutil

        cpu_pct = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory()
        ram_avail_gb = round(mem.available / (1024 ** 3), 1)
        ram_total_gb = round(mem.total / (1024 ** 3), 1)
        ram_avail_pct = mem.available / mem.total * 100 if mem.total else 100
        ram_used_pct = 100.0 - ram_avail_pct

        vram_used_pct = 0.0
        if self._gpu:
            try:
                from core.platform import get_vram_used_pct
                vram_used_pct = get_vram_used_pct()
            except Exception:
                pass

        with self._lock:
            current_workers = self._snapshot["num_workers"]
            current_batch = self._snapshot["batch_size"]
            current_prefetch = self._snapshot["prefetch_qsize"]

            now = time.time()
            allow_change = (now - self._last_change_ts) >= HYSTERESIS_SEC
            in_cooldown = now < self._cooldown_until

            new_workers = current_workers
            new_batch = current_batch
            new_prefetch = current_prefetch
            reason = ""

            # ── Critical: pause + cooldown ──
            should_pause = ram_avail_pct < RAM_CRITICAL_AVAIL_PCT
            if should_pause:
                new_workers = max(WORKERS_FLOOR, current_workers // 2)
                new_batch = max(self._batch_init // 2, current_batch // 2)
                new_prefetch = PREFETCH_FLOOR
                self._cooldown_until = now + COOLDOWN_SEC
                self._last_change_ts = now
                reason = "RAM_CRITICAL"

            # ── Scale down on overshoot (independent of hysteresis) ──
            elif cpu_pct > CPU_HIGH_PCT:
                new_workers = max(WORKERS_FLOOR,
                                  int(current_workers * SCALE_DOWN_STEP))
                self._last_change_ts = now
                reason = "CPU_HIGH"
            elif ram_avail_pct < RAM_LOW_AVAIL_PCT:
                new_batch = max(self._batch_init,
                                int(current_batch * SCALE_DOWN_STEP))
                new_workers = max(WORKERS_FLOOR,
                                  int(current_workers * SCALE_DOWN_STEP))
                new_prefetch = PREFETCH_FLOOR
                self._last_change_ts = now
                reason = "RAM_LOW"
            elif self._gpu and vram_used_pct > VRAM_HIGH_PCT:
                new_batch = max(self._batch_init,
                                int(current_batch * SCALE_DOWN_STEP))
                self._last_change_ts = now
                reason = "VRAM_HIGH"

            # ── Scale up toward targets, gated by hysteresis & cooldown ──
            elif allow_change and not in_cooldown:
                cpu_room = cpu_pct < CPU_TARGET_PCT
                ram_room = ram_used_pct < RAM_USED_TARGET_PCT
                vram_room = (not self._gpu) or vram_used_pct < VRAM_TARGET_PCT

                if cpu_room and ram_room and current_workers < self._workers_ceil:
                    new_workers = min(self._workers_ceil,
                                      max(current_workers + 1,
                                          int(current_workers * SCALE_UP_STEP)))
                    self._last_change_ts = now
                    reason = "scale_up_workers"

                if vram_room and ram_room and current_batch < self._batch_ceil:
                    new_batch = min(self._batch_ceil,
                                    max(current_batch + 4,
                                        int(current_batch * SCALE_UP_STEP)))
                    if not reason:
                        reason = "scale_up_batch"
                    self._last_change_ts = now

                if ram_room and current_prefetch < self._prefetch_ceil:
                    new_prefetch = min(self._prefetch_ceil, current_prefetch + 1)
                    if not reason:
                        reason = "scale_up_prefetch"
                    self._last_change_ts = now

            self._snapshot.update({
                "cpu_pct": round(cpu_pct, 1),
                "ram_used_pct": round(ram_used_pct, 1),
                "ram_avail_gb": ram_avail_gb,
                "ram_total_gb": ram_total_gb,
                "ram_avail_pct": round(ram_avail_pct, 1),
                "vram_used_pct": round(vram_used_pct, 1),
                "batch_size": new_batch,
                "num_workers": new_workers,
                "prefetch_qsize": new_prefetch,
                "should_pause": should_pause,
                "cpu_target": CPU_TARGET_PCT,
                "ram_target": RAM_USED_TARGET_PCT,
                "vram_target": VRAM_TARGET_PCT,
                "throttle_reason": reason,
            })

        if reason:
            _logger.debug(
                f"[Monitor] {reason}  workers={new_workers}  "
                f"batch={new_batch}  prefetch={new_prefetch}  "
                f"cpu={cpu_pct:.0f}%  ram_avail={ram_avail_pct:.0f}%  "
                f"vram={vram_used_pct:.0f}%"
            )