"""
shevam/error_log.py — Centralised error/event logger.

Writes structured JSON-lines to ~/.shevam/shevam.log
Each line: {"ts": "...", "level": "ERROR|WARN|INFO", "source": "...", "msg": "...", "detail": "..."}

Usage anywhere in shevam:
    from shevam.error_log import log_error, log_warn, log_info
    log_error("git_info", "git status failed", detail=str(e))
"""

from __future__ import annotations

import json
import traceback
from datetime import datetime
from pathlib import Path

SHEVAM_DIR = Path.home() / ".shevam"
LOG_PATH   = SHEVAM_DIR / "shevam.log"
MAX_LINES  = 2000          # rotate when file exceeds this many lines


def _write(level: str, source: str, msg: str, detail: str = "") -> None:
    SHEVAM_DIR.mkdir(parents=True, exist_ok=True)
    entry = json.dumps({
        "ts":     datetime.now().isoformat(timespec="seconds"),
        "level":  level,
        "source": source,
        "msg":    msg,
        "detail": detail,
    }, ensure_ascii=False)
    try:
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(entry + "\n")
        _maybe_rotate()
    except Exception:
        pass   # logger must never crash the app


def _maybe_rotate() -> None:
    """Keep log under MAX_LINES by dropping oldest half when limit hit."""
    try:
        lines = LOG_PATH.read_text(encoding="utf-8").splitlines()
        if len(lines) > MAX_LINES:
            keep = lines[MAX_LINES // 2 :]
            LOG_PATH.write_text("\n".join(keep) + "\n", encoding="utf-8")
    except Exception:
        pass


def log_error(source: str, msg: str, *, detail: str = "", exc: BaseException | None = None) -> None:
    if exc is not None and not detail:
        detail = traceback.format_exc()
    _write("ERROR", source, msg, detail)


def log_warn(source: str, msg: str, *, detail: str = "") -> None:
    _write("WARN", source, msg, detail)


def log_info(source: str, msg: str, *, detail: str = "") -> None:
    _write("INFO", source, msg, detail)


def read_log(limit: int = 200, level: str | None = None) -> list[dict]:
    """Return recent log entries as dicts, newest first."""
    if not LOG_PATH.exists():
        return []
    entries = []
    try:
        for line in LOG_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
                if level is None or e.get("level") == level:
                    entries.append(e)
            except Exception:
                pass
    except Exception:
        pass
    return list(reversed(entries))[-limit:]


def clear_log() -> None:
    if LOG_PATH.exists():
        LOG_PATH.write_text("", encoding="utf-8")
