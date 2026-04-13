"""
shevam/tui.py — Plugin-extensible Textual TUI
Aesthetic: deep-space terminal · phosphor-green on black · mono precision
"""

from __future__ import annotations

from datetime import datetime
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, ScrollableContainer
from textual.widgets import (
    Button, DataTable, Footer, Header, Input,
    Label, Select, Static, ContentSwitcher,
)
from textual.screen import ModalScreen
from textual import on
from rich.text import Text

from .manager import (
    ProjectManager, ProjectExistsError,
    ProjectNotFoundError, ProjectFileNotFoundError,
)
from .models import Project, PROJECT_STATUSES, PROJECT_TYPES, KNOWN_TOOLS

# ─────────────────────────────────────────────────────────────────────────────
# Base CSS
# ─────────────────────────────────────────────────────────────────────────────

BASE_CSS = """
Screen { background: #020408; color: #a0ffb0; }

Header {
    background: #020408; color: #00ff88;
    border-bottom: solid #0a3020; text-style: bold;
}
Footer {
    background: #020408; border-top: solid #0a3020; color: #1a5030;
}
Footer .footer--key { color: #00ff88; background: #030d07; }

#nav {
    width: 20; background: #030d07;
    border-right: solid #0a3020; padding: 1 0; height: 100%;
    overflow-y: auto;
}
#nav-brand {
    text-align: center; color: #00ff88; text-style: bold;
    padding: 0 1; margin-bottom: 1; border-bottom: solid #0a3020;
    height: 3; content-align: center middle;
}
.nav-btn {
    background: transparent; border: none; color: #2a8050;
    width: 100%; height: 2; text-align: left; padding: 0 2;
}
.nav-btn:hover { background: #030d07; color: #00ff88; }
.nav-btn.active-nav {
    color: #00ff88; background: #041a0c;
    border-left: solid #00ff88; padding-left: 1;
}
.nav-spacer { height: 1; }
.nav-danger { color: #502020; }
.nav-danger:hover { color: #ff4040; }
.nav-plugin { color: #1a4a40; }
.nav-plugin:hover { color: #00ccaa; }
.nav-plugin.active-nav { color: #00ccaa; border-left: solid #00ccaa; }

#content { padding: 0; }

/* Dashboard */
#dash-header {
    height: 4; background: #020408; border-bottom: solid #041a0c;
    padding: 0 2; content-align: left middle;
}
#dash-greeting { color: #00ff88; text-style: bold; }
#dash-sub { color: #1a5030; }
#dash-stats-row {
    height: 5; background: #020408;
    border-bottom: solid #041a0c; padding: 0 2;
}
.stat-card {
    width: 1fr; height: 100%; border-right: solid #041a0c;
    padding: 0 2; content-align: left middle;
}
.stat-value { color: #00ff88; text-style: bold; }
.stat-label { color: #1a5030; }
#recent-title { color: #1a5030; padding: 1 2 0 2; height: 2; }
#recent-table { margin: 0 2; height: auto; min-height: 8; }
#dash-plugin-widgets { height: auto; padding: 0 2 1 2; }
.plugin-widget-wrap {
    border: solid #0a3020; margin-bottom: 1;
    background: #020a05;
}
.plugin-widget-label {
    color: #1a5030; height: 1; padding: 0 1;
    border-bottom: solid #041a0c;
}

/* Projects view */
#projects-toolbar {
    height: 3; background: #020408;
    border-bottom: solid #041a0c; padding: 0 1; align: left middle;
}
#projects-toolbar Button {
    height: 1; background: #030d07; border: solid #0a3020;
    color: #2a8050; margin-right: 1;
}
#projects-toolbar Button:hover { color: #00ff88; border: solid #00ff88; }
#projects-toolbar .btn-danger:hover { color: #ff4040; border: solid #ff4040; }
#projects-search {
    width: 24; height: 1; margin-left: 1;
    border: none; background: #030d07;
    color: #00ff88;
}
#projects-search:focus { border: solid #00ff88; }
#projects-table { margin: 0; height: 1fr; }
#detail-pane {
    height: 10; background: #030d07;
    border-top: solid #0a3020; padding: 1 2; overflow-y: auto;
}

/* DataTable */
DataTable { background: #020408; color: #4a9060; }
DataTable > .datatable--header { background: #030d07; color: #00ff88; text-style: bold; }
DataTable > .datatable--cursor { background: #041a0c; color: #00ff88; }
DataTable > .datatable--hover  { background: #030d07; }

/* Modals */
ModalScreen { align: center middle; background: rgba(2,4,8,0.88); }

ConfirmModal > Container {
    width: 54; height: auto; border: solid #ff4040;
    background: #0a0404; padding: 1 2;
}
ConfirmModal Label {
    width: 100%; text-align: center; color: #ff8080; margin-bottom: 1;
}
ConfirmModal Horizontal { height: auto; align: center middle; }
ConfirmModal Button { margin: 0 1; }

/* Form modal — scrollable */
ProjectFormScreen > Vertical {
    width: 72; height: 90%;
    border: solid #00ff88; background: #020a05;
}
.form-scroll {
    height: 1fr;
    padding: 0 2 1 2;
    overflow-y: auto;
}
.form-title {
    color: #00ff88; text-style: bold;
    border-bottom: solid #0a3020; padding: 1 2;
    height: 3; content-align: left middle;
}
.field-label { color: #1a5030; height: 1; margin-top: 1; }
Input { background: #030d07; border: solid #0a3020; color: #a0ffb0; }
Input:focus { border: solid #00ff88; color: #00ff88; }
Select { background: #030d07; border: solid #0a3020; color: #a0ffb0; }
Select:focus { border: solid #00ff88; }
.btn-row {
    height: 3; align: right middle;
    padding: 0 2; border-top: solid #0a3020;
}
.btn-row Button { margin-left: 1; }
Button.primary-btn { background: #041a0c; border: solid #00ff88; color: #00ff88; }
Button.cancel-btn  { background: #030d07; border: solid #0a3020; color: #2a8050; }

AddFromDirScreen > Vertical {
    width: 62; height: auto;
    border: solid #00ff88; background: #020a05; padding: 2;
}

/* Plugins view */
#view-plugins { padding: 1 2; }
#plugins-title {
    color: #00ff88; text-style: bold;
    border-bottom: solid #0a3020; height: 3;
    content-align: left middle; margin-bottom: 1;
}
#plugins-table { height: 1fr; }

/* Status bar */
#statusbar {
    dock: bottom; height: 1; background: #030d07;
    color: #1a5030; padding: 0 2; border-top: solid #041a0c;
}
"""

