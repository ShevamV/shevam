"""
plugins_builtin/stats_widget/plugin.py

Built-in plugin: Stats Widget
Adds a "PROJECT BREAKDOWN" panel to the dashboard bottom section.
Also registers a CLI command: shevam stats
"""

from __future__ import annotations
import typer
from textual.widgets import Static
from textual.reactive import reactive

from shevam.plugin_engine import ShevamPlugin


# ── TUI Widget ────────────────────────────────────────────────────────────────

class StatsWidget(Static):
    """Renders a compact type/status breakdown table."""

    DEFAULT_CSS = """
    StatsWidget {
        height: 9;
        border: solid #0a3020;
        padding: 0 1;
        background: #020a05;
    }
    """

    def on_mount(self) -> None:
        self._render_stats()

    def _render_stats(self) -> None:
        try:
            from shevam.db import Database
            db = Database.get()
            projects = db.all_projects()
            if not projects:
                self.update("[dim]no projects yet[/]")
                return

            from collections import Counter
            types    = Counter(p.get("project_type", "other") for p in projects)
            statuses = Counter(p.get("status", "active")      for p in projects)
            langs    = Counter(p.get("language", "") for p in projects if p.get("language"))

            lines = ["[bold #1a5030]TYPE BREAKDOWN[/]"]
            for t, c in types.most_common():
                bar = "█" * c + "░" * max(0, 8 - c)
                lines.append(f"  [#2a8050]{t:<12}[/] [#00ff88]{bar}[/] {c}")

            lines.append("")
            lines.append("[bold #1a5030]TOP LANGUAGES[/]")
            for lang, c in langs.most_common(3):
                lines.append(f"  [#2a8050]{lang:<12}[/] [#00ff88]{c}[/]")

            self.update("\n".join(lines))
        except Exception as e:
            self.update(f"[red]stats error: {e}[/]")


# ── CLI sub-app ───────────────────────────────────────────────────────────────

cli_app = typer.Typer(name="stats", help="Project statistics")


@cli_app.command("summary")
def cmd_summary() -> None:
    """Show a project type/language breakdown."""
    from rich.console import Console
    from rich.table import Table
    from collections import Counter
    from shevam.db import Database

    console = Console()
    projects = Database.get().all_projects()
    if not projects:
        console.print("[dim]no projects[/]"); return

    types    = Counter(p.get("project_type", "other") for p in projects)
    statuses = Counter(p.get("status", "active")      for p in projects)
    langs    = Counter(p.get("language", "")           for p in projects if p.get("language"))

    t = Table(title="[cyan]Project Stats[/]", border_style="cyan", header_style="bold cyan")
    t.add_column("CATEGORY"); t.add_column("VALUE"); t.add_column("COUNT", style="cyan")
    for tp, c in types.most_common():
        t.add_row("type", tp, str(c))
    for st, c in statuses.most_common():
        t.add_row("status", st, str(c))
    for lg, c in langs.most_common(5):
        t.add_row("language", lg, str(c))
    console.print(t)


# ── Plugin class ──────────────────────────────────────────────────────────────

class StatsWidgetPlugin(ShevamPlugin):
    plugin_id   = "stats_widget"
    plugin_name = "Stats Widget"
    version     = "0.1.0"
    description = "Adds a type/language breakdown widget to the dashboard"
    author      = "shevam built-in"

    def load(self) -> None:
        # 1. Dashboard widget
        self.add_dashboard_widget(
            label="PROJECT BREAKDOWN",
            factory=StatsWidget,
            position="bottom",
            height=9,
        )
        # 2. CLI sub-app
        self.add_cli_app(cli_app)
        # 3. Hook: log every project removal
        self.add_hook("after_remove", self._on_remove)

    def _on_remove(self, context: dict) -> None:
        name = context.get("name", "?")
        import json
        from shevam.db import SHEVAM_DIR
        log_path = SHEVAM_DIR / "removal_log.json"
        from datetime import datetime
        entry = {"name": name, "at": datetime.now().isoformat(timespec="seconds")}
        existing = []
        if log_path.exists():
            try:
                existing = json.loads(log_path.read_text())
            except Exception:
                pass
        existing.append(entry)
        log_path.write_text(json.dumps(existing, indent=2))
