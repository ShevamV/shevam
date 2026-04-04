"""
shevam/db.py — JSON-backed storage layer
  · Global DB:  ~/.shevam/db.json         (registered projects)
  · Recent log: ~/.shevam/recent.json      (access history with timestamps)
  · Per-project: <project_dir>/project.json (source of truth written by `init`)
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

# ── Paths ──────────────────────────────────────────────────────────────────
SHEVAM_DIR   = Path.home() / ".shevam"
DB_PATH      = SHEVAM_DIR / "db.json"
RECENT_PATH  = SHEVAM_DIR / "recent.json"
PROJECT_FILE = "project.json"

MAX_RECENT = 20


# ── Helpers ────────────────────────────────────────────────────────────────

def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _read(path: Path) -> Any:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
    return None


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ── Project file (per-directory) ────────────────────────────────────────────

class ProjectFile:
    """Reads and writes a project.json in a given directory."""

    def __init__(self, directory: Path) -> None:
        self.path = Path(directory) / PROJECT_FILE

    def exists(self) -> bool:
        return self.path.exists()

    def read(self) -> dict | None:
        return _read(self.path)

    def write(self, data: dict) -> None:
        data.setdefault("created_at", _now())
        data["updated_at"] = _now()
        _write(self.path, data)

    def delete(self) -> None:
        if self.path.exists():
            self.path.unlink()


# ── Global DB ───────────────────────────────────────────────────────────────

class Database:
    """
    Manages ~/.shevam/db.json  — dict keyed by project name.
    Also manages ~/.shevam/recent.json — list of recent access records.
    """

    _instance: "Database | None" = None

    def __init__(self) -> None:
        SHEVAM_DIR.mkdir(parents=True, exist_ok=True)

    @classmethod
    def get(cls) -> "Database":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ── Internal load/save ──────────────────────────────────────────────────
    def _load_db(self) -> dict[str, Any]:
        data = _read(DB_PATH)
        return data if isinstance(data, dict) else {}

    def _save_db(self, data: dict[str, Any]) -> None:
        _write(DB_PATH, data)

    def _load_recent(self) -> list[dict]:
        data = _read(RECENT_PATH)
        return data if isinstance(data, list) else []

    def _save_recent(self, data: list[dict]) -> None:
        _write(RECENT_PATH, data)

    # ── Project CRUD ────────────────────────────────────────────────────────
    def insert_project(self, name: str, record: dict) -> None:
        db = self._load_db()
        record.setdefault("created_at", _now())
        record["updated_at"] = _now()
        db[name] = record
        self._save_db(db)
        self._touch_recent(name, record)

    def get_project(self, name: str) -> dict | None:
        return self._load_db().get(name)

    def all_projects(self) -> list[dict]:
        db = self._load_db()
        rows = []
        for name, data in db.items():
            entry = dict(data)
            entry["name"] = name
            rows.append(entry)
        return sorted(rows, key=lambda r: r.get("updated_at", ""), reverse=True)

    def update_project(self, name: str, fields: dict) -> bool:
        db = self._load_db()
        if name not in db:
            return False
        db[name].update(fields)
        db[name]["updated_at"] = _now()
        self._save_db(db)
        self._touch_recent(name, db[name])
        return True

    def remove_project(self, name: str) -> bool:
        db = self._load_db()
        if name not in db:
            return False
        del db[name]
        self._save_db(db)
        recent = [r for r in self._load_recent() if r.get("name") != name]
        self._save_recent(recent)
        return True

    def project_exists(self, name: str) -> bool:
        return name in self._load_db()

    def find_by_path(self, path: str) -> dict | None:
        """Find a project record by its absolute filesystem path."""
        path_obj = Path(path).resolve()
        for name, data in self._load_db().items():
            if data.get("path") and Path(data["path"]).resolve() == path_obj:
                entry = dict(data)
                entry["name"] = name
                return entry
        return None

    # ── Recent access log ───────────────────────────────────────────────────
    def _touch_recent(self, name: str, record: dict) -> None:
        recent = self._load_recent()
        recent = [r for r in recent if r.get("name") != name]
        recent.insert(0, {
            "name":         name,
            "description":  record.get("description", ""),
            "path":         record.get("path", ""),
            "project_type": record.get("project_type", "other"),
            "status":       record.get("status", "active"),
            "language":     record.get("language", ""),
            "accessed_at":  _now(),
        })
        self._save_recent(recent[:MAX_RECENT])

    def touch_recent_by_name(self, name: str) -> None:
        record = self.get_project(name)
        if record:
            self._touch_recent(name, record)

    def get_recent(self, limit: int = 8) -> list[dict]:
        return self._load_recent()[:limit]
