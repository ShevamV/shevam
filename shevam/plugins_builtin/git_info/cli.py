"""
plugins_builtin/git_info/cli.py — Full git CLI via subprocess.
shevam git_info <command>  OR  shevam -m git_info <command>
"""
from __future__ import annotations
from pathlib import Path
from typing import Optional
import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from .git_core import (
    repo_status, commit_log, list_branches,
    staged_diff_stat, unstaged_diff_stat,
    git_stash_list, git_tag_list,
    git_init, git_stage, git_unstage, git_commit,
    git_branch_create, git_checkout, git_merge,
    git_stash, git_stash_pop, git_tag_create,
    git_revert, git_reset, git_discard,
    git_remote_add, git_fetch, git_pull, git_push,
)

console     = Console()
err_console = Console(stderr=True, style="bold red")
cli_app     = typer.Typer(name="git_info",
                          help="Git operations (subprocess)",
                          no_args_is_help=True)

def _ok(m):  console.print(f"[bold green]✔[/]  {m}")
def _err(m): err_console.print(f"✗  {m}")
def _info(m):console.print(f"[dim cyan]  {m}[/]")

def _resolve(target: str) -> str:
    try:
        from shevam.db import Database
        p = Database.get().get_project(target)
        if p and p.get("path"):
            return str(Path(p["path"]).expanduser().resolve())
    except Exception: pass
    return str(Path(target).expanduser().resolve())

def _sc(label):
    if "clean" in label:      return "green"
    if "not a repo" in label: return "dim"
    if "error" in label:      return "red"
    return "yellow"

# ── status ────────────────────────────────────────────────────────────────────
@cli_app.command("status")
def cmd_status(target: str = typer.Argument(".", help="Project name or path")) -> None:
    """Detailed git status."""
    path = _resolve(target)
    st   = repo_status(path)
    if not st.is_repo:
        console.print(Panel(
            f"[dim]{path}[/]\n\n[bold #ff4040]✕  Not a git repository[/]\n\n"
            "Run [bold cyan]shevam git_info init[/] to initialise.",
            title="◈ git status", border_style="red"))
        return
    ab = ""
    if st.upstream:
        p = []
        if st.ahead:  p.append(f"[green]↑{st.ahead}[/]")
        if st.behind: p.append(f"[red]↓{st.behind}[/]")
        ab = "  " + " ".join(p) if p else ""
    lines = [
        f"[bold #00ff88]{st.branch}[/]"
        + (f"  [dim]→ {st.upstream}[/]{ab}" if st.upstream else "")
        + (f"  [dim]tag:{st.nearest_tag}[/]" if st.nearest_tag else ""),
        f"[dim]{path}[/]", "",
    ]
    lc = st.last_commit
    if lc:
        lines += [f"[bold]last commit[/]  [cyan]{lc.short}[/]  {lc.msg}",
                  f"[dim]by {lc.author}  ·  {lc.date}[/]", ""]
    def _sec(items, title, color, icon):
        if not items: return
        lines.append(f"[bold {color}]{icon}  {title}  ({len(items)})[/]")
        for fc in items:
            lines.append(f"  [{color}]{fc.label:<10}[/{color}] {fc.path}")
        lines.append("")
    _sec(st.staged,    "STAGED",    "green",  "+")
    _sec(st.unstaged,  "MODIFIED",  "yellow", "~")
    _sec(st.untracked, "UNTRACKED", "#ff8040","?")
    _sec(st.conflicts, "CONFLICTS", "red",    "!")
    if st.is_clean: lines.append("[green]●  working tree clean[/]")
    if st.remotes:  lines.append(f"[dim]remotes:  {', '.join(st.remotes)}[/]")
    border = "green" if st.is_clean else "yellow"
    console.print(Panel("\n".join(lines), title=f"◈ git status · {target}", border_style=border))

