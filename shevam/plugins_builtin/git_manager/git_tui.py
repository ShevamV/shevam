"""
plugins_builtin/git_manager/git_tui.py

Full Git Dashboard TUI for Shevam.
Views:
  GitDashboardView   — overview of all projects with git status
  GitDetailView      — selected project: commits / branches / diff / stash
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import (
    Container, Horizontal, Vertical, ScrollableContainer,
)
from textual.screen import ModalScreen
from textual.widgets import (
    Button, DataTable, Input, Label,
    RichLog, Select, Static, TabbedContent, TabPane,
)
from textual import on, work
from rich.text import Text
from rich.panel import Panel
from rich.table import Table

from .git_core import (
    GIT_AVAILABLE, RepoStatus,
    repo_status, commit_log, list_branches, diff_stat,
    git_init, git_stage, git_commit, git_branch_create,
    git_checkout, git_stash, git_stash_pop, git_tag,
    git_revert, git_reset, git_discard,
)


# ── CSS ───────────────────────────────────────────────────────────────────────

GIT_CSS = """
/* ── Git Dashboard ── */
GitDashboardView {
    background: #020408;
}
#gd-header {
    height: 3;
    background: #020408;
    border-bottom: solid #0a2518;
    padding: 0 2;
    content-align: left middle;
    color: #00ff88;
    text-style: bold;
}
#gd-no-pygit2 {
    color: #ff8040;
    padding: 1 2;
    height: 3;
}
#gd-summary-row {
    height: 4;
    background: #020408;
    border-bottom: solid #041a0c;
    padding: 0 2;
}
.gd-stat {
    width: 1fr; height: 100%;
    border-right: solid #041a0c;
    padding: 0 2; content-align: left middle;
}
.gd-stat-val { color: #00ff88; text-style: bold; }
.gd-stat-lbl { color: #1a5030; }
#gd-table-wrap { height: 1fr; }
#gd-projects-table { height: 3fr; margin: 0; }
#gd-detail-pane {
    height: 2fr;
    background: #020a05;
    border-top: solid #0a2518;
    overflow-y: auto;
    padding: 0;
}
#gd-toolbar {
    height: 3;
    background: #020408;
    border-bottom: solid #041a0c;
    padding: 0 1;
    align: left middle;
}
#gd-toolbar Button {
    height: 2; background: #030d07;
    border: solid #0a3020; color: #2a8050; margin-right: 1;
}
#gd-toolbar Button:hover { color: #00ff88; border: solid #00ff88; }
#gd-toolbar .tb-danger:hover { color: #ff4040; border: solid #ff4040; }
#gd-toolbar .tb-warn:hover   { color: #ffcc00; border: solid #ffcc00; }

