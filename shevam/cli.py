"""
shevam/cli.py — Typer CLI

Flow:
  shevam init          → interactive wizard, writes project.json in cwd (or chosen dir)
  shevam add [dir]     → reads project.json from dir, registers in db
  shevam list          → table of all projects in db
  shevam show <name>   → project detail panel
  shevam update <name> → update fields in db + rewrite project.json
  shevam remove <name> → remove from db
  shevam ui            → Textual TUI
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

from .db import Database, PROJECT_FILE
from .manager import (
    ProjectExistsError, ProjectFileNotFoundError,
    ProjectManager, ProjectNotFoundError,
)
from .models import Project, PROJECT_STATUSES, PROJECT_TYPES
from .tui import launch

# ── App ────────────────────────────────────────────────────────────────────
app = typer.Typer(
    name="shevam",
    help="[bold cyan]Shevam[/] — Project & Tools Manager",
    rich_markup_mode="rich",
    no_args_is_help=True,
    add_completion=False,
)

console     = Console()
err_console = Console(stderr=True, style="bold red")


def _mgr() -> ProjectManager:
    return ProjectManager(Database.get())


def _err(msg: str)     -> None: err_console.print(f"✗  {msg}")
def _ok(msg: str)      -> None: console.print(f"[bold green]✔[/]  {msg}")
def _info(msg: str)    -> None: console.print(f"[dim cyan]  {msg}[/]")


def _ask(prompt: str, default: str = "", required: bool = False) -> str:
    sfx = " [red]*[/]" if required else (f" [[dim]{default}[/]]" if default else "")
    console.print(f"  {prompt}{sfx}")
    val = Prompt.ask("  [dim]›[/]", default=default, console=console)
    if required and not val:
        console.print("  [red]Required.[/]")
        return _ask(prompt, default, required)
    return val


def _choose(prompt: str, options: list[str], default: str) -> str:
    opts = "  ".join(f"[cyan]{o}[/]" for o in options)
    console.print(f"  {prompt}  {opts}  [[dim]{default}[/]]")
    val = Prompt.ask("  [dim]›[/]", default=default, console=console)
    while val not in options:
        console.print(f"  [red]Choose:[/] {', '.join(options)}")
        val = Prompt.ask("  [dim]›[/]", default=default, console=console)
    return val


# ── Commands ───────────────────────────────────────────────────────────────

@app.command()
def ui() -> None:
    """Launch the interactive Textual TUI."""
    launch()


@app.command()
def init(
    directory: str = typer.Argument(
        ".", help="Directory to write project.json into (default: current dir)"
    ),
) -> None:
    """
    Initialise a project.json in a directory (like [cyan]npm init[/]).

    This does NOT register the project in the database.
    Run [cyan]shevam add <dir>[/] afterwards to register it.
    """
    dir_path = Path(directory).expanduser().resolve()

    console.print(Panel.fit(
        f"[bold cyan]shevam init[/]  ·  [dim]{dir_path}[/]",
        border_style="cyan",
    ))

    existing_pf_path = dir_path / PROJECT_FILE
    if existing_pf_path.exists():
        if not Confirm.ask(
            f"  [yellow]project.json already exists here. Overwrite?[/]",
            console=console, default=False,
        ):
            console.print("[dim]Aborted.[/]")
            raise typer.Exit()

    console.print()
    name        = _ask("project name",  default=dir_path.name, required=True)
    description = _ask("description")
    proj_type   = _choose("type", PROJECT_TYPES, "other")
    language    = _ask("language",      default="")
    version     = _ask("version",       default="0.1.0")
    author      = _ask("author",        default="")
    repo_url    = _ask("repo url",      default="")
    tags_raw    = _ask("tags",          default="")
    notes       = _ask("notes",         default="")

    tags = [t.strip() for t in tags_raw.split(",") if t.strip()]

    console.print()
    console.print("[dim]─────────────────────────────────[/]")
    console.print(f"  [bold]name[/]     {name}")
    console.print(f"  [bold]type[/]     {proj_type}   [bold]lang[/]  {language or '—'}   [bold]ver[/]  {version}")
    console.print(f"  [bold]path[/]     {dir_path}")
    console.print(f"  [bold]tags[/]     {', '.join(tags) or '—'}")
    console.print("[dim]─────────────────────────────────[/]")
    console.print()

    if not Confirm.ask("  Write project.json?", console=console, default=True):
        console.print("[dim]Aborted.[/]")
        raise typer.Exit()

    mgr  = _mgr()
    proj = Project(
        name=name, description=description,
        path=str(dir_path), project_type=proj_type,
        language=language, version=version,
        author=author, repo_url=repo_url,
        tags=tags, notes=notes,
    )
    pf_path = mgr.init(proj)
    _ok(f"Written  →  {pf_path}")
    _info(f"Run  [cyan]shevam add {directory}[/]  to register in the database.")


@app.command()
def add(
    directory: str = typer.Argument(
        ".", help="Directory containing project.json (default: current dir)"
    ),
) -> None:
    """
    Register a project from its project.json into the database.

    Reads [cyan]project.json[/] from [yellow]<directory>[/] and saves the record to
    [dim]~/.shevam/db.json[/].
    """
    mgr = _mgr()
    try:
        proj = mgr.add_from_dir(directory)
        _ok(f"Registered  '{proj.name}'  →  ~/.shevam/db.json")
    except ProjectFileNotFoundError as e:
        _err(str(e))
        raise typer.Exit(1)
    except ProjectExistsError as e:
        _err(str(e))
        raise typer.Exit(1)


@app.command(name="list")
def list_projects(
    status: Optional[str] = typer.Option(None, "-s", "--status",
                                          help=f"Filter: {PROJECT_STATUSES}"),
    type_:  Optional[str] = typer.Option(None, "-t", "--type",
                                          help=f"Filter: {PROJECT_TYPES}"),
) -> None:
    """List all registered projects."""
    mgr      = _mgr()
    projects = mgr.list_all()

    if status: projects = [p for p in projects if p.status == status]
    if type_:  projects = [p for p in projects if p.project_type == type_]

    if not projects:
        console.print("[dim]no projects found.[/]")
        return

    table = Table(
        title=f"[bold cyan]shevam[/]  ·  {len(projects)} project(s)",
        border_style="cyan", header_style="bold cyan", show_lines=False,
    )
    table.add_column("NAME",    style="bold")
    table.add_column("TYPE",    style="cyan")
    table.add_column("STATUS")
    table.add_column("LANG",    style="dim")
    table.add_column("VER",     style="dim")
    table.add_column("PATH",    style="dim", max_width=32)
    table.add_column("UPDATED", style="dim")

    sc = {"active": "green", "paused": "yellow", "archived": "dim", "completed": "cyan"}
    for p in projects:
        table.add_row(
            p.name, p.project_type,
            Text(p.status, style=sc.get(p.status, "white")),
            p.language or "—", p.version,
            p.path or "—",
            (p.updated_at or "")[:10],
        )
    console.print(table)


@app.command()
def show(name: str = typer.Argument(..., help="Project name")) -> None:
    """Show full detail for a single project."""
    mgr = _mgr()
    try:
        p = mgr.get(name)
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)

    sc = {"active": "green", "paused": "yellow", "archived": "dim", "completed": "cyan"}
    lines = [
        f"[bold]{p.name}[/]   [{sc.get(p.status,'white')}]{p.status}[/]   [dim]{p.project_type}[/]",
        f"[dim]{p.description or 'no description'}[/]",
        "",
        f"[bold]lang[/]    {p.language or '—'}   [bold]ver[/]  {p.version}   [bold]author[/]  {p.author or '—'}",
        f"[bold]path[/]    {p.path or '—'}",
        f"[bold]repo[/]    {p.repo_url or '—'}",
        f"[bold]tags[/]    {', '.join(p.tags) if p.tags else '—'}",
        f"[bold]notes[/]   {p.notes or '—'}",
        "",
        f"[dim]created {p.created_at}   updated {p.updated_at}[/]",
    ]
    console.print(Panel("\n".join(lines), title=f"◈ {p.name}", border_style="cyan"))


@app.command()
def remove(
    name:  str  = typer.Argument(..., help="Project name"),
    force: bool = typer.Option(False, "-f", "--force", help="Skip confirmation"),
) -> None:
    """Remove a project from the registry."""
    mgr = _mgr()
    if not mgr.exists(name):
        _err(f"No project named '{name}'."); raise typer.Exit(1)

    if not force:
        if not Confirm.ask(f"  [yellow]Remove '{name}'?[/]", console=console, default=False):
            console.print("[dim]Aborted.[/]"); raise typer.Exit()

    try:
        mgr.remove(name)
        _ok(f"Removed '{name}'.")
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)


@app.command()
def update(
    name:         str           = typer.Argument(..., help="Project name"),
    description:  Optional[str] = typer.Option(None, "-d", "--desc"),
    path:         Optional[str] = typer.Option(None, "-p", "--path"),
    project_type: Optional[str] = typer.Option(None, "-t", "--type"),
    status:       Optional[str] = typer.Option(None, "-s", "--status"),
    language:     Optional[str] = typer.Option(None, "-l", "--lang"),
    version:      Optional[str] = typer.Option(None, "--ver"),
    author:       Optional[str] = typer.Option(None, "-a", "--author"),
    repo_url:     Optional[str] = typer.Option(None, "-r", "--repo"),
    notes:        Optional[str] = typer.Option(None, "-n", "--notes"),
) -> None:
    """
    Update fields of a registered project.

    Also rewrites project.json in the project directory if it exists.
    """
    mgr = _mgr()
    if not mgr.exists(name):
        _err(f"No project named '{name}'."); raise typer.Exit(1)

    fields: dict = {}
    if description  is not None: fields["description"]  = description
    if path         is not None: fields["path"]          = mgr.resolve_path(path)
    if project_type is not None:
        if project_type not in PROJECT_TYPES:
            _err(f"Invalid type. Choose from: {PROJECT_TYPES}"); raise typer.Exit(1)
        fields["project_type"] = project_type
    if status is not None:
        if status not in PROJECT_STATUSES:
            _err(f"Invalid status. Choose from: {PROJECT_STATUSES}"); raise typer.Exit(1)
        fields["status"] = status
    if language is not None: fields["language"]  = language
    if version  is not None: fields["version"]   = version
    if author   is not None: fields["author"]    = author
    if repo_url is not None: fields["repo_url"]  = repo_url
    if notes    is not None: fields["notes"]     = notes

    if not fields:
        console.print("[yellow]No fields supplied. Use --help.[/]"); raise typer.Exit()

    try:
        mgr.update(name, fields)
        _ok(f"'{name}' updated.")
        for k, v in fields.items():
            _info(f"{k}  →  {v}")
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)


@app.command()
def recent(limit: int = typer.Option(8, "-n", help="How many to show")) -> None:
    """Show recently accessed projects."""
    mgr  = _mgr()
    rows = mgr.get_recent(limit)
    if not rows:
        console.print("[dim]no recent activity.[/]"); return

    table = Table(
        title="[bold cyan]recent activity[/]",
        border_style="cyan", header_style="bold cyan",
    )
    table.add_column("PROJECT", style="bold")
    table.add_column("TYPE",    style="cyan")
    table.add_column("STATUS")
    table.add_column("LANG",    style="dim")
    table.add_column("ACCESSED",style="dim")

    sc = {"active": "green", "paused": "yellow", "archived": "dim", "completed": "cyan"}
    for r in rows:
        table.add_row(
            r["name"], r.get("project_type", "—"),
            Text(r.get("status", "—"), style=sc.get(r.get("status", ""), "white")),
            r.get("language") or "—",
            (r.get("accessed_at") or "")[:16].replace("T", " "),
        )
    console.print(table)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
