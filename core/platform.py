"""Platform detection: OS, GPU backend, fonts, and system capabilities.

Single source of truth for all platform-dependent behavior.
Import this module instead of scattering sys.platform checks across the codebase.
"""

import sys
import platform
import os
import logging
from typing import Literal

_logger = logging.getLogger("PhotoSortAI.platform")

# ─── OS Detection ────────────────────────────────────────────────────────────

OS: Literal["windows", "linux", "darwin"] = (
    "windows" if sys.platform == "win32"
    else "darwin" if sys.platform == "darwin"
    else "linux"
)

IS_WINDOWS = OS == "windows"
IS_MACOS = OS == "darwin"
IS_LINUX = OS == "linux"

IS_APPLE_SILICON = IS_MACOS and platform.machine() == "arm64"


# ─── GPU Backend Detection ───────────────────────────────────────────────────

def _detect_gpu_backend() -> Literal["cuda", "mps", "cpu"]:
    """Detect best available GPU backend at runtime."""
    try:
        import torch
    except ImportError:
        return "cpu"

    # CUDA: Windows + Linux with NVIDIA GPU
    if torch.cuda.is_available():
        _logger.info(f"GPU backend: CUDA ({torch.cuda.get_device_name(0)})")
        return "cuda"

    # MPS: macOS Apple Silicon
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        _logger.info("GPU backend: MPS (Apple Silicon)")
        return "mps"

    _logger.info("GPU backend: CPU (no GPU acceleration)")
    return "cpu"


def get_device() -> str:
    """Return the torch device string for the current platform."""
    return _detect_gpu_backend()


# ─── GPU Info ────────────────────────────────────────────────────────────────

def get_gpu_name() -> str:
    """Human-readable GPU name."""
    try:
        import torch
        if torch.cuda.is_available():
            return torch.cuda.get_device_name(0)
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            chip = platform.processor() or "Apple Silicon"
            return f"{chip} (MPS)"
    except ImportError:
        pass
    return "None"


def get_vram_gb() -> float:
    """Usable VRAM in GB. Apple Silicon: reports unified memory."""
    try:
        import torch
        if torch.cuda.is_available():
            return torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            import psutil
            return psutil.virtual_memory().total / (1024 ** 3)
    except (ImportError, Exception):
        pass
    return 0.0


def get_vram_used_pct() -> float:
    """Current VRAM usage percentage. 0.0 if no GPU."""
    try:
        import torch
        if torch.cuda.is_available():
            reserved = torch.cuda.memory_reserved(0)
            total = torch.cuda.get_device_properties(0).total_memory
            return (reserved / total * 100) if total else 0.0
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            allocated = torch.mps.current_allocated_memory()
            import psutil
            total = psutil.virtual_memory().total
            return (allocated / total * 100) if total else 0.0
    except (ImportError, Exception):
        pass
    return 0.0


def release_gpu_cache():
    """Free cached GPU memory. Safe no-op if no GPU."""
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        elif hasattr(torch, "mps") and hasattr(torch.mps, "empty_cache"):
            torch.mps.empty_cache()
    except (ImportError, Exception):
        pass


# ─── UI / Fonts ──────────────────────────────────────────────────────────────

def get_font_family() -> str:
    """Platform-native UI font."""
    if IS_MACOS:
        return "SF Pro Display"
    if IS_WINDOWS:
        return "Segoe UI"
    return "Noto Sans"  # Linux


# ─── Installer Specs ─────────────────────────────────────────────────────────

TORCH_CUDA_SPEC = ["torch==2.5.1", "torchvision==0.20.1"]
TORCH_CUDA_INDEX = "https://download.pytorch.org/whl/cu121"
TORCH_DEFAULT_SPEC = ["torch==2.5.1", "torchvision==0.20.1"]  # CPU + MPS
ONNX_GPU_SPEC = "onnxruntime-gpu==1.17.1"
ONNX_CPU_SPEC = "onnxruntime==1.17.1"


def get_torch_install_spec() -> tuple:
    """Return (packages, index_url_or_None) for torch installation."""
    if IS_MACOS:
        # macOS: default PyPI torch includes MPS backend
        return (TORCH_DEFAULT_SPEC, None)
    # Windows/Linux: try CUDA wheels
    return (TORCH_CUDA_SPEC, TORCH_CUDA_INDEX)


def get_onnx_install_spec() -> str:
    """Return onnxruntime pip spec based on platform."""
    if IS_MACOS:
        return ONNX_CPU_SPEC  # No CUDA on macOS
    return ONNX_GPU_SPEC


# ─── Performance Tuning ──────────────────────────────────────────────────────

def get_default_num_workers() -> int:
    """Optimal DataLoader num_workers per platform."""
    cpu_count = os.cpu_count() or 4
    if IS_MACOS:
        # macOS: forkserver/spawn overhead → fewer workers
        return min(cpu_count, 4)
    if IS_LINUX:
        # Linux: fork is fast, IO benefits from more workers
        return min(cpu_count, 8)
    # Windows: spawn-only, moderate
    return min(cpu_count, 4)


def get_multiprocessing_context() -> str:
    """Safe multiprocessing start method per platform."""
    if IS_MACOS or IS_WINDOWS:
        return "spawn"
    return "fork"  # Linux: fork is faster


def supports_torch_compile() -> bool:
    """Whether torch.compile is stable on this platform."""
    if IS_MACOS:
        # torch.compile + MPS: experimental, can be unstable
        return False
    return True


# ─── Summary ─────────────────────────────────────────────────────────────────

def log_platform_info():
    """Log detected platform configuration."""
    _logger.info(f"OS: {OS} ({platform.platform()})")
    _logger.info(f"Architecture: {platform.machine()}")
    _logger.info(f"Python: {platform.python_version()}")
    _logger.info(f"GPU: {get_gpu_name()}")
    _logger.info(f"VRAM: {get_vram_gb():.1f} GB")
    _logger.info(f"Font: {get_font_family()}")
    _logger.info(f"Workers: {get_default_num_workers()}")
    _logger.info(f"torch.compile: {'yes' if supports_torch_compile() else 'no'}")
