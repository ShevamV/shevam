"""
shevam/cli.py — Typer CLI with plugin support

Usage:
  shevam <command>               built-in commands
  shevam -m <plugin_id> <cmd>   plugin sub-commands
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import os
import subprocess
import shlex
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
from .models import Project, PROJECT_STATUSES, PROJECT_TYPES, KNOWN_TOOLS
from .tui import launch

console     = Console()
err_console = Console(stderr=True, style="bold red")


def _mgr() -> ProjectManager:
    return ProjectManager(Database.get())

def _err(msg: str)  -> None: err_console.print(f"✗  {msg}")
def _ok(msg: str)   -> None: console.print(f"[bold green]✔[/]  {msg}")
def _info(msg: str) -> None: console.print(f"[dim cyan]  {msg}[/]")

def _resolve_and_quote_args(all_args: list[str]) -> str:
    """
    Resolves relative paths in arguments based on current working directory
    and returns a shell-quoted string of all arguments.
    """
    processed = []
    for arg in all_args:
        # Resolve if it doesn't start with - and is not absolute
        if not arg.startswith("-") and not os.path.isabs(arg):
            # Resolve if it exists in CWD OR looks like a path (contains . or / or \)
            # but skip if it looks like a version number and doesn't exist.
            if os.path.exists(arg) or "." in arg or "/" in arg or "\\" in arg:
                is_version = not os.path.exists(arg) and all(c.isdigit() or c == "." for c in arg)
                if not is_version:
                    arg = os.path.abspath(arg)
        processed.append(arg)
    
    if os.name == "nt":
        return subprocess.list2cmdline(processed)
    else:
        return " ".join(shlex.quote(a) for a in processed)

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


# ── Main app ───────────────────────────────────────────────────────────────────
app = typer.Typer(
    name="shevam",
    help="[bold cyan]Shevam[/] — Project & Tools Manager",
    rich_markup_mode="rich",
    no_args_is_help=True,
    add_completion=False,
)


# ── Built-in commands ──────────────────────────────────────────────────────────

@app.command()
def ui() -> None:
    """Launch the interactive Textual TUI."""
    launch()


@app.command()
def init(
    directory: str = typer.Argument(".", help="Directory to write project.json into"),
) -> None:
    """
    Initialise a project.json in a directory (like [cyan]npm init[/]).

    Does NOT register the project. Run [cyan]shevam add <dir>[/] afterwards.
    """
    dir_path = Path(directory).expanduser().resolve()
    console.print(Panel.fit(
        f"[bold cyan]shevam init[/]  ·  [dim]{dir_path}[/]",
        border_style="cyan",
    ))
    existing = dir_path / PROJECT_FILE
    if existing.exists():
        if not Confirm.ask("  [yellow]project.json already exists. Overwrite?[/]",
                           console=console, default=False):
            console.print("[dim]Aborted.[/]"); raise typer.Exit()

    console.print()
    name        = _ask("project name", default=dir_path.name, required=True)
    description = _ask("description")
    proj_type   = _choose("type", PROJECT_TYPES, "other")
    language    = _ask("language", default="")
    version     = _ask("version",  default="0.1.0")
    author      = _ask("author",   default="")
    repo_url    = _ask("repo url", default="")
    tags_raw    = _ask("tags",     default="")
    notes       = _ask("notes",    default="")
    tags        = [t.strip() for t in tags_raw.split(",") if t.strip()]

    # ── Scripts (npm-style) ──────────────────────────────────────────────
    console.print()
    console.print("  [bold cyan]scripts[/]  [dim](name: command pairs — press Enter with no name to finish)[/]")
    scripts: dict[str, str] = {}
    # Suggest sensible defaults based on type
    _script_defaults = {
        "app":     [("start", "python main.py"), ("dev", "python main.py --dev")],
        "service": [("start", "python server.py"), ("stop", "")],
        "script":  [("run", f"python {dir_path.name}.py")],
        "library": [("test", "pytest"), ("build", "python -m build")],
        "tool":    [("run", ""), ("test", "pytest")],
        "other":   [],
    }
    for sname, scmd in _script_defaults.get(proj_type, []):
        if Confirm.ask(f"  [dim]Add default script[/] [cyan]{sname}[/][dim]: {scmd or '…'}[/]?",
                       console=console, default=True):
            cmd = _ask(f"  command for '{sname}'", default=scmd) if not scmd else scmd
            if cmd:
                scripts[sname] = cmd
    while True:
        sname = _ask("  script name", default="")
        if not sname:
            break
        scmd = _ask(f"  command for '{sname}'", default="", required=True)
        scripts[sname] = scmd

    # ── Toolstack ────────────────────────────────────────────────────────
    console.print()
    console.print("  [bold cyan]toolstack[/]  [dim](comma-separated tools/frameworks, e.g. Python, Docker, PostgreSQL)[/]")
    console.print(f"  [dim]known: {', '.join(KNOWN_TOOLS[:16])}…[/]")
    toolstack_raw = _ask("  tools", default=language if language else "")
    toolstack = [t.strip() for t in toolstack_raw.split(",") if t.strip()]

    console.print()
    console.print("[dim]─────────────────────────────────[/]")
    console.print(f"  [bold]name[/]  {name}   [bold]type[/]  {proj_type}   [bold]lang[/]  {language or '—'}")
    console.print(f"  [bold]path[/]  {dir_path}")
    if scripts:
        console.print(f"  [bold]scripts[/]  " +
                      "  ".join(f"[cyan]{k}[/]" for k in scripts))
    if toolstack:
        console.print(f"  [bold]stack[/]  {', '.join(toolstack)}")
    console.print("[dim]─────────────────────────────────[/]\n")

    if not Confirm.ask("  Write project.json?", console=console, default=True):
        console.print("[dim]Aborted.[/]"); raise typer.Exit()

    from .plugin_engine import engine, hooks
    engine.load_all()

    mgr  = _mgr()
    proj = Project(name=name, description=description, path=str(dir_path),
                   project_type=proj_type, language=language, version=version,
                   author=author, repo_url=repo_url, tags=tags, notes=notes,
                   scripts=scripts, toolstack=toolstack)
    ctx = {"name": proj.name, "path": proj.path}
    hooks.fire("before_init", ctx)
    pf_path = mgr.init(proj)
    hooks.fire("after_init", ctx)
    _ok(f"Written  →  {pf_path}")
    if scripts:
        _info(f"Scripts: " + "  ".join(f"[cyan]{k}[/]" for k in scripts))
        _info(f"Run scripts with:  [cyan]shevam run {name} <script>[/]")
    _info(f"Run  [cyan]shevam add {directory}[/]  to register in the database.")


@app.command()
def add(
    directory: str = typer.Argument(".", help="Directory containing project.json"),
) -> None:
    """
    Register a project from its project.json into the database.
    """
    from .plugin_engine import engine, hooks
    engine.load_all()
    mgr = _mgr()
    try:
        ctx = {"directory": directory}
        hooks.fire("before_add_from_dir", ctx)
        proj = mgr.add_from_dir(directory)
        hooks.fire("after_add", {"name": proj.name, "path": proj.path,
                                  "project_type": proj.project_type})
        _ok(f"Registered  '{proj.name}'  →  ~/.shevam/db.json")
    except ProjectFileNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)
    except ProjectExistsError as e:
        _err(str(e)); raise typer.Exit(1)


@app.command(name="list")
def list_projects(
    status: Optional[str] = typer.Option(None, "-s", "--status"),
    type_:  Optional[str] = typer.Option(None, "-t", "--type"),
) -> None:
    """List all registered projects."""
    mgr      = _mgr()
    projects = mgr.list_all()
    if status: projects = [p for p in projects if p.status == status]
    if type_:  projects = [p for p in projects if p.project_type == type_]
    if not projects:
        console.print("[dim]no projects found.[/]"); return

    t = Table(title=f"[bold cyan]shevam[/]  ·  {len(projects)} project(s)",
              border_style="cyan", header_style="bold cyan", show_lines=False)
    t.add_column("NAME", style="bold"); t.add_column("TYPE", style="cyan")
    t.add_column("STATUS"); t.add_column("LANG", style="dim")
    t.add_column("VER",  style="dim"); t.add_column("PATH", style="dim", max_width=32)
    t.add_column("UPDATED", style="dim")

    sc = {"active": "green", "paused": "yellow", "archived": "dim", "completed": "cyan"}
    for p in projects:
        t.add_row(p.name, p.project_type, Text(p.status, style=sc.get(p.status, "white")),
                  p.language or "—", p.version, p.path or "—", (p.updated_at or "")[:10])
    console.print(t)


@app.command()
def search(
    query: str = typer.Argument(..., help="Query to search for in name, description, tags, toolstacks, etc."),
) -> None:
    """Search for projects in the database."""
    mgr      = _mgr()
    projects = mgr.search(query)
    
    if not projects:
        console.print(f"[dim]No projects found matching '[cyan]{query}[/]'.[/]"); return

    t = Table(title=f"[bold cyan]shevam search[/]  ·  '[cyan]{query}[/]'  ·  {len(projects)} result(s)",
              border_style="cyan", header_style="bold cyan", show_lines=False)
    t.add_column("NAME", style="bold"); t.add_column("TYPE", style="cyan")
    t.add_column("STATUS"); t.add_column("LANG", style="dim")
    t.add_column("TAGS", style="dim", max_width=32)
    t.add_column("PATH", style="dim", max_width=32)

    sc = {"active": "green", "paused": "yellow", "archived": "dim", "completed": "cyan"}
    for p in projects:
        t.add_row(
            p.name, p.project_type, 
            Text(p.status, style=sc.get(p.status, "white")),
            p.language or "—",
            ", ".join(p.tags) if p.tags else "—",
            p.path or "—"
        )
    console.print(t)


@app.command()
def show(name: str = typer.Argument(...)) -> None:
    """Show full details for a single project."""
    try:
        p = _mgr().get(name)
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)
    sc = {"active": "green", "paused": "yellow", "archived": "dim", "completed": "cyan"}
    lines = [
        f"[bold]{p.name}[/]   [{sc.get(p.status,'white')}]{p.status}[/]   [dim]{p.project_type}[/]",
        f"[dim]{p.description or 'no description'}[/]", "",
        f"[bold]lang[/]  {p.language or '—'}   [bold]ver[/]  {p.version}   [bold]author[/]  {p.author or '—'}",
        f"[bold]path[/]  {p.path or '—'}", f"[bold]repo[/]  {p.repo_url or '—'}",
        f"[bold]tags[/]  {', '.join(p.tags) if p.tags else '—'}",
        f"[bold]notes[/] {p.notes or '—'}",
    ]
    if p.toolstack:
        lines.append(f"[bold]stack[/] {', '.join(p.toolstack)}")
    if p.scripts:
        lines.append("")
        lines.append("[bold]scripts[/]")
        for sname, scmd in p.scripts.items():
            lines.append(f"  [cyan]{sname:<14}[/]  {scmd}")
    lines += ["", f"[dim]created {p.created_at}   updated {p.updated_at}[/]"]
    console.print(Panel("\n".join(lines), title=f"◈ {p.name}", border_style="cyan"))


@app.command()
def wd(
    name: Optional[str] = typer.Argument(None, help="Project name (defaults to current dir)"),
) -> None:
    """Open project directory in file explorer."""
    try:
        path = _mgr().resolve_path(name) if name else os.getcwd()
        if name and _mgr().exists(name):
            path = _mgr().get(name).path or path
        
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            _err(f"Path does not exist: {path}"); raise typer.Exit(1)

        _info(f"Opening explorer: {path}")
        if os.name == "nt":
            os.startfile(path)
        elif os.name == "posix":
            subprocess.Popen(["xdg-open", path])
        else:
            subprocess.Popen(["open", path])
    except Exception as e:
        _err(f"Error: {e}"); raise typer.Exit(1)


@app.command()
def term(
    name: Optional[str] = typer.Argument(None, help="Project name (defaults to current dir)"),
) -> None:
    """Open a new terminal in project directory."""
    try:
        path = _mgr().resolve_path(name) if name else os.getcwd()
        if name and _mgr().exists(name):
            path = _mgr().get(name).path or path
            
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            _err(f"Path does not exist: {path}"); raise typer.Exit(1)

        _info(f"Opening terminal: {path}")
        if os.name == "nt":
            subprocess.Popen(["cmd", "/c", "start", "cmd"], cwd=path)
        elif os.name == "posix":
            # Try common terminals
            for term_bin in ["gnome-terminal", "konsole", "xfce4-terminal", "xterm"]:
                if subprocess.run(["which", term_bin], capture_output=True).returncode == 0:
                    subprocess.Popen([term_bin], cwd=path)
                    return
            _err("No supported terminal found (gnome-terminal, konsole, etc.)")
        else:
            subprocess.Popen(["open", "-a", "Terminal", path])
    except Exception as e:
        _err(f"Error: {e}"); raise typer.Exit(1)


@app.command()
def remove(
    name:  str  = typer.Argument(...),
    force: bool = typer.Option(False, "-f", "--force"),
) -> None:
    """Remove a project from the registry."""
    from .plugin_engine import engine, hooks
    engine.load_all()
    mgr = _mgr()
    if not mgr.exists(name):
        _err(f"No project named '{name}'."); raise typer.Exit(1)
    if not force:
        if not Confirm.ask(f"  [yellow]Remove '{name}'?[/]", console=console, default=False):
            console.print("[dim]Aborted.[/]"); raise typer.Exit()
    ctx = {"name": name}
    if not hooks.fire_until_false("before_remove", ctx):
        _err("Remove aborted by a plugin."); raise typer.Exit(1)
    try:
        mgr.remove(name)
        hooks.fire("after_remove", {"name": name})
        _ok(f"Removed '{name}'.")
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)


@app.command()
def update(
    name:         str           = typer.Argument(...),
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
    """Update fields of a registered project (also rewrites project.json)."""
    from .plugin_engine import engine, hooks
    engine.load_all()
    mgr = _mgr()
    if not mgr.exists(name):
        _err(f"No project named '{name}'."); raise typer.Exit(1)

    fields: dict = {}
    if description  is not None: fields["description"]  = description
    if path         is not None: fields["path"]          = mgr.resolve_path(path)
    if project_type is not None:
        if project_type not in PROJECT_TYPES:
            _err(f"Invalid type. Choose: {PROJECT_TYPES}"); raise typer.Exit(1)
        fields["project_type"] = project_type
    if status is not None:
        if status not in PROJECT_STATUSES:
            _err(f"Invalid status. Choose: {PROJECT_STATUSES}"); raise typer.Exit(1)
        fields["status"] = status
    if language is not None: fields["language"] = language
    if version  is not None: fields["version"]  = version
    if author   is not None: fields["author"]   = author
    if repo_url is not None: fields["repo_url"] = repo_url
    if notes    is not None: fields["notes"]    = notes

    if not fields:
        console.print("[yellow]No fields supplied. Use --help.[/]"); raise typer.Exit()

    if not hooks.fire_until_false("before_update", {"name": name, "fields": fields}):
        _err("Update aborted by a plugin."); raise typer.Exit(1)
    try:
        mgr.update(name, fields)
        hooks.fire("after_update", {"name": name})
        _ok(f"'{name}' updated.")
        for k, v in fields.items():
            _info(f"{k}  →  {v}")
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)


@app.command()
def recent(limit: int = typer.Option(8, "-n")) -> None:
    """Show recently accessed projects."""
    rows = _mgr().get_recent(limit)
    if not rows:
        console.print("[dim]no recent activity.[/]"); return
    t = Table(title="[bold cyan]recent activity[/]",
              border_style="cyan", header_style="bold cyan")
    t.add_column("PROJECT", style="bold"); t.add_column("TYPE", style="cyan")
    t.add_column("STATUS"); t.add_column("LANG", style="dim")
    t.add_column("ACCESSED", style="dim")
    sc = {"active": "green", "paused": "yellow", "archived": "dim", "completed": "cyan"}
    for r in rows:
        t.add_row(r["name"], r.get("project_type", "—"),
                  Text(r.get("status", "—"), style=sc.get(r.get("status", ""), "white")),
                  r.get("language") or "—",
                  (r.get("accessed_at") or "")[:16].replace("T", " "))
    console.print(t)


# ── Scripts / run ──────────────────────────────────────────────────────────────

@app.command(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def run(
    ctx: typer.Context,
    name:        str           = typer.Argument(..., help="Project name"),
    script_name: str           = typer.Argument(..., help="Script name to run"),
    args:        Optional[list[str]] = typer.Argument(None, help="Extra arguments to pass to the script"),
    dry_run:     bool          = typer.Option(False, "--dry-run", "-n",
                                              help="Print command without running"),
    cwd_override: Optional[str] = typer.Option(None, "--cwd",
                                               help="Override working directory"),
) -> None:
    """
    Run a named script defined in project.json.

    Example: [cyan]shevam run myapp start --port 8080[/]
    """
    import subprocess
    try:
        p = _mgr().get(name)
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)

    if not p.scripts:
        _err(f"'{name}' has no scripts. Use [cyan]shevam script add {name} <name> <cmd>[/]")
        raise typer.Exit(1)

    if script_name not in p.scripts:
        _err(f"Script '{script_name}' not found in '{name}'.")
        console.print(f"  Available: " + "  ".join(f"[cyan]{s}[/]" for s in p.scripts))
        raise typer.Exit(1)

    command = p.scripts[script_name]
    
    # Combine positional args and unknown options (extra_args)
    all_args = (args or []) + ctx.args
    if all_args:
        command += " " + _resolve_and_quote_args(all_args)
    
    cwd     = cwd_override or p.path or None

    console.print(f"  [bold cyan]▶ {name}[/] [dim]·[/] [cyan]{script_name}[/]")
    console.print(f"  [dim]{command}[/]")
    if cwd:
        console.print(f"  [dim]cwd: {cwd}[/]")
    console.print()

    if dry_run:
        _info("Dry run — command not executed.")
        return

    try:
        result = subprocess.run(
            command, shell=True, cwd=cwd or None,
        )
        if result.returncode != 0:
            _err(f"Script '{script_name}' exited with code {result.returncode}")
            raise typer.Exit(result.returncode)
    except FileNotFoundError as e:
        _err(f"Could not run script: {e}"); raise typer.Exit(1)


# ── Script management ──────────────────────────────────────────────────────────

script_app = typer.Typer(name="script", help="Manage project scripts")
app.add_typer(script_app)


@script_app.command("list")
def script_list(name: str = typer.Argument(..., help="Project name")) -> None:
    """List all scripts for a project."""
    try:
        p = _mgr().get(name)
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)
    if not p.scripts:
        console.print(f"[dim]'{name}' has no scripts.[/]"); return
    t = Table(title=f"[bold cyan]scripts · {name}[/]",
              border_style="cyan", header_style="bold cyan")
    t.add_column("NAME", style="cyan"); t.add_column("COMMAND")
    for sname, scmd in p.scripts.items():
        t.add_row(sname, scmd)
    console.print(t)


@script_app.command("add")
def script_add(
    name:        str = typer.Argument(..., help="Project name"),
    script_name: str = typer.Argument(..., help="Script name"),
    command:     str = typer.Argument(..., help="Shell command to run"),
) -> None:
    """Add or update a script in a project."""
    mgr = _mgr()
    try:
        p = mgr.get(name)
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)
    scripts = dict(p.scripts or {})
    scripts[script_name] = command
    mgr.update(name, {"scripts": scripts})
    _ok(f"Script '{script_name}' set for '{name}'.")
    _info(f"Run with:  [cyan]shevam run {name} {script_name}[/]")


@script_app.command("remove")
def script_remove(
    name:        str  = typer.Argument(..., help="Project name"),
    script_name: str  = typer.Argument(..., help="Script name"),
    force:       bool = typer.Option(False, "-f"),
) -> None:
    """Remove a script from a project."""
    mgr = _mgr()
    try:
        p = mgr.get(name)
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)
    if script_name not in (p.scripts or {}):
        _err(f"Script '{script_name}' not found."); raise typer.Exit(1)
    if not force:
        if not Confirm.ask(f"  Remove script '{script_name}' from '{name}'?",
                           console=console, default=False):
            console.print("[dim]Aborted.[/]"); raise typer.Exit()
    scripts = dict(p.scripts)
    del scripts[script_name]
    mgr.update(name, {"scripts": scripts})
    _ok(f"Script '{script_name}' removed from '{name}'.")


@script_app.command("run", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def script_run_alias(
    ctx: typer.Context,
    name:        str = typer.Argument(..., help="Project name"),
    script_name: str = typer.Argument(..., help="Script name"),
    args:        Optional[list[str]] = typer.Argument(None, help="Extra arguments to pass"),
) -> None:
    """Alias for [cyan]shevam run <project> <script>[/]."""
    import subprocess
    try:
        p = _mgr().get(name)
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)
    if script_name not in (p.scripts or {}):
        _err(f"Script '{script_name}' not found."); raise typer.Exit(1)
    
    command = p.scripts[script_name]
    
    # Combine positional args and unknown options (extra_args)
    all_args = (args or []) + ctx.args
    if all_args:
        command += " " + _resolve_and_quote_args(all_args)
    
    console.print(f"  [bold cyan]▶ {name}[/] [dim]·[/] [cyan]{script_name}[/]  [dim]{command}[/]\n")
    result = subprocess.run(command, shell=True, cwd=p.path or None)
    if result.returncode != 0:
        raise typer.Exit(result.returncode)


# ── Toolstack management ───────────────────────────────────────────────────────

stack_app = typer.Typer(name="stack", help="Manage project toolstack")
app.add_typer(stack_app)


@stack_app.command("show")
def stack_show(name: str = typer.Argument(...)) -> None:
    """Show toolstack for a project."""
    try:
        p = _mgr().get(name)
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)
    if not p.toolstack:
        console.print(f"[dim]'{name}' has no toolstack defined.[/]"); return
    console.print(Panel(
        "  " + "  ".join(f"[cyan]{t}[/]" for t in p.toolstack),
        title=f"◈ toolstack · {name}", border_style="cyan",
    ))


@stack_app.command("set")
def stack_set(
    name:      str       = typer.Argument(..., help="Project name"),
    tools:     list[str] = typer.Argument(..., help="Tool names"),
) -> None:
    """Set (replace) toolstack for a project."""
    mgr = _mgr()
    try:
        mgr.get(name)
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)
    mgr.update(name, {"toolstack": list(tools)})
    _ok(f"Toolstack updated for '{name}'.")


@stack_app.command("add")
def stack_add(
    name:  str       = typer.Argument(..., help="Project name"),
    tools: list[str] = typer.Argument(..., help="Tools to add"),
) -> None:
    """Add tools to project toolstack."""
    mgr = _mgr()
    try:
        p = mgr.get(name)
    except ProjectNotFoundError as e:
        _err(str(e)); raise typer.Exit(1)
    existing = list(p.toolstack or [])
    added = []
    for t in tools:
        if t not in existing:
            existing.append(t); added.append(t)
    mgr.update(name, {"toolstack": existing})
    _ok(f"Added: {', '.join(added) if added else 'none (already present)'}")


@stack_app.command("compare")
def stack_compare(
    names: list[str] = typer.Argument(..., help="Two or more project names"),
) -> None:
    """Compare toolstacks across multiple projects."""
    mgr = _mgr()
    projects = []
    for n in names:
        try:
            projects.append(mgr.get(n))
        except ProjectNotFoundError as e:
            _err(str(e)); raise typer.Exit(1)

    # Gather all unique tools
    all_tools: set[str] = set()
    for p in projects:
        all_tools.update(p.toolstack or [])
    if not all_tools:
        console.print("[dim]No toolstack data found.[/]"); return

    t = Table(title="[bold cyan]toolstack comparison[/]",
              border_style="cyan", header_style="bold cyan")
    t.add_column("TOOL", style="cyan")
    for p in projects:
        t.add_column(p.name, justify="center")

    for tool in sorted(all_tools):
        row = [tool]
        for p in projects:
            row.append("[green]✔[/]" if tool in (p.toolstack or []) else "[dim]—[/]")
        t.add_row(*row)
    console.print(t)


# ── Plugin management commands ──────────────────────────────────────────────────

plugin_app = typer.Typer(name="plugin", help="Manage Shevam plugins")
app.add_typer(plugin_app)


@plugin_app.command("list")
def plugin_list() -> None:
    """List all discovered/loaded plugins."""
    from .plugin_engine import engine
    engine.load_all()
    t = Table(title="[bold cyan]Plugins[/]",
              border_style="cyan", header_style="bold cyan")
    t.add_column("ID"); t.add_column("NAME"); t.add_column("VER")
    t.add_column("DESCRIPTION"); t.add_column("STATUS")

    if not engine.loaded() and not engine.errors():
        console.print("[dim]no plugins found.[/]"); return

    for pid, p in engine.loaded().items():
        t.add_row(pid, p.plugin_name, p.version,
                  p.description[:48], Text("● loaded", style="green"))
    for pid, err in engine.errors().items():
        t.add_row(pid, "—", "—", err[:48], Text("✕ error", style="red"))
    console.print(t)


@plugin_app.command("install")
def plugin_install(
    source: str = typer.Argument(..., help="Path to plugin directory")
) -> None:
    """Install a user plugin from a local directory."""
    from .plugin_engine import engine
    src = Path(source).expanduser().resolve()
    try:
        pid = engine.install_user_plugin(src)
        _ok(f"Plugin '{pid}' installed to ~/.shevam/plugins/{pid}/")
        _info("Restart shevam to activate it.")
    except Exception as e:
        _err(str(e)); raise typer.Exit(1)


@plugin_app.command("disable")
def plugin_disable(
    plugin_id: str = typer.Argument(..., help="Plugin ID to disable")
) -> None:
    """Disable a plugin (persisted in ~/.shevam/plugins.json)."""
    from .plugin_engine import engine
    engine.load_all()
    engine.disable(plugin_id)
    _ok(f"Plugin '{plugin_id}' disabled.")


@plugin_app.command("enable")
def plugin_enable(
    plugin_id: str = typer.Argument(..., help="Plugin ID to enable")
) -> None:
    """Re-enable a disabled plugin."""
    from .plugin_engine import engine
    engine.load_all()
    engine.enable(plugin_id)
    _ok(f"Plugin '{plugin_id}' enabled.")


# ── Error log commands ──────────────────────────────────────────────────────────

log_app = typer.Typer(name="logs", help="View and manage the shevam error log")
app.add_typer(log_app)


@log_app.command("show")
def logs_show(
    limit:  int            = typer.Option(50,   "-n", help="Number of entries to show"),
    level:  Optional[str]  = typer.Option(None, "-l", "--level",
                                          help="Filter: ERROR | WARN | INFO"),
    source: Optional[str]  = typer.Option(None, "-s", "--source",
                                          help="Filter by source (e.g. git_info)"),
    errors_only: bool      = typer.Option(False, "-e", "--errors",
                                          help="Show only ERROR entries"),
) -> None:
    """Show recent entries from ~/.shevam/shevam.log."""
    from .error_log import read_log, LOG_PATH
    if errors_only:
        level = "ERROR"
    entries = read_log(limit=limit, level=level)
    if source:
        entries = [e for e in entries if e.get("source") == source]
    if not entries:
        console.print(f"[dim]No log entries found.  (log: {LOG_PATH})[/]")
        return

    level_styles = {"ERROR": "bold red", "WARN": "yellow", "INFO": "dim cyan"}
    t = Table(
        title=f"[bold cyan]shevam log[/]  [dim]({LOG_PATH})[/]",
        border_style="cyan", header_style="bold cyan",
        show_lines=False,
    )
    t.add_column("TIME",   style="dim",  width=20, no_wrap=True)
    t.add_column("LEVEL",  width=7)
    t.add_column("SOURCE", style="cyan", width=16, no_wrap=True)
    t.add_column("MESSAGE")

    for e in entries:
        lvl   = e.get("level", "INFO")
        style = level_styles.get(lvl, "white")
        t.add_row(
            e.get("ts", ""),
            Text(lvl, style=style),
            e.get("source", ""),
            e.get("msg", ""),
        )
    console.print(t)

    # Print detail for any errors
    errors = [e for e in entries if e.get("level") == "ERROR" and e.get("detail")]
    if errors and not level and not errors_only:
        console.print(f"\n[dim]{len(errors)} error(s) have detail — run [bold]shevam logs detail[/] to expand[/]")


@log_app.command("detail")
def logs_detail(
    limit:  int           = typer.Option(10,   "-n", help="How many error entries"),
    source: Optional[str] = typer.Option(None, "-s", help="Filter by source"),
) -> None:
    """Show full stack traces for recent ERROR entries."""
    from .error_log import read_log
    entries = read_log(limit=200, level="ERROR")
    if source:
        entries = [e for e in entries if e.get("source") == source]
    entries = entries[:limit]
    if not entries:
        console.print("[dim]No error entries.[/]"); return

    for e in entries:
        console.print(Panel(
            f"[dim]{e.get('detail') or '(no detail)'}[/]",
            title=f"[bold red]{e.get('ts','')}[/]  [red]{e.get('source','')}[/]  "
                  f"[white]{e.get('msg','')}[/]",
            border_style="red",
        ))


@log_app.command("clear")
def logs_clear(
    force: bool = typer.Option(False, "-f", "--force", help="Skip confirmation"),
) -> None:
    """Clear the shevam log file."""
    from .error_log import clear_log, LOG_PATH
    if not force:
        from rich.prompt import Confirm
        if not Confirm.ask(f"  Clear {LOG_PATH}?", console=console, default=False):
            console.print("[dim]Aborted.[/]"); raise typer.Exit()
    clear_log()
    _ok(f"Log cleared: {LOG_PATH}")


@log_app.command("path")
def logs_path() -> None:
    """Print the log file path."""
    from .error_log import LOG_PATH
    console.print(str(LOG_PATH))


# ── Module mode: shevam -m <plugin_id> <cmd> ──────────────────────────────────

@app.callback(invoke_without_command=True)
def main_callback(
    ctx: typer.Context = typer.Option(None, is_eager=False),
    module: Optional[str] = typer.Option(
        None, "-m",
        help="Run a plugin module command: shevam -m <plugin_id> <command>",
    ),
) -> None:
    pass


def _build_module_app() -> None:
    """
    After plugins are loaded, mount each plugin's CLI app as a sub-command
    under a module dispatcher so `shevam -m stats_widget summary` works.
    """
    from .plugin_engine import engine, cli_registry
    engine.load_all()

    # Also add any top-level commands registered by plugins
    for cmd_def in cli_registry.commands():
        app.command(**cmd_def["kwargs"])(cmd_def["fn"])

    # Mount each plugin's Typer sub-app at shevam plugin_id <cmd>
    for pid, sub_app in cli_registry.apps().items():
        try:
            app.add_typer(sub_app, name=pid)
        except Exception:
            pass


def main() -> None:
    import sys
    # Check for -m flag and route to plugin module
    if "-m" in sys.argv:
        idx = sys.argv.index("-m")
        if idx + 1 < len(sys.argv):
            plugin_id = sys.argv[idx + 1]
            # Remove -m <plugin_id> from argv and route remaining args
            remaining = sys.argv[idx + 2:]
            sys.argv = [sys.argv[0], plugin_id] + remaining
            _build_module_app()
            app()
            return

    _build_module_app()
    app()


if __name__ == "__main__":
    main()
