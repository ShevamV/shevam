"""
plugins_builtin/git_info/plugin.py — Git Info Plugin (subprocess, no extra deps).
"""
from __future__ import annotations
from shevam.plugin_engine import ShevamPlugin


class GitInfoPlugin(ShevamPlugin):
    plugin_id   = "git_info"
    plugin_name = "Git Info"
    version     = "0.3.0"
    description = "Full git dashboard + CLI via subprocess (no extra deps)"
    author      = "shevam built-in"

    def load(self) -> None:
        try:
            from shevam.error_log import log_info
            log_info("git_info", "plugin loading")
        except Exception:
            pass

        # 1. TUI view (key 3)
        self.add_tui_view(
            view_id="git", label="03 · GIT",
            factory=self._make_view, nav_key="3",
        )

        # 2. Dashboard badge widget
        from shevam.plugin_engine import dashboard_widgets
        dashboard_widgets.register(
            plugin_id=self.plugin_id, label="GIT STATUS BADGES",
            factory=self._make_badge_widget, position="bottom", height=3,
        )

        # 3. CLI sub-app
        try:
            from shevam.plugins_builtin.git_info.cli import cli_app
            self.add_cli_app(cli_app)
        except Exception as e:
            try:
                from shevam.error_log import log_error
                log_error("git_info", f"CLI load failed: {e}")
            except Exception:
                pass

        # 4. Hooks
        self.add_hook("after_add",  self._on_after_add)
        self.add_hook("after_init", self._on_after_init)

        # 5. Nav CSS
        self.add_css("""
#nav_plugin_git_info_git { color: #1a5040; }
#nav_plugin_git_info_git:hover { color: #00ff88; }
#nav_plugin_git_info_git.active-nav { color: #00ff88; border-left: solid #00ff88; }
        """)

    @staticmethod
    def _make_view():
        from shevam.plugins_builtin.git_info.view import GitInfoView
        return GitInfoView()

    @staticmethod
    def _make_badge_widget():
        from textual.widgets import Static

        class GitBadgeWidget(Static):
            DEFAULT_CSS = "GitBadgeWidget { height: auto; min-height: 2; padding: 0 1; background: #020a05; }"

            def on_mount(self) -> None:
                self.refresh_badges()

            def refresh_badges(self) -> None:
                try:
                    from shevam.db import Database
                    from shevam.plugins_builtin.git_info.git_core import repo_status
                    projects = Database.get().all_projects()
                    badges = []
                    for p in projects[:14]:
                        st = repo_status(p.get("path",""))
                        n  = p["name"]
                        if not st.is_repo:
                            badges.append(f"[dim]{n}·—[/]")
                        elif st.is_clean:
                            badges.append(f"[#a0ffb0]{n}[/][#00ff88]·✔[/]")
                        else:
                            badges.append(f"[#a0ffb0]{n}[/][#ffcc00]·{st.change_count}↕[/]")
                    self.update("  " + "   ".join(badges) if badges else "[dim]no projects[/]")
                except Exception as e:
                    self.update(f"[dim]git badges error: {e}[/]")

        return GitBadgeWidget()

    def _on_after_add(self, context: dict) -> None:
        path = context.get("path","")
        if not path: return
        try:
            from shevam.plugins_builtin.git_info.git_core import repo_status
            st = repo_status(path)
            if not st.is_repo:
                from shevam.error_log import log_warn
                log_warn("git_info", f"no git repo at {path} for '{context.get('name')}'")
                print(f"  [git_info] ⚠  no git repo — run: shevam git_info init")
        except Exception as e:
            try:
                from shevam.error_log import log_error
                log_error("git_info", "after_add hook error", detail=str(e))
            except Exception:
                pass

    def _on_after_init(self, context: dict) -> None:
        path = context.get("path","")
        if not path: return
        try:
            from shevam.plugins_builtin.git_info.git_core import repo_status
            if not repo_status(path).is_repo:
                print(f"  [git_info] hint: shevam git_info init {path}")
        except Exception:
            pass
