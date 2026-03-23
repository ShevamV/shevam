"""
plugins_builtin/git_info/view.py — Enhanced Git Dashboard TUI view.
Full git dashboard with activity heatmap, commit graph, branch topology.
"""
from __future__ import annotations

import os
import subprocess
from datetime import datetime, timedelta
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical, ScrollableContainer
from textual.screen import ModalScreen
from textual.widgets import (
    Button, DataTable, Input, Label,
    RichLog, Select, Static, TabbedContent, TabPane,
)
from textual import on
from rich.text import Text

from .git_core import (
    RepoStatus, FileChange,
    repo_status, commit_log, list_branches,
    staged_diff_stat, unstaged_diff_stat,
    git_stash_list, git_tag_list,
    git_init, git_stage, git_unstage, git_commit,
    git_branch_create, git_checkout, git_merge,
    git_stash, git_stash_pop, git_tag_create,
    git_revert, git_reset, git_discard,
)

GIT_CSS = """
#gv-header {
    height: 3; background: #020408; border-bottom: solid #0a2518;
    padding: 0 2; content-align: left middle;
    color: #00ff88; text-style: bold;
}
#gv-stats {
    height: 4; background: #020408; border-bottom: solid #041a0c; padding: 0 2;
}
.gv-stat {
    width: 1fr; height: 100%; border-right: solid #041a0c;
    padding: 0 2; content-align: left middle;
}
.gv-stat-val { color: #00ff88; text-style: bold; }
.gv-stat-lbl { color: #1a5030; }
#gv-toolbar {
    height: 5; background: #020408; border-bottom: solid #041a0c;
    padding: 0 1; align: left middle; overflow-x: auto;
}
#gv-toolbar Button {
    height: 3; background: #030d07; border: solid #0a3020;
    color: #40c070; margin: 0 1; width: auto; min-width: 12;
}
#gv-toolbar Button:hover    { color: #00ff88; border: solid #00ff88; background: #041a0c; }
#gv-toolbar .tb-danger:hover{ color: #ff4040; border: solid #ff4040; }
#gv-toolbar .tb-warn:hover  { color: #ffcc00; border: solid #ffcc00; }
#gv-toolbar .tb-info { color: #00ffff; border: solid #008080; }
#gv-toolbar .tb-info:hover { color: #80ffff; border: solid #00ffff; }
#gv-toolbar .tb-ext { color: #bb88ff; border: solid #442266; }
#gv-toolbar .tb-ext:hover { color: #ddccff; border: solid #bb88ff; }

/* Main split layout */
#gv-main-split { height: 1fr; }
#gv-left-panel { width: 50%; border-right: solid #0a2518; }
#gv-right-panel { width: 50%; }

#gv-projects { height: 1fr; margin: 0; }
#gv-activity { height: 6; background: #020a05; border-top: solid #0a2518; padding: 0 1; }
#gv-activity-title { height: 1; color: #1a5030; padding: 0 1; }

#gv-detail   { height: 100%; background: #020a05; }
TabbedContent { background: #020a05; height: 100%; }
TabPane       { background: #020a05; padding: 1 2; }
Tab           { color: #1a5030; }
Tab.-active   { color: #00ff88; }
ContentTabs   { background: #020a05; border-bottom: solid #041a0c; }
#gv-commit-table { height: 1fr; }
#gv-branch-table { height: 1fr; }
#gv-diff-log  { height: 1fr; background: #020408; }
#gv-stash-log { height: 1fr; background: #020408; }
#gv-tag-log   { height: 1fr; background: #020408; }
#gv-graph-log { height: 1fr; background: #020408; }

GitConfirmModal Container {
    width: 60; height: auto; border: solid #ff4040;
    background: #0a0404; padding: 1 2;
}
GitConfirmModal Label {
    width: 100%; text-align: center; color: #ff8080; margin: 0 0 1 0;
}
GitConfirmModal Horizontal { height: auto; align: center middle; }
GitConfirmModal Button { margin: 0 1; }

GitCommitModal Vertical,
GitBranchModal Vertical,
GitTagModal    Vertical,
GitInputModal  Vertical {
    width: 66; height: auto; max-height: 90%;
    border: solid #00ff88; background: #020a05;
}
.gm-title {
    color: #00ff88; text-style: bold; border-bottom: solid #0a3020;
    padding: 1 2; height: 3; content-align: left middle;
}
.gm-scroll { height: auto; max-height: 55vh; padding: 1 2; }
.gm-label  { color: #1a5030; height: 1; margin: 1 0; }
.gm-staged {
    background: #030d07; border: solid #0a3020;
    height: auto; max-height: 8; padding: 0 1; overflow-y: auto;
}
.gm-footer { height: 3; align: right middle; padding: 0 2; }
.gm-input  { background: #030d07; border: solid #0a3020; color: #a0ffb0; }
.gm-input:focus { border: solid #00ff88; color: #00ff88; }
.gm-select { background: #030d07; border: solid #0a3020; color: #a0ffb0; }
.gm-select:focus { border: solid #00ff88; }
Button.gm-ok     { background: #041a0c; border: solid #00ff88; color: #00ff88; }
Button.gm-cancel { background: #030d07; border: solid #0a3020; color: #2a8050; }
Button.gm-danger { background: #0a0404; border: solid #ff4040; color: #ff4040; }
Button.gm-warn   { background: #0a0800; border: solid #ffcc00; color: #ffcc00; }
"""