# ─────────────────────────────────────────────────────────────────────────────
# Confirm Modal
# ─────────────────────────────────────────────────────────────────────────────

class ConfirmModal(ModalScreen[bool]):
    def __init__(self, message: str) -> None:
        super().__init__()
        self.message = message

    def compose(self) -> ComposeResult:
        with Container():
            yield Label(f"⚠  {self.message}")
            with Horizontal():
                yield Button("[ CONFIRM ]", id="yes", classes="primary-btn")
                yield Button("[ CANCEL ]",  id="no",  classes="cancel-btn")

    @on(Button.Pressed, "#yes")
    def yes(self) -> None: self.dismiss(True)
    @on(Button.Pressed, "#no")
    def no(self)  -> None: self.dismiss(False)


# ─────────────────────────────────────────────────────────────────────────────
# Add-from-dir Modal
# ─────────────────────────────────────────────────────────────────────────────

class AddFromDirScreen(ModalScreen[str | None]):
    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("◈  REGISTER FROM DIRECTORY", classes="form-title")
            yield Label("Directory containing project.json", classes="field-label")
            yield Input(placeholder="~/projects/my-app  or  .", id="dir_input")
            yield Label("[dim]project.json written by `init` will be read and saved to db[/dim]",
                        classes="field-label")
            with Horizontal(classes="btn-row"):
                yield Button("[ REGISTER ]", id="btn_ok",     classes="primary-btn")
                yield Button("[ CANCEL ]",   id="btn_cancel", classes="cancel-btn")

    @on(Button.Pressed, "#btn_ok")
    def ok(self) -> None:
        val = self.query_one("#dir_input", Input).value.strip()
        if not val:
            self.notify("Path is required.", severity="error"); return
        self.dismiss(val)

    @on(Button.Pressed, "#btn_cancel")
    def cancel(self) -> None: self.dismiss(None)


# ─────────────────────────────────────────────────────────────────────────────
# Project Form Modal — with scrollable body, scripts, toolstack
# ─────────────────────────────────────────────────────────────────────────────

