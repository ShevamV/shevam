from __future__ import annotations
from pathlib import Path
import subprocess
from textual.widgets import Static, DataTable
from textual.containers import Vertical
from rich.text import Text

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

class GitInfoView(Vertical):
    DEFAULT_CSS = """
    GitInfoView { padding: 1 2; }
    #git-title { color: #00ff88; text-style: bold; border-bottom: solid #0a3020; height: 2; }
    #git-table { height: 1fr; }
    """
    def compose(self):
        yield Static("◈  GIT STATUS  ·  project repositories", id="git-title")
        yield DataTable(id="git-table", cursor_type="row")
    def on_mount(self):
        dt = self.query_one("#git-table", DataTable)
        dt.add_columns("PROJECT","BRANCH","STATUS","PATH")
        self._refresh()
    def _refresh(self):
        from shevam.db import Database
        dt = self.query_one("#git-table", DataTable)
        dt.clear()
        for p in Database.get().all_projects():
            path = p.get("path","")
            branch, status = _git_info(path)
            sc = "#00ff88" if status=="clean" else "#ffcc00"
            dt.add_row(Text(p["name"],style="bold #a0ffb0"),branch,
                       Text(status,style=sc),(path or "—")[-30:],key=p["name"])
