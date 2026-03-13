"""
plugins_builtin/git_manager/git_cli.py

CLI sub-app for the git_manager plugin.
Usage: shevam git <command>  OR  shevam -m git_manager <command>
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
    GIT_AVAILABLE,
    repo_status, commit_log, list_branches, diff_stat,
    git_init, git_stage, git_unstage, git_commit,
    git_branch_create, git_checkout, git_stash,
    git_stash_pop, git_tag, git_revert, git_reset, git_discard,
)

console     = Console()
err_console = Console(stderr=True, style="bold red")

cli_app = typer.Typer(
    name="git",
    help="[bold cyan]Git Manager[/] — full git operations via gitpython",
    rich_markup_mode="rich",
    no_args_is_help=True,
)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _ok(msg: str)  -> None: console.print(f"[bold green]✔[/]  {msg}")
def _err(msg: str) -> None: err_console.print(f"✗  {msg}")
def _info(msg: str)-> None: console.print(f"[dim cyan]  {msg}[/]")

STATUS_COLORS = {
    "clean":      "green",
    "not a repo": "dim",
    "no path":    "dim",
}


def _sc(label: str) -> str:
    for k, v in STATUS_COLORS.items():
        if k in label:
            return v
    return "yellow"


def _resolve(project_or_path: str) -> str:
    """
    Accept either a registered project name or a raw filesystem path.
    Returns absolute path string.
    """
    # Try as project name first
    try:
        from shevam.db import Database
        p = Database.get().get_project(project_or_path)
        if p and p.get("path"):
            return str(Path(p["path"]).expanduser().resolve())
    except Exception:
        pass
    # Fall back to raw path
    return str(Path(project_or_path).expanduser().resolve())


def _check_git() -> None:
    if not GIT_AVAILABLE:
        _err("gitpython is not installed.  Run:  pip install gitpython")
        raise typer.Exit(1)


# ── status ─────────────────────────────────────────────────────────────────────

@cli_app.command("status")
def cmd_status(
    target: str = typer.Argument(".", help="Project name or path (default: cwd)"),
) -> None:
    """Show detailed git status for a project."""
    _check_git()
    path = _resolve(target)
    st   = repo_status(path)

    if not st.is_repo:
        console.print(Panel(
            f"[dim]{path}[/]\n\n[bold #ff4040]✕  Not a git repository[/]\n\n"
            "Run [bold cyan]shevam git init[/] to initialise.",
            title="◈ git status", border_style="red",
        ))
        return

    a_line = ""
    if st.upstream:
        parts = []
        if st.ahead:  parts.append(f"[green]↑{st.ahead}[/]")
        if st.behind: parts.append(f"[red]↓{st.behind}[/]")
        a_line = f"  [dim]tracking[/] {st.upstream}" + (f"  {' '.join(parts)}" if parts else "")

    lines = [
        f"[bold #00ff88]{st.branch}[/]{a_line}"
        + (f"  [dim]tag:{st.tag}[/]" if st.tag else ""),
        f"[dim]{path}[/]",
        "",
    ]

    if st.last_commit_hash:
        lines += [
            f"[bold]last commit[/]  [#4a9060]{st.last_commit_hash}[/]  {st.last_commit_msg}",
            f"[dim]by {st.last_commit_author}  ·  {st.last_commit_time}[/]",
            "",
        ]

    if st.staged:
        lines.append(f"[bold green]staged  ({len(st.staged)})[/]")
        for f in st.staged:
            lines.append(f"  [green]+[/] {f}")
        lines.append("")

    if st.unstaged:
        lines.append(f"[bold yellow]modified  ({len(st.unstaged)})[/]")
        for f in st.unstaged:
            lines.append(f"  [yellow]~[/] {f}")
        lines.append("")

    if st.untracked:
        lines.append(f"[bold #ff8040]untracked  ({len(st.untracked)})[/]")
        for f in st.untracked:
            lines.append(f"  [#ff8040]?[/] {f}")
        lines.append("")

    if st.is_clean:
        lines.append("[green]●  working tree clean[/]")

    if st.remotes:
        lines.append(f"[dim]remotes:  {', '.join(st.remotes)}[/]")

    border = "green" if st.is_clean else "yellow"
    console.print(Panel("\n".join(lines), title=f"◈ git status · {target}", border_style=border))


# ── init ───────────────────────────────────────────────────────────────────────

@cli_app.command("init")
def cmd_init(
    target: str = typer.Argument(".", help="Project name or path"),
) -> None:
    """Initialise a git repository."""
    _check_git()
    path    = _resolve(target)
    ok, msg = git_init(path)
    if ok:
        _ok(msg)
    else:
        _err(msg); raise typer.Exit(1)


# ── stage / unstage ────────────────────────────────────────────────────────────

@cli_app.command("add")
def cmd_add(
    target: str       = typer.Argument(".", help="Project name or path"),
    files:  list[str] = typer.Argument(None, help="Files to stage (default: all)"),
) -> None:
    """Stage files (default: all changes)."""
    _check_git()
    path    = _resolve(target)
    ok, msg = git_stage(path, list(files) if files else None)
    if ok: _ok(msg)
    else:  _err(msg); raise typer.Exit(1)


@cli_app.command("unstage")
def cmd_unstage(
    target: str       = typer.Argument(".", help="Project name or path"),
    files:  list[str] = typer.Argument(None, help="Files to unstage (default: all)"),
) -> None:
    """Unstage files."""
    _check_git()
    path    = _resolve(target)
    ok, msg = git_unstage(path, list(files) if files else None)
    if ok: _ok(msg)
    else:  _err(msg); raise typer.Exit(1)


# ── commit ─────────────────────────────────────────────────────────────────────

@cli_app.command("commit")
def cmd_commit(
    target:  str           = typer.Argument(".", help="Project name or path"),
    message: Optional[str] = typer.Option(None, "-m", "--message", help="Commit message"),
    author:  Optional[str] = typer.Option(None, "-a", "--author",  help="Author name"),
    email:   Optional[str] = typer.Option(None, "-e", "--email",   help="Author email"),
    all_:    bool          = typer.Option(False, "--all",           help="Stage all before commit"),
) -> None:
    """Stage (optionally) and commit changes."""
    _check_git()
    path = _resolve(target)

    if all_:
        ok, msg = git_stage(path)
        if not ok:
            _err(f"Stage failed: {msg}"); raise typer.Exit(1)
        _info(msg)

    if not message:
        st = repo_status(path)
        if st.staged:
            console.print(f"[bold]Staged:[/]")
            for f in st.staged:
                console.print(f"  [green]+[/] {f}")
            console.print()
        message = Prompt.ask("  [dim]commit message[/]", console=console)
        if not message:
            _err("Commit message is required."); raise typer.Exit(1)

    ok, msg = git_commit(path, message, author or "", email or "")
    if ok: _ok(msg)
    else:  _err(msg); raise typer.Exit(1)


# ── log ────────────────────────────────────────────────────────────────────────

@cli_app.command("log")
def cmd_log(
    target: str = typer.Argument(".", help="Project name or path"),
    limit:  int = typer.Option(20, "-n", "--limit"),
    oneline:bool= typer.Option(False, "--oneline"),
) -> None:
    """Show commit history."""
    _check_git()
    path    = _resolve(target)
    commits = commit_log(path, limit)

    if not commits:
        console.print("[dim]no commits found[/]"); return

    if oneline:
        for c in commits:
            console.print(f"[#4a9060]{c.short_hash}[/]  {c.message}")
        return

    t = Table(
        title=f"[bold cyan]git log · {target}[/]  ({len(commits)} commits)",
        border_style="cyan", header_style="bold cyan", show_lines=False,
    )
    t.add_column("HASH",    style="cyan", width=9)
    t.add_column("MESSAGE", max_width=55)
    t.add_column("AUTHOR",  style="dim", max_width=20)
    t.add_column("TIME",    style="dim")

    for c in commits:
        t.add_row(c.short_hash, c.message, c.author, c.time)

    console.print(t)


# ── branch ─────────────────────────────────────────────────────────────────────

@cli_app.command("branch")
def cmd_branch(
    target:   str           = typer.Argument(".", help="Project name or path"),
    new_name: Optional[str] = typer.Option(None, "-c", "--create", help="Create new branch"),
    from_ref: str           = typer.Option("HEAD", "--from", help="Base ref for new branch"),
    checkout: Optional[str] = typer.Option(None,  "-s", "--switch", help="Switch to branch"),
) -> None:
    """List, create, or switch branches."""
    _check_git()
    path = _resolve(target)

    if new_name:
        ok, msg = git_branch_create(path, new_name, from_ref)
        if ok: _ok(msg)
        else:  _err(msg); raise typer.Exit(1)
        return

    if checkout:
        ok, msg = git_checkout(path, checkout)
        if ok: _ok(msg)
        else:  _err(msg); raise typer.Exit(1)
        return

    # List
    branches = list_branches(path)
    if not branches:
        console.print("[dim]no branches[/]"); return

    t = Table(
        title=f"[bold cyan]branches · {target}[/]",
        border_style="cyan", header_style="bold cyan",
    )
    t.add_column("BRANCH");  t.add_column("HEAD")
    t.add_column("UPSTREAM"); t.add_column("↑"); t.add_column("↓")
    t.add_column("LAST COMMIT", max_width=45)

    for b in branches:
        head = Text("◈", style="bold green") if b.is_head else Text("")
        t.add_row(
            Text(b.name, style="bold" if b.is_head else ""),
            head,
            b.upstream or "—",
            str(b.ahead)  if b.ahead  else "—",
            str(b.behind) if b.behind else "—",
            b.last_commit,
        )
    console.print(t)


# ── diff ───────────────────────────────────────────────────────────────────────

@cli_app.command("diff")
def cmd_diff(
    target: str = typer.Argument(".", help="Project name or path"),
) -> None:
    """Show diff stats for staged changes."""
    _check_git()
    path  = _resolve(target)
    stats = diff_stat(path)

    if not stats:
        console.print("[dim]no staged diff[/]"); return

    t = Table(
        title=f"[bold cyan]staged diff · {target}[/]",
        border_style="cyan", header_style="bold cyan",
    )
    t.add_column("S", width=3); t.add_column("FILE", max_width=55)
    t.add_column("+", style="green"); t.add_column("-", style="red")

    sc_map = {"A": "green", "M": "yellow", "D": "red", "R": "cyan"}
    for d in stats:
        t.add_row(
            Text(d.status, style=sc_map.get(d.status, "")),
            d.path,
            str(d.insertions), str(d.deletions),
        )
    console.print(t)


# ── stash ──────────────────────────────────────────────────────────────────────

@cli_app.command("stash")
def cmd_stash(
    target:  str           = typer.Argument(".", help="Project name or path"),
    pop:     bool          = typer.Option(False, "--pop", help="Pop the stash instead"),
    message: Optional[str] = typer.Option(None,  "-m",   help="Stash message"),
) -> None:
    """Stash or pop stashed changes."""
    _check_git()
    path = _resolve(target)
    if pop:
        ok, msg = git_stash_pop(path)
    else:
        ok, msg = git_stash(path, message or "")
    if ok: _ok(msg)
    else:  _err(msg); raise typer.Exit(1)


# ── tag ────────────────────────────────────────────────────────────────────────

@cli_app.command("tag")
def cmd_tag(
    target:  str           = typer.Argument(".", help="Project name or path"),
    name:    Optional[str] = typer.Option(None, "-n", "--name",    help="Tag name"),
    message: Optional[str] = typer.Option(None, "-m", "--message", help="Annotated tag message"),
) -> None:
    """Create a tag on HEAD."""
    _check_git()
    path = _resolve(target)
    if not name:
        name = Prompt.ask("  [dim]tag name[/]", console=console)
        if not name:
            _err("Tag name required."); raise typer.Exit(1)
    ok, msg = git_tag(path, name, message or "")
    if ok: _ok(msg)
    else:  _err(msg); raise typer.Exit(1)


# ── revert ─────────────────────────────────────────────────────────────────────

@cli_app.command("revert")
def cmd_revert(
    target: str = typer.Argument(".", help="Project name or path"),
    commit: str = typer.Argument(..., help="Commit hash to revert"),
) -> None:
    """Revert a commit (creates new revert commit)."""
    _check_git()
    path    = _resolve(target)
    ok, msg = git_revert(path, commit)
    if ok: _ok(msg)
    else:  _err(msg); raise typer.Exit(1)


# ── reset ──────────────────────────────────────────────────────────────────────

@cli_app.command("reset")
def cmd_reset(
    target: str = typer.Argument(".", help="Project name or path"),
    commit: str = typer.Argument(..., help="Commit hash or ref"),
    mode:   str = typer.Option("mixed", "-m", "--mode",
                               help="soft | mixed | hard"),
    force:  bool= typer.Option(False, "-f", "--force", help="Skip confirmation for hard reset"),
) -> None:
    """Reset HEAD to a commit."""
    _check_git()
    if mode == "hard" and not force:
        if not Confirm.ask(f"  [red]Hard reset to {commit}? This will discard all changes.[/]",
                           console=console, default=False):
            console.print("[dim]Aborted.[/]"); raise typer.Exit()

    path    = _resolve(target)
    ok, msg = git_reset(path, commit, mode)
    if ok: _ok(msg)
    else:  _err(msg); raise typer.Exit(1)


# ── discard ────────────────────────────────────────────────────────────────────

@cli_app.command("discard")
def cmd_discard(
    target: str       = typer.Argument(".", help="Project name or path"),
    files:  list[str] = typer.Argument(None, help="Files to discard (default: all)"),
    force:  bool      = typer.Option(False, "-f", "--force"),
) -> None:
    """Discard working tree changes (DESTRUCTIVE)."""
    _check_git()
    if not force:
        what = ", ".join(files) if files else "ALL changes"
        if not Confirm.ask(f"  [red]Discard {what}? This cannot be undone.[/]",
                           console=console, default=False):
            console.print("[dim]Aborted.[/]"); raise typer.Exit()

    path    = _resolve(target)
    ok, msg = git_discard(path, list(files) if files else None)
    if ok: _ok(msg)
    else:  _err(msg); raise typer.Exit(1)


# ── overview ───────────────────────────────────────────────────────────────────

@cli_app.command("overview")
def cmd_overview() -> None:
    """Show git status for ALL registered projects."""
    _check_git()
    try:
        from shevam.db import Database
        projects = Database.get().all_projects()
    except Exception:
        _err("Could not load projects."); raise typer.Exit(1)

    if not projects:
        console.print("[dim]no projects registered[/]"); return

    t = Table(
        title="[bold cyan]git overview · all projects[/]",
        border_style="cyan", header_style="bold cyan",
    )
    t.add_column("PROJECT",  style="bold")
    t.add_column("BRANCH",   style="cyan")
    t.add_column("STATUS")
    t.add_column("STAGED", style="green")
    t.add_column("MOD",    style="yellow")
    t.add_column("UNTR",   style="#ff8040")
    t.add_column("LAST COMMIT", max_width=40)
    t.add_column("TIME",   style="dim")

    for p in projects:
        path = p.get("path", "")
        st   = repo_status(path)
        sc   = _sc(st.status_label)
        t.add_row(
            p["name"],
            st.branch,
            Text(st.status_label, style=sc),
            str(len(st.staged))    if st.is_repo else "—",
            str(len(st.unstaged))  if st.is_repo else "—",
            str(len(st.untracked)) if st.is_repo else "—",
            (st.last_commit_hash + " " + st.last_commit_msg[:32]) if st.last_commit_hash else "—",
            st.last_commit_time[:16] if st.last_commit_time else "—",
        )

    console.print(t)