class ProjectFormScreen(ModalScreen[dict | None]):
    def __init__(self, project: Project | None = None) -> None:
        super().__init__()
        self.project = project

    def compose(self) -> ComposeResult:
        p = self.project
        title = "◈  EDIT PROJECT" if p else "◈  NEW PROJECT"

        # Pre-build scripts string: "name:cmd, name2:cmd2"
        scripts_val = ""
        if p and p.scripts:
            scripts_val = "  |  ".join(f"{k}: {v}" for k, v in p.scripts.items())

        toolstack_val = ", ".join(p.toolstack) if p and p.toolstack else ""

        with Vertical():
            yield Label(title, classes="form-title")
            with ScrollableContainer(classes="form-scroll"):
                yield Label("NAME *", classes="field-label")
                yield Input(value=p.name if p else "", placeholder="my-project",
                            id="f_name", disabled=bool(p))

                yield Label("DESCRIPTION", classes="field-label")
                yield Input(value=p.description if p else "",
                            placeholder="What this project does", id="f_desc")

                yield Label("SAVE PATH", classes="field-label")
                yield Input(value=p.path if p else "",
                            placeholder="~/projects/my-app", id="f_path")

                yield Label("TYPE", classes="field-label")
                yield Select([(t, t) for t in PROJECT_TYPES],
                             value=p.project_type if p else "other", id="f_type")

                yield Label("STATUS", classes="field-label")
                yield Select([(s, s) for s in PROJECT_STATUSES],
                             value=p.status if p else "active", id="f_status")

                yield Label("LANGUAGE", classes="field-label")
                yield Input(value=p.language if p else "",
                            placeholder="Python / TypeScript / Go …", id="f_lang")

                yield Label("VERSION", classes="field-label")
                yield Input(value=p.version if p else "0.1.0",
                            placeholder="0.1.0", id="f_ver")

                yield Label("AUTHOR", classes="field-label")
                yield Input(value=p.author if p else "",
                            placeholder="Your name", id="f_author")

                yield Label("REPO URL", classes="field-label")
                yield Input(value=p.repo_url if p else "",
                            placeholder="https://github.com/…", id="f_repo")

                yield Label("TAGS  (comma-separated)", classes="field-label")
                yield Input(value=", ".join(p.tags) if p and p.tags else "",
                            placeholder="cli, tools, python", id="f_tags")

                yield Label("TOOLSTACK  (comma-separated tools/frameworks)", classes="field-label")
                yield Input(value=toolstack_val,
                            placeholder=f"e.g. {', '.join(KNOWN_TOOLS[:5])}…",
                            id="f_toolstack")

                yield Label(
                    "SCRIPTS  (name: command  |  name2: command2)",
                    classes="field-label",
                )
                yield Input(value=scripts_val,
                            placeholder="start: python main.py  |  test: pytest",
                            id="f_scripts")

                yield Label("NOTES", classes="field-label")
                yield Input(value=p.notes if p else "",
                            placeholder="Extra notes", id="f_notes")

            with Horizontal(classes="btn-row"):
                yield Button("[ SAVE ]",   id="btn_save",   classes="primary-btn")
                yield Button("[ CANCEL ]", id="btn_cancel", classes="cancel-btn")

    def _parse_scripts(self, raw: str) -> dict[str, str]:
        """Parse 'name: cmd  |  name2: cmd2' into a dict."""
        result = {}
        for part in raw.split("|"):
            part = part.strip()
            if ":" in part:
                k, _, v = part.partition(":")
                k = k.strip(); v = v.strip()
                if k:
                    result[k] = v
        return result

    def _collect(self) -> dict:
        def v(id_: str) -> str:
            return self.query_one(f"#{id_}", Input).value.strip()
        def s(id_: str) -> str:
            return str(self.query_one(f"#{id_}", Select).value)
        tags      = [t.strip() for t in v("f_tags").split(",")      if t.strip()]
        toolstack = [t.strip() for t in v("f_toolstack").split(",") if t.strip()]
        scripts   = self._parse_scripts(v("f_scripts"))
        return {
            "name": v("f_name"), "description": v("f_desc"),
            "path": v("f_path"), "project_type": s("f_type"),
            "status": s("f_status"), "language": v("f_lang"),
            "version": v("f_ver"), "author": v("f_author"),
            "repo_url": v("f_repo"), "tags": tags,
            "toolstack": toolstack, "scripts": scripts,
            "notes": v("f_notes"),
        }

    @on(Button.Pressed, "#btn_save")
    def save(self) -> None:
        data = self._collect()
        if not data["name"]:
            self.notify("Name is required.", severity="error"); return
        self.dismiss(data)

    @on(Button.Pressed, "#btn_cancel")
    def cancel(self) -> None: self.dismiss(None)


# ─────────────────────────────────────────────────────────────────────────────
# Plugins View (built into TUI)
# ─────────────────────────────────────────────────────────────────────────────

class PluginsView(Vertical):
    """Lists all loaded plugins and errors."""

    DEFAULT_CSS = ""

    def compose(self) -> ComposeResult:
        yield Static("◈  PLUGIN REGISTRY", id="plugins-title")
        yield DataTable(id="plugins-table", cursor_type="row")

    def on_mount(self) -> None:
        dt = self.query_one("#plugins-table", DataTable)
        dt.add_columns("ID", "NAME", "VERSION", "DESCRIPTION", "STATUS")
        self._load()

    def _load(self) -> None:
        from .plugin_engine import engine
        dt = self.query_one("#plugins-table", DataTable)
        dt.clear()

        for pid, plugin in engine.loaded().items():
            dt.add_row(
                Text(pid, style="#00ccaa"),
                plugin.plugin_name or pid,
                plugin.version,
                plugin.description[:45] + ("…" if len(plugin.description) > 45 else ""),
                Text("● LOADED", style="#00ff88"),
                key=pid,
            )
        for pid, err in engine.errors().items():
            dt.add_row(
                Text(pid, style="#ff4040"),
                "—", "—",
                err[:45],
                Text("✕ ERROR", style="#ff4040"),
                key=f"err_{pid}",
            )

        if not engine.loaded() and not engine.errors():
            dt.add_row("—", "no plugins found", "—", "—", "—")


