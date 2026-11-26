"""Activity logging. Every module writes to logs/activity.log.

Log line format (parsed by scripts/log_summary.sh, keep in sync):
    2026-01-01 12:00:00 | INFO | osim.scheduler | message
"""
import logging
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_FOLDER = os.path.join(BASE_DIR, "logs")
LOG_PATH = os.path.join(LOG_FOLDER, "activity.log")

_ready = False


def _configure():
    global _ready
    if _ready:
        return
    os.makedirs(LOG_FOLDER, exist_ok=True)
    file_hdlr = logging.FileHandler(LOG_PATH, encoding="utf-8")
    file_hdlr.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"))
    pkg_logger = logging.getLogger("osim")
    pkg_logger.setLevel(logging.DEBUG)
    pkg_logger.addHandler(file_hdlr)
    pkg_logger.propagate = False
    _ready = True


def get_logger(mod_name: str) -> logging.Logger:
    _configure()
    return logging.getLogger(f"osim.{mod_name}")
