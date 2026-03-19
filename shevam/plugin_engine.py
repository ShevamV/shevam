"""
shevam/plugin_engine.py — Plugin Engine

Plugin capabilities:
  1. Dashboard widgets   — add Textual widgets to the dashboard panel
  2. CLI commands        — register Typer sub-apps (shevam -m <plugin> <cmd>)
  3. TUI views           — add new views/screens to ContentSwitcher + nav entries
  4. Theme overrides     — inject CSS strings into the TUI stylesheet
  5. Hooks               — wrap / replace core behaviour (add, remove, update, init)
  6. Nav entries         — add sidebar nav buttons that switch to plugin views

Plugin discovery:
  • Built-in plugins:  shevam/plugins_builtin/<name>/plugin.py
  • User plugins:      ~/.shevam/plugins/<name>/plugin.py
  • Installed via pip: package entry-point group "shevam.plugins"

Each plugin module must expose a class that inherits ShevamPlugin.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path
from typing import Any, Callable, Generator, TYPE_CHECKING

if TYPE_CHECKING:
    import typer
    from textual.widget import Widget
    from textual.app import ComposeResult

# ── Plugin config location ────────────────────────────────────────────────────
SHEVAM_DIR       = Path.home() / ".shevam"
USER_PLUGINS_DIR = SHEVAM_DIR / "plugins"
PLUGINS_CFG      = SHEVAM_DIR / "plugins.json"

import json


def _read_cfg() -> dict:
    if PLUGINS_CFG.exists():
        try:
            return json.loads(PLUGINS_CFG.read_text())
        except Exception:
            return {}
    return {}


def _write_cfg(data: dict) -> None:
    PLUGINS_CFG.parent.mkdir(parents=True, exist_ok=True)
    PLUGINS_CFG.write_text(json.dumps(data, indent=2))


# ── Hook registry ─────────────────────────────────────────────────────────────

class HookRegistry:
    """
    Lightweight hook / middleware system.
    Plugins register callables under named hooks.
    Core code calls fire() to invoke them in order.

    Hook calling convention:
      before_<action>(context: dict) → dict   (can mutate context, return False to abort)
      after_<action>(context: dict, result: Any) → Any
    """

    def __init__(self) -> None:
        self._hooks: dict[str, list[Callable]] = {}

    def register(self, hook_name: str, fn: Callable) -> None:
        self._hooks.setdefault(hook_name, []).append(fn)

    def fire(self, hook_name: str, *args, **kwargs) -> list[Any]:
        results = []
        for fn in self._hooks.get(hook_name, []):
            try:
                results.append(fn(*args, **kwargs))
            except Exception as e:
                print(f"[plugin hook error] {hook_name} → {fn}: {e}")
        return results

    def fire_until_false(self, hook_name: str, context: dict) -> bool:
        """Returns False if any hook aborts (returns False)."""
        for fn in self._hooks.get(hook_name, []):
            try:
                result = fn(context)
                if result is False:
                    return False
            except Exception as e:
                print(f"[plugin hook error] {hook_name} → {fn}: {e}")
        return True


hooks = HookRegistry()


# ── Dashboard widget registry ─────────────────────────────────────────────────

class DashboardWidgetRegistry:
    """
    Plugins register widget factories here.
    ShevamApp reads this at compose time to mount extra widgets into the dashboard.
    """

    def __init__(self) -> None:
        self._widgets: list[dict] = []

    def register(
        self,
        *,
        plugin_id: str,
        label: str,
        factory: Callable[[], "Widget"],
        position: str = "bottom",   # "top" | "bottom" | "stats"
        width: str = "1fr",
        height: int = 8,
    ) -> None:
        self._widgets.append({
            "plugin_id": plugin_id,
            "label":     label,
            "factory":   factory,
            "position":  position,
            "width":     width,
            "height":    height,
        })

    def all(self) -> list[dict]:
        return list(self._widgets)

    def for_position(self, position: str) -> list[dict]:
        return [w for w in self._widgets if w["position"] == position]


dashboard_widgets = DashboardWidgetRegistry()


# ── TUI view registry ─────────────────────────────────────────────────────────

class TUIViewRegistry:
    """
    Plugins register new views (Textual widgets/containers) here.
    ShevamApp mounts them inside ContentSwitcher and adds nav buttons.
    """

    def __init__(self) -> None:
        self._views: list[dict] = []

    def register(
        self,
        *,
        plugin_id: str,
        view_id: str,           # used as ContentSwitcher key: "view-<view_id>"
        label: str,             # shown in nav rail
        nav_key: str | None = None,   # keyboard shortcut
        factory: Callable[[], "Widget"],
        css: str = "",
    ) -> None:
        self._views.append({
            "plugin_id": plugin_id,
            "view_id":   view_id,
            "label":     label,
            "nav_key":   nav_key,
            "factory":   factory,
            "css":       css,
        })

    def all(self) -> list[dict]:
        return list(self._views)


tui_views = TUIViewRegistry()


# ── Theme registry ────────────────────────────────────────────────────────────

class ThemeRegistry:
    """
    Plugins register CSS strings (and optionally full replacement themes).
    All registered CSS is appended to the TUI's CSS at load time.
    """

    def __init__(self) -> None:
        self._patches: list[str] = []
        self._active_theme: str | None = None

    def patch(self, css: str) -> None:
        """Append CSS to the existing theme."""
        self._patches.append(css)

    def replace(self, css: str) -> None:
        """Replace the entire base theme."""
        self._active_theme = css

    def build(self, base_css: str) -> str:
        if self._active_theme is not None:
            base = self._active_theme
        else:
            base = base_css
        return base + "\n" + "\n".join(self._patches)


theme_registry = ThemeRegistry()


# ── CLI command registry ──────────────────────────────────────────────────────

class CLIRegistry:
    """
    Plugins register Typer apps or individual commands here.
    The main CLI mounts them as `shevam -m <plugin_id> <command>`.
    """

    def __init__(self) -> None:
        self._apps: dict[str, Any] = {}      # plugin_id → typer.Typer
        self._commands: list[dict] = []       # top-level commands added to main app

    def register_app(self, plugin_id: str, typer_app: Any) -> None:
        """Register a full Typer sub-app (shevam -m plugin_id ...)."""
        self._apps[plugin_id] = typer_app

    def register_command(self, fn: Callable, **typer_kwargs) -> None:
        """Register a single command to be added to the main shevam app."""
        self._commands.append({"fn": fn, "kwargs": typer_kwargs})

    def apps(self) -> dict[str, Any]:
        return dict(self._apps)

    def commands(self) -> list[dict]:
        return list(self._commands)


cli_registry = CLIRegistry()


# ── Base plugin class ─────────────────────────────────────────────────────────

class ShevamPlugin:
    """
    Base class for all Shevam plugins.

    Subclass this and implement the methods you need.
    The engine calls load() on startup and unload() on shutdown.

    Minimal example
    ---------------
    class MyPlugin(ShevamPlugin):
        plugin_id   = "my_plugin"
        plugin_name = "My Plugin"
        version     = "0.1.0"
        description = "Does something cool"

        def load(self) -> None:
            # register dashboard widget
            dashboard_widgets.register(
                plugin_id=self.plugin_id,
                label="MY WIDGET",
                factory=MyWidget,
                position="bottom",
            )
            # register CLI sub-app
            cli_registry.register_app(self.plugin_id, my_typer_app)
            # register hook
            hooks.register("before_add", self.on_before_add)

        def on_before_add(self, context: dict) -> None:
            print(f"Adding project: {context['name']}")
    """

    plugin_id:   str = ""
    plugin_name: str = ""
    version:     str = "0.1.0"
    description: str = ""
    author:      str = ""

    def load(self) -> None:
        """Called once when the plugin is activated."""

    def unload(self) -> None:
        """Called when the plugin is disabled/removed (best-effort cleanup)."""

    # ── Convenience helpers ────────────────────────────────────────────────
    def add_dashboard_widget(self, label: str, factory: Callable,
                             position: str = "bottom", height: int = 8) -> None:
        dashboard_widgets.register(
            plugin_id=self.plugin_id, label=label,
            factory=factory, position=position, height=height,
        )

    def add_tui_view(self, view_id: str, label: str, factory: Callable,
                     nav_key: str | None = None, css: str = "") -> None:
        tui_views.register(
            plugin_id=self.plugin_id, view_id=view_id,
            label=label, factory=factory, nav_key=nav_key, css=css,
        )

    def add_css(self, css: str) -> None:
        theme_registry.patch(css)

    def add_hook(self, name: str, fn: Callable) -> None:
        hooks.register(name, fn)

    def add_cli_app(self, typer_app: Any) -> None:
        cli_registry.register_app(self.plugin_id, typer_app)

    def add_cli_command(self, fn: Callable, **kwargs) -> None:
        cli_registry.register_command(fn, **kwargs)


# ── Plugin loader ─────────────────────────────────────────────────────────────

class PluginEngine:
    """
    Discovers, loads, and manages plugins.

    Load order:
      1. Built-in plugins (shevam/plugins_builtin/<name>/plugin.py)
      2. User plugins     (~/.shevam/plugins/<name>/plugin.py)
      3. Installed plugins (entry-point group "shevam.plugins")
    """

    def __init__(self) -> None:
        self._loaded: dict[str, ShevamPlugin] = {}
        self._errors: dict[str, str] = {}

    # ── Discovery ──────────────────────────────────────────────────────────
    def _discover_builtin(self) -> Generator[tuple[str, Path], None, None]:
        builtin_dir = Path(__file__).parent / "plugins_builtin"
        if builtin_dir.exists():
            for d in sorted(builtin_dir.iterdir()):
                if d.is_dir() and (d / "plugin.py").exists():
                    yield d.name, d / "plugin.py"

    def _discover_user(self) -> Generator[tuple[str, Path], None, None]:
        if USER_PLUGINS_DIR.exists():
            for d in sorted(USER_PLUGINS_DIR.iterdir()):
                if d.is_dir() and (d / "plugin.py").exists():
                    yield d.name, d / "plugin.py"

    def _discover_installed(self) -> Generator[tuple[str, Any], None, None]:
        try:
            from importlib.metadata import entry_points
            eps = entry_points(group="shevam.plugins")
            for ep in eps:
                yield ep.name, ep
        except Exception:
            pass

    # ── Loading ────────────────────────────────────────────────────────────
    def _load_from_path(self, name: str, path: Path) -> ShevamPlugin | None:
        try:
            spec = importlib.util.spec_from_file_location(
                f"shevam_plugin_{name}", path
            )
            if spec is None or spec.loader is None:
                return None
            module = importlib.util.module_from_spec(spec)
            sys.modules[f"shevam_plugin_{name}"] = module
            spec.loader.exec_module(module)  # type: ignore
            # Find the plugin class
            for attr in vars(module).values():
                if (isinstance(attr, type)
                        and issubclass(attr, ShevamPlugin)
                        and attr is not ShevamPlugin
                        and attr.plugin_id):
                    return attr()
        except Exception as e:
            import traceback
            detail = traceback.format_exc()
            self._errors[name] = str(e)
            try:
                from shevam.error_log import log_error
                log_error("plugin_engine", f"failed to load plugin '{name}'",
                          detail=detail)
            except Exception:
                pass
        return None

    def _load_from_entrypoint(self, name: str, ep: Any) -> ShevamPlugin | None:
        try:
            cls = ep.load()
            if isinstance(cls, type) and issubclass(cls, ShevamPlugin):
                return cls()
        except Exception as e:
            import traceback
            detail = traceback.format_exc()
            self._errors[name] = str(e)
            try:
                from shevam.error_log import log_error
                log_error("plugin_engine", f"failed to load entrypoint plugin '{name}'",
                          detail=detail)
            except Exception:
                pass
        return None

    # ── Enabled set ────────────────────────────────────────────────────────
    def _enabled_ids(self) -> set[str]:
        cfg = _read_cfg()
        enabled = cfg.get("enabled", None)
        # None means "all discovered" (default); list means explicit whitelist
        return set(enabled) if enabled is not None else None  # type: ignore

    def _is_enabled(self, plugin_id: str, enabled_ids) -> bool:
        if enabled_ids is None:
            return True   # load everything by default
        return plugin_id in enabled_ids

    # ── Public API ─────────────────────────────────────────────────────────
    def load_all(self) -> None:
        """Discover and load all enabled plugins."""
        enabled_ids = self._enabled_ids()

        sources: list[tuple[str, Any, str]] = []  # (name, source, kind)
        for name, path in self._discover_builtin():
            sources.append((name, path, "path"))
        for name, path in self._discover_user():
            sources.append((name, path, "path"))
        for name, ep in self._discover_installed():
            sources.append((name, ep, "ep"))

        for name, source, kind in sources:
            if not self._is_enabled(name, enabled_ids):
                continue
            if name in self._loaded:
                continue
            if kind == "path":
                plugin = self._load_from_path(name, source)
            else:
                plugin = self._load_from_entrypoint(name, source)

            if plugin:
                try:
                    plugin.load()
                    self._loaded[plugin.plugin_id or name] = plugin
                except Exception as e:
                    import traceback as _tb
                    _det = _tb.format_exc()
                    self._errors[name] = f"load() failed: {e}"
                    try:
                        from shevam.error_log import log_error
                        log_error("plugin_engine",
                                  f"plugin '{name}' load() raised: {e}",
                                  detail=_det)
                    except Exception:
                        pass

    def loaded(self) -> dict[str, ShevamPlugin]:
        return dict(self._loaded)

    def errors(self) -> dict[str, str]:
        return dict(self._errors)

    def enable(self, plugin_id: str) -> None:
        cfg = _read_cfg()
        enabled = cfg.get("enabled", None)
        if enabled is None:
            return  # all enabled already
        if plugin_id not in enabled:
            enabled.append(plugin_id)
            cfg["enabled"] = enabled
            _write_cfg(cfg)

    def disable(self, plugin_id: str) -> None:
        cfg = _read_cfg()
        # Build explicit list from currently loaded minus this one
        loaded_ids = list(self._loaded.keys())
        enabled = [pid for pid in loaded_ids if pid != plugin_id]
        cfg["enabled"] = enabled
        _write_cfg(cfg)
        if plugin_id in self._loaded:
            try:
                self._loaded[plugin_id].unload()
            except Exception:
                pass
            del self._loaded[plugin_id]

    def install_user_plugin(self, source_dir: Path) -> str:
        """
        Copy a plugin directory into ~/.shevam/plugins/.
        Returns the plugin_id.
        """
        import shutil
        plugin_py = source_dir / "plugin.py"
        if not plugin_py.exists():
            raise FileNotFoundError(f"No plugin.py in {source_dir}")
        dest = USER_PLUGINS_DIR / source_dir.name
        USER_PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(source_dir, dest)
        return source_dir.name

    def uninstall_user_plugin(self, plugin_id: str) -> None:
        import shutil
        target = USER_PLUGINS_DIR / plugin_id
        if target.exists():
            shutil.rmtree(target)
        self.disable(plugin_id)


# ── Singleton engine ──────────────────────────────────────────────────────────
engine = PluginEngine()