# ─────────────────────────────────────────────────────────────────────────────
# Log View (built into TUI — key 0)
# ─────────────────────────────────────────────────────────────────────────────

class LogView(Vertical):
    """Live viewer for ~/.shevam/shevam.log"""

    DEFAULT_CSS = """
    LogView { padding: 0; background: #020408; }
    #log-header {
        height: 3; background: #020408; border-bottom: solid #0a2518;
        padding: 0 2; content-align: left middle;
        color: #00ff88; text-style: bold;
    }
    #log-toolbar {
        height: 3; background: #020408; border-bottom: solid #041a0c;
        padding: 0 1; align: left middle;
    }
    #log-toolbar Button {
        height: 3; background: #030d07; border: solid #0a3020;
        color: #40c070; margin-right: 1; width: auto; min-width: 12;
    }
    #log-toolbar Button:hover { color: #00ff88; border: solid #00ff88; background: #041a0c; }
    #log-toolbar .log-danger:hover { color: #ff4040; border: solid #ff4040; }
    #log-table { height: 1fr; margin: 0; }
    #log-detail {
        height: 8; background: #030d07;
        border-top: solid #0a2518; padding: 1 2; overflow-y: auto;
    }
    #log-path { color: #1a5030; padding: 0 2; height: 2; content-align: left middle; }
    """

    def compose(self) -> ComposeResult:
        from .error_log import LOG_PATH
        yield Static("◈  ERROR LOG  ·  ~/.shevam/shevam.log", id="log-header")
        yield Static(f"  {LOG_PATH}", id="log-path")
        with Horizontal(id="log-toolbar"):
            yield Button("⟳ REFRESH",     id="log_refresh")
            yield Button("⚠ ERRORS ONLY", id="log_errors")
            yield Button("ℹ ALL LEVELS",  id="log_all")
            yield Button("✕ CLEAR LOG",   id="log_clear", classes="log-danger")
        yield DataTable(id="log-table", cursor_type="row")
        yield Static("", id="log-detail")

    def on_mount(self) -> None:
        dt = self.query_one("#log-table", DataTable)
        dt.add_columns("TIME", "LEVEL", "SOURCE", "MESSAGE")
        self._filter: str | None = None
        self._load()

    def _load(self) -> None:
        from .error_log import read_log
        dt = self.query_one("#log-table", DataTable)
        dt.clear()
        self._log_entries: list = []
        entries = read_log(limit=200, level=self._filter)
        lvl_colors = {"ERROR": "#ff4040", "WARN": "#ffcc00", "INFO": "#2a8050"}
        for i, e in enumerate(entries):
            lvl   = e.get("level", "INFO")
            color = lvl_colors.get(lvl, "#4a9060")
            self._log_entries.append(e)
            dt.add_row(
                Text(e.get("ts","")[:19],    style="#1a4030"),
                Text(lvl,                    style=color),
                Text(e.get("source","")[:16],style="#2a6040"),
                Text(e.get("msg","")[:80],   style="#a0ffb0" if lvl=="ERROR" else "#4a9060"),
            )
        if not entries:
            dt.add_row("—","—","—", Text("no log entries", style="dim"))

    @on(DataTable.RowHighlighted, "#log-table")
    def row_hl(self, e: DataTable.RowHighlighted) -> None:
        entries = getattr(self, "_log_entries", [])
        idx = e.cursor_row
        if idx < 0 or idx >= len(entries): return
        entry  = entries[idx]
        detail = entry.get("detail","").strip()
        msg    = entry.get("msg","")
        text   = (f"[bold]{msg}[/]\n\n[dim]{detail[:500]}[/]"
                  if detail else f"[bold]{msg}[/]\n[dim](no detail)[/]")
        try: self.query_one("#log-detail", Static).update(text)
        except Exception: pass

    @on(Button.Pressed, "#log_refresh")
    def do_refresh(self, _) -> None: self._load(); self.notify("Refreshed.", severity="information")

    @on(Button.Pressed, "#log_errors")
    def do_errors(self, _) -> None: self._filter = "ERROR"; self._load()

    @on(Button.Pressed, "#log_all")
    def do_all(self, _)   -> None: self._filter = None;    self._load()

    @on(Button.Pressed, "#log_clear")
    def do_clear(self, _) -> None:
        def confirmed(yes: bool) -> None:
            if not yes: return
            from .error_log import clear_log
            clear_log(); self._load()
            self.notify("Log cleared.", severity="warning")

        class _Confirm(ModalScreen):
            DEFAULT_CSS = """
            _Confirm { align: center middle; background: rgba(2,4,8,0.88); }
            _Confirm Container { width: 50; height: auto; border: solid #ff4040; background: #0a0404; padding: 1 2; }
            _Confirm Label { width: 100%; text-align: center; color: #ff8080; margin-bottom: 1; }
            _Confirm Horizontal { height: auto; align: center middle; }
            _Confirm Button { margin: 0 1; }
            """
            def compose(self_c) -> ComposeResult:
                with Container():
                    yield Label("⚠  Clear the entire log file?")
                    with Horizontal():
                        yield Button("[ CLEAR ]",  id="qc_yes", classes="cancel-btn")
                        yield Button("[ CANCEL ]", id="qc_no",  classes="primary-btn")
            @on(Button.Pressed, "#qc_yes")
            def yes(self_c, _): self_c.dismiss(True)
            @on(Button.Pressed, "#qc_no")
            def no(self_c, _):  self_c.dismiss(False)

        self.app.push_screen(_Confirm(), confirmed)