# ── overview ──────────────────────────────────────────────────────────────────
@cli_app.command("overview")
def cmd_overview() -> None:
    """Git status for ALL registered projects."""
    try:
        from shevam.db import Database
        projects = Database.get().all_projects()
    except Exception: _err("Could not load projects."); raise typer.Exit(1)
    if not projects: console.print("[dim]no projects[/]"); return
    t = Table(title="[bold cyan]git overview[/]",
              border_style="cyan", header_style="bold cyan")
    for col in ["PROJECT","BRANCH","STATUS","S","M","?","LAST COMMIT","DATE"]:
        t.add_column(col)
    for p in projects:
        st = repo_status(p.get("path",""))
        lc = st.last_commit
        t.add_row(
            p["name"], st.branch,
            Text(st.status_label, style=_sc(st.status_label)),
            str(len(st.staged)),str(len(st.unstaged)),str(len(st.untracked)),
            (f"{lc.short} {lc.msg[:32]}" if lc else "—"),
            (lc.date[:10] if lc else "—"),
        )
    console.print(t)

# ── init ──────────────────────────────────────────────────────────────────────
@cli_app.command("init", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_init(
    ctx: typer.Context,
    target: str = typer.Argument(".", help="Project name or path"),
) -> None:
    """git init."""
    ok, msg = git_init(_resolve(target), extra_args=ctx.args)
    (_ok if ok else _err)(msg)
    if not ok: raise typer.Exit(1)

# ── add / unstage ─────────────────────────────────────────────────────────────
@cli_app.command("add", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_add(
    ctx: typer.Context,
    target: str       = typer.Argument(".", help="Project name or path"),
    files:  list[str] = typer.Argument(None),
) -> None:
    """Stage files (default: all)."""
    ok, msg = git_stage(_resolve(target), list(files) if files else None, extra_args=ctx.args)
    (_ok if ok else _err)(msg)
    if not ok: raise typer.Exit(1)

@cli_app.command("unstage", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_unstage(
    ctx: typer.Context,
    target: str       = typer.Argument(".", help="Project name or path"),
    files:  list[str] = typer.Argument(None),
) -> None:
    """Unstage files."""
    ok, msg = git_unstage(_resolve(target), list(files) if files else None, extra_args=ctx.args)
    (_ok if ok else _err)(msg)
    if not ok: raise typer.Exit(1)

# ── commit ────────────────────────────────────────────────────────────────────
@cli_app.command("commit", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_commit(
    ctx: typer.Context,
    target:  str           = typer.Argument(".", help="Project name or path"),
    message: Optional[str] = typer.Option(None, "-m", "--message"),
    author:  Optional[str] = typer.Option(None, "-a", "--author"),
    email:   Optional[str] = typer.Option(None, "-e", "--email"),
    all_:    bool          = typer.Option(False, "--all", help="Stage all first"),
) -> None:
    """Commit staged changes."""
    path = _resolve(target)
    if all_:
        ok, msg = git_stage(path)
        if not ok: _err(f"Stage failed: {msg}"); raise typer.Exit(1)
        _info(msg)
    if not message:
        st = repo_status(path)
        if st.staged:
            console.print("[bold]Staged:[/]")
            for fc in st.staged: console.print(f"  [green]+[/] {fc.path}")
            console.print()
        message = Prompt.ask("  [dim]commit message[/]", console=console)
        if not message: _err("Message required."); raise typer.Exit(1)
    
    ok, msg = git_commit(path, message, author or "", email or "", extra_args=ctx.args)
    (_ok if ok else _err)(msg)
    if not ok: raise typer.Exit(1)

# ── log ───────────────────────────────────────────────────────────────────────
@cli_app.command("log")
def cmd_log(
    target:  str = typer.Argument(".", help="Project name or path"),
    limit:   int = typer.Option(20, "-n"),
    oneline: bool= typer.Option(False, "--oneline"),
) -> None:
    """Commit history."""
    commits = commit_log(_resolve(target), limit)
    if not commits: console.print("[dim]no commits[/]"); return
    if oneline:
        for c in commits: console.print(f"[cyan]{c.short}[/]  {c.msg}")
        return
    t = Table(title=f"[bold cyan]git log · {target}[/]",
              border_style="cyan", header_style="bold cyan")
    t.add_column("HASH",style="cyan",width=9); t.add_column("MESSAGE",max_width=55)
    t.add_column("AUTHOR",style="dim",max_width=20); t.add_column("DATE",style="dim")
    t.add_column("REFS",style="dim",max_width=28)
    for c in commits:
        t.add_row(c.short, c.msg, c.author, c.date, c.refs or "—")
    console.print(t)

# ── branch ────────────────────────────────────────────────────────────────────
@cli_app.command("branch", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_branch(
    ctx: typer.Context,
    target:   str           = typer.Argument(".", help="Project name or path"),
    create:   Optional[str] = typer.Option(None, "-c","--create"),
    switch:   Optional[str] = typer.Option(None, "-s","--switch"),
    merge_br: Optional[str] = typer.Option(None, "--merge"),
    from_ref: str           = typer.Option("HEAD","--from"),
) -> None:
    """List, create, switch, or merge branches."""
    path = _resolve(target)
    if create:
        ok, msg = git_branch_create(path, create, from_ref, extra_args=ctx.args)
        (_ok if ok else _err)(msg); return
    if switch:
        ok, msg = git_checkout(path, switch, extra_args=ctx.args)
        (_ok if ok else _err)(msg); return
    if merge_br:
        ok, msg = git_merge(path, merge_br, extra_args=ctx.args)
        (_ok if ok else _err)(msg); return
    branches = list_branches(path)
    if not branches: console.print("[dim]no branches[/]"); return
    t = Table(title=f"[bold cyan]branches · {target}[/]",
              border_style="cyan", header_style="bold cyan")
    for col in ["BRANCH","HEAD","UPSTREAM","↑","↓","LAST COMMIT"]:
        t.add_column(col)
    for b in branches:
        t.add_row(
            Text(b.name, style="bold" if b.is_head else ""),
            Text("◈", style="bold green") if b.is_head else Text(""),
            b.upstream or "—",
            str(b.ahead)  if b.ahead  else "—",
            str(b.behind) if b.behind else "—",
            b.last_msg,
        )
    console.print(t)

# ── diff ──────────────────────────────────────────────────────────────────────
@cli_app.command("diff")
def cmd_diff(target: str = typer.Argument(".", help="Project name or path")) -> None:
    """Show staged + unstaged diff stats."""
    path = _resolve(target)
    s = staged_diff_stat(path); u = unstaged_diff_stat(path)
    if not s and not u: console.print("[dim]no changes[/]"); return
    t = Table(title=f"[bold cyan]diff · {target}[/]",
              border_style="cyan", header_style="bold cyan")
    t.add_column("AREA",width=8); t.add_column("FILE",max_width=55)
    t.add_column("+",style="green"); t.add_column("-",style="red")
    for d in s:  t.add_row(Text("STAGED","green"),   d.path, str(d.insertions), str(d.deletions))
    for d in u:  t.add_row(Text("UNSTAGED","yellow"),d.path, str(d.insertions), str(d.deletions))
    console.print(t)

# ── stash ─────────────────────────────────────────────────────────────────────
@cli_app.command("stash", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_stash(
    ctx: typer.Context,
    target:  str           = typer.Argument(".", help="Project name or path"),
    pop:     bool          = typer.Option(False,"--pop"),
    message: Optional[str] = typer.Option(None,"-m"),
    list_:   bool          = typer.Option(False,"--list"),
) -> None:
    """Stash, pop, or list stashes."""
    path = _resolve(target)
    if list_:
        stashes = git_stash_list(path)
        if not stashes: console.print("[dim]no stashes[/]"); return
        for s in stashes: console.print(f"  [cyan]{s}[/]")
        return
    ok, msg = git_stash_pop(path, extra_args=ctx.args) if pop else git_stash(path, message or "", extra_args=ctx.args)
    (_ok if ok else _err)(msg)
    if not ok: raise typer.Exit(1)

# ── tag ───────────────────────────────────────────────────────────────────────
@cli_app.command("tag", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_tag(
    ctx: typer.Context,
    target:  str           = typer.Argument(".", help="Project name or path"),
    name:    Optional[str] = typer.Option(None,"-n","--name"),
    message: Optional[str] = typer.Option(None,"-m","--message"),
    list_:   bool          = typer.Option(False,"--list"),
) -> None:
    """Create or list tags."""
    path = _resolve(target)
    if list_ or not name:
        tags = git_tag_list(path)
        if not tags: console.print("[dim]no tags[/]"); return
        for t in tags: console.print(f"  [yellow]◷[/]  {t}")
        return
    ok, msg = git_tag_create(path, name, message or "", extra_args=ctx.args)
    (_ok if ok else _err)(msg)
    if not ok: raise typer.Exit(1)

# ── revert ────────────────────────────────────────────────────────────────────
@cli_app.command("revert", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_revert(
    ctx: typer.Context,
    target: str = typer.Argument(".", help="Project name or path"),
    commit: str = typer.Argument(...),
) -> None:
    """Revert a commit (creates revert commit)."""
    ok, msg = git_revert(_resolve(target), commit, extra_args=ctx.args)
    (_ok if ok else _err)(msg)
    if not ok: raise typer.Exit(1)

# ── reset ─────────────────────────────────────────────────────────────────────
@cli_app.command("reset", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_reset(
    ctx: typer.Context,
    target: str  = typer.Argument(".", help="Project name or path"),
    ref:    str  = typer.Argument(...),
    mode:   str  = typer.Option("mixed","-m","--mode"),
    force:  bool = typer.Option(False,"-f","--force"),
) -> None:
    """Reset HEAD to a ref."""
    if mode == "hard" and not force:
        if not Confirm.ask(f"  [red]Hard reset to {ref}? Discards all changes.[/]",
                           console=console, default=False):
            console.print("[dim]Aborted.[/]"); raise typer.Exit()
    ok, msg = git_reset(_resolve(target), ref, mode, extra_args=ctx.args)
    (_ok if ok else _err)(msg)
    if not ok: raise typer.Exit(1)

# ── discard ───────────────────────────────────────────────────────────────────
@cli_app.command("discard", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_discard(
    ctx: typer.Context,
    target: str       = typer.Argument(".", help="Project name or path"),
    files:  list[str] = typer.Argument(None),
    force:  bool      = typer.Option(False,"-f","--force"),
) -> None:
    """Discard working tree changes (DESTRUCTIVE)."""
    if not force:
        what = ", ".join(files) if files else "ALL changes"
        if not Confirm.ask(f"  [red]Discard {what}?[/]", console=console, default=False):
            console.print("[dim]Aborted.[/]"); raise typer.Exit()
    ok, msg = git_discard(_resolve(target), list(files) if files else None, extra_args=ctx.args)
    (_ok if ok else _err)(msg)
    if not ok: raise typer.Exit(1)

# ── remote ────────────────────────────────────────────────────────────────────
@cli_app.command("remote", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_remote(
    ctx: typer.Context,
    target: str           = typer.Argument(".", help="Project name or path"),
    add:    Optional[str] = typer.Option(None,"--add", help="remote_name:url"),
) -> None:
    """Manage remotes."""
    path = _resolve(target)
    if add:
        if ":" not in add: _err("Use --add name:url"); raise typer.Exit(1)
        name, url = add.split(":", 1)
        # Note: git_remote_add currently doesn't take extra_args, but we add Typer settings for consistency
        ok, msg = git_remote_add(path, name, url)
        (_ok if ok else _err)(msg); return
    st = repo_status(path)
    if st.remotes:
        for r in st.remotes: console.print(f"  [cyan]{r}[/]")
    else:
        console.print("[dim]no remotes[/]")

# ── fetch / pull / push ───────────────────────────────────────────────────────
@cli_app.command("fetch", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_fetch(
    ctx: typer.Context,
    target: str           = typer.Argument(".", help="Project name or path"),
    remote: Optional[str] = typer.Argument(None),
) -> None:
    """Fetch from remote(s)."""
    ok, msg = git_fetch(_resolve(target), remote or "", extra_args=ctx.args)
    (_ok if ok else _err)(msg)

@cli_app.command("pull", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_pull(
    ctx: typer.Context,
    target: str           = typer.Argument(".", help="Project name or path"),
    remote: Optional[str] = typer.Argument(None),
    branch: Optional[str] = typer.Argument(None),
) -> None:
    """Pull from remote."""
    ok, msg = git_pull(_resolve(target), remote or "", branch or "", extra_args=ctx.args)
    (_ok if ok else _err)(msg)

@cli_app.command("push", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_push(
    ctx: typer.Context,
    target:       str           = typer.Argument(".", help="Project name or path"),
    remote:       str           = typer.Argument("origin"),
    branch:       Optional[str] = typer.Argument(None),
    set_upstream: bool          = typer.Option(False,"-u","--set-upstream"),
) -> None:
    """Push to remote."""
    ok, msg = git_push(_resolve(target), remote, branch or "", set_upstream, extra_args=ctx.args)
    (_ok if ok else _err)(msg)


# ── graph ──────────────────────────────────────────────────────────────────────
@cli_app.command("graph")
def cmd_graph(
    target: str = typer.Argument(".", help="Project name or path"),
    limit:  int = typer.Option(20, "-n"),
) -> None:
    """Pseudo commit graph with branch markers."""
    from datetime import datetime, timedelta
    path    = _resolve(target)
    commits = commit_log(path, limit)
    branches = list_branches(path)
    branch_names = {b.name for b in branches}

    if not commits:
        console.print("[dim]no commits[/]"); return

    console.print(f"\n[bold cyan]commit graph · {target}[/]  [dim]({len(commits)} commits)[/]\n")

    for i, c in enumerate(commits):
        is_last  = i == len(commits) - 1
        node     = "●" if i == 0 else "○"
        ncol     = "bold green" if i == 0 else "cyan"
        conn     = " " if is_last else "│"

        ref_str = ""
        if c.refs:
            for part in c.refs.split(", "):
                part = part.strip()
                if "HEAD" in part:
                    ref_str += f" [bold green](HEAD)[/]"
                elif any(b in part for b in branch_names):
                    ref_str += f" [yellow]({part})[/]"
                elif part.startswith("tag:"):
                    ref_str += f" [magenta]{part}[/]"

        console.print(f"[{ncol}]{node}[/{ncol}] [cyan]{c.short}[/]{ref_str}  {c.msg[:60]}")
        console.print(f"[dim]{conn}[/] [dim]  {c.author[:20]}  ·  {c.date}[/]")

    console.print()


# ── summary ────────────────────────────────────────────────────────────────────
@cli_app.command("summary")
def cmd_summary(
    target: str = typer.Argument(".", help="Project name or path"),
) -> None:
    """Rich project git summary panel."""
    from datetime import datetime, timedelta
    path = _resolve(target)
    st   = repo_status(path)

    if not st.is_repo:
        console.print(Panel(
            f"[dim]{path}[/]\n\n[bold red]✕  Not a git repository[/]",
            title=f"◈ {target}", border_style="red")); return

    commits = commit_log(path, 100)
    branches = list_branches(path)
    tags = git_tag_list(path)

    # Activity heatmap (14d)
    counts: dict[str, int] = {}
    for c in commits:
        try: counts[c.date[:10]] = counts.get(c.date[:10], 0) + 1
        except Exception: pass
    blocks = ["·", "▁", "▂", "▄", "▆", "█"]
    today = datetime.now().date()
    heat_cells = []
    for i in range(13, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        n = counts.get(d, 0)
        idx = min(len(blocks)-1, n * 2)
        heat_cells.append(blocks[idx] if n else "·")
    heat = "".join(heat_cells)

    # Authors stat
    author_counts: dict[str, int] = {}
    for c in commits:
        author_counts[c.author] = author_counts.get(c.author, 0) + 1
    top_authors = sorted(author_counts.items(), key=lambda x: -x[1])[:3]

    # Build panel
    sc_map = {"clean": "green", "not a repo": "dim", "error": "red"}
    sc = next((v for k, v in sc_map.items() if k in st.status_label), "yellow")

    ab = ""
    if st.upstream:
        p = []
        if st.ahead:  p.append(f"[green]↑{st.ahead}[/]")
        if st.behind: p.append(f"[red]↓{st.behind}[/]")
        ab = "  " + " ".join(p) if p else "  [dim]in sync[/]"

    lines = [
        f"[bold green]{st.branch}[/]"
        + (f"  [dim]→ {st.upstream}[/]{ab}" if st.upstream else "")
        + f"  [{sc}]{st.status_label}[/{sc}]"
        + (f"  [dim]tag: {st.nearest_tag}[/]" if st.nearest_tag else ""),
        f"[dim]{path}[/]",
        "",
        f"[bold]COMMITS[/]  {len(commits)}    [bold]BRANCHES[/]  {len(branches)}    "
        f"[bold]TAGS[/]  {len(tags)}    [bold]STASH[/]  {st.stash_count}",
        "",
        f"[bold]ACTIVITY (14d)[/]  {heat}",
        "",
    ]

    if top_authors:
        lines.append("[bold]TOP AUTHORS[/]")
        for auth, cnt in top_authors:
            bar = "█" * min(20, cnt // max(1, len(commits) // 20))
            lines.append(f"  {auth[:20]:<20}  {cnt:>4} commits  [green]{bar}[/]")
        lines.append("")

    lc = st.last_commit
    if lc:
        lines += [
            f"[bold]LAST COMMIT[/]  [cyan]{lc.short}[/]  {lc.msg}",
            f"[dim]by {lc.author}  ·  {lc.date}[/]",
        ]

    if not st.is_clean:
        parts = []
        if st.staged:    parts.append(f"[green]+{len(st.staged)} staged[/]")
        if st.unstaged:  parts.append(f"[yellow]~{len(st.unstaged)} modified[/]")
        if st.untracked: parts.append(f"[#ff8040]?{len(st.untracked)} untracked[/]")
        if st.conflicts: parts.append(f"[red]!{len(st.conflicts)} conflicts[/]")
        lines += ["", "[bold]CHANGES[/]  " + "  ".join(parts)]

    border = "green" if st.is_clean else "yellow"
    console.print(Panel("\n".join(lines), title=f"◈ git summary · {target}",
                        border_style=border))


# ── cherry-pick ────────────────────────────────────────────────────────────────
@cli_app.command("cherry-pick", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_cherry_pick(
    ctx: typer.Context,
    target: str = typer.Argument(".", help="Project name or path"),
    commit: str = typer.Argument(..., help="Commit hash to cherry-pick"),
) -> None:
    """Cherry-pick a commit into current branch."""
    from .git_core import _run
    path = _resolve(target)
    args = ["cherry-pick", commit] + ctx.args
    ok, out = _run(*args, cwd=path)
    (_ok if ok else _err)(out or f"Cherry-picked {commit[:7]}")
    if not ok: raise typer.Exit(1)


# ── whoami ─────────────────────────────────────────────────────────────────────
@cli_app.command("whoami", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_whoami(
    ctx: typer.Context,
    target: str = typer.Argument(".", help="Project name or path"),
) -> None:
    """Show git user.name and user.email for this repo."""
    from .git_core import _run
    path = _resolve(target)
    ok1, name  = _run("config", "user.name",  cwd=path)
    ok2, email = _run("config", "user.email", cwd=path)
    console.print(Panel(
        f"[bold]name[/]   {name  or '[dim]not set[/]'}\n"
        f"[bold]email[/]  {email or '[dim]not set[/]'}",
        title="◈ git identity", border_style="cyan",
    ))


# ── clean ──────────────────────────────────────────────────────────────────────
@cli_app.command("clean", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_clean(
    ctx: typer.Context,
    target: str  = typer.Argument(".", help="Project name or path"),
    dry_run: bool = typer.Option(False, "-n", "--dry-run"),
    force:   bool = typer.Option(False, "-f", "--force"),
) -> None:
    """Remove untracked files (git clean)."""
    from .git_core import _run
    path = _resolve(target)
    if dry_run:
        args = ["clean", "-nd"] + ctx.args
        ok, out = _run(*args, cwd=path)
        console.print(out or "[dim]nothing to clean[/]"); return
    if not force:
        st = repo_status(path)
        if not st.untracked:
            console.print("[dim]no untracked files[/]"); return
        console.print("[bold]Untracked files:[/]")
        for fc in st.untracked: console.print(f"  [#ff8040]?[/] {fc.path}")
        if not Confirm.ask("  [red]Remove all untracked?[/]", console=console, default=False):
            console.print("[dim]Aborted.[/]"); raise typer.Exit()
    args = ["clean", "-fd"] + ctx.args
    ok, out = _run(*args, cwd=path)
    (_ok if ok else _err)(out or "Cleaned")
    if not ok: raise typer.Exit(1)


# ── show (show a single commit) ────────────────────────────────────────────────
@cli_app.command("show", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_show(
    ctx: typer.Context,
    target: str = typer.Argument(".", help="Project name or path"),
    ref:    str = typer.Argument("HEAD", help="Commit ref to show"),
) -> None:
    """Show details of a specific commit."""
    from .git_core import _run
    path = _resolve(target)
    args = ["show", "--stat", "--format=fuller", ref] + ctx.args
    ok, out = _run(
        *args,
        cwd=path, timeout=10,
    )
    if not ok:
        _err(out); raise typer.Exit(1)
    console.print(Panel(out[:3000], title=f"◈ git show {ref}", border_style="cyan"))