def _status_color(label: str) -> str:
    if "clean"    in label: return "#00ff88"
    if "not a repo" in label: return "#1a5030"
    if "error"    in label: return "#ff4040"
    if "no path"  in label: return "#503020"
    return "#ffcc00"


def _all_projects() -> list[tuple[str, str]]:
    try:
        from shevam.db import Database
        return [(p["name"], p.get("path", "")) for p in Database.get().all_projects()]
    except Exception:
        return []


def _build_activity_heatmap(commits: list, days: int = 28) -> str:
    """Build a compact activity heatmap from recent commits (2 rows x N cols)."""
    counts: dict[str, int] = {}
    for c in commits:
        try:
            day = c.date[:10]
            counts[day] = counts.get(day, 0) + 1
        except Exception:
            pass

    blocks = ["·", "▁", "▂", "▃", "▄", "▅", "▆", "█"]
    cells: list[str] = []
    today = datetime.now().date()
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        n = counts.get(d, 0)
        idx = min(len(blocks) - 1, n * 2) if n else 0
        if n == 0:
            cells.append(f"[#0a2010]{blocks[0]}[/]")
        elif n < 3:
            cells.append(f"[#1a5030]{blocks[idx]}[/]")
        elif n < 6:
            cells.append(f"[#2a8050]{blocks[idx]}[/]")
        else:
            cells.append(f"[#00ff88]{blocks[idx]}[/]")
    return "".join(cells)


def _build_branch_graph(branches) -> list[str]:
    """Build a simple ASCII branch topology visualization."""
    lines = []
    for b in branches[:12]:
        head_mark = "●" if b.is_head else "○"
        color = "#00ff88" if b.is_head else "#2a6040"
        ab = ""
        if b.ahead:  ab += f" [#00ff88]↑{b.ahead}[/]"
        if b.behind: ab += f" [#ff4040]↓{b.behind}[/]"
        up = f" [#1a5030]→ {b.upstream}[/]" if b.upstream else ""
        lines.append(
            f"  [{color}]{head_mark} {b.name}[/]{up}{ab}"
            f"  [dim]{b.last_msg[:35]}[/]"
        )
    return lines


# ─── Modals ───────────────────────────────────────────────────────────────────

class GitConfirmModal(ModalScreen):
    DEFAULT_CSS = GIT_CSS
    def __init__(self, msg: str) -> None:
        super().__init__(); self._msg = msg
    def compose(self) -> ComposeResult:
        with Container():
            yield Label(f"⚠  {self._msg}")
            with Horizontal():
                yield Button("[ CONFIRM ]", id="c_yes", classes="gm-danger")
                yield Button("[ CANCEL ]",  id="c_no",  classes="gm-cancel")
    @on(Button.Pressed, "#c_yes")
    def yes(self, _): self.dismiss(True)
    @on(Button.Pressed, "#c_no")
    def no(self, _):  self.dismiss(False)


