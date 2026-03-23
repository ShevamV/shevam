from __future__ import annotations
from textual.widgets import Static

class StatsWidget(Static):
    DEFAULT_CSS = """
    StatsWidget { height: 18; border: solid #0a3020; padding: 0 1; background: #020a05; }
    """
    def on_mount(self) -> None: self.refresh_stats()

    def refresh_stats(self) -> None:
        try:
            from shevam.db import Database
            from collections import Counter
            projects = Database.get().all_projects()
            if not projects:
                self.update("[dim]no projects yet[/]"); return

            langs   = Counter(p.get("language", "")          for p in projects if p.get("language"))
            statuses= Counter(p.get("status", "active")      for p in projects)
            recent  = Database.get().get_recent(5)

            # Toolstack aggregation
            tool_counts: Counter = Counter()
            for p in projects:
                for tool in (p.get("toolstack") or []):
                    tool_counts[tool] += 1

            lines = []

            # Toolstack Comparison (replaces Type Breakdown)
            if tool_counts:
                lines.append("[bold #1a5030]TOOLSTACK COMPARISON[/]")
                max_tc = max(tool_counts.values(), default=1)
                for tool, c in tool_counts.most_common(5):
                    bar_len = max(1, round(c / max_tc * 12))
                    bar = "[#00ccaa]" + "█" * bar_len + "[/]" + "[#0a3020]" + "░" * (12 - bar_len) + "[/]"
                    lines.append(f"  [#2a8050]{tool:<12}[/] {bar} {c}")
                lines.append("")

            # Status summary inline
            sc_map = {"active": "#00ff88", "paused": "#ffcc00",
                      "archived": "#2a8050", "completed": "#00ccff"}
            status_parts = []
            for st, cnt in statuses.most_common():
                col = sc_map.get(st, "#4a9060")
                status_parts.append(f"[{col}]{st} {cnt}[/]")
            lines.append("[bold #1a5030]STATUS[/]  " + "  ".join(status_parts))

            lines.append("")

            # Top languages
            if langs:
                lines.append("[bold #1a5030]TOP LANGUAGES[/]")
                for lang, c in langs.most_common(3):
                    bar_len = max(1, round(c / max(langs.values()) * 10))
                    lines.append(f"  [#2a8050]{lang:<12}[/] [#00ff88]{'█' * bar_len}[/] {c}")
                lines.append("")

            # Recent Activity
            if recent:
                lines.append("[bold #1a5030]RECENT ACTIVITY[/]")
                for r in recent:
                    ts = (r.get("accessed_at") or "")[11:16] # HH:MM
                    name = r.get("name", "unk")[:14]
                    st   = r.get("status", "")
                    col  = sc_map.get(st, "#4a9060")
                    lines.append(f"  [dim]{ts}[/] [#a0ffb0]{name:<14}[/] [{col}]{st:>10}[/]")

            self.update("\n".join(lines))
        except Exception as e:
            self.update(f"[red]stats error: {e}[/]")
