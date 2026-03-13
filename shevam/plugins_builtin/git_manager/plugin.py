"""
plugins_builtin/git_manager/plugin.py

Git Manager Plugin for Shevam
==============================
Full git workflow plugin powered by gitpython.

TUI additions:
  • Git Dashboard view (key 4) — overview table + STATUS/LOG/BRANCHES/DIFF tabs
  • Dashboard mini-widget — compact status badge strip

CLI sub-app (shevam git ...):
  init, add, unstage, commit, log, branch, diff,
  stash, tag, revert, reset, discard, overview, status

Hooks:
  after_init  — auto-runs git init if the project dir has no repo
  after_add   — warns about untracked repo state
"""

from __future__ import annotations

from pathlib import Path

from shevam.plugin_engine import ShevamPlugin
from .git_cli import cli_app
from .git_tui import GitDashboardView, GIT_CSS
from .git_core import GIT_AVAILABLE, repo_status


# ── Dashboard mini-widget ─────────────────────────────────────────────────────

class GitMiniWidget:
    """
    Factory that returns a Textual Static widget showing a compact
    status badge row for all registered projects.
    """

    @staticmethod
    def make():
        from textual.widgets import Static

        class GitBadgeWidget(Static):
            DEFAULT_CSS = """
            GitBadgeWidget {
                height: auto;
                min-height: 3;
                padding: 0 1;
                background: #020a05;
            }
            """

            def on_mount(self) -> None:
                self._render()

            def _render(self) -> None:
                if not GIT_AVAILABLE:
                    self.update("[dim #505020]  gitpython not installed — git badges unavailable[/]")
                    return
                try:
                    from shevam.db import Database
                    projects = Database.get().all_projects()
                except Exception:
                    self.update("[dim]no projects[/]")
                    return

                badges = []
                for p in projects[:12]:   # cap at 12 to avoid overflow
                    path = p.get("path", "")
                    st   = repo_status(path)
                    if not st.is_repo:
                        badge = f"[dim]{p['name']}[/][#1a5030]·—[/]"
                    elif st.is_clean:
                        badge = f"[#a0ffb0]{p['name']}[/][#00ff88]·✔[/]"
                    else:
                        c = st.change_count
                        badge = f"[#a0ffb0]{p['name']}[/][#ffcc00]·{c}↕[/]"
                    badges.append(badge)

                self.update("  " + "   ".join(badges))

        return GitBadgeWidget()


# ── Plugin class ──────────────────────────────────────────────────────────────

class GitManagerPlugin(ShevamPlugin):
    plugin_id   = "git_manager"
    plugin_name = "Git Manager"
    version     = "0.2.0"
    description = "Full git workflow (gitpython): TUI dashboard + CLI + hooks"
    author      = "shevam built-in"

    def load(self) -> None:
        # 1. Full TUI Git Dashboard view
        self.add_tui_view(
            view_id  = "gitdash",
            label    = "04 · GIT",
            factory  = GitDashboardView,
            nav_key  = "4",
            css      = GIT_CSS,
        )

        # 2. Dashboard mini-widget (compact badge row)
        from shevam.plugin_engine import dashboard_widgets
        dashboard_widgets.register(
            plugin_id = self.plugin_id,
            label     = "GIT STATUS BADGES",
            factory   = GitMiniWidget.make,
            position  = "bottom",
            height    = 3,
        )

        # 3. CLI sub-app: shevam git <cmd>
        self.add_cli_app(cli_app)

        # 4. CSS patches (extra nav styling)
        self.add_css("""
#nav_plugin_git_manager_gitdash {
    color: #1a5040;
}
#nav_plugin_git_manager_gitdash:hover,
#nav_plugin_git_manager_gitdash.active-nav {
    color: #00ff88;
}
        """)

        # 5. Hook: after project is added, check if it has a git repo
        self.add_hook("after_add",  self._on_after_add)
        # 6. Hook: after init, optionally git-init the dir
        self.add_hook("after_init", self._on_after_init)

    # ── Hooks ──────────────────────────────────────────────────────────────

    def _on_after_add(self, context: dict) -> None:
        path = context.get("path", "")
        if not path or not GIT_AVAILABLE:
            return
        st = repo_status(path)
        if not st.is_repo:
            print(
                f"  [git_manager] ⚠  '{context.get('name')}' has no git repo at {path}\n"
                f"  Run: shevam git init {context.get('name', path)}"
            )

    def _on_after_init(self, context: dict) -> None:
        """After shevam init: if dir has no git repo, offer to create one."""
        path = context.get("path", "")
        if not path or not GIT_AVAILABLE:
            return
        st = repo_status(path)
        if not st.is_repo:
            # Non-interactive: just print a hint (TUI/CLI handles interactive case)
            print(
                f"  [git_manager] hint: run [shevam git init {path}] "
                "to initialise a git repository."
            )
