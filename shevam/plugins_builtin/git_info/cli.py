from __future__ import annotations
import subprocess
from pathlib import Path
import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

cli_app = typer.Typer(name="git_info", help="Simple git info (subprocess)")

def _git_info(path):
    if not path or not Path(path).is_dir():
        return "—","no path"
    try:
        branch = subprocess.check_output(["git","-C",path,"rev-parse","--abbrev-ref","HEAD"],
            stderr=subprocess.DEVNULL,text=True,timeout=3).strip()
        out = subprocess.check_output(["git","-C",path,"status","--porcelain"],
            stderr=subprocess.DEVNULL,text=True,timeout=3).strip()
        return branch,("clean" if not out else f"{len(out.splitlines())} changes")
    except Exception:
        return "—","not a repo"

@cli_app.command("status")
def cmd_status(name: str = typer.Argument(..., help="Project name or 'all'")) -> None:
    """Show git status."""
    from shevam.db import Database
    console = Console()
    db = Database.get()
    projects = db.all_projects() if name=="all" else [db.get_project(name)]
    projects = [p for p in projects if p]
    if not projects: console.print("[red]not found[/]"); return
    t = Table(border_style="cyan", header_style="bold cyan")
    t.add_column("PROJECT"); t.add_column("BRANCH"); t.add_column("STATUS"); t.add_column("PATH",max_width=35)
    for p in projects:
        branch, status = _git_info(p.get("path",""))
        t.add_row(p["name"],branch,Text(status,style="green" if status=="clean" else "yellow"),p.get("path","—"))
    console.print(t)
