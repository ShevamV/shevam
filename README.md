# Shevam 🗂️

**Shevam** is a modular project & tools management CLI built with [Typer](https://typer.tiangolo.com/) and [Textual](https://textual.textualize.io/), backed by [TinyDB](https://tinydb.readthedocs.io/).

---

## Features

| Command | Description |
|---------|-------------|
| `shevam init` | Interactive wizard (like `npm init`) to register a project |
| `shevam add <name>` | Non-interactive add via flags |
| `shevam list` | Table view of all projects |
| `shevam show <name>` | Full details panel for one project |
| `shevam remove <name>` | Remove a project (with confirmation) |
| `shevam update <name>` | Update individual fields (placeholder-ready) |
| `shevam ui` | Launch the full Textual TUI |

---

## Installation

```bash
pip install -e .
# or
pip install .
```

Requires **Python 3.10+**.

---

## Quick Start

```bash
# Interactive wizard
shevam init

# One-liner add
shevam add myapp -d "My awesome app" -t app -l Python --tag cli --tag tools

# List projects
shevam list

# Filter by status / type
shevam list --status active --type app

# Inspect a project
shevam show myapp

# Update fields (placeholder logic, extend as needed)
shevam update myapp --status paused --ver 0.2.0

# Remove
shevam remove myapp

# Launch full TUI
shevam ui
```

---

## Architecture

```
shevam/
├── __init__.py      # Package metadata
├── cli.py           # Typer CLI commands (entrypoint)
├── tui.py           # Textual TUI (ShevamApp + screens)
├── manager.py       # ProjectManager — all business logic
├── models.py        # Project dataclass + enums
└── db.py            # Database (TinyDB singleton wrapper)
```

### Design principles

- **Separation of concerns** — CLI, TUI, business logic, storage are independent layers.
- **Singleton DB** — `Database.get()` returns the same instance app-wide.
- **Modular** — swap TinyDB for SQLite / SQLAlchemy with changes only to `db.py`.
- **Placeholder paths** — `ProjectManager.resolve_path()` expands `~` and resolves absolute paths. Future: scaffold directories, open in editor, etc.
- **Update placeholder** — `shevam update` passes the field dict straight to `manager.update()`; add validation / hooks there without touching the CLI.

---

## Data location

Projects are stored in `~/.shevam/db.json`.

---

## TUI Key Bindings

| Key | Action |
|-----|--------|
| `a` | Add project |
| `e` | Edit selected project |
| `r` | Remove selected project |
| `q` | Quit |
| `F5` | Refresh list |
