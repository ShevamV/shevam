from __future__ import annotations
from textual.widgets import Static

class StatsWidget(Static):
    DEFAULT_CSS = """
    StatsWidget { height: 9; border: solid #0a3020; padding: 0 1; background: #020a05; }
    """
    def on_mount(self) -> None: self._render()
    def _render(self) -> None:
        try:
            from shevam.db import Database
            from collections import Counter
            projects = Database.get().all_projects()
            if not projects:
                self.update("[dim]no projects yet[/]"); return
            types = Counter(p.get("project_type","other") for p in projects)
            langs = Counter(p.get("language","")          for p in projects if p.get("language"))
            lines = ["[bold #1a5030]TYPE BREAKDOWN[/]"]
            for t, c in types.most_common():
                bar = "█" * c + "░" * max(0, 8-c)
                lines.append(f"  [#2a8050]{t:<12}[/] [#00ff88]{bar}[/] {c}")
            lines.append("")
            lines.append("[bold #1a5030]TOP LANGUAGES[/]")
            for lang, c in langs.most_common(3):
                lines.append(f"  [#2a8050]{lang:<12}[/] [#00ff88]{c}[/]")
            self.update("\n".join(lines))
        except Exception as e:
            self.update(f"[red]stats error: {e}[/]")
