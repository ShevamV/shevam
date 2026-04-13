"""
shevam/manager.py — ProjectManager class (all business logic)

Flow:
  init  →  writes project.json into the target directory
  add   →  reads project.json from a directory and registers it in db.json
  remove →  removes from db.json (project.json stays in the dir)
  update →  updates db.json entry + rewrites project.json in that dir
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .db import Database, ProjectFile
from .models import Project


class ProjectExistsError(Exception):
    pass


class ProjectNotFoundError(Exception):
    pass


class ProjectFileNotFoundError(Exception):
    pass


class ProjectManager:
    """High-level operations on projects."""

    def __init__(self, db: Database | None = None) -> None:
        self.db = db or Database.get()

    # ── Path helper ─────────────────────────────────────────────────────────
    def resolve_path(self, path_str: str) -> str:
        if not path_str:
            return str(Path.cwd())
        return str(Path(path_str).expanduser().resolve())

    # ── INIT — write project.json to disk, do NOT register in db ───────────
    def init(self, project: Project) -> Path:
        """
        Write project.json into project.path directory.
        Returns the path of the written file.
        Does NOT touch the global db.
        """
        dir_path = Path(project.path)
        dir_path.mkdir(parents=True, exist_ok=True)
        pf = ProjectFile(dir_path)
        data = project.to_dict()
        pf.write(data)
        return pf.path

    # ── ADD — read project.json from a dir and register in db ──────────────
    def add_from_dir(self, directory: str) -> Project:
        """
        Read project.json from `directory` and save it to the global db.
        Raises ProjectFileNotFoundError if no project.json exists there.
        Raises ProjectExistsError if that project name is already in db.
        """
        dir_path = Path(directory).expanduser().resolve()
        pf = ProjectFile(dir_path)
        if not pf.exists():
            raise ProjectFileNotFoundError(
                f"No project.json found in '{dir_path}'. Run `shevam init` first."
            )
        data = pf.read()
        if not data or not data.get("name"):
            raise ProjectFileNotFoundError("project.json is missing or has no 'name' field.")

        name = data["name"]
        if self.db.project_exists(name):
            raise ProjectExistsError(f"Project '{name}' is already registered in the database.")

        # ensure path stored is absolute
        data["path"] = str(dir_path)
        self.db.insert_project(name, data)
        return Project.from_dict(data)

    # ── ADD (direct / non-interactive) ──────────────────────────────────────
    def add(self, project: Project) -> Project:
        """Register a Project object directly into the db (no project.json needed)."""
        if self.db.project_exists(project.name):
            raise ProjectExistsError(f"Project '{project.name}' is already registered.")
        self.db.insert_project(project.name, project.to_dict())
        return project

    # ── READ ────────────────────────────────────────────────────────────────
    def get(self, name: str) -> Project:
        data = self.db.get_project(name)
        if data is None:
            raise ProjectNotFoundError(f"No project named '{name}' found.")
        self.db.touch_recent_by_name(name)
        p = Project.from_dict(data)
        p.name = name
        return p

    def list_all(self) -> list[Project]:
        rows = self.db.all_projects()
        result = []
        for row in rows:
            p = Project.from_dict(row)
            result.append(p)
        return result

    def search(self, query: str) -> list[Project]:
        """Search projects by name, tags, notes, description, language and toolstacks."""
        query = query.lower()
        projects = self.list_all()
        results = []
        for p in projects:
            if (query in p.name.lower() or
                query in (p.description or "").lower() or
                query in (p.language or "").lower() or
                query in (p.notes or "").lower() or
                any(query in t.lower() for t in p.tags) or
                any(query in ts.lower() for ts in p.toolstack)):
                results.append(p)
        return results

    def get_recent(self, limit: int = 8) -> list[dict]:
        return self.db.get_recent(limit)

    # ── UPDATE — update db + rewrite project.json in the project dir ────────
    def update(self, name: str, fields: dict[str, Any]) -> Project:
        if not self.db.project_exists(name):
            raise ProjectNotFoundError(f"No project named '{name}' found.")
        self.db.update_project(name, fields)
        updated = self.get(name)
        # Also rewrite project.json if the path is set
        if updated.path:
            dir_path = Path(updated.path)
            pf = ProjectFile(dir_path)
            if pf.exists():
                pf.write(updated.to_dict())
        return updated

    # ── REMOVE ──────────────────────────────────────────────────────────────
    def remove(self, name: str) -> None:
        if not self.db.project_exists(name):
            raise ProjectNotFoundError(f"No project named '{name}' found.")
        self.db.remove_project(name)

    # ── Helpers ─────────────────────────────────────────────────────────────
    def exists(self, name: str) -> bool:
        return self.db.project_exists(name)

    def get_project_for_dir(self, directory: str | Path | None = None) -> Project | None:
        """
        Walk up from `directory` until we find a `project.json` that matches
        a registered project.
        """
        curr = Path(directory or Path.cwd()).resolve()
        while True:
            # check for project.json first
            pf = ProjectFile(curr)
            if pf.exists():
                data = pf.read()
                if data and data.get("name"):
                    name = data["name"]
                    if self.db.project_exists(name):
                        return self.get(name)
            
            # then check if this exact path is registered in db
            p_data = self.db.find_by_path(str(curr))
            if p_data:
                return self.get(p_data["name"])

            # parent
            parent = curr.parent
            if parent == curr:
                break
            curr = parent
        return None
