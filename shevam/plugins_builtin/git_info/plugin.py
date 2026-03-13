"""
plugins_builtin/git_info/plugin.py

Built-in plugin: Git Info
• Adds a "GIT" view to the TUI (shows git status of selected project path)
• Adds CLI sub-app: shevam -m git_info status <project>
• Patches theme with subtle git-specific CSS
• Hook: after_add — prints git remote info if detected
"""

from __future__ import annotations
import subprocess
from pathlib import Path

import typer
from textual.widgets import Static, DataTable
from textual.containers import Vertical, ScrollableContainer

from shevam.plugin_engine import ShevamPlugin


# ── TUI Widget ────────────────────────────────────────────────────────────────

class GitInfoView(Vertical):
    """Shows git status of the currently registered projects."""

    DEFAULT_CSS = """
    GitInfoView {
        padding: 1 2;
    }
    #git-title {
        color: #00ff88;
        text-style: bold;
        border-bottom: solid #0a3020;
        height: 2;
        margin-bottom: 1;
    }
    #git-table { height: 1fr; }
    """

    def compose(self):
        yield Static("◈  GIT STATUS  ·  project repositories", id="git-title")
        yield DataTable(id="git-table", cursor_type="row")

    def on_mount(self) -> None:
        dt = self.query_one("#git-table", DataTable)
        dt.add_columns("PROJECT", "BRANCH", "STATUS", "PATH")
        self._refresh()

    def _refresh(self) -> None:
        from shevam.db import Database
        dt = self.query_one("#git-table", DataTable)
        dt.clear()
        for p in Database.get().all_projects():
            path = p.get("path", "")
            branch, status = _git_info(path)
            from rich.text import Text
            sc = "#00ff88" if status == "clean" else "#ffcc00"
            dt.add_row(
                Text(p["name"], style="bold #a0ffb0"),
                branch,
                Text(status, style=sc),
                (path or "—")[-30:],
                key=p["name"],
            )


def _git_info(path: str) -> tuple[str, str]:
    if not path or not Path(path).is_dir():
        return "—", "no path"
    try:
        branch = subprocess.check_output(
            ["git", "-C", path, "rev-parse", "--abbrev-ref", "HEAD"],
            stderr=subprocess.DEVNULL, text=True, timeout=3,
        ).strip()
        status_out = subprocess.check_output(
            ["git", "-C", path, "status", "--porcelain"],
            stderr=subprocess.DEVNULL, text=True, timeout=3,
        ).strip()
        status = "clean" if not status_out else f"{len(status_out.splitlines())} changes"
        return branch, status
    except Exception:
        return "—", "not a repo"


# ── CLI sub-app ───────────────────────────────────────────────────────────────

cli_app = typer.Typer(name="git", help="Git info for projects")


@cli_app.command("status")
def cmd_git_status(
    name: str = typer.Argument(..., help="Project name (or 'all')")
) -> None:
    """Show git branch and status for a project."""
    from rich.console import Console
    from rich.table import Table
    from shevam.db import Database

    console = Console()
    db      = Database.get()

    projects = db.all_projects() if name == "all" else [db.get_project(name)]
    projects = [p for p in projects if p]

    if not projects:
        console.print("[red]project not found[/]"); return

    t = Table(title="[cyan]Git Status[/]", border_style="cyan", header_style="bold cyan")
    t.add_column("PROJECT"); t.add_column("BRANCH"); t.add_column("STATUS"); t.add_column("PATH", max_width=35)

    for p in projects:
        branch, status = _git_info(p.get("path", ""))
        from rich.text import Text
        sc = "green" if status == "clean" else "yellow"
        t.add_row(p["name"], branch, Text(status, style=sc), p.get("path", "—"))

    console.print(t)


@cli_app.command("log")
def cmd_git_log(
    name:  str = typer.Argument(..., help="Project name"),
    lines: int = typer.Option(10,    "-n", help="Number of log entries"),
) -> None:
    """Show recent git log for a project."""
    from rich.console import Console
    from shevam.db import Database

    console = Console()
    p = Database.get().get_project(name)
    if not p:
        console.print("[red]project not found[/]"); return

    path = p.get("path", "")
    if not path or not Path(path).is_dir():
        console.print("[yellow]no path set[/]"); return

    try:
        log = subprocess.check_output(
            ["git", "-C", path, "log", f"-{lines}", "--oneline"],
            stderr=subprocess.DEVNULL, text=True, timeout=5,
        )
        console.print(f"[bold cyan]git log · {name}[/]\n[dim]{log}[/]")
    except Exception as e:
        console.print(f"[red]{e}[/]")


# ── Plugin class ──────────────────────────────────────────────────────────────

class GitInfoPlugin(ShevamPlugin):
    plugin_id   = "git_info"
    plugin_name = "Git Info"
    version     = "0.1.0"
    description = "Git status view in TUI + CLI commands for project repos"
    author      = "shevam built-in"

    def load(self) -> None:
        # 1. New TUI view
        self.add_tui_view(
            view_id="git",
            label="03 · GIT",
            factory=GitInfoView,
            nav_key="3",
            css="",
        )
        # 2. CLI sub-app
        self.add_cli_app(cli_app)
        # 3. CSS patch — style the git nav entry
        self.add_css("""
#nav_plugin_git_info {
    color: #2a6040;
}
#nav_plugin_git_info:hover {
    color: #00ff88;
}
        """)
        # 4. Hook: warn if project has no git repo on add
        self.add_hook("after_add", self._on_after_add)

    def _on_after_add(self, context: dict) -> None:
        path = context.get("path", "")
        if path and Path(path).is_dir():
            _, status = _git_info(path)
            if status == "not a repo":
                print(f"  [git_info] Note: '{context.get('name')}' path has no git repo.")
