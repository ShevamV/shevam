"""
shevam/models.py — Data models / dataclasses for Shevam entities
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


PROJECT_STATUSES = ["active", "paused", "archived", "completed"]
PROJECT_TYPES = ["app", "library", "script", "service", "tool", "other"]


@dataclass
class Project:
    name: str
    description: str
    path: str                          # save/workspace path (placeholder)
    project_type: str = "other"
    status: str = "active"
    tags: list[str] = field(default_factory=list)
    language: str = ""
    version: str = "0.1.0"
    author: str = ""
    repo_url: str = ""
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""

    # doc_id assigned by DB after insert
    _id: Optional[int] = field(default=None, repr=False)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("_id", None)
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        allowed = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in allowed}
        return cls(**filtered)
