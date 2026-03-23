from __future__ import annotations
from shevam.plugin_engine import ShevamPlugin, cli_registry

class StatsWidgetPlugin(ShevamPlugin):
    plugin_id   = "stats_widget"
    plugin_name = "Stats Widget"
    version     = "0.1.0"
    description = "Type/language breakdown widget on dashboard + CLI"

    def load(self) -> None:
        from shevam.plugin_engine import dashboard_widgets
        dashboard_widgets.register(
            plugin_id="stats_widget",
            label="TOOLSTACK COMPARISON & ACTIVITY",
            factory=self._make_widget,
            position="bottom",
            height=18,
        )
        try:
            from shevam.plugins_builtin.stats_widget.cli import cli_app
            cli_registry.register_app("stats_widget", cli_app)
        except ImportError:
            pass
        from shevam.plugin_engine import hooks
        hooks.register("after_remove", self._on_remove)

    @staticmethod
    def _make_widget():
        from shevam.plugins_builtin.stats_widget.widget import StatsWidget
        return StatsWidget()

    @staticmethod
    def _make_compare_widget():
        from shevam.plugins_builtin.stats_widget.tool_compare import ToolstackCompareWidget
        return ToolstackCompareWidget()

    def _on_remove(self, context: dict) -> None:
        import json
        from shevam.db import SHEVAM_DIR
        from datetime import datetime
        log_path = SHEVAM_DIR / "removal_log.json"
        entry    = {"name": context.get("name","?"),
                    "at": datetime.now().isoformat(timespec="seconds")}
        existing = []
        if log_path.exists():
            try: existing = json.loads(log_path.read_text())
            except Exception: pass
        existing.append(entry)
        log_path.write_text(json.dumps(existing, indent=2))
