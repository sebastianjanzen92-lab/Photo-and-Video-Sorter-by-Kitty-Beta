#!/bin/bash
# PhotoSort AI v3 – Universal Launcher (Linux + macOS)
set -e
cd "$(dirname "$0")"

MIN_PY="3.10"
OS_TYPE="$(uname -s)"

# ─── Find Python ─────────────────────────────────────────────────────────────

find_python() {
    # Prefer explicit 3.10
    if command -v python3.10 &>/dev/null; then
        echo "python3.10"
        return
    fi
    # Fall back to python3 if correct version
    if command -v python3 &>/dev/null; then
        local ver
        ver=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
        if [ "$ver" = "$MIN_PY" ]; then
            echo "python3"
            return
        fi
    fi
    return 1
}

PY=$(find_python) || {
    echo "ERROR: Python $MIN_PY not found."
    echo ""
    if [ "$OS_TYPE" = "Darwin" ]; then
        echo "Install via:  brew install python@3.10"
    else
        echo "Install via:  sudo apt install python3.10 python3.10-venv python3.10-tk"
        echo "        or:  sudo dnf install python3.10"
    fi
    exit 1
}

echo "Using: $PY ($($PY --version 2>&1))"

# ─── Virtual Environment ─────────────────────────────────────────────────────

if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    $PY -m venv venv
    source venv/bin/activate
    pip install --upgrade pip
else
    source venv/bin/activate
fi

# ─── System Dependencies Hint ────────────────────────────────────────────────

check_tkinter() {
    $PY -c "import tkinter" 2>/dev/null && return 0
    echo ""
    echo "WARNING: tkinter not found."
    if [ "$OS_TYPE" = "Darwin" ]; then
        echo "Install via:  brew install python-tk@3.10"
    else
        echo "Install via:  sudo apt install python3-tk python3.10-tk"
    fi
    echo ""
    return 0  # continue anyway, installer UI will fail gracefully
}

check_tkinter

# ─── Launch ──────────────────────────────────────────────────────────────────

python photosort_ai.py "$@"
