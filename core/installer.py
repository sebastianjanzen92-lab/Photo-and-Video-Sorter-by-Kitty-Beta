"""Dependency management: install missing packages from a pinned requirements list.

Cross-platform installer:
  - Windows/Linux: CUDA torch + onnxruntime-gpu
  - macOS: Default torch (MPS on Apple Silicon) + onnxruntime (CPU)
  - Fallback: CPU-only everywhere

Auto-update is removed; only first-run installer remains with pinned versions.
"""

import subprocess
import sys
import importlib
import threading
import queue
from pathlib import Path
from datetime import datetime
from typing import List, Tuple, Optional
import logging

from core.platform import (
    IS_MACOS, IS_LINUX, IS_WINDOWS,
    get_torch_install_spec, get_onnx_install_spec, get_font_family,
    TORCH_CUDA_INDEX,
)

_logger = logging.getLogger("PhotoSortAI.installer")

# (importable_name, pip_install_spec). Version pins must match requirements.txt.
REQUIRED: List[Tuple[str, str]] = [
    ("customtkinter",  "customtkinter==5.2.2"),
    ("open_clip",      "open-clip-torch==2.24.0"),
    ("insightface",    "insightface==0.7.3"),
    ("cv2",            "opencv-python-headless==4.10.0.84"),
    ("numpy",          "numpy==1.26.4"),
    ("PIL",            "Pillow==10.4.0"),
    ("sklearn",        "scikit-learn==1.5.0"),
    ("faiss",          "faiss-cpu==1.8.0"),
    ("imagehash",      "imagehash==4.3.1"),
    ("piexif",         "piexif==1.1.3"),
    ("psutil",         "psutil==5.9.8"),
]

PIP_TIMEOUT_SEC = 600


def _check_torch_gpu() -> bool:
    """Check if torch has the expected GPU backend for this platform."""
    try:
        import torch
        if IS_MACOS:
            return True
        if torch.cuda.is_available():
            _logger.info(f"  Torch {torch.__version__} with CUDA OK")
            return True
        if "+cpu" in torch.__version__:
            _logger.warning(f"  Torch {torch.__version__} is CPU-only")
            return False
        return True
    except ImportError:
        return False


def _check_onnx() -> bool:
    """Check if onnxruntime is installed (with GPU on Win/Linux)."""
    try:
        import onnxruntime
        if IS_MACOS:
            return True
        return "CUDAExecutionProvider" in onnxruntime.get_available_providers()
    except ImportError:
        return False


def find_missing_deps() -> List[Tuple[str, str]]:
    """Return [(module, install_spec), ...] for missing packages."""
    missing: List[Tuple[str, str]] = []
    for mod, spec in REQUIRED:
        try:
            importlib.import_module(mod)
            _logger.info(f"  OK: {mod}")
        except ImportError:
            _logger.warning(f"  MISSING: {mod} ({spec})")
            missing.append((mod, spec))

    need_torch = False
    try:
        importlib.import_module("torch")
        importlib.import_module("torchvision")
        if not _check_torch_gpu():
            need_torch = True
    except ImportError:
        need_torch = True

    if need_torch:
        missing.insert(0, ("torch+torchvision", "__TORCH__"))

    try:
        importlib.import_module("onnxruntime")
        if not _check_onnx():
            missing.append(("onnxruntime", "__ONNX__"))
    except ImportError:
        missing.append(("onnxruntime", "__ONNX__"))

    return missing


def _build_pip_command(spec: str) -> List[str]:
    """Build pip install command, platform-aware."""
    base = [sys.executable, "-m", "pip", "install", "--no-warn-script-location"]
    in_venv = sys.prefix != sys.base_prefix
    if not in_venv and not IS_MACOS:
        base.append("--user")

    if spec == "__TORCH__":
        packages, index_url = get_torch_install_spec()
        cmd = base + packages
        if index_url:
            cmd += ["--index-url", index_url]
        return cmd

    if spec == "__ONNX__":
        return base + [get_onnx_install_spec()]

    return base + [spec]


