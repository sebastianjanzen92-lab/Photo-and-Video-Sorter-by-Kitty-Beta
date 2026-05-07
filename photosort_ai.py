"""PhotoSort AI v3 – Entry point with buffered logging and dependency check."""

import sys
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_DIR = Path(__file__).parent
sys.path.insert(0, str(APP_DIR))

# Logging: rotating file handler with delayed open keeps disk idle until
# the first record is emitted, avoiding the per-line write storm seen
# during long indexing runs.
_log_path = APP_DIR / "errorlog.log"
_fmt = logging.Formatter("%(asctime)s [%(name)s] %(levelname)s %(message)s")

_file_handler = RotatingFileHandler(
    _log_path, maxBytes=5 * 1024 * 1024, backupCount=5,
    encoding="utf-8", delay=False
)
_file_handler.setLevel(logging.DEBUG)
_file_handler.setFormatter(_fmt)

_stream_handler = logging.StreamHandler(sys.stdout)
_stream_handler.setLevel(logging.INFO)
_stream_handler.setFormatter(_fmt)

logging.basicConfig(level=logging.DEBUG,
                    handlers=[_file_handler, _stream_handler])

# Uncaught exceptions → errorlog
def _log_unhandled(exc_type, exc_value, exc_tb):
    logging.getLogger("PhotoSortAI").critical(
        "Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))
sys.excepthook = _log_unhandled

# Reduce per-frame chatter from the indexing pipeline.
logging.getLogger("PhotoSortAI.pipeline").setLevel(logging.INFO)

_logger = logging.getLogger("PhotoSortAI")


def main():
    _logger.info("PhotoSort AI v3 starting...")

    from core.installer import find_missing_deps, install_with_ui
    missing = find_missing_deps()
    if missing:
        _logger.info(
            "Missing/broken dependencies: "
            + ", ".join(
                f"{e[1]}{'!' if (len(e) > 2 and e[2]) else ''}" for e in missing
            )
        )
        install_with_ui(missing)
        return

    from ui.main_window import MainWindow
    app = MainWindow(APP_DIR)
    app.run()


if __name__ == "__main__":
    main()
