from __future__ import annotations
from textual.widgets import Static, DataTable
from rich.text import Text

class ToolstackCompareWidget(Static):
    DEFAULT_CSS = """
    ToolstackCompareWidget {
        height: 18; border: solid #0a3020; background: #020a05;
        padding: 0;
    }
    #ts-compare-table { height: 1fr; border: none; margin: 0; }
    """

    def compose(self):
        yield DataTable(id="ts-compare-table", cursor_type="row")

    def on_mount(self) -> None:
        self.refresh_compare()

    def refresh_compare(self) -> None:
        try:
            from shevam.db import Database
            projects = Database.get().all_projects()
            
            dt = self.query_one("#ts-compare-table", DataTable)
            dt.clear(columns=True)
            dt.add_column("TOOL")

            if not projects:
                dt.add_row("[dim]no projects yet[/]")
                return
            
            display_projs = projects[:5]
            for p in display_projs:
                dt.add_column(p["name"])

            # Gather all tools
            all_tools = set()
            for p in projects:
                for t in (p.get("toolstack") or []):
                    all_tools.add(t)

            if not all_tools:
                dt.add_row("[dim]no toolstack data[/]")
                return

            for tool in sorted(all_tools):
                row = [Text(tool, style="cyan")]
                for p in display_projs:
                    has_tool = tool in (p.get("toolstack") or [])
                    row.append(Text("✔", style="green") if has_tool else Text("—", style="dim"))
                dt.add_row(*row)

        except Exception as e:
            from shevam.error_log import log_error
            log_error("stats_widget", f"tool compare error: {e}")
