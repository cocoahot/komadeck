from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import sys
import threading
import traceback
from typing import Optional

DEBUG_LOG_FILENAME = "komadeck-debug.log"
MAX_LOG_BYTES = 5 * 1024 * 1024  # 5 MB

_lock = threading.RLock()
_enabled = False
_log_path: Optional[Path] = None


def is_debug_requested() -> bool:
    """Return True if debug logging is requested via CLI arg or environment variable."""
    return "--debug" in sys.argv or os.environ.get("KOMADECK_DEBUG") == "1"


def init_debug_log(data_dir: Path) -> Optional[Path]:
    """Initialize debug logging when enabled; rotate existing log if over 5 MB."""
    global _enabled, _log_path
    with _lock:
        if not is_debug_requested():
            _enabled = False
            _log_path = None
            return None

        try:
            data_dir.mkdir(parents=True, exist_ok=True)
            log_path = data_dir / DEBUG_LOG_FILENAME
            if log_path.exists() and log_path.stat().st_size > MAX_LOG_BYTES:
                old_path = log_path.with_name(f"{DEBUG_LOG_FILENAME}.old")
                os.replace(log_path, old_path)
            _log_path = log_path
            _enabled = True
            return _log_path
        except OSError:
            _enabled = False
            _log_path = None
            return None


def is_debug_enabled() -> bool:
    return _enabled


def get_debug_log_path() -> Optional[Path]:
    return _log_path


def log_debug(message: str) -> None:
    """Append a timestamped line to komadeck-debug.log when debug mode is active."""
    if not _enabled or _log_path is None:
        return
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    lines = message.splitlines() or [""]
    formatted = "".join(f"[{ts}] {line}\n" for line in lines)
    with _lock:
        try:
            with _log_path.open("a", encoding="utf-8") as f:
                f.write(formatted)
        except OSError:
            pass


def log_exception(context: str, exc: Optional[BaseException] = None) -> None:
    """Log an error message with traceback when debug mode is active."""
    if not _enabled or _log_path is None:
        return
    if exc is not None:
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    else:
        tb = traceback.format_exc()
    log_debug(f"ERROR: {context}\n{tb.rstrip()}")