def install_with_ui(missing: List[Tuple[str, str]]):
    """Show Tkinter progress window and install packages in background thread."""
    import os
    import tkinter as tk
    from tkinter import ttk

    font = get_font_family()
    msg_queue: queue.Queue = queue.Queue()
    root = tk.Tk()
    root.title("PhotoSort AI - Installing Dependencies")
    root.geometry("560x210")
    root.resizable(False, False)
    root.configure(bg="#1a1a2e")

    tk.Label(root, text="PhotoSort AI v3", font=(font, 16, "bold"),
             fg="#e0e0e0", bg="#1a1a2e").pack(pady=(15, 5))
    status_var = tk.StringVar(value="Preparing installation...")
    tk.Label(root, textvariable=status_var, font=(font, 10),
             fg="#a0a0c0", bg="#1a1a2e").pack(pady=(0, 4))
    detail_var = tk.StringVar(value="")
    tk.Label(root, textvariable=detail_var, font=(font, 8),
             fg="#606080", bg="#1a1a2e").pack(pady=(0, 6))
    style = ttk.Style()
    style.theme_use("default")
    style.configure("install.Horizontal.TProgressbar",
                    troughcolor="#2a2a4a", background="#4ecca3", thickness=22)
    bar = ttk.Progressbar(root, length=480, mode="determinate",
                          style="install.Horizontal.TProgressbar",
                          maximum=len(missing) * 100)
    bar.pack(pady=(0, 5))
    pct_var = tk.StringVar(value="0%")
    tk.Label(root, textvariable=pct_var, font=(font, 9),
             fg="#808090", bg="#1a1a2e").pack()
    root.update()

    install_done = threading.Event()
    install_result = {"failed": [], "success": True}

    def _display_name(mod, spec):
        if spec == "__TORCH__":
            return "torch+torchvision (MPS)" if IS_MACOS else "torch+torchvision (CUDA)"
        if spec == "__ONNX__":
            return "onnxruntime (CPU)" if IS_MACOS else "onnxruntime (GPU)"
        return spec

    def pip_worker():
        failed = []
        for i, (mod, spec) in enumerate(missing):
            display = _display_name(mod, spec)
            msg_queue.put(("status", f"Installing {display}  ({i+1}/{len(missing)})"))
            msg_queue.put(("bar", i * 100))
            msg_queue.put(("pct", int((i / len(missing)) * 100)))
            _logger.info(f"  Installing {display} ({i+1}/{len(missing)})...")

            cmd = _build_pip_command(spec)
            proc = None
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True,
                                        bufsize=1, encoding="utf-8", errors="replace")
                for line in proc.stdout:
                    line = line.strip()
                    if line:
                        _logger.info(f"    pip: {line}")
                        if any(k in line for k in ("Downloading", "%", "Installing")):
                            msg_queue.put(("detail", line[:80]))
                proc.wait(timeout=PIP_TIMEOUT_SEC)
                if proc.returncode != 0:
                    _logger.error(f"  FAILED {display} (exit {proc.returncode})")
                    failed.append(display)
                else:
                    _logger.info(f"  OK: {display}")
                    msg_queue.put(("detail", f"{display} installed"))
            except subprocess.TimeoutExpired:
                if proc is not None:
                    proc.kill()
                failed.append(display)
            except Exception as ex:
                _logger.error(f"  EXCEPTION {display}: {ex}")
                failed.append(display)

        msg_queue.put(("bar", len(missing) * 100))
        msg_queue.put(("pct", 100))
        install_result["failed"] = failed
        install_result["success"] = len(failed) == 0
        install_done.set()

    def poll():
        try:
            while True:
                kind, val = msg_queue.get_nowait()
                if kind == "status":
                    status_var.set(val)
                elif kind == "detail":
                    detail_var.set(val)
                elif kind == "bar":
                    bar["value"] = val
                elif kind == "pct":
                    pct_var.set(f"{val}%")
        except queue.Empty:
            pass

        if install_done.is_set():
            if install_result["success"]:
                status_var.set("All packages installed! Restarting...")
                _logger.info("All dependencies installed. Restarting...")
                root.after(1500, lambda: (root.destroy(),
                    os.execv(sys.executable, [sys.executable] + sys.argv)))
            else:
                fl = ", ".join(install_result["failed"])
                status_var.set(f"Failed: {fl}")
                _logger.error(f"Failed packages: {install_result['failed']}")
                root.after(8000, root.destroy)
        else:
            root.after(100, poll)

    threading.Thread(target=pip_worker, daemon=True).start()
    root.after(100, poll)
    root.mainloop()

    if not install_result["success"]:
        input("FEHLER - siehe photosort_ai.log. Enter zum Beenden...")
        sys.exit(1)


def backup_packages(backup_dir: Path) -> Path:
    """Save pip freeze to backup_config folder."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M")
    path = backup_dir / f"packages_{ts}.txt"
    result = subprocess.run([sys.executable, "-m", "pip", "freeze"],
                            capture_output=True, text=True)
    path.write_text(result.stdout, encoding="utf-8")
    _logger.info(f"Package backup saved: {path}")
    return path


def list_backups(backup_dir: Path) -> List[Path]:
    if not backup_dir.exists():
        return []
    return sorted(backup_dir.glob("packages_*.txt"), reverse=True)[:5]