# ─────────────────────────────────────────────────────────────────────────────
# Main App
# ─────────────────────────────────────────────────────────────────────────────

class ShevamApp(App):
    TITLE = "SHEVAM"

    BINDINGS = [
        Binding("1",  "goto_dash",     "Dashboard",  show=True),
        Binding("2",  "goto_projects", "Projects",   show=True),
        Binding("8",  "goto_logs",     "Logs",       show=True),
        Binding("9",  "goto_plugins",  "Plugins",    show=True),
        Binding("a",  "add_project",   "Add",        show=True),
        Binding("d",  "remove_project","Delete",     show=True),
        Binding("e",  "edit_project",  "Edit",       show=True),
        Binding("r",  "refresh",       "Refresh",    show=False),
        Binding("q",  "quit",          "Quit",       show=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.manager   = ProjectManager()
        self._selected: str | None = None
        self._view     = "dash"
        # Load plugin engine
        from .plugin_engine import engine, theme_registry
        self._engine        = engine
        self._theme_registry = theme_registry

    # ── CSS property — merged with plugin patches ──────────────────────────
    @property
    def CSS(self) -> str:  # type: ignore[override]
        return self._theme_registry.build(BASE_CSS)

    # ── Layout ────────────────────────────────────────────────────────────
    def compose(self) -> ComposeResult:
        from .plugin_engine import tui_views, dashboard_widgets

        yield Header(show_clock=True)
        with Horizontal():
            # ── Nav rail (built-in + plugin entries)
            with Vertical(id="nav"):
                yield Static("◈ SHEVAM", id="nav-brand")
                yield Button("  01 · DASHBOARD",  id="nav_dash",     classes="nav-btn active-nav")
                yield Button("  02 · PROJECTS",   id="nav_projects", classes="nav-btn")

                # Plugin-registered views get nav buttons
                for v in tui_views.all():
                    vid  = v["view_id"]
                    label = f"  {v['label']}"
                    yield Button(label, id=f"nav_plugin_{v['plugin_id']}_{vid}",
                                 classes="nav-btn nav-plugin")

                yield Button("  08 · LOGS",      id="nav_logs",     classes="nav-btn nav-plugin")
                yield Button("  09 · PLUGINS",    id="nav_plugins",  classes="nav-btn nav-plugin")
                yield Static("", classes="nav-spacer")
                yield Button("  ⊕  ADD",          id="nav_add",      classes="nav-btn")
                yield Button("  ⊞  REGISTER",     id="nav_reg",      classes="nav-btn")
                yield Static("", classes="nav-spacer")
                yield Button("  ✕  QUIT",         id="nav_quit",     classes="nav-btn nav-danger")

            # ── ContentSwitcher (built-in + plugin views)
            with ContentSwitcher(initial="view-dash", id="content"):

                # ── Dashboard ──────────────────────────────────────────
                with ScrollableContainer(id="view-dash"):
                    with Horizontal(id="dash-header"):
                        with Vertical():
                            yield Static("", id="dash-greeting")
                            yield Static("project registry · local intelligence system", id="dash-sub")
                    with Horizontal(id="dash-stats-row"):
                        with Vertical(classes="stat-card"):
                            yield Static("", id="stat-total-val", classes="stat-value")
                            yield Static("REGISTERED", classes="stat-label")
                        with Vertical(classes="stat-card"):
                            yield Static("", id="stat-active-val", classes="stat-value")
                            yield Static("ACTIVE", classes="stat-label")
                        with Vertical(classes="stat-card"):
                            yield Static("", id="stat-langs-val", classes="stat-value")
                            yield Static("LANGUAGES", classes="stat-label")
                        with Vertical(classes="stat-card"):
                            yield Static("", id="stat-recent-val", classes="stat-value")
                            yield Static("RECENT (7d)", classes="stat-label")
                    yield Static("─── RECENT ACTIVITY", id="recent-title")
                    yield DataTable(id="recent-table", cursor_type="row")
                    # Plugin dashboard widgets (position="bottom")
                    with Vertical(id="dash-plugin-widgets"):
                        for w in dashboard_widgets.for_position("bottom"):
                            with Vertical(classes="plugin-widget-wrap"):
                                yield Static(f"◈ {w['label']}", classes="plugin-widget-label")
                                yield w["factory"]()

                # ── Projects ───────────────────────────────────────────
                with Vertical(id="view-projects"):
                    with Horizontal(id="projects-toolbar"):
                        yield Button("⊕ ADD",      id="tb_add")
                        yield Button("⊞ REGISTER", id="tb_reg")
                        yield Button("✎ EDIT",     id="tb_edit")
                        yield Button("✕ REMOVE",   id="tb_remove", classes="btn-danger")
                        yield Button("⟳ REFRESH",  id="tb_refresh")
                        yield Input(placeholder="SEARCH...", id="projects-search")
                    yield DataTable(id="projects-table", cursor_type="row")
                    yield ScrollableContainer(
                        Static("select a project ·", id="detail-text"),
                        id="detail-pane",
                    )

                # ── Plugin-registered views ────────────────────────────
                for v in tui_views.all():
                    widget = v["factory"]()
                    widget.id = f"view-{v['view_id']}"   # type: ignore[attr-defined]
                    yield widget

                # ── Log view ───────────────────────────────────────────
                yield LogView(id="view-logs")

                # ── Plugins management view ────────────────────────────
                yield PluginsView(id="view-plugins")

        yield Static("", id="statusbar")
        yield Footer()

    # ── Dynamic keybindings for plugin views ──────────────────────────────
    def on_mount(self) -> None:
        from .plugin_engine import tui_views

        # Register plugin keybindings dynamically
        for v in tui_views.all():
            if v.get("nav_key"):
                self._bindings.bind(
                    v["nav_key"],
                    f"goto_plugin_view('{v['view_id']}')",
                    v["label"],
                    show=True,
                )

        self._build_recent_table()
        self._build_projects_table()
        self._load_dashboard()
        self._load_projects()

    # ── Table builders ────────────────────────────────────────────────────
    def _build_recent_table(self) -> None:
        dt: DataTable = self.query_one("#recent-table", DataTable)
        dt.add_columns("PROJECT", "TYPE", "STATUS", "LANG", "ACCESSED")

    def _build_projects_table(self) -> None:
        dt: DataTable = self.query_one("#projects-table", DataTable)
        dt.add_columns("NAME", "TYPE", "STATUS", "LANG", "VERSION", "PATH", "UPDATED")

    # ── Dashboard ─────────────────────────────────────────────────────────
    def _load_dashboard(self) -> None:
        hour = datetime.now().hour
        greet = "GOOD MORNING" if hour < 12 else ("GOOD AFTERNOON" if hour < 18 else "GOOD EVENING")
        self.query_one("#dash-greeting", Static).update(
            f"[bold #00ff88]{greet}[/]  ·  {datetime.now().strftime('%Y-%m-%d  %H:%M')}"
        )
        projects = self.manager.list_all()
        total    = len(projects)
        active   = sum(1 for p in projects if p.status == "active")
        langs    = len({p.language for p in projects if p.language})
        from datetime import timedelta
        cutoff = (datetime.now() - timedelta(days=7)).isoformat()
        recent_count = sum(1 for p in projects if (p.updated_at or "") >= cutoff)

        self.query_one("#stat-total-val",  Static).update(str(total))
        self.query_one("#stat-active-val", Static).update(str(active))
        self.query_one("#stat-langs-val",  Static).update(str(langs))
        self.query_one("#stat-recent-val", Static).update(str(recent_count))

        dt: DataTable = self.query_one("#recent-table", DataTable)
        dt.clear()
        sc = {"active": "#00ff88", "paused": "#ffcc00", "archived": "#2a8050", "completed": "#00ccff"}
        for r in self.manager.get_recent(10):
            c = sc.get(r.get("status", ""), "#4a9060")
            dt.add_row(
                Text(r["name"], style="bold #a0ffb0"),
                r.get("project_type", "—"),
                Text(r.get("status", "—"), style=c),
                r.get("language") or "—",
                (r.get("accessed_at", "") or "")[:16].replace("T", " "),
            )

    # ── Projects ──────────────────────────────────────────────────────────
    def _load_projects(self, query: str = "") -> None:
        dt: DataTable = self.query_one("#projects-table", DataTable)
        dt.clear()
        sc = {"active": "#00ff88", "paused": "#ffcc00", "archived": "#2a8050", "completed": "#00ccff"}
        
        if query:
            projects = self.manager.search(query)
        else:
            projects = self.manager.list_all()

        self._project_rows: list[str] = []
        for p in projects:
            c = sc.get(p.status, "#4a9060")
            self._project_rows.append(p.name)
            dt.add_row(
                Text(p.name, style="bold #a0ffb0"),
                p.project_type,
                Text(p.status, style=c),
                p.language or "—", p.version,
                (p.path or "—")[-28:],
                (p.updated_at or "")[:10],
            )
        msg = f"{len(projects)} projects"
        if query:
            msg += f" matching '{query}'"
        self._status(msg)

    @on(Input.Changed, "#projects-search")
    def on_projects_search_changed(self, event: Input.Changed) -> None:
        self._load_projects(event.value)

    def _status(self, msg: str) -> None:
        self.query_one("#statusbar", Static).update(f"  ◈  {msg}")

    def _show_detail(self, name: str) -> None:
        try:
            p = self.manager.get(name)
        except ProjectNotFoundError:
            return
        sc = {"active": "#00ff88", "paused": "#ffcc00", "archived": "#2a8050", "completed": "#00ccff"}
        c  = sc.get(p.status, "#a0ffb0")
        lines = [
            f"[bold #00ff88]{p.name}[/]   [{c}]{p.status}[/{c}]   [dim]{p.project_type}[/]",
            f"[dim]{p.description or 'no description'}[/]",
            "",
            f"[#1a5030]LANG[/]  {p.language or '—'}   [#1a5030]VER[/]  {p.version}   [#1a5030]AUTHOR[/]  {p.author or '—'}",
            f"[#1a5030]PATH[/]  {p.path or '—'}",
            f"[#1a5030]REPO[/]  {p.repo_url or '—'}",
            f"[#1a5030]TAGS[/]  {', '.join(p.tags) if p.tags else '—'}",
            f"[#1a5030]STACK[/] {', '.join(p.toolstack) if p.toolstack else '—'}",
        ]
        if p.scripts:
            lines.append("")
            lines.append("[#1a5030]SCRIPTS[/]")
            for sname, scmd in p.scripts.items():
                lines.append(f"  [#00ff88]{sname:<14}[/]  [dim]{scmd}[/]")
        lines.append(f"\n[dim]created {p.created_at}   updated {p.updated_at}[/]")
        self.query_one("#detail-text", Static).update("\n".join(lines))

    # ── View switching ────────────────────────────────────────────────────
    def _switch(self, view_id: str) -> None:
        self._view = view_id
        switcher = self.query_one("ContentSwitcher")
        try:
            switcher.current = f"view-{view_id}"
        except Exception:
            return
        # Update nav button active states
        for btn in self.query(".nav-btn").results(Button):
            btn.remove_class("active-nav")
        nav_map = {
            "dash": "nav_dash", "projects": "nav_projects",
            "logs": "nav_logs", "plugins": "nav_plugins",
        }
        target_id = nav_map.get(view_id)
        if target_id:
            try:
                self.query_one(f"#{target_id}", Button).add_class("active-nav")
            except Exception:
                pass
        else:
            # plugin view — find its nav button
            from .plugin_engine import tui_views
            for v in tui_views.all():
                if v["view_id"] == view_id:
                    btn_id = f"nav_plugin_{v['plugin_id']}_{view_id}"
                    try:
                        self.query_one(f"#{btn_id}", Button).add_class("active-nav")
                    except Exception:
                        pass
                    break

    def action_goto_dash(self)     -> None: self._load_dashboard(); self._switch("dash")
    def action_goto_projects(self) -> None: self._load_projects();  self._switch("projects")
    def action_goto_logs(self)     -> None: self._switch("logs")
    def action_goto_plugins(self)  -> None: self._switch("plugins")

    def action_goto_plugin_view(self, view_id: str) -> None:
        self._switch(view_id)

    def action_refresh(self) -> None:
        self._load_dashboard()
        query = ""
        try:
            query = self.query_one("#projects-search", Input).value
        except Exception:
            pass
        self._load_projects(query)

    # ── Row selection ─────────────────────────────────────────────────────
    @on(DataTable.RowHighlighted, "#projects-table")
    def row_hl_projects(self, e: DataTable.RowHighlighted) -> None:
        rows = getattr(self, "_project_rows", [])
        idx  = e.cursor_row
        if 0 <= idx < len(rows):
            self._selected = rows[idx]
            self._show_detail(self._selected)

    @on(DataTable.RowHighlighted, "#recent-table")
    def row_hl_recent(self, e: DataTable.RowHighlighted) -> None:
        pass  # recent table is display-only; no key needed

    # ── Nav button events ─────────────────────────────────────────────────
    @on(Button.Pressed, "#nav_dash")
    def nb_dash(self)     -> None: self.action_goto_dash()
    @on(Button.Pressed, "#nav_projects")
    def nb_projects(self) -> None: self.action_goto_projects()
    @on(Button.Pressed, "#nav_logs")
    def nb_logs(self)     -> None: self.action_goto_logs()
    @on(Button.Pressed, "#nav_plugins")
    def nb_plugins(self)  -> None: self.action_goto_plugins()
    @on(Button.Pressed, "#nav_add")
    def nb_add(self)      -> None: self.action_add_project()
    @on(Button.Pressed, "#nav_reg")
    def nb_reg(self)      -> None: self._open_register()
    @on(Button.Pressed, "#nav_quit")
    def nb_quit(self)     -> None: self.exit()

    # Plugin nav buttons (dynamic dispatch)
    @on(Button.Pressed, ".nav-plugin")
    def nb_plugin(self, e: Button.Pressed) -> None:
        from .plugin_engine import tui_views
        btn_id = e.button.id or ""
        if btn_id == "nav_plugins":
            self.action_goto_plugins(); return
        if btn_id == "nav_logs":
            self.action_goto_logs(); return
        for v in tui_views.all():
            if btn_id == f"nav_plugin_{v['plugin_id']}_{v['view_id']}":
                self._switch(v["view_id"])
                return

    # ── Toolbar buttons ───────────────────────────────────────────────────
    @on(Button.Pressed, "#tb_add")
    def tb_add(self)     -> None: self.action_add_project()
    @on(Button.Pressed, "#tb_reg")
    def tb_reg(self)     -> None: self._open_register()
    @on(Button.Pressed, "#tb_edit")
    def tb_edit(self)    -> None: self.action_edit_project()
    @on(Button.Pressed, "#tb_remove")
    def tb_remove(self)  -> None: self.action_remove_project()
    @on(Button.Pressed, "#tb_refresh")
    def tb_refresh(self) -> None:
        query = self.query_one("#projects-search", Input).value
        self._load_projects(query)
        self._load_dashboard()

    # ── Project actions ───────────────────────────────────────────────────
    def action_add_project(self) -> None:
        from .plugin_engine import hooks

        def handle(result: dict | None) -> None:
            if not result: return
            ctx = dict(result)
            if not hooks.fire_until_false("before_add", ctx):
                self.notify("Add aborted by plugin.", severity="warning"); return
            proj = Project(**{k: v for k, v in ctx.items()
                              if k in Project.__dataclass_fields__})
            proj.path = self.manager.resolve_path(proj.path)
            try:
                self.manager.add(proj)
                hooks.fire("after_add", {"name": proj.name, "path": proj.path,
                                         "project_type": proj.project_type})
                self._load_projects(); self._load_dashboard()
                self.notify(f"'{proj.name}' registered.", severity="information")
            except ProjectExistsError as e:
                self.notify(str(e), severity="error")
        self.push_screen(ProjectFormScreen(), handle)

    def _open_register(self) -> None:
        def handle(path: str | None) -> None:
            if not path: return
            try:
                proj = self.manager.add_from_dir(path)
                self._load_projects(); self._load_dashboard()
                self.notify(f"'{proj.name}' imported from {path}", severity="information")
            except (ProjectFileNotFoundError, ProjectExistsError) as e:
                self.notify(str(e), severity="error")
        self.push_screen(AddFromDirScreen(), handle)

    def action_edit_project(self) -> None:
        if not self._selected:
            self.notify("Select a project first.", severity="warning"); return
        try:
            p = self.manager.get(self._selected)
        except ProjectNotFoundError as e:
            self.notify(str(e), severity="error"); return

        def handle(result: dict | None) -> None:
            if not result: return
            result.pop("name", None)
            from .plugin_engine import hooks
            if not hooks.fire_until_false("before_update",
                                          {"name": self._selected, "fields": result}):
                self.notify("Update aborted by plugin.", severity="warning"); return
            try:
                self.manager.update(self._selected, result)
                hooks.fire("after_update", {"name": self._selected})
                self._load_projects(); self._load_dashboard()
                self._show_detail(self._selected)
                self.notify("Project updated.", severity="information")
            except ProjectNotFoundError as e:
                self.notify(str(e), severity="error")
        self.push_screen(ProjectFormScreen(project=p), handle)

    def action_remove_project(self) -> None:
        if not self._selected:
            self.notify("Select a project first.", severity="warning"); return
        name = self._selected

        def confirmed(yes: bool) -> None:
            if not yes: return
            from .plugin_engine import hooks
            if not hooks.fire_until_false("before_remove", {"name": name}):
                self.notify("Remove aborted by plugin.", severity="warning"); return
            try:
                self.manager.remove(name)
                hooks.fire("after_remove", {"name": name})
                self._selected = None
                self.query_one("#detail-text", Static).update("select a project ·")
                self._load_projects(); self._load_dashboard()
                self.notify(f"'{name}' removed.", severity="warning")
            except ProjectNotFoundError as e:
                self.notify(str(e), severity="error")
        self.push_screen(ConfirmModal(f"REMOVE  '{name}'?"), confirmed)


# ── Entry point ───────────────────────────────────────────────────────────────

def launch() -> None:
    from .plugin_engine import engine
    engine.load_all()
    ShevamApp().run()
