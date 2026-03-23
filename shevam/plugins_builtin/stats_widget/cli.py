from __future__ import annotations
import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from collections import Counter

console = Console()
cli_app = typer.Typer(name="stats", help="Project statistics & toolstack analysis")


@cli_app.command("summary")
def cmd_summary() -> None:
    """Show project type/language/status breakdown."""
    from shevam.db import Database
    projects = Database.get().all_projects()
    if not projects: console.print("[dim]no projects[/]"); return

    types    = Counter(p.get("project_type", "other") for p in projects)
    statuses = Counter(p.get("status", "active")      for p in projects)
    langs    = Counter(p.get("language", "")           for p in projects if p.get("language"))

    t = Table(title="[cyan]Project Stats[/]", border_style="cyan", header_style="bold cyan")
    t.add_column("CATEGORY"); t.add_column("VALUE"); t.add_column("COUNT", style="cyan")
    for tp, c in types.most_common():    t.add_row("type",     tp, str(c))
    for st, c in statuses.most_common(): t.add_row("status",   st, str(c))
    for lg, c in langs.most_common(5):   t.add_row("language", lg, str(c))
    console.print(t)


@cli_app.command("toolstack")
def cmd_toolstack(
    top: int = typer.Option(10, "-n", help="How many tools to show"),
) -> None:
    """Aggregate toolstack usage across all projects."""
    from shevam.db import Database
    projects = Database.get().all_projects()
    if not projects: console.print("[dim]no projects[/]"); return

    tool_counts: Counter = Counter()
    tool_projects: dict[str, list[str]] = {}
    for p in projects:
        for tool in (p.get("toolstack") or []):
            tool_counts[tool] += 1
            tool_projects.setdefault(tool, []).append(p.get("name", "?"))

    if not tool_counts:
        console.print("[dim]no toolstack data — run `shevam init` or `shevam stack add`[/]")
        return

    t = Table(title="[cyan]Toolstack Usage[/]", border_style="cyan",
              header_style="bold cyan", show_lines=False)
    t.add_column("TOOL",     style="cyan")
    t.add_column("COUNT",    style="bold", justify="right")
    t.add_column("BAR")
    t.add_column("PROJECTS", style="dim")

    max_c = max(tool_counts.values(), default=1)
    for tool, c in tool_counts.most_common(top):
        bar_len = max(1, round(c / max_c * 16))
        bar = Text("█" * bar_len, style="#00ccaa")
        projs = ", ".join(tool_projects.get(tool, [])[:4])
        if len(tool_projects.get(tool, [])) > 4:
            projs += f" +{len(tool_projects[tool]) - 4}"
        t.add_row(tool, str(c), bar, projs)
    console.print(t)


@cli_app.command("compare")
def cmd_compare(
    names: list[str] = typer.Argument(..., help="Project names to compare"),
) -> None:
    """Compare toolstacks and scripts between projects."""
    from shevam.db import Database
    db = Database.get()
    projects = []
    for name in names:
        p = db.get_project(name)
        if not p:
            console.print(f"[red]✗[/]  Project '{name}' not found."); continue
        p["name"] = name
        projects.append(p)

    if len(projects) < 2:
        console.print("[yellow]Need at least 2 projects to compare.[/]"); return

    # ── Toolstack comparison ──
    all_tools: set[str] = set()
    for p in projects:
        all_tools.update(p.get("toolstack") or [])

    if all_tools:
        t = Table(title="[cyan]Toolstack Comparison[/]", border_style="cyan",
                  header_style="bold cyan")
        t.add_column("TOOL", style="cyan")
        for p in projects:
            t.add_column(p["name"], justify="center")
        for tool in sorted(all_tools):
            row = [tool]
            for p in projects:
                row.append("[green]✔[/]" if tool in (p.get("toolstack") or []) else "[dim]—[/]")
            t.add_row(*row)
        console.print(t)

    # ── Scripts comparison ──
    all_scripts: set[str] = set()
    for p in projects:
        all_scripts.update((p.get("scripts") or {}).keys())

    if all_scripts:
        console.print()
        t2 = Table(title="[cyan]Scripts Comparison[/]", border_style="cyan",
                   header_style="bold cyan")
        t2.add_column("SCRIPT", style="cyan")
        for p in projects:
            t2.add_column(p["name"])
        for script in sorted(all_scripts):
            row = [script]
            for p in projects:
                cmd = (p.get("scripts") or {}).get(script, "")
                row.append(Text(cmd[:30], style="#a0ffb0") if cmd else Text("—", style="dim"))
            t2.add_row(*row)
        console.print(t2)


@cli_app.command("scripts")
def cmd_scripts(
    name: str | None = typer.Argument(None, help="Project name (all if omitted)"),
) -> None:
    """List all scripts, optionally filtered by project."""
    from shevam.db import Database
    db = Database.get()

    if name:
        p = db.get_project(name)
        if not p:
            console.print(f"[red]✗[/]  Project '{name}' not found."); return
        scripts = p.get("scripts") or {}
        if not scripts:
            console.print(f"[dim]'{name}' has no scripts.[/]"); return
        t = Table(title=f"[cyan]scripts · {name}[/]", border_style="cyan",
                  header_style="bold cyan")
        t.add_column("NAME", style="cyan"); t.add_column("COMMAND")
        for sname, scmd in scripts.items():
            t.add_row(sname, scmd)
        console.print(t)
        return

    # All projects
    projects = db.all_projects()
    has_any  = False
    t = Table(title="[cyan]All Scripts[/]", border_style="cyan",
              header_style="bold cyan", show_lines=False)
    t.add_column("PROJECT", style="bold"); t.add_column("SCRIPT", style="cyan")
    t.add_column("COMMAND")
    for p in projects:
        for sname, scmd in (p.get("scripts") or {}).items():
            t.add_row(p.get("name", "?"), sname, scmd)
            has_any = True
    if has_any:
        console.print(t)
    else:
        console.print("[dim]no scripts defined in any project.[/]")
