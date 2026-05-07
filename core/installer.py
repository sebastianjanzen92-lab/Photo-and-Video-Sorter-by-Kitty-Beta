"""Dependency management with version-validation and bootloop guard.

Cross-platform installer:
  - Windows/Linux: CUDA torch + onnxruntime-gpu
  - macOS: Default torch (MPS on Apple Silicon) + onnxruntime (CPU)

v3.0.2 boot-loop fix:
  - Validates pinned version against installed module version.
  - Re-installs with --force-reinstall on version mismatch (closes the
    "import OK at wrong version" gap that left numpy 2.x running in front
    of faiss-cpu==1.8.0, which is built for numpy 1.x).
  - Force-reinstalls ABI partners together (faiss <-> numpy 1.x).
  - PSAI_INSTALL_ATTEMPT counter prevents infinite restart loops.
"""

import os
import re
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

# When key import fails, force-reinstall the listed pip specs alongside.
ABI_PARTNERS = {"faiss": ["numpy==1.26.4"]}

PIP_TIMEOUT_SEC = 600
MAX_INSTALL_ATTEMPTS = 3
ATTEMPT_ENV = "PSAI_INSTALL_ATTEMPT"


def _parse_pin(spec: str) -> Optional[str]:
    m = re.match(r"^[A-Za-z0-9_\-\.]+==([0-9][0-9A-Za-z\.\-+]*)$", spec)
    return m.group(1) if m else None


_PIP_ALIASES = {"cv2": "opencv-python-headless", "PIL": "Pillow",
                "sklearn": "scikit-learn", "faiss": "faiss-cpu",
                "open_clip": "open-clip-torch"}


def _module_version(mod_name: str) -> Optional[str]:
    # Prefer pip metadata: many packages truncate __version__ (e.g. cv2 reports
    # "4.10.0" while pip pin is "4.10.0.84"), causing false version mismatches.
    try:
        from importlib.metadata import version as _v
        return _v(_PIP_ALIASES.get(mod_name, mod_name))
    except Exception:
        pass
    try:
        m = importlib.import_module(mod_name)
    except Exception:
        return None
    for attr in ("__version__", "VERSION", "version"):
        v = getattr(m, attr, None)
        if isinstance(v, str):
            return v
        if isinstance(v, tuple):
            return ".".join(str(x) for x in v)
    return None


def _versions_match(installed: str, pinned: str) -> bool:
    """Component-wise equality; shorter version accepted as prefix of longer.

    Tolerates module-reported versions that omit build-suffix segments
    (e.g. cv2 "4.10.0" ≡ pinned "4.10.0.84").
    """
    def _parts(v: str):
        return [p for p in re.split(r"[.\-+]", v) if p]
    a, b = _parts(installed), _parts(pinned)
    n = min(len(a), len(b))
    return a[:n] == b[:n]


def _try_import(mod_name: str) -> Tuple[bool, Optional[str]]:
    try:
        importlib.import_module(mod_name)
        return True, None
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def _check_torch_gpu() -> bool:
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
    try:
        import onnxruntime
        if IS_MACOS:
            return True
        return "CUDAExecutionProvider" in onnxruntime.get_available_providers()
    except ImportError:
        return False


def find_missing_deps() -> List[Tuple[str, str, bool]]:
    """Return [(module, install_spec, force_reinstall), ...]."""
    missing: List[Tuple[str, str, bool]] = []
    forced_extras: set = set()

    for mod, spec in REQUIRED:
        ok, err = _try_import(mod)
        pinned = _parse_pin(spec)
        installed = _module_version(mod) if ok else None

        if not ok:
            _logger.warning(f"  MISSING: {mod} ({spec}) [{err}]")
            missing.append((mod, spec, True))
            for extra in ABI_PARTNERS.get(mod, []):
                forced_extras.add(extra)
            continue

        if pinned and installed and not _versions_match(installed, pinned):
            _logger.warning(
                f"  VERSION MISMATCH: {mod} {installed} != pinned {pinned} -> force"
            )
            missing.append((mod, spec, True))
            for extra in ABI_PARTNERS.get(mod, []):
                forced_extras.add(extra)
            continue

        _logger.info(f"  OK: {mod}" + (f" {installed}" if installed else ""))

    already = {spec for _, spec, _ in missing}
    for extra in forced_extras:
        if extra not in already:
            mod_name = extra.split("==")[0].replace("-", "_").lower()
            import_alias = {"faiss_cpu": "faiss", "opencv_python_headless": "cv2",
                            "pillow": "PIL", "scikit_learn": "sklearn",
                            "open_clip_torch": "open_clip"}
            mod = import_alias.get(mod_name, mod_name)
            _logger.warning(f"  ABI partner force-reinstall: {extra}")
            missing.append((mod, extra, True))

    need_torch = False
    try:
        importlib.import_module("torch")
        importlib.import_module("torchvision")
        if not _check_torch_gpu():
            need_torch = True
    except ImportError:
        need_torch = True

    if need_torch:
        missing.insert(0, ("torch+torchvision", "__TORCH__", False))

    try:
        importlib.import_module("onnxruntime")
        if not _check_onnx():
            missing.append(("onnxruntime", "__ONNX__", False))
    except ImportError:
        missing.append(("onnxruntime", "__ONNX__", False))

    return missing