/* ── Detail tabs ── */
TabbedContent {
    background: #020a05;
    height: 100%;
}
TabPane {
    background: #020a05;
    padding: 1 2;
}
Tab { color: #1a5030; }
Tab.-active { color: #00ff88; }

/* ── Commit log ── */
#commit-table { height: 1fr; }

/* ── Branch table ── */
#branch-table { height: 1fr; }

/* ── Diff view ── */
#diff-log { height: 1fr; background: #020408; }

/* ── Modals ── */
CommitModal > Vertical {
    width: 64; height: auto;
    border: solid #00ff88;
    background: #020a05;
    padding: 0;
}
CommitModal .cm-scroll { height: auto; max-height: 60vh; padding: 1 2; }
CommitModal .cm-title {
    color: #00ff88; text-style: bold;
    border-bottom: solid #0a3020;
    padding: 1 2; height: 3; content-align: left middle;
}
CommitModal .cm-label { color: #1a5030; height: 1; margin-top: 1; }
CommitModal .cm-staged-box {
    background: #030d07; border: solid #0a3020;
    height: auto; max-height: 8; padding: 0 1;
    margin-top: 0; overflow-y: auto;
}
CommitModal .cm-footer { height: 3; align: right middle; padding: 0 2; }
CommitModal Input { background: #030d07; border: solid #0a3020; color: #a0ffb0; }
CommitModal Input:focus { border: solid #00ff88; }

BranchModal > Vertical {
    width: 56; height: auto;
    border: solid #00ccaa;
    background: #020a05;
    padding: 2;
}
BranchModal Label { color: #1a5030; height: 1; margin-top: 1; }
BranchModal Input { background: #030d07; border: solid #0a3020; color: #a0ffb0; }
BranchModal Input:focus { border: solid #00ccaa; }
BranchModal .bf-title {
    color: #00ccaa; text-style: bold;
    border-bottom: solid #0a3020; height: 2;
    margin-bottom: 1; content-align: left middle;
}
BranchModal .bf-footer { height: 3; align: right middle; margin-top: 2; }

TagModal > Vertical {
    width: 56; height: auto;
    border: solid #ffcc00;
    background: #020a05;
    padding: 2;
}
TagModal Label { color: #1a5030; height: 1; margin-top: 1; }
TagModal Input { background: #030d07; border: solid #0a3020; color: #a0ffb0; }
TagModal Input:focus { border: solid #ffcc00; }
TagModal .tf-title {
    color: #ffcc00; text-style: bold;
    border-bottom: solid #0a3020; height: 2;
    margin-bottom: 1; content-align: left middle;
}
TagModal .tf-footer { height: 3; align: right middle; margin-top: 2; }

Button.git-primary { background: #041a0c; border: solid #00ff88; color: #00ff88; }
Button.git-branch  { background: #020a10; border: solid #00ccaa; color: #00ccaa; }
Button.git-tag     { background: #0a0a00; border: solid #ffcc00; color: #ffcc00; }
Button.git-cancel  { background: #030d07; border: solid #0a3020; color: #2a8050; }
Button.git-danger  { background: #0a0404; border: solid #ff4040; color: #ff4040; }
"""


# ── Helpers ───────────────────────────────────────────────────────────────────

STATUS_COLOR = {
    "clean":       "#00ff88",
    "not a repo":  "#1a5030",
    "no path":     "#503020",
    "git n/a":  "#505020",
}


def _sc(status_label: str) -> str:
    for key, color in STATUS_COLOR.items():
        if key in status_label:
            return color
    return "#ffcc00"  # dirty / changes


def _all_project_paths() -> list[tuple[str, str]]:
    """Return [(name, path), ...] from db."""
    try:
        from shevam.db import Database
        return [(p["name"], p.get("path", "")) for p in Database.get().all_projects()]
    except Exception:
        return []


# ── Commit Modal ──────────────────────────────────────────────────────────────

class CommitModal(ModalScreen[tuple[str, str] | None]):
    """Commit modal — shows staged files and asks for a commit message."""

    def __init__(self, repo_path: str, staged: list[str]) -> None:
        super().__init__()
        self._repo_path = repo_path
        self._staged    = staged

    def compose(self) -> ComposeResult:
        staged_text = "\n".join(self._staged) if self._staged else "(no staged files)"
        with Vertical():
            yield Label("◈  COMMIT", classes="cm-title")
            with ScrollableContainer(classes="cm-scroll"):
                yield Label("STAGED FILES", classes="cm-label")
                yield Static(staged_text, classes="cm-staged-box")
                yield Label("COMMIT MESSAGE *", classes="cm-label")
                yield Input(placeholder="feat: describe your change", id="cm_msg")
                yield Label("AUTHOR NAME  (blank = git config)", classes="cm-label")
                yield Input(placeholder="", id="cm_author")
                yield Label("AUTHOR EMAIL  (blank = git config)", classes="cm-label")
                yield Input(placeholder="", id="cm_email")
            with Horizontal(classes="cm-footer"):
                yield Button("[ COMMIT ]", id="cm_ok",     classes="git-primary")
                yield Button("[ CANCEL ]", id="cm_cancel", classes="git-cancel")

    @on(Button.Pressed, "#cm_ok")
    def do_commit(self) -> None:
        msg = self.query_one("#cm_msg",    Input).value.strip()
        if not msg:
            self.notify("Message required.", severity="error"); return
        author = self.query_one("#cm_author", Input).value.strip()
        email  = self.query_one("#cm_email",  Input).value.strip()
        self.dismiss((msg, author + "|" + email))

    @on(Button.Pressed, "#cm_cancel")
    def cancel(self) -> None: self.dismiss(None)


# ── Branch Modal ──────────────────────────────────────────────────────────────

class BranchModal(ModalScreen[str | None]):
    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("◈  NEW BRANCH", classes="bf-title")
            yield Label("BRANCH NAME *")
            yield Input(placeholder="feature/my-feature", id="br_name")
            yield Label("FROM  (blank = HEAD)")
            yield Input(placeholder="HEAD", id="br_from")
            with Horizontal(classes="bf-footer"):
                yield Button("[ CREATE ]", id="br_ok",     classes="git-branch")
                yield Button("[ CANCEL ]", id="br_cancel", classes="git-cancel")

    @on(Button.Pressed, "#br_ok")
    def ok(self) -> None:
        name = self.query_one("#br_name", Input).value.strip()
        if not name:
            self.notify("Branch name required.", severity="error"); return
        from_ref = self.query_one("#br_from", Input).value.strip() or "HEAD"
        self.dismiss(f"{name}|{from_ref}")

    @on(Button.Pressed, "#br_cancel")
    def cancel(self) -> None: self.dismiss(None)


# ── Tag Modal ─────────────────────────────────────────────────────────────────

class TagModal(ModalScreen[tuple[str, str] | None]):
    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("◈  CREATE TAG", classes="tf-title")
            yield Label("TAG NAME *")
            yield Input(placeholder="v1.0.0", id="tag_name")
            yield Label("MESSAGE  (blank = lightweight tag)")
            yield Input(placeholder="Release v1.0.0", id="tag_msg")
            with Horizontal(classes="tf-footer"):
                yield Button("[ TAG ]",    id="tag_ok",     classes="git-tag")
                yield Button("[ CANCEL ]", id="tag_cancel", classes="git-cancel")

    @on(Button.Pressed, "#tag_ok")
    def ok(self) -> None:
        name = self.query_one("#tag_name", Input).value.strip()
        if not name:
            self.notify("Tag name required.", severity="error"); return
        msg = self.query_one("#tag_msg", Input).value.strip()
        self.dismiss((name, msg))

    @on(Button.Pressed, "#tag_cancel")
    def cancel(self) -> None: self.dismiss(None)


# ── Git Dashboard View ────────────────────────────────────────────────────────

class GitDashboardView(Vertical):
    """
    Full Git Dashboard — top table overview + tabbed detail panel.
    """

    DEFAULT_CSS = GIT_CSS

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._statuses: dict[str, RepoStatus] = {}
        self._selected_name: str | None = None
        self._selected_path: str | None = None

    def compose(self) -> ComposeResult:
        yield Static("◈  GIT MANAGER  ·  repository dashboard", id="gd-header")

        if not GIT_AVAILABLE:
            yield Static(
                "  [bold #ff8040]⚠  gitpython not installed[/]  ·  "
                "run [bold]pip install gitpython[/] to enable full git features",
                id="gd-no-pygit2",
            )

        # Summary stats row
        with Horizontal(id="gd-summary-row"):
            with Vertical(classes="gd-stat"):
                yield Static("", id="gs-total",   classes="gd-stat-val")
                yield Static("REPOS",             classes="gd-stat-lbl")
            with Vertical(classes="gd-stat"):
                yield Static("", id="gs-clean",   classes="gd-stat-val")
                yield Static("CLEAN",             classes="gd-stat-lbl")
            with Vertical(classes="gd-stat"):
                yield Static("", id="gs-dirty",   classes="gd-stat-val")
                yield Static("DIRTY",             classes="gd-stat-lbl")
            with Vertical(classes="gd-stat"):
                yield Static("", id="gs-norepo",  classes="gd-stat-val")
                yield Static("NO GIT",            classes="gd-stat-lbl")
            with Vertical(classes="gd-stat"):
                yield Static("", id="gs-staged",  classes="gd-stat-val")
                yield Static("STAGED",            classes="gd-stat-lbl")

        # Toolbar
        with Horizontal(id="gd-toolbar"):
            yield Button("⟳ REFRESH",    id="gd_refresh")
            yield Button("⊕ GIT INIT",   id="gd_init")
            yield Button("+ STAGE ALL",  id="gd_stage")
            yield Button("✔ COMMIT",     id="gd_commit")
            yield Button("⌥ BRANCH",     id="gd_branch")
            yield Button("◷ TAG",        id="gd_tag")
            yield Button("≡ STASH",      id="gd_stash")
            yield Button("↑ STASH POP",  id="gd_stash_pop")
            yield Button("↺ DISCARD",    id="gd_discard",   classes="tb-danger")

        # Main table
        with Vertical(id="gd-table-wrap"):
            yield DataTable(id="gd-projects-table", cursor_type="row")

            # Detail pane — tabbed
            with Container(id="gd-detail-pane"):
                with TabbedContent(id="gd-tabs"):
                    with TabPane("STATUS",   id="tab-status"):
                        yield Static(
                            "[dim]select a project above[/]",
                            id="gd-status-detail",
                        )
                    with TabPane("LOG",      id="tab-log"):
                        yield DataTable(id="commit-table", cursor_type="row")
                    with TabPane("BRANCHES", id="tab-branches"):
                        yield DataTable(id="branch-table", cursor_type="row")
                    with TabPane("DIFF",     id="tab-diff"):
                        yield RichLog(id="diff-log", highlight=True, markup=True)

    def on_mount(self) -> None:
        # Build table columns
        dt = self.query_one("#gd-projects-table", DataTable)
        dt.add_columns(
            "PROJECT", "BRANCH", "STATUS",
            "STAGED", "MODIFIED", "UNTRACKED",
            "LAST COMMIT", "AUTHOR", "TIME", "REMOTE",
        )

        commit_dt = self.query_one("#commit-table", DataTable)
        commit_dt.add_columns("HASH", "MESSAGE", "AUTHOR", "TIME")

        branch_dt = self.query_one("#branch-table", DataTable)
        branch_dt.add_columns("BRANCH", "HEAD", "UPSTREAM", "↑", "↓", "LAST COMMIT")

        self._load_all()

    def _load_all(self) -> None:
        projects = _all_project_paths()
        self._statuses = {}
        for name, path in projects:
            self._statuses[name] = repo_status(path)
        self._render_table()
        self._render_stats()

    def _render_stats(self) -> None:
        total   = len(self._statuses)
        clean   = sum(1 for s in self._statuses.values() if s.is_repo and s.is_clean)
        dirty   = sum(1 for s in self._statuses.values() if s.is_repo and not s.is_clean)
        norepo  = sum(1 for s in self._statuses.values() if not s.is_repo)
        staged  = sum(len(s.staged) for s in self._statuses.values())

        try:
            self.query_one("#gs-total",  Static).update(str(total))
            self.query_one("#gs-clean",  Static).update(str(clean))
            self.query_one("#gs-dirty",  Static).update(str(dirty))
            self.query_one("#gs-norepo", Static).update(str(norepo))
            self.query_one("#gs-staged", Static).update(str(staged))
        except Exception:
            pass

    def _render_table(self) -> None:
        dt = self.query_one("#gd-projects-table", DataTable)
        dt.clear()
        for name, st in self._statuses.items():
            color = _sc(st.status_label)
            dt.add_row(
                Text(name, style="bold #a0ffb0"),
                Text(st.branch, style="#2a9060" if st.is_repo else "#1a5030"),
                Text(st.status_label, style=color),
                Text(str(len(st.staged)),    style="#00ff88" if st.staged    else "#1a5030"),
                Text(str(len(st.unstaged)),  style="#ffcc00" if st.unstaged  else "#1a5030"),
                Text(str(len(st.untracked)), style="#ff8040" if st.untracked else "#1a5030"),
                Text(st.last_commit_hash + " " + st.last_commit_msg[:32],
                     style="#4a6a58") if st.last_commit_hash else Text("—", style="#1a5030"),
                Text(st.last_commit_author[:16], style="#2a6040"),
                Text(st.last_commit_time[:16],   style="#1a4030"),
                Text(", ".join(st.remotes) if st.remotes else "—", style="#1a5030"),
                key=name,
            )

    # ── Row selection ─────────────────────────────────────────────────────
    @on(DataTable.RowHighlighted, "#gd-projects-table")
    def row_selected(self, e: DataTable.RowHighlighted) -> None:
        if e.row_key and e.row_key.value:
            name = str(e.row_key.value)
            self._selected_name = name
            st = self._statuses.get(name)
            if st:
                self._selected_path = st.path
                self._render_status_detail(st)
                self._render_commit_log(st.path)
                self._render_branches(st.path)
                self._render_diff(st)

    def _render_status_detail(self, st: RepoStatus) -> None:
        color = _sc(st.status_label)
        lines: list[str] = []

        if not st.is_repo:
            lines.append(f"[dim]  {st.path}[/]")
            lines.append(f"  [bold #ff4040]✕ not a git repository[/]")
            lines.append("")
            lines.append("  run [bold]shevam git init <project>[/] to initialise")
        else:
            a_str = (f"[#00ff88]↑{st.ahead}[/]" if st.ahead else "") + \
                    ("  " if st.ahead and st.behind else "") + \
                    (f"[#ff4040]↓{st.behind}[/]" if st.behind else "")
            lines.append(
                f"  [bold #00ff88]{st.branch}[/]"
                + (f"  →  [dim]{st.upstream}[/]" if st.upstream else "")
                + (f"  {a_str}" if (st.ahead or st.behind) else "")
                + f"  [{color}]{st.status_label}[/{color}]"
                + (f"  [dim]tag:{st.tag}[/]" if st.tag else "")
            )
            lines.append(f"  [dim]{st.path}[/]")
            lines.append("")

            if st.last_commit_hash:
                lines.append(
                    f"  [#1a5030]LAST COMMIT[/]  [#4a9060]{st.last_commit_hash}[/]"
                    f"  {st.last_commit_msg}"
                )
                lines.append(
                    f"  [#1a5030]BY[/]  {st.last_commit_author}"
                    f"   [#1a5030]AT[/]  {st.last_commit_time}"
                )
                lines.append("")

            if st.staged:
                lines.append(f"  [bold #00ff88]STAGED  ({len(st.staged)})[/]")
                for f in st.staged[:10]:
                    lines.append(f"    [#00ff88]+[/] {f}")
                if len(st.staged) > 10:
                    lines.append(f"    [dim]… {len(st.staged)-10} more[/]")
                lines.append("")

            if st.unstaged:
                lines.append(f"  [bold #ffcc00]MODIFIED  ({len(st.unstaged)})[/]")
                for f in st.unstaged[:10]:
                    lines.append(f"    [#ffcc00]~[/] {f}")
                if len(st.unstaged) > 10:
                    lines.append(f"    [dim]… {len(st.unstaged)-10} more[/]")
                lines.append("")

            if st.untracked:
                lines.append(f"  [bold #ff8040]UNTRACKED  ({len(st.untracked)})[/]")
                for f in st.untracked[:10]:
                    lines.append(f"    [#ff8040]?[/] {f}")
                if len(st.untracked) > 10:
                    lines.append(f"    [dim]… {len(st.untracked)-10} more[/]")
                lines.append("")

            if st.is_clean:
                lines.append("  [#00ff88]●  working tree clean[/]")

            if st.remotes:
                lines.append(f"  [#1a5030]REMOTES[/]  {', '.join(st.remotes)}")

            if st.error:
                lines.append(f"  [#ff4040]error: {st.error}[/]")

        try:
            self.query_one("#gd-status-detail", Static).update("\n".join(lines))
        except Exception:
            pass

    def _render_commit_log(self, path: str) -> None:
        dt = self.query_one("#commit-table", DataTable)
        dt.clear()
        if not path:
            return
        for c in commit_log(path, 30):
            dt.add_row(
                Text(c.short_hash, style="#4a9060"),
                Text(c.message[:60], style="#a0ffb0"),
                Text(c.author[:20],  style="#2a6040"),
                Text(c.time,         style="#1a4030"),
                key=c.hash,
            )

    def _render_branches(self, path: str) -> None:
        dt = self.query_one("#branch-table", DataTable)
        dt.clear()
        if not path:
            return
        for b in list_branches(path):
            head_mark = Text("◈ HEAD", style="#00ff88") if b.is_head else Text("", style="")
            dt.add_row(
                Text(b.name, style="bold #a0ffb0" if b.is_head else "#4a9060"),
                head_mark,
                Text(b.upstream or "—", style="#1a5030"),
                Text(str(b.ahead)  if b.ahead  else "—", style="#00ff88"),
                Text(str(b.behind) if b.behind else "—", style="#ff4040"),
                Text(b.last_commit[:40], style="#2a6040"),
                key=b.name,
            )

    def _render_diff(self, st: RepoStatus) -> None:
        log = self.query_one("#diff-log", RichLog)
        log.clear()
        if not st.is_repo or not st.path:
            return
        stats = diff_stat(st.path)
        if not stats:
            log.write("[dim]  no staged diff[/dim]")
            return
        log.write(f"[bold #00ff88]  staged diff  ·  {len(stats)} file(s)[/bold #00ff88]")
        log.write("")
        status_colors = {"A": "#00ff88", "M": "#ffcc00", "D": "#ff4040", "R": "#00ccff"}
        for d in stats:
            sc = status_colors.get(d.status, "#a0ffb0")
            ins = f"[#00ff88]+{d.insertions}[/]" if d.insertions else ""
            dls = f"[#ff4040]-{d.deletions}[/]"  if d.deletions  else ""
            log.write(f"  [{sc}]{d.status}[/{sc}]  {d.path}  {ins}  {dls}")

    # ── Toolbar actions ───────────────────────────────────────────────────
    @on(Button.Pressed, "#gd_refresh")
    def do_refresh(self) -> None:
        self._load_all()
        self.notify("Refreshed.", severity="information")

    @on(Button.Pressed, "#gd_init")
    def do_init(self) -> None:
        if not self._selected_path:
            self.notify("Select a project first.", severity="warning"); return
        ok, msg = git_init(self._selected_path)
        if ok:
            self.notify(msg, severity="information")
            self._load_all()
        else:
            self.notify(msg, severity="error")

    @on(Button.Pressed, "#gd_stage")
    def do_stage(self) -> None:
        if not self._selected_path:
            self.notify("Select a project first.", severity="warning"); return
        ok, msg = git_stage(self._selected_path)
        if ok:
            self.notify(msg, severity="information")
            self._load_all()
        else:
            self.notify(msg, severity="error")

    @on(Button.Pressed, "#gd_commit")
    def do_commit(self) -> None:
        if not self._selected_path:
            self.notify("Select a project first.", severity="warning"); return
        st = self._statuses.get(self._selected_name or "", None)
        staged = st.staged if st else []

        def handle(result: tuple[str, str] | None) -> None:
            if not result: return
            msg, meta = result
            parts        = meta.split("|", 1)
            author_name  = parts[0]
            author_email = parts[1] if len(parts) > 1 else ""
            ok, out = git_commit(self._selected_path, msg, author_name, author_email)
            if ok:
                self.notify(out, severity="information")
                self._load_all()
            else:
                self.notify(out, severity="error")

        self.app.push_screen(CommitModal(self._selected_path, staged), handle)

    @on(Button.Pressed, "#gd_branch")
    def do_branch(self) -> None:
        if not self._selected_path:
            self.notify("Select a project first.", severity="warning"); return

        def handle(result: str | None) -> None:
            if not result: return
            parts    = result.split("|", 1)
            name     = parts[0]
            from_ref = parts[1] if len(parts) > 1 else "HEAD"
            ok, msg  = git_branch_create(self._selected_path, name, from_ref)
            if ok:
                self.notify(msg, severity="information")
                self._load_all()
            else:
                self.notify(msg, severity="error")

        self.app.push_screen(BranchModal(), handle)

    @on(Button.Pressed, "#gd_tag")
    def do_tag(self) -> None:
        if not self._selected_path:
            self.notify("Select a project first.", severity="warning"); return

        def handle(result: tuple[str, str] | None) -> None:
            if not result: return
            name, msg = result
            ok, out   = git_tag(self._selected_path, name, msg)
            if ok:
                self.notify(out, severity="information")
                self._load_all()
            else:
                self.notify(out, severity="error")

        self.app.push_screen(TagModal(), handle)

    @on(Button.Pressed, "#gd_stash")
    def do_stash(self) -> None:
        if not self._selected_path:
            self.notify("Select a project first.", severity="warning"); return
        ok, msg = git_stash(self._selected_path)
        if ok:
            self.notify(msg, severity="information")
            self._load_all()
        else:
            self.notify(msg, severity="error")

    @on(Button.Pressed, "#gd_stash_pop")
    def do_stash_pop(self) -> None:
        if not self._selected_path:
            self.notify("Select a project first.", severity="warning"); return
        ok, msg = git_stash_pop(self._selected_path)
        if ok:
            self.notify(msg, severity="information")
            self._load_all()
        else:
            self.notify(msg, severity="error")

    @on(Button.Pressed, "#gd_discard")
    def do_discard(self) -> None:
        if not self._selected_path:
            self.notify("Select a project first.", severity="warning"); return

        def confirmed(yes: bool) -> None:
            if not yes: return
            ok, msg = git_discard(self._selected_path)
            if ok:
                self.notify(msg, severity="warning")
                self._load_all()
            else:
                self.notify(msg, severity="error")

        from textual.screen import ModalScreen
        from textual.containers import Container
        from textual.widgets import Label

        class QuickConfirm(ModalScreen):
            def compose(self_inner):
                with Container(classes="confirm-box"):
                    yield Label(f"⚠  DISCARD all changes in '{self._selected_name}'?",
                                classes="confirm-label")
                    with Horizontal(classes="confirm-row"):
                        yield Button("[ DISCARD ]", id="c_yes", classes="git-danger")
                        yield Button("[ CANCEL ]",  id="c_no",  classes="git-cancel")

            DEFAULT_CSS = """
            QuickConfirm { align: center middle; background: rgba(2,4,8,0.88); }
            QuickConfirm .confirm-box {
                width: 58; height: auto; border: solid #ff4040;
                background: #0a0404; padding: 1 2;
            }
            QuickConfirm .confirm-label {
                width: 100%; text-align: center; color: #ff8080; margin-bottom: 1;
            }
            QuickConfirm .confirm-row { height: auto; align: center middle; }
            QuickConfirm Button { margin: 0 1; }
            """

            @on(Button.Pressed, "#c_yes")
            def yes(self_inner, _): self_inner.dismiss(True)
            @on(Button.Pressed, "#c_no")
            def no(self_inner, _):  self_inner.dismiss(False)

        self.app.push_screen(QuickConfirm(), confirmed)
