"""
shevam/models.py — Data models / dataclasses for Shevam entities
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


PROJECT_STATUSES = ["active", "paused", "archived", "completed"]
PROJECT_TYPES    = ["app", "library", "script", "service", "tool", "other"]

# Known tools for toolstack — used for comparison in stats_widget / dashboard
KNOWN_TOOLS = [
    "Python", "Node.js", "Rust", "Go", "TypeScript", "JavaScript",
    "Java", "C++", "C", "Ruby", "PHP", "Kotlin", "Swift",
    # Frameworks
    "React", "Vue", "Angular", "FastAPI", "Django", "Flask",
    "Express", "NestJS", "Next.js", "Nuxt",
    # Tooling
    "Docker", "Kubernetes", "PostgreSQL", "MongoDB", "Redis",
    "SQLite", "MySQL", "Git", "GitHub Actions", "Terraform",
    # Editors/IDEs
    "VSCode", "Neovim", "PyCharm", "IntelliJ",
]


@dataclass
class Project:
    name: str
    description: str
    path: str
    project_type: str = "other"
    status: str = "active"
    tags: list[str] = field(default_factory=list)
    language: str = ""
    version: str = "0.1.0"
    author: str = ""
    repo_url: str = ""
    notes: str = ""
    # Scripts: dict of name → shell command, e.g. {"start": "python main.py"}
    scripts: dict[str, str] = field(default_factory=dict)
    # Toolstack: list of tool/framework/dependency names
    toolstack: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""

    _id: Optional[int] = field(default=None, repr=False)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("_id", None)
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        allowed = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in allowed}
        # Ensure scripts is always a dict, toolstack always a list
        if "scripts" in filtered and not isinstance(filtered["scripts"], dict):
            filtered["scripts"] = {}
        if "toolstack" in filtered and not isinstance(filtered["toolstack"], list):
            filtered["toolstack"] = []
        return cls(**filtered)
