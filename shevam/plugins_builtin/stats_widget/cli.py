from __future__ import annotations
import typer
cli_app = typer.Typer(name="stats", help="Project statistics")

@cli_app.command("summary")
def cmd_summary() -> None:
    """Show project type/language breakdown."""
    from rich.console import Console
    from rich.table import Table
    from collections import Counter
    from shevam.db import Database
    console  = Console()
    projects = Database.get().all_projects()
    if not projects: console.print("[dim]no projects[/]"); return
    types    = Counter(p.get("project_type","other") for p in projects)
    statuses = Counter(p.get("status","active")      for p in projects)
    langs    = Counter(p.get("language","")           for p in projects if p.get("language"))
    t = Table(title="[cyan]Project Stats[/]", border_style="cyan", header_style="bold cyan")
    t.add_column("CATEGORY"); t.add_column("VALUE"); t.add_column("COUNT", style="cyan")
    for tp, c in types.most_common():    t.add_row("type",     tp, str(c))
    for st, c in statuses.most_common(): t.add_row("status",   st, str(c))
    for lg, c in langs.most_common(5):   t.add_row("language", lg, str(c))
    console.print(t)