class GitCommitModal(ModalScreen):
    DEFAULT_CSS = GIT_CSS
    def __init__(self, staged: list) -> None:
        super().__init__(); self._staged = staged
    def compose(self) -> ComposeResult:
        txt = "\n".join(f"  {fc.label:<10} {fc.path}" for fc in self._staged) \
              or "  (no staged files)"
        with Vertical():
            yield Label("◈  COMMIT", classes="gm-title")
            with ScrollableContainer(classes="gm-scroll"):
                yield Label("STAGED", classes="gm-label")
                yield Static(txt, classes="gm-staged")
                yield Label("MESSAGE *", classes="gm-label")
                yield Input(placeholder="feat: describe your change",
                            id="cm_msg", classes="gm-input")
                yield Label("AUTHOR NAME  (blank → git config)", classes="gm-label")
                yield Input(placeholder="", id="cm_author", classes="gm-input")
                yield Label("AUTHOR EMAIL  (blank → git config)", classes="gm-label")
                yield Input(placeholder="", id="cm_email",  classes="gm-input")
            with Horizontal(classes="gm-footer"):
                yield Button("[ COMMIT ]", id="cm_ok",     classes="gm-ok")
                yield Button("[ CANCEL ]", id="cm_cancel", classes="gm-cancel")
    @on(Button.Pressed, "#cm_ok")
    def ok(self, _):
        msg = self.query_one("#cm_msg", Input).value.strip()
        if not msg: self.notify("Message required.", severity="error"); return
        self.dismiss({"msg": msg,
                      "author": self.query_one("#cm_author", Input).value.strip(),
                      "email":  self.query_one("#cm_email",  Input).value.strip()})
    @on(Button.Pressed, "#cm_cancel")
    def cancel(self, _): self.dismiss(None)


class GitBranchModal(ModalScreen):
    DEFAULT_CSS = GIT_CSS
    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("◈  BRANCH", classes="gm-title")
            with ScrollableContainer(classes="gm-scroll"):
                yield Label("ACTION", classes="gm-label")
                yield Select([("Create new branch","create"),
                              ("Switch to branch", "switch"),
                              ("Merge into current","merge")],
                             value="create", id="br_action", classes="gm-select")
                yield Label("BRANCH NAME *", classes="gm-label")
                yield Input(placeholder="feature/my-feature",
                            id="br_name", classes="gm-input")
                yield Label("FROM  (create only, blank = HEAD)", classes="gm-label")
                yield Input(placeholder="HEAD", id="br_from", classes="gm-input")
            with Horizontal(classes="gm-footer"):
                yield Button("[ OK ]",     id="br_ok",     classes="gm-ok")
                yield Button("[ CANCEL ]", id="br_cancel", classes="gm-cancel")
    @on(Button.Pressed, "#br_ok")
    def ok(self, _):
        name = self.query_one("#br_name", Input).value.strip()
        if not name: self.notify("Branch name required.", severity="error"); return
        self.dismiss({"action": str(self.query_one("#br_action", Select).value),
                      "name":   name,
                      "from":   self.query_one("#br_from", Input).value.strip() or "HEAD"})
    @on(Button.Pressed, "#br_cancel")
    def cancel(self, _): self.dismiss(None)


class GitTagModal(ModalScreen):
    DEFAULT_CSS = GIT_CSS
    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("◈  TAG", classes="gm-title")
            with ScrollableContainer(classes="gm-scroll"):
                yield Label("TAG NAME *", classes="gm-label")
                yield Input(placeholder="v1.0.0", id="tag_name", classes="gm-input")
                yield Label("MESSAGE  (blank = lightweight)", classes="gm-label")
                yield Input(placeholder="Release v1.0.0",
                            id="tag_msg", classes="gm-input")
            with Horizontal(classes="gm-footer"):
                yield Button("[ CREATE TAG ]", id="tag_ok",     classes="gm-warn")
                yield Button("[ CANCEL ]",     id="tag_cancel", classes="gm-cancel")
    @on(Button.Pressed, "#tag_ok")
    def ok(self, _):
        name = self.query_one("#tag_name", Input).value.strip()
        if not name: self.notify("Tag name required.", severity="error"); return
        self.dismiss({"name": name,
                      "msg":  self.query_one("#tag_msg", Input).value.strip()})
    @on(Button.Pressed, "#tag_cancel")
    def cancel(self, _): self.dismiss(None)


class GitInputModal(ModalScreen):
    DEFAULT_CSS = GIT_CSS
    def __init__(self, title: str, label: str, placeholder: str = "") -> None:
        super().__init__()
        self._title = title; self._label = label; self._ph = placeholder
    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label(f"◈  {self._title}", classes="gm-title")
            with ScrollableContainer(classes="gm-scroll"):
                yield Label(self._label, classes="gm-label")
                yield Input(placeholder=self._ph, id="gi_val", classes="gm-input")
            with Horizontal(classes="gm-footer"):
                yield Button("[ OK ]",     id="gi_ok",     classes="gm-ok")
                yield Button("[ CANCEL ]", id="gi_cancel", classes="gm-cancel")
    @on(Button.Pressed, "#gi_ok")
    def ok(self, _):
        val = self.query_one("#gi_val", Input).value.strip()
        self.dismiss(val or None)
    @on(Button.Pressed, "#gi_cancel")
    def cancel(self, _): self.dismiss(None)