def _build_pip_command(spec: str, force_reinstall: bool = False) -> List[str]:
    base = [sys.executable, "-m", "pip", "install", "--no-warn-script-location"]
    in_venv = sys.prefix != sys.base_prefix
    if not in_venv and not IS_MACOS:
        base.append("--user")
    if force_reinstall:
        base += ["--force-reinstall", "--no-deps"]

    if spec == "__TORCH__":
        packages, index_url = get_torch_install_spec()
        cmd = base + packages
        if index_url:
            cmd += ["--index-url", index_url]
        return cmd
    if spec == "__ONNX__":
        return base + [get_onnx_install_spec()]
    return base + [spec]


def _check_attempt_guard() -> int:
    try:
        n = int(os.environ.get(ATTEMPT_ENV, "0"))
    except ValueError:
        n = 0
    if n >= MAX_INSTALL_ATTEMPTS:
        msg = (f"Install attempt {n} >= MAX {MAX_INSTALL_ATTEMPTS}. "
               f"Aborting to prevent boot-loop.")
        _logger.critical(msg)
        sys.stderr.write(msg + "\n")
        sys.stderr.write("Tipp: pip install -r requirements.txt --force-reinstall\n")
        sys.exit(2)
    return n


def install_with_ui(missing: List[Tuple[str, str, bool]]):
    import tkinter as tk
    from tkinter import ttk

    attempt = _check_attempt_guard()

    font = get_font_family()
    msg_queue: queue.Queue = queue.Queue()
    root = tk.Tk()
    root.title("PhotoSort AI - Installing Dependencies")
    root.geometry("560x230")
    root.resizable(False, False)
    root.configure(bg="#1a1a2e")

    tk.Label(root, text="PhotoSort AI v3", font=(font, 16, "bold"),
             fg="#e0e0e0", bg="#1a1a2e").pack(pady=(15, 2))
    tk.Label(root, text=f"Install attempt {attempt + 1}/{MAX_INSTALL_ATTEMPTS}",
             font=(font, 9), fg="#606080", bg="#1a1a2e").pack()
    status_var = tk.StringVar(value="Preparing installation...")
    tk.Label(root, textvariable=status_var, font=(font, 10),
             fg="#a0a0c0", bg="#1a1a2e").pack(pady=(4, 4))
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
        for i, entry in enumerate(missing):
            if len(entry) == 3:
                mod, spec, force = entry
            else:
                mod, spec = entry
                force = False
            display = _display_name(mod, spec)
            tag = " [force]" if force else ""
            msg_queue.put(("status",
                           f"Installing {display}{tag}  ({i+1}/{len(missing)})"))
            msg_queue.put(("bar", i * 100))
            msg_queue.put(("pct", int((i / len(missing)) * 100)))
            _logger.info(f"  Installing {display}{tag} ({i+1}/{len(missing)})...")

            cmd = _build_pip_command(spec, force_reinstall=force)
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
                env = os.environ.copy()
                env[ATTEMPT_ENV] = str(attempt + 1)
                os.environ[ATTEMPT_ENV] = str(attempt + 1)
                root.after(1500, lambda: (root.destroy(),
                    os.execve(sys.executable, [sys.executable] + sys.argv, env)))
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
        sys.stderr.write(
            "FEHLER bei der Installation - siehe errorlog.log.\n"
            "Bitte manuell: pip install -r requirements.txt\n"
        )
        sys.exit(1)


def backup_packages(backup_dir: Path) -> Path:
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