# ─── Main View ────────────────────────────────────────────────────────────────

class GitInfoView(Vertical):
    DEFAULT_CSS = GIT_CSS

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._statuses: dict[str, RepoStatus] = {}
        self._sel_name: str | None = None
        self._sel_path: str | None = None
        self._sel_st:   RepoStatus | None = None

    def compose(self) -> ComposeResult:
        # ── Header ──
        yield Static("◈  GIT DASHBOARD  ·  repository control center", id="gv-header")

        # ── Toolbar ──
        with Horizontal(id="gv-toolbar"):
            yield Button("⟳ REFRESH",    id="gv_refresh")
            yield Button("⊕ INIT",       id="gv_init")
            yield Button("+ STAGE ALL",  id="gv_stage")
            yield Button("− UNSTAGE",    id="gv_unstage")
            yield Button("✔ COMMIT",     id="gv_commit")
            yield Button("⌥ BRANCH",    id="gv_branch")
            yield Button("◷ TAG",       id="gv_tag")
            yield Button("≡ STASH",     id="gv_stash")
            yield Button("↑ POP",       id="gv_stash_pop")
            yield Button("↺ REVERT",    id="gv_revert",  classes="tb-warn")
            yield Button("⇤ RESET",     id="gv_reset",   classes="tb-warn")
            yield Button("✕ DISCARD",   id="gv_discard", classes="tb-danger")
            yield Button("📁 EXPLORER",  id="gv_explorer", classes="tb-ext")
            yield Button("⌨ TERMINAL",  id="gv_terminal", classes="tb-ext")

        # ── Global stats bar ──
        with Horizontal(id="gv-stats"):
            for id_, lbl in [
                ("gvs-total",  "REPOS"),
                ("gvs-clean",  "CLEAN"),
                ("gvs-dirty",  "DIRTY"),
                ("gvs-norepo", "NO GIT"),
                ("gvs-staged", "STAGED"),
                ("gvs-commits","COMMITS (sel)"),
                ("gvs-branch", "BRANCH (sel)"),
            ]:
                with Vertical(classes="gv-stat"):
                    yield Static("", id=id_, classes="gv-stat-val")
                    yield Static(lbl, classes="gv-stat-lbl")

        # ── Main split: project list (left) + detail tabs (right) ──
        with Horizontal(id="gv-main-split"):
            with Vertical(id="gv-left-panel"):
                yield DataTable(id="gv-projects", cursor_type="row")
                # Activity heatmap strip
                yield Static("─── ACTIVITY  (28d)", id="gv-activity-title")
                yield Static("[dim]select a project to view activity[/]", id="gv-activity")

            with Container(id="gv-detail"):
                with TabbedContent(id="gv-tabs"):
                    with TabPane("STATUS",   id="tp-status"):
                        yield ScrollableContainer(
                            Static("[dim]select a project[/]", id="gv-status-body")
                        )
                    with TabPane("GRAPH",    id="tp-graph"):
                        yield RichLog(id="gv-graph-log",  highlight=True, markup=True)
                    with TabPane("LOG",      id="tp-log"):
                        yield DataTable(id="gv-commit-table", cursor_type="row")
                    with TabPane("BRANCHES", id="tp-branches"):
                        yield RichLog(id="gv-branch-log", highlight=True, markup=True)
                    with TabPane("DIFF",     id="tp-diff"):
                        yield RichLog(id="gv-diff-log",  highlight=True, markup=True)
                    with TabPane("STASH",    id="tp-stash"):
                        yield RichLog(id="gv-stash-log", highlight=True, markup=True)
                    with TabPane("TAGS",     id="tp-tags"):
                        yield RichLog(id="gv-tag-log",   highlight=True, markup=True)

    def on_mount(self) -> None:
        self.query_one("#gv-projects", DataTable).add_columns(
            "PROJECT","BRANCH","STATUS","S","M","?","!",
            "LAST COMMIT","DATE","TAG",
        )
        self.query_one("#gv-commit-table", DataTable).add_columns(
            "HASH","MESSAGE","AUTHOR","DATE","REFS",
        )
        self._load_all()

    # ── Data ──────────────────────────────────────────────────────────────

    def _load_all(self) -> None:
        self._statuses = {}
        for name, path in _all_projects():
            self._statuses[name] = repo_status(path)
        self._render_table(); self._render_stats()

    def _render_stats(self) -> None:
        sv = list(self._statuses.values())
        sel_commits = "—"
        sel_branch  = "—"
        if self._sel_st and self._sel_st.is_repo:
            sel_branch  = self._sel_st.branch
            logs = commit_log(self._sel_path or "", 999)
            sel_commits = str(len(logs))

        vals = {
            "gvs-total":   str(len(sv)),
            "gvs-clean":   str(sum(1 for s in sv if s.is_repo and s.is_clean)),
            "gvs-dirty":   str(sum(1 for s in sv if s.is_repo and not s.is_clean)),
            "gvs-norepo":  str(sum(1 for s in sv if not s.is_repo)),
            "gvs-staged":  str(sum(len(s.staged) for s in sv)),
            "gvs-commits": sel_commits,
            "gvs-branch":  sel_branch,
        }
        for id_, val in vals.items():
            try: self.query_one(f"#{id_}", Static).update(val)
            except Exception: pass

    def _render_table(self) -> None:
        dt = self.query_one("#gv-projects", DataTable)
        dt.clear()
        self._project_names: list[str] = []
        for name, st in self._statuses.items():
            color = _status_color(st.status_label)
            lc = st.last_commit
            self._project_names.append(name)
            dt.add_row(
                Text(name, style="bold #a0ffb0"),
                Text(st.branch, style="#2a9060" if st.is_repo else "#1a5030"),
                Text(st.status_label, style=color),
                Text(str(len(st.staged)),    style="#00ff88" if st.staged    else "#1a4028"),
                Text(str(len(st.unstaged)),  style="#ffcc00" if st.unstaged  else "#1a4028"),
                Text(str(len(st.untracked)), style="#ff8040" if st.untracked else "#1a4028"),
                Text(str(len(st.conflicts)), style="#ff4040" if st.conflicts else "#1a4028"),
                Text(f"{lc.short} {lc.msg[:28]}", style="#4a6a58") if lc else Text("—", style="#1a5030"),
                Text(lc.date[:10] if lc else "—", style="#1a4030"),
                Text(st.nearest_tag or "—", style="#505030"),
            )

    # ── Row selection ─────────────────────────────────────────────────────

    @on(DataTable.RowHighlighted, "#gv-projects")
    def row_sel(self, e: DataTable.RowHighlighted) -> None:
        names = getattr(self, "_project_names", [])
        idx = e.cursor_row
        if idx < 0 or idx >= len(names): return
        name = names[idx]
        self._sel_name = name
        st = self._statuses.get(name)
        if not st: return
        self._sel_st = st; self._sel_path = st.path
        self._render_status(st)
        self._render_graph(st.path)
        self._render_log(st.path)
        self._render_branches_rich(st.path)
        self._render_diff(st)
        self._render_stash(st.path)
        self._render_tags(st.path)
        self._render_activity(st.path)
        self._render_stats()

    # ── Tab renderers ─────────────────────────────────────────────────────

    def _render_status(self, st: RepoStatus) -> None:
        lines: list[str] = []
        if not st.is_repo:
            lines += [f"  [dim]{st.path}[/]",
                      "  [bold #ff4040]✕  not a git repository[/]", "",
                      "  press [bold]⊕ INIT[/] to initialise"]
        else:
            c  = _status_color(st.status_label)
            ab = ""
            if st.upstream:
                p = []
                if st.ahead:  p.append(f"[#00ff88]↑{st.ahead}[/]")
                if st.behind: p.append(f"[#ff4040]↓{st.behind}[/]")
                ab = "  " + " ".join(p) if p else ""
            lines.append(
                f"  [bold #00ff88]{st.branch}[/]"
                + (f"  [dim]→ {st.upstream}[/]{ab}" if st.upstream else "")
                + f"  [{c}]{st.status_label}[/{c}]"
                + (f"  [dim]tag:{st.nearest_tag}[/]" if st.nearest_tag else "")
            )
            lines.append(f"  [dim]{st.path}[/]")
            if st.remotes:
                lines.append(f"  [#1a5030]remotes:[/]  {', '.join(st.remotes)}")
            if st.stash_count:
                lines.append(f"  [#1a5030]stash:[/]  {st.stash_count} stash(es)")
            lines.append("")
            lc = st.last_commit
            if lc:
                lines += [
                    f"  [#1a5030]LAST COMMIT[/]  [#4a9060]{lc.short}[/]  {lc.msg}",
                    f"  [#1a5030]BY[/]  {lc.author}  [#1a5030]·[/]  {lc.date}",
                    (f"  [#1a5030]REFS[/]  [dim]{lc.refs}[/]" if lc.refs else ""),
                    "",
                ]

            def _sec(items, title, color, icon):
                if not items: return
                lines.append(f"  [bold {color}]{icon}  {title}  ({len(items)})[/]")
                for fc in items[:15]:
                    lines.append(f"    [{color}]{fc.label:<10}[/{color}] {fc.path}")
                if len(items) > 15: lines.append(f"    [dim]… {len(items)-15} more[/]")
                lines.append("")

            _sec(st.staged,    "STAGED",    "#00ff88", "+")
            _sec(st.unstaged,  "MODIFIED",  "#ffcc00", "~")
            _sec(st.untracked, "UNTRACKED", "#ff8040", "?")
            _sec(st.conflicts, "CONFLICTS", "#ff4040", "!")
            if st.is_clean: lines.append("  [#00ff88]●  working tree clean[/]")
            if st.error: lines.append(f"\n  [#ff4040]error: {st.error}[/]")

        try: self.query_one("#gv-status-body", Static).update("\n".join(lines))
        except Exception: pass

    def _render_graph(self, path: str) -> None:
        """Render pseudo commit graph in the GRAPH tab."""
        log = self.query_one("#gv-graph-log", RichLog); log.clear()
        if not path: log.write("[dim]  no repository[/dim]"); return

        commits = commit_log(path, 30)
        if not commits:
            log.write("[dim]  no commits[/dim]"); return

        branches = list_branches(path)
        branch_names = [b.name for b in branches]

        log.write(f"[bold #00ff88]  COMMIT GRAPH  ({len(commits)} commits)[/bold #00ff88]\n")

        # Draw a simplified linear graph with branch markers
        for i, c in enumerate(commits):
            connector = "│" if i < len(commits) - 1 else "╵"
            node = "●" if i == 0 else "○"
            node_color = "#00ff88" if i == 0 else "#2a6040"

            # Check if commit refs match branch names
            ref_badges = ""
            if c.refs:
                for ref_part in c.refs.split(", "):
                    ref_part = ref_part.strip()
                    if "HEAD" in ref_part:
                        ref_badges += f" [bold #00ff88]◈ HEAD[/]"
                    elif any(b in ref_part for b in branch_names):
                        ref_badges += f" [#2a8050]⊸ {ref_part}[/]"
                    elif ref_part.startswith("tag:"):
                        ref_badges += f" [#505030]◷ {ref_part[4:]}[/]"

            log.write(
                f"  [{node_color}]{node}[/] [#4a9060]{c.short}[/]{ref_badges}  "
                f"[#a0ffb0]{c.msg[:45]}[/]"
            )
            log.write(
                f"  [{node_color}]{connector}[/]   [dim]{c.author[:18]}  ·  {c.date}[/]"
            )

    def _render_log(self, path: str) -> None:
        dt = self.query_one("#gv-commit-table", DataTable); dt.clear()
        if not path: return
        self._commit_list: list = []
        for c in commit_log(path, 50):
            self._commit_list.append(c)
            dt.add_row(
                Text(c.short,         style="#4a9060"),
                Text(c.msg[:56],      style="#a0ffb0"),
                Text(c.author[:18],   style="#2a6040"),
                Text(c.date,          style="#1a4030"),
                Text(c.refs[:28] if c.refs else "—", style="#505030"),
            )

    def _render_branches_rich(self, path: str) -> None:
        """Enhanced branch view with topology in RichLog."""
        log = self.query_one("#gv-branch-log", RichLog); log.clear()
        if not path: log.write("[dim]  no repository[/dim]"); return

        branches = list_branches(path)
        if not branches:
            log.write("[dim]  no branches[/dim]"); return

        log.write(f"[bold #00ff88]  BRANCHES  ({len(branches)})[/bold #00ff88]\n")
        for line in _build_branch_graph(branches):
            log.write(line)

        # Ahead/behind summary
        has_tracking = [b for b in branches if b.upstream]
        if has_tracking:
            log.write("")
            log.write("[bold #1a5030]  TRACKING[/bold #1a5030]")
            for b in has_tracking:
                s = f"  [#2a6040]{b.name}[/]  [dim]→ {b.upstream}[/]"
                if b.ahead:  s += f"  [#00ff88]↑ {b.ahead} ahead[/]"
                if b.behind: s += f"  [#ff4040]↓ {b.behind} behind[/]"
                if not b.ahead and not b.behind: s += "  [dim]in sync[/]"
                log.write(s)

    def _render_activity(self, path: str) -> None:
        """Render commit activity heatmap strip."""
        try:
            heatmap_w = self.query_one("#gv-activity", Static)
            if not path:
                heatmap_w.update("[dim]no repository[/]"); return
            commits = commit_log(path, 300)
            heat = _build_activity_heatmap(commits, 28)
            # Add labels
            today = datetime.now()
            four_w = (today - timedelta(days=27)).strftime("%b %d")
            line = f"[dim]{four_w}[/]  {heat}  [dim]today[/]"
            heatmap_w.update(line)
        except Exception:
            pass

    def _render_diff(self, st: RepoStatus) -> None:
        log = self.query_one("#gv-diff-log", RichLog); log.clear()
        if not st.is_repo or not st.path:
            log.write("[dim]  no repository selected[/dim]"); return
        s = staged_diff_stat(st.path)
        u = unstaged_diff_stat(st.path)
        if s:
            log.write(f"[bold #00ff88]  STAGED  ({len(s)} files)[/bold #00ff88]")
            for d in s:
                ins = f"[#00ff88]+{d.insertions}[/]" if d.insertions else ""
                dls = f"[#ff4040]-{d.deletions}[/]"  if d.deletions  else ""
                bar = "█" * min(20, d.insertions // 2 if d.insertions else 0)
                log.write(f"  [#00ff88]S[/]  {d.path}  {ins}  {dls}  [#00ff88]{bar}[/]")
            log.write("")
        if u:
            log.write(f"[bold #ffcc00]  UNSTAGED  ({len(u)} files)[/bold #ffcc00]")
            for d in u:
                ins = f"[#00ff88]+{d.insertions}[/]" if d.insertions else ""
                dls = f"[#ff4040]-{d.deletions}[/]"  if d.deletions  else ""
                bar = "█" * min(20, d.insertions // 2 if d.insertions else 0)
                log.write(f"  [#ffcc00]M[/]  {d.path}  {ins}  {dls}  [#ffcc00]{bar}[/]")
        if not s and not u: log.write("[dim]  no changes to diff[/dim]")

    def _render_stash(self, path: str) -> None:
        log = self.query_one("#gv-stash-log", RichLog); log.clear()
        stashes = git_stash_list(path) if path else []
        if not stashes: log.write("[dim]  no stashes[/dim]"); return
        log.write(f"[bold #00ff88]  STASH LIST  ({len(stashes)})[/bold #00ff88]\n")
        for s in stashes: log.write(f"  [#4a9060]{s}[/]")

    def _render_tags(self, path: str) -> None:
        log = self.query_one("#gv-tag-log", RichLog); log.clear()
        tags = git_tag_list(path) if path else []
        if not tags: log.write("[dim]  no tags[/dim]"); return
        log.write(f"[bold #ffcc00]  TAGS  ({len(tags)})[/bold #ffcc00]\n")
        for t in tags[:50]: log.write(f"  [#505030]◷[/]  [#a0ffb0]{t}[/]")

    # ── Toolbar ───────────────────────────────────────────────────────────

    def _need_sel(self) -> bool:
        if self._sel_path: return False
        self.notify("Select a project first.", severity="warning"); return True

    def _reload_sel(self) -> None:
        if self._sel_name and self._sel_path:
            st = repo_status(self._sel_path)
            self._statuses[self._sel_name] = st; self._sel_st = st
            self._render_table(); self._render_stats()
            self._render_status(st); self._render_graph(self._sel_path)
            self._render_log(self._sel_path)
            self._render_branches_rich(self._sel_path)
            self._render_diff(st)
            self._render_stash(self._sel_path); self._render_tags(self._sel_path)
            self._render_activity(self._sel_path)

    @on(Button.Pressed, "#gv_refresh")
    def do_refresh(self, _): self._load_all(); self.notify("Refreshed.", severity="information")

    @on(Button.Pressed, "#gv_init")
    def do_init(self, _):
        if self._need_sel(): return
        ok, msg = git_init(self._sel_path)
        self.notify(msg, severity="information" if ok else "error")
        if ok: self._reload_sel()

    @on(Button.Pressed, "#gv_stage")
    def do_stage(self, _):
        if self._need_sel(): return
        ok, msg = git_stage(self._sel_path)
        self.notify(msg, severity="information" if ok else "error")
        if ok: self._reload_sel()

    @on(Button.Pressed, "#gv_unstage")
    def do_unstage(self, _):
        if self._need_sel(): return
        ok, msg = git_unstage(self._sel_path)
        self.notify(msg, severity="information" if ok else "error")
        if ok: self._reload_sel()

    @on(Button.Pressed, "#gv_commit")
    def do_commit(self, _):
        if self._need_sel(): return
        staged = self._sel_st.staged if self._sel_st else []
        def handle(r):
            if not r: return
            ok, msg = git_commit(self._sel_path, r["msg"], r["author"], r["email"])
            self.notify(msg, severity="information" if ok else "error")
            if ok: self._reload_sel()
        self.app.push_screen(GitCommitModal(staged), handle)

    @on(Button.Pressed, "#gv_branch")
    def do_branch(self, _):
        if self._need_sel(): return
        def handle(r):
            if not r: return
            if r["action"] == "create":
                ok, msg = git_branch_create(self._sel_path, r["name"], r["from"])
            elif r["action"] == "switch":
                ok, msg = git_checkout(self._sel_path, r["name"])
            else:
                ok, msg = git_merge(self._sel_path, r["name"])
            self.notify(msg, severity="information" if ok else "error")
            if ok: self._reload_sel()
        self.app.push_screen(GitBranchModal(), handle)

    @on(Button.Pressed, "#gv_tag")
    def do_tag(self, _):
        if self._need_sel(): return
        def handle(r):
            if not r: return
            ok, msg = git_tag_create(self._sel_path, r["name"], r["msg"])
            self.notify(msg, severity="information" if ok else "error")
            if ok: self._reload_sel()
        self.app.push_screen(GitTagModal(), handle)

    @on(Button.Pressed, "#gv_stash")
    def do_stash(self, _):
        if self._need_sel(): return
        def handle(m):
            ok, msg = git_stash(self._sel_path, m or "")
            self.notify(msg, severity="information" if ok else "error")
            if ok: self._reload_sel()
        self.app.push_screen(
            GitInputModal("STASH", "MESSAGE  (optional)", "wip: in progress"), handle)

    @on(Button.Pressed, "#gv_stash_pop")
    def do_stash_pop(self, _):
        if self._need_sel(): return
        ok, msg = git_stash_pop(self._sel_path)
        self.notify(msg, severity="information" if ok else "error")
        if ok: self._reload_sel()

    @on(Button.Pressed, "#gv_revert")
    def do_revert(self, _):
        if self._need_sel(): return
        def handle(h):
            if not h: return
            ok, msg = git_revert(self._sel_path, h)
            self.notify(msg, severity="information" if ok else "error")
            if ok: self._reload_sel()
        self.app.push_screen(
            GitInputModal("REVERT", "COMMIT HASH to revert", "abc1234"), handle)

    @on(Button.Pressed, "#gv_reset")
    def do_reset(self, _):
        if self._need_sel(): return
        def handle_ref(ref):
            if not ref: return
            def confirmed(yes):
                if not yes: return
                ok, msg = git_reset(self._sel_path, ref, "mixed")
                self.notify(msg, severity="information" if ok else "error")
                if ok: self._reload_sel()
            self.app.push_screen(
                GitConfirmModal(f"Reset to '{ref}' (mixed)?"), confirmed)
        self.app.push_screen(
            GitInputModal("RESET", "RESET TO  (ref or hash)", "HEAD~1"), handle_ref)

    @on(Button.Pressed, "#gv_discard")
    def do_discard(self, _):
        if self._need_sel(): return
        def confirmed(yes):
            if not yes: return
            ok, msg = git_discard(self._sel_path)
            self.notify(msg, severity="warning" if ok else "error")
            if ok: self._reload_sel()
        self.app.push_screen(
            GitConfirmModal(
                f"DISCARD all changes in '{self._sel_name}'?  Cannot be undone."),
            confirmed)

    @on(Button.Pressed, "#gv_explorer")
    def do_explorer(self, _):
        if self._need_sel(): return
        try:
            path = os.path.abspath(self._sel_path)
            if os.name == "nt":
                os.startfile(path)
            elif os.name == "posix":
                subprocess.Popen(["xdg-open", path])
            else:
                subprocess.Popen(["open", path])
            self.notify(f"Opened explorer: {path}")
        except Exception as e:
            self.notify(f"Error opening explorer: {e}", severity="error")

    @on(Button.Pressed, "#gv_terminal")
    def do_terminal(self, _):
        if self._need_sel(): return
        try:
            path = os.path.abspath(self._sel_path)
            if os.name == "nt":
                subprocess.Popen(["cmd", "/c", "start", "cmd"], cwd=path)
            elif os.name == "posix":
                # Try common terminals
                for term in ["gnome-terminal", "konsole", "xfce4-terminal", "xterm"]:
                    if subprocess.run(["which", term], capture_output=True).returncode == 0:
                        subprocess.Popen([term], cwd=path)
                        break
            else:
                subprocess.Popen(["open", "-a", "Terminal", path])
            self.notify(f"Opened terminal in: {path}")
        except Exception as e:
            self.notify(f"Error opening terminal: {e}", severity="error")
