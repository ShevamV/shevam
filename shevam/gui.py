"""
shevam_gui/gui.py — PyQt6 GUI wrapper for Shevam
Drop this file next to the `shevam` package directory and run:
    python gui.py
Requires: PyQt6  (pip install PyQt6)
Uses the same ~/.shevam/db.json as the CLI/TUI.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# ── Make sure the shevam package is importable ──────────────────────────────
# Adjust this if needed (e.g. if gui.py lives one level above shevam/)
sys.path.insert(0, str(Path(__file__).parent.parent))

from shevam.db import Database
from shevam.manager import (
    ProjectManager, ProjectExistsError,
    ProjectNotFoundError, ProjectFileNotFoundError,
)
from shevam.models import Project, PROJECT_STATUSES, PROJECT_TYPES, KNOWN_TOOLS

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QStackedWidget, QLabel, QPushButton, QLineEdit, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QDialog,
    QDialogButtonBox, QFormLayout, QScrollArea, QFrame,
    QSplitter, QTextEdit, QMessageBox, QSizePolicy,
    QAbstractItemView, QStatusBar,
)
from PyQt6.QtCore import (
    Qt, QThread, QObject, pyqtSignal, QTimer, QSize,
)
from PyQt6.QtGui import (
    QColor, QFont, QPalette, QIcon, QFontDatabase,
)


# ─────────────────────────────────────────────────────────────────────────────
# Design tokens
# ─────────────────────────────────────────────────────────────────────────────

C = {
    "bg":        "#0d0d0f",
    "surface":   "#141417",
    "surface2":  "#1a1a1f",
    "border":    "#252530",
    "border2":   "#303040",
    "accent":    "#7c6af7",
    "accent2":   "#5e50d6",
    "accentFg":  "#ffffff",
    "green":     "#4ade80",
    "yellow":    "#fbbf24",
    "red":       "#f87171",
    "blue":      "#60a5fa",
    "dim":       "#4a4a60",
    "text":      "#e2e2f0",
    "textSub":   "#888899",
    "textDim":   "#555566",
    "tagBg":     "#1e1e2e",
    "tagFg":     "#9999cc",
}

STATUS_COLORS = {
    "active":    C["green"],
    "paused":    C["yellow"],
    "archived":  C["dim"],
    "completed": C["blue"],
}

TYPE_ICONS = {
    "app": "◉", "library": "◎", "script": "⌘",
    "service": "⊡", "tool": "⊕", "other": "○",
}

BASE_STYLE = f"""
QWidget {{
    background: {C['bg']};
    color: {C['text']};
    font-family: 'Inter', 'Segoe UI', 'SF Pro Display', sans-serif;
    font-size: 13px;
    border: none;
    outline: none;
}}
QScrollBar:vertical {{
    background: {C['surface']};
    width: 6px;
    border-radius: 3px;
}}
QScrollBar::handle:vertical {{
    background: {C['border2']};
    border-radius: 3px;
    min-height: 20px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{
    background: {C['surface']};
    height: 6px;
    border-radius: 3px;
}}
QScrollBar::handle:horizontal {{
    background: {C['border2']};
    border-radius: 3px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QToolTip {{
    background: {C['surface2']};
    color: {C['text']};
    border: 1px solid {C['border']};
    border-radius: 4px;
    padding: 4px 8px;
}}
"""


def _style_input(w: QLineEdit | QComboBox | QTextEdit) -> None:
    w.setStyleSheet(f"""
        background: {C['surface']};
        border: 1px solid {C['border']};
        border-radius: 6px;
        color: {C['text']};
        padding: 6px 10px;
        selection-background-color: {C['accent']};
    """)
    if isinstance(w, (QLineEdit, QTextEdit)):
        w.setPlaceholderText(getattr(w, "_ph", ""))


def _btn(label: str, primary: bool = False, danger: bool = False,
         small: bool = False) -> QPushButton:
    b = QPushButton(label)
    if primary:
        style = f"""
            QPushButton {{
                background: {C['accent']}; color: {C['accentFg']};
                border-radius: 6px; font-weight: 600;
                padding: {'4px 14px' if small else '8px 20px'};
            }}
            QPushButton:hover {{ background: {C['accent2']}; }}
            QPushButton:pressed {{ background: {C['accent2']}; opacity: 0.8; }}
            QPushButton:disabled {{ background: {C['border']}; color: {C['dim']}; }}
        """
    elif danger:
        style = f"""
            QPushButton {{
                background: transparent; color: {C['red']};
                border: 1px solid {C['border']}; border-radius: 6px;
                padding: {'4px 14px' if small else '8px 20px'};
            }}
            QPushButton:hover {{ border-color: {C['red']}; background: rgba(248,113,113,0.08); }}
        """
    else:
        style = f"""
            QPushButton {{
                background: {C['surface2']}; color: {C['text']};
                border: 1px solid {C['border']}; border-radius: 6px;
                padding: {'4px 14px' if small else '8px 20px'};
            }}
            QPushButton:hover {{ border-color: {C['border2']}; background: {C['surface']}; }}
            QPushButton:pressed {{ background: {C['bg']}; }}
            QPushButton:disabled {{ color: {C['dim']}; }}
        """
    b.setStyleSheet(style)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def _label(text: str, sub: bool = False, bold: bool = False,
           color: str = "") -> QLabel:
    lb = QLabel(text)
    col = color or (C["textSub"] if sub else C["text"])
    lb.setStyleSheet(
        f"color: {col}; font-weight: {'600' if bold else '400'};"
        + (" font-size: 11px;" if sub else "")
    )
    return lb


def _divider() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.Shape.HLine)
    f.setStyleSheet(f"background: {C['border']}; max-height: 1px; border: none;")
    return f


def _tag(text: str, color: str = "") -> QLabel:
    lb = QLabel(text)
    col = color or C["tagFg"]
    lb.setStyleSheet(f"""
        background: {C['tagBg']}; color: {col};
        border-radius: 4px; padding: 1px 7px;
        font-size: 11px; font-weight: 500;
    """)
    return lb


# ─────────────────────────────────────────────────────────────────────────────
# Nav sidebar button
# ─────────────────────────────────────────────────────────────────────────────

class NavButton(QPushButton):
    def __init__(self, icon: str, label: str, parent=None):
        super().__init__(parent)
        self.setText(f"  {icon}  {label}")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(40)
        self._apply()

    def _apply(self):
        self.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C['textSub']};
                border: none; border-radius: 8px;
                text-align: left; padding: 0 12px;
                font-size: 13px;
            }}
            QPushButton:hover {{ background: {C['surface2']}; color: {C['text']}; }}
            QPushButton:checked {{
                background: {C['surface2']}; color: {C['text']};
                font-weight: 600;
            }}
        """)


# ─────────────────────────────────────────────────────────────────────────────
# Project Form Dialog
# ─────────────────────────────────────────────────────────────────────────────

class ProjectDialog(QDialog):
    """Add / Edit project dialog."""

    def __init__(self, parent=None, project: Project | None = None):
        super().__init__(parent)
        self.project = project
        self.setWindowTitle("Edit Project" if project else "New Project")
        self.setMinimumWidth(520)
        self.setModal(True)
        self.setStyleSheet(BASE_STYLE + f"""
            QDialog {{ background: {C['surface']}; border-radius: 12px; }}
            QLabel {{ background: transparent; }}
            QFormLayout {{ spacing: 4px; }}
        """)
        self._build()

    def _build(self):
        p = self.project
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(0)

        # Title
        title = QLabel("Edit Project" if p else "New Project")
        title.setStyleSheet(f"color: {C['text']}; font-size: 17px; font-weight: 700;")
        root.addWidget(title)
        root.addSpacing(4)
        sub = _label("All fields except name are optional", sub=True)
        root.addWidget(sub)
        root.addSpacing(18)

        # Scroll area for form
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { border: none; }")
        form_w = QWidget()
        form_w.setStyleSheet(f"background: transparent;")
        form = QVBoxLayout(form_w)
        form.setSpacing(12)
        form.setContentsMargins(0, 0, 12, 0)

        def _row(label: str, widget: QWidget) -> QWidget:
            w = QWidget()
            w.setStyleSheet("background: transparent;")
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(4)
            lb = _label(label.upper(), sub=True)
            v.addWidget(lb)
            v.addWidget(widget)
            return w

        # Name
        self.f_name = QLineEdit(p.name if p else "")
        self.f_name.setPlaceholderText("my-project")
        self.f_name.setReadOnly(bool(p))
        if p: self.f_name.setStyleSheet(
            f"background: {C['bg']}; color: {C['dim']}; border: 1px solid {C['border']};"
            f"border-radius: 6px; padding: 6px 10px;")
        else: _style_input(self.f_name)
        form.addWidget(_row("Name *", self.f_name))

        # Description
        self.f_desc = QLineEdit(p.description if p else "")
        self.f_desc.setPlaceholderText("What this project does")
        _style_input(self.f_desc)
        form.addWidget(_row("Description", self.f_desc))

        # Path
        self.f_path = QLineEdit(p.path if p else "")
        self.f_path.setPlaceholderText("~/projects/my-app")
        _style_input(self.f_path)
        form.addWidget(_row("Path", self.f_path))

        # Type + Status side by side
        ts_row = QHBoxLayout()
        ts_row.setSpacing(12)

        type_w = QWidget(); type_w.setStyleSheet("background: transparent;")
        tv = QVBoxLayout(type_w); tv.setContentsMargins(0,0,0,0); tv.setSpacing(4)
        tv.addWidget(_label("TYPE", sub=True))
        self.f_type = QComboBox()
        self.f_type.addItems(PROJECT_TYPES)
        self.f_type.setCurrentText(p.project_type if p else "other")
        self.f_type.setStyleSheet(f"""
            QComboBox {{
                background: {C['surface2']}; border: 1px solid {C['border']};
                border-radius: 6px; color: {C['text']}; padding: 6px 10px;
            }}
            QComboBox::drop-down {{ border: none; width: 20px; }}
            QComboBox QAbstractItemView {{
                background: {C['surface2']}; border: 1px solid {C['border']};
                color: {C['text']}; selection-background-color: {C['accent']};
            }}
        """)
        tv.addWidget(self.f_type)
        ts_row.addWidget(type_w)

        stat_w = QWidget(); stat_w.setStyleSheet("background: transparent;")
        sv = QVBoxLayout(stat_w); sv.setContentsMargins(0,0,0,0); sv.setSpacing(4)
        sv.addWidget(_label("STATUS", sub=True))
        self.f_status = QComboBox()
        self.f_status.addItems(PROJECT_STATUSES)
        self.f_status.setCurrentText(p.status if p else "active")
        self.f_status.setStyleSheet(self.f_type.styleSheet())
        sv.addWidget(self.f_status)
        ts_row.addWidget(stat_w)

        ts_cont = QWidget(); ts_cont.setStyleSheet("background: transparent;")
        ts_cont.setLayout(ts_row)
        form.addWidget(ts_cont)

        # Language + Version
        lv_row = QHBoxLayout(); lv_row.setSpacing(12)
        self.f_lang = QLineEdit(p.language if p else "")
        self.f_lang.setPlaceholderText("Python / TypeScript / Go …")
        _style_input(self.f_lang)
        self.f_ver = QLineEdit(p.version if p else "0.1.0")
        self.f_ver.setPlaceholderText("0.1.0")
        _style_input(self.f_ver)
        lang_w = _row("Language", self.f_lang)
        ver_w  = _row("Version",  self.f_ver)
        lv_row.addWidget(lang_w); lv_row.addWidget(ver_w)
        lv_cont = QWidget(); lv_cont.setStyleSheet("background: transparent;")
        lv_cont.setLayout(lv_row)
        form.addWidget(lv_cont)

        # Author + Repo
        self.f_author = QLineEdit(p.author if p else "")
        self.f_author.setPlaceholderText("Your name")
        _style_input(self.f_author)
        form.addWidget(_row("Author", self.f_author))

        self.f_repo = QLineEdit(p.repo_url if p else "")
        self.f_repo.setPlaceholderText("https://github.com/…")
        _style_input(self.f_repo)
        form.addWidget(_row("Repo URL", self.f_repo))

        # Tags
        self.f_tags = QLineEdit(", ".join(p.tags) if p and p.tags else "")
        self.f_tags.setPlaceholderText("cli, tool, python")
        _style_input(self.f_tags)
        form.addWidget(_row("Tags  (comma-separated)", self.f_tags))

        # Toolstack
        self.f_stack = QLineEdit(", ".join(p.toolstack) if p and p.toolstack else "")
        self.f_stack.setPlaceholderText(f"e.g. {', '.join(KNOWN_TOOLS[:4])}…")
        _style_input(self.f_stack)
        form.addWidget(_row("Toolstack  (comma-separated)", self.f_stack))

        # Scripts  — name: cmd  |  name2: cmd2
        scripts_val = ""
        if p and p.scripts:
            scripts_val = "  |  ".join(f"{k}: {v}" for k, v in p.scripts.items())
        self.f_scripts = QLineEdit(scripts_val)
        self.f_scripts.setPlaceholderText("start: python main.py  |  test: pytest")
        _style_input(self.f_scripts)
        form.addWidget(_row("Scripts  (name: cmd  |  name2: cmd2)", self.f_scripts))

        # Notes
        self.f_notes = QLineEdit(p.notes if p else "")
        self.f_notes.setPlaceholderText("Extra notes…")
        _style_input(self.f_notes)
        form.addWidget(_row("Notes", self.f_notes))

        form.addStretch()
        scroll.setWidget(form_w)
        root.addWidget(scroll, 1)
        root.addSpacing(20)
        root.addWidget(_divider())
        root.addSpacing(14)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel = _btn("Cancel")
        cancel.clicked.connect(self.reject)
        save = _btn("Save Project", primary=True)
        save.clicked.connect(self._save)
        btn_row.addWidget(cancel)
        btn_row.addSpacing(8)
        btn_row.addWidget(save)
        root.addLayout(btn_row)

    def _parse_scripts(self, raw: str) -> dict[str, str]:
        result = {}
        for part in raw.split("|"):
            part = part.strip()
            if ":" in part:
                k, _, v = part.partition(":")
                k = k.strip(); v = v.strip()
                if k:
                    result[k] = v
        return result

    def _save(self):
        if not self.f_name.text().strip():
            self.f_name.setStyleSheet(
                f"border: 1px solid {C['red']}; border-radius: 6px; "
                f"background: {C['surface']}; color: {C['text']}; padding: 6px 10px;")
            return
        self.accept()

    def collect(self) -> dict:
        def _list(s): return [x.strip() for x in s.split(",") if x.strip()]
        return {
            "name":         self.f_name.text().strip(),
            "description":  self.f_desc.text().strip(),
            "path":         self.f_path.text().strip(),
            "project_type": self.f_type.currentText(),
            "status":       self.f_status.currentText(),
            "language":     self.f_lang.text().strip(),
            "version":      self.f_ver.text().strip(),
            "author":       self.f_author.text().strip(),
            "repo_url":     self.f_repo.text().strip(),
            "tags":         _list(self.f_tags.text()),
            "toolstack":    _list(self.f_stack.text()),
            "scripts":      self._parse_scripts(self.f_scripts.text()),
            "notes":        self.f_notes.text().strip(),
        }


# ─────────────────────────────────────────────────────────────────────────────
# Run Script Dialog
# ─────────────────────────────────────────────────────────────────────────────

class RunScriptDialog(QDialog):
    def __init__(self, parent, project: Project):
        super().__init__(parent)
        self.project = project
        self.setWindowTitle(f"Run Script — {project.name}")
        self.setMinimumWidth(500)
        self.setModal(True)
        self.setStyleSheet(BASE_STYLE + f"QDialog {{ background: {C['surface']}; }}")
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        title = QLabel(f"Scripts — {self.project.name}")
        title.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {C['text']};")
        root.addWidget(title)

        if not self.project.scripts:
            root.addWidget(_label("No scripts defined for this project.", sub=True))
            close = _btn("Close")
            close.clicked.connect(self.reject)
            root.addWidget(close)
            return

        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.output.setMinimumHeight(180)
        self.output.setStyleSheet(f"""
            background: {C['bg']}; color: {C['green']};
            border: 1px solid {C['border']}; border-radius: 6px;
            font-family: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', monospace;
            font-size: 12px; padding: 8px;
        """)
        self.output.setPlaceholderText("Script output appears here…")

        for sname, scmd in self.project.scripts.items():
            row = QHBoxLayout()
            name_lbl = QLabel(sname)
            name_lbl.setStyleSheet(
                f"color: {C['accent']}; font-weight: 600; min-width: 110px;")
            cmd_lbl = QLabel(scmd)
            cmd_lbl.setStyleSheet(f"color: {C['textSub']}; font-size: 12px;")
            cmd_lbl.setWordWrap(True)
            run_btn = _btn(f"▶  Run", primary=True, small=True)
            run_btn.setFixedWidth(80)
            run_btn.clicked.connect(lambda _, n=sname, c=scmd: self._run(n, c))
            row.addWidget(name_lbl)
            row.addWidget(cmd_lbl, 1)
            row.addWidget(run_btn)
            w = QWidget(); w.setStyleSheet(
                f"background: {C['surface2']}; border-radius: 6px;")
            w.setLayout(row)
            w.setContentsMargins(0, 0, 0, 0)
            inner = QHBoxLayout(w)
            inner.setContentsMargins(12, 8, 12, 8)
            inner.addWidget(name_lbl)
            inner.addWidget(cmd_lbl, 1)
            inner.addWidget(run_btn)
            root.addWidget(w)

        root.addWidget(_label("Output", sub=True))
        root.addWidget(self.output)

        close = _btn("Close")
        close.clicked.connect(self.accept)
        root.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)

    def _run(self, name: str, cmd: str):
        self.output.clear()
        self.output.append(f"$ {cmd}\n")
        try:
            result = subprocess.run(
                cmd, shell=True,
                cwd=self.project.path or None,
                capture_output=True, text=True, timeout=60,
            )
            if result.stdout:
                self.output.append(result.stdout)
            if result.stderr:
                err_color = C["red"]
                self.output.append(
                    f"<span style='color:{err_color}'>{result.stderr}</span>")
            ok_color = C["green"] if result.returncode == 0 else C["red"]
            self.output.append(
                f"\n<span style='color:{ok_color}'>"
                f"Exited with code {result.returncode}</span>")
        except subprocess.TimeoutExpired:
            tc = C["red"]
            self.output.append(f"<span style='color:{tc}'>Timeout.</span>")
        except Exception as e:
            ec = C["red"]
            self.output.append(f"<span style='color:{ec}'>{e}</span>")


# ─────────────────────────────────────────────────────────────────────────────
# Project card (detail panel)
# ─────────────────────────────────────────────────────────────────────────────

class DetailPanel(QScrollArea):
    run_requested = pyqtSignal(str)       # project name
    edit_requested = pyqtSignal(str)
    delete_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(f"background: {C['surface']}; border-left: 1px solid {C['border']};")
        self._name: str | None = None
        self._placeholder()

    def _placeholder(self):
        w = QWidget()
        w.setStyleSheet(f"background: {C['surface']};")
        v = QVBoxLayout(w)
        v.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico = QLabel("◉")
        ico.setStyleSheet(f"font-size: 40px; color: {C['border2']};")
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        msg = _label("Select a project", sub=True)
        msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(ico)
        v.addSpacing(8)
        v.addWidget(msg)
        self.setWidget(w)

    def load(self, p: Project):
        self._name = p.name
        w = QWidget()
        w.setStyleSheet(f"background: {C['surface']};")
        v = QVBoxLayout(w)
        v.setContentsMargins(24, 24, 24, 24)
        v.setSpacing(0)

        # Header
        hdr = QHBoxLayout()
        icon_lbl = QLabel(TYPE_ICONS.get(p.project_type, "○"))
        icon_lbl.setStyleSheet(f"font-size: 28px; color: {C['accent']};")
        hdr.addWidget(icon_lbl)
        hdr.addSpacing(10)
        title_col = QVBoxLayout()
        name_lbl = QLabel(p.name)
        name_lbl.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {C['text']};")
        title_col.addWidget(name_lbl)
        if p.description:
            desc = _label(p.description, sub=True)
            desc.setWordWrap(True)
            title_col.addWidget(desc)
        hdr.addLayout(title_col, 1)

        # Status badge
        stat_color = STATUS_COLORS.get(p.status, C["dim"])
        stat = QLabel(p.status.upper())
        stat.setStyleSheet(f"""
            background: transparent; color: {stat_color};
            border: 1px solid {stat_color}; border-radius: 4px;
            padding: 2px 10px; font-size: 11px; font-weight: 600;
        """)
        hdr.addWidget(stat, alignment=Qt.AlignmentFlag.AlignTop)
        v.addLayout(hdr)
        v.addSpacing(20)
        v.addWidget(_divider())
        v.addSpacing(16)

        # Meta grid
        def _meta_row(key: str, val: str, color: str = ""):
            row = QHBoxLayout()
            k = _label(key, sub=True)
            k.setFixedWidth(80)
            val_lbl = QLabel(val or "—")
            val_lbl.setStyleSheet(f"color: {color or C['text']};")
            val_lbl.setWordWrap(True)
            row.addWidget(k)
            row.addWidget(val_lbl, 1)
            return row

        for key, val, col in [
            ("Language",  p.language,  C["accent"]),
            ("Version",   p.version,   ""),
            ("Author",    p.author,    ""),
            ("Type",      p.project_type, ""),
            ("Path",      p.path,      C["textSub"]),
            ("Repo",      p.repo_url,  C["blue"]),
        ]:
            v.addLayout(_meta_row(key, val, col))
            v.addSpacing(6)

        # Tags
        if p.tags:
            v.addSpacing(4)
            tag_row = QHBoxLayout()
            tag_row.setSpacing(6)
            tag_row.addWidget(_label("Tags", sub=True))
            for t in p.tags:
                tag_row.addWidget(_tag(t))
            tag_row.addStretch()
            v.addLayout(tag_row)

        # Toolstack
        if p.toolstack:
            v.addSpacing(8)
            stack_row = QHBoxLayout()
            stack_row.setSpacing(6)
            stack_row.addWidget(_label("Stack", sub=True))
            for t in p.toolstack:
                stack_row.addWidget(_tag(t, C["blue"]))
            stack_row.addStretch()
            v.addLayout(stack_row)

        # Scripts
        if p.scripts:
            v.addSpacing(16)
            v.addWidget(_divider())
            v.addSpacing(12)
            v.addWidget(_label("SCRIPTS", sub=True))
            v.addSpacing(6)
            for sname, scmd in p.scripts.items():
                sr = QHBoxLayout()
                sn = QLabel(sname)
                sn.setStyleSheet(
                    f"color: {C['accent']}; font-weight: 600; min-width: 100px;")
                sc_ = _label(scmd, sub=True)
                sc_.setWordWrap(True)
                sr.addWidget(sn)
                sr.addWidget(sc_, 1)
                v.addLayout(sr)
                v.addSpacing(4)

        # Notes
        if p.notes:
            v.addSpacing(12)
            v.addWidget(_divider())
            v.addSpacing(8)
            v.addWidget(_label("NOTES", sub=True))
            notes_lbl = QLabel(p.notes)
            notes_lbl.setWordWrap(True)
            notes_lbl.setStyleSheet(f"color: {C['textSub']}; font-size: 12px;")
            v.addWidget(notes_lbl)

        # Timestamps
        v.addSpacing(16)
        v.addWidget(_divider())
        v.addSpacing(8)
        ts = _label(
            f"Created {p.created_at[:10] or '—'}   ·   Updated {p.updated_at[:10] or '—'}",
            sub=True)
        v.addWidget(ts)
        v.addSpacing(20)

        # Action buttons
        btn_row = QHBoxLayout()
        run_btn  = _btn("▶  Run Scripts", primary=True, small=True)
        edit_btn = _btn("✎  Edit", small=True)
        del_btn  = _btn("✕  Delete", danger=True, small=True)
        run_btn.setEnabled(bool(p.scripts))
        run_btn.clicked.connect(lambda: self.run_requested.emit(p.name))
        edit_btn.clicked.connect(lambda: self.edit_requested.emit(p.name))
        del_btn.clicked.connect(lambda: self.delete_requested.emit(p.name))
        btn_row.addWidget(run_btn)
        btn_row.addWidget(edit_btn)
        btn_row.addStretch()
        btn_row.addWidget(del_btn)
        v.addLayout(btn_row)

        v.addStretch()
        self.setWidget(w)


# ─────────────────────────────────────────────────────────────────────────────
# Projects page
# ─────────────────────────────────────────────────────────────────────────────

class ProjectsPage(QWidget):
    status_msg = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mgr = ProjectManager(Database.get())
        self._projects: list[Project] = []
        self._filtered: list[Project] = []
        self._build()
        self.refresh()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Top bar ──────────────────────────────────────────────────────
        topbar = QWidget()
        topbar.setStyleSheet(f"background: {C['surface']}; border-bottom: 1px solid {C['border']};")
        topbar.setFixedHeight(56)
        tb = QHBoxLayout(topbar)
        tb.setContentsMargins(20, 0, 20, 0)

        title = QLabel("Projects")
        title.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {C['text']};")
        tb.addWidget(title)
        tb.addSpacing(20)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search…")
        self.search.setFixedWidth(220)
        self.search.setStyleSheet(f"""
            background: {C['bg']}; border: 1px solid {C['border']};
            border-radius: 6px; color: {C['text']}; padding: 5px 10px;
        """)
        self.search.textChanged.connect(self._apply_filter)
        tb.addWidget(self.search)

        self.filter_status = QComboBox()
        self.filter_status.addItem("All Statuses")
        self.filter_status.addItems(PROJECT_STATUSES)
        self.filter_status.setFixedWidth(130)
        self.filter_status.setStyleSheet(f"""
            QComboBox {{
                background: {C['bg']}; border: 1px solid {C['border']};
                border-radius: 6px; color: {C['text']}; padding: 5px 8px;
            }}
            QComboBox::drop-down {{ border: none; width: 16px; }}
            QComboBox QAbstractItemView {{
                background: {C['surface2']}; border: 1px solid {C['border']};
                color: {C['text']}; selection-background-color: {C['accent']};
            }}
        """)
        self.filter_status.currentTextChanged.connect(self._apply_filter)
        tb.addWidget(self.filter_status)

        tb.addStretch()

        add_btn = _btn("+ Add Project", primary=True, small=True)
        add_btn.clicked.connect(self._add_project)
        tb.addWidget(add_btn)
        root.addWidget(topbar)

        # ── Splitter: list + detail ───────────────────────────────────────
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setStyleSheet(f"""
            QSplitter::handle {{ background: {C['border']}; width: 1px; }}
        """)

        # Project list
        list_w = QWidget()
        list_w.setStyleSheet(f"background: {C['bg']};")
        lv = QVBoxLayout(list_w)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(0)

        self.table = QTableWidget()
        self.table.setStyleSheet(f"""
            QTableWidget {{
                background: {C['bg']}; color: {C['text']};
                border: none; gridline-color: {C['surface']};
                selection-background-color: {C['surface2']};
                font-size: 13px;
            }}
            QTableWidget::item {{
                padding: 10px 12px; border-bottom: 1px solid {C['surface']};
            }}
            QTableWidget::item:selected {{
                background: {C['surface2']}; color: {C['text']};
            }}
            QHeaderView::section {{
                background: {C['surface']}; color: {C['textSub']};
                border: none; border-bottom: 1px solid {C['border']};
                padding: 8px 12px; font-size: 11px; font-weight: 600;
                letter-spacing: 0.5px;
            }}
        """)
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["NAME", "TYPE", "STATUS", "LANGUAGE", "UPDATED"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 80)
        self.table.setColumnWidth(2, 90)
        self.table.setColumnWidth(3, 100)
        self.table.setColumnWidth(4, 95)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.table.itemSelectionChanged.connect(self._on_select)

        lv.addWidget(self.table)
        splitter.addWidget(list_w)

        # Detail panel
        self.detail = DetailPanel()
        self.detail.edit_requested.connect(self._edit_project)
        self.detail.delete_requested.connect(self._delete_project)
        self.detail.run_requested.connect(self._run_scripts)
        splitter.addWidget(self.detail)

        splitter.setSizes([580, 380])
        root.addWidget(splitter, 1)

    # ── Data ──────────────────────────────────────────────────────────────

    def refresh(self):
        self._projects = self.mgr.list_all()
        self._apply_filter()
        self.status_msg.emit(f"{len(self._projects)} projects")

    def _apply_filter(self):
        query  = self.search.text().lower()
        status = self.filter_status.currentText()

        self._filtered = [
            p for p in self._projects
            if (not query or query in p.name.lower() or query in (p.description or "").lower()
                or query in (p.language or "").lower())
            and (status == "All Statuses" or p.status == status)
        ]
        self._populate_table()

    def _populate_table(self):
        self.table.setRowCount(len(self._filtered))
        self.table.setRowCount(0)  # clear
        self.table.setRowCount(len(self._filtered))

        for row, p in enumerate(self._filtered):
            self.table.setRowHeight(row, 44)

            # Name with icon
            name_item = QTableWidgetItem(f"{TYPE_ICONS.get(p.project_type, '○')}  {p.name}")
            name_item.setForeground(QColor(C["text"]))
            font = name_item.font(); font.setWeight(QFont.Weight.DemiBold)
            name_item.setFont(font)
            self.table.setItem(row, 0, name_item)

            # Type
            type_item = QTableWidgetItem(p.project_type)
            type_item.setForeground(QColor(C["textSub"]))
            self.table.setItem(row, 1, type_item)

            # Status (colored)
            stat_item = QTableWidgetItem(p.status)
            stat_item.setForeground(QColor(STATUS_COLORS.get(p.status, C["dim"])))
            self.table.setItem(row, 2, stat_item)

            # Language
            lang_item = QTableWidgetItem(p.language or "—")
            lang_item.setForeground(QColor(C["textSub"]))
            self.table.setItem(row, 3, lang_item)

            # Updated
            upd = (p.updated_at or "")[:10]
            upd_item = QTableWidgetItem(upd or "—")
            upd_item.setForeground(QColor(C["textDim"]))
            self.table.setItem(row, 4, upd_item)

    def _on_select(self):
        rows = self.table.selectedItems()
        if not rows: return
        row = self.table.currentRow()
        if 0 <= row < len(self._filtered):
            p = self._filtered[row]
            try:
                full = self.mgr.get(p.name)
                self.detail.load(full)
            except Exception:
                pass

    # ── Actions ───────────────────────────────────────────────────────────

    def _add_project(self):
        dlg = ProjectDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        data = dlg.collect()
        if not data["name"]:
            return
        try:
            proj = Project(**data)
            proj.path = self.mgr.resolve_path(proj.path)
            self.mgr.add(proj)
            self.refresh()
            self.status_msg.emit(f"Added '{proj.name}'")
        except ProjectExistsError as e:
            QMessageBox.warning(self, "Already exists", str(e))
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def _edit_project(self, name: str):
        try:
            p = self.mgr.get(name)
        except ProjectNotFoundError:
            return
        dlg = ProjectDialog(self, project=p)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        data = dlg.collect()
        data.pop("name", None)
        try:
            self.mgr.update(name, data)
            self.refresh()
            # Re-select
            updated = self.mgr.get(name)
            self.detail.load(updated)
            self.status_msg.emit(f"Updated '{name}'")
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def _delete_project(self, name: str):
        ans = QMessageBox.question(
            self, "Delete project",
            f"Remove '{name}' from the registry?\n(project.json stays on disk)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            self.mgr.remove(name)
            self.detail._placeholder()
            self.refresh()
            self.status_msg.emit(f"Removed '{name}'")
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def _run_scripts(self, name: str):
        try:
            p = self.mgr.get(name)
        except ProjectNotFoundError:
            return
        RunScriptDialog(self, p).exec()


# ─────────────────────────────────────────────────────────────────────────────
# Dashboard page
# ─────────────────────────────────────────────────────────────────────────────

class DashboardPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Top bar
        topbar = QWidget()
        topbar.setStyleSheet(f"background: {C['surface']}; border-bottom: 1px solid {C['border']};")
        topbar.setFixedHeight(56)
        tb = QHBoxLayout(topbar)
        tb.setContentsMargins(20, 0, 20, 0)
        title = QLabel("Dashboard")
        title.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {C['text']};")
        tb.addWidget(title)
        tb.addStretch()
        refresh = _btn("⟳  Refresh", small=True)
        refresh.clicked.connect(self.refresh)
        tb.addWidget(refresh)
        root.addWidget(topbar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(f"background: {C['bg']};")
        inner = QWidget()
        inner.setStyleSheet(f"background: {C['bg']};")
        self.inner_layout = QVBoxLayout(inner)
        self.inner_layout.setContentsMargins(24, 24, 24, 24)
        self.inner_layout.setSpacing(24)
        scroll.setWidget(inner)
        root.addWidget(scroll, 1)
        self._content_layout = self.inner_layout
        self.refresh()

    def refresh(self):
        # Clear existing
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        from collections import Counter
        db = Database.get()
        projects = db.all_projects()
        recent   = db.get_recent(8)

        # ── Stat cards row ────────────────────────────────────────────────
        total    = len(projects)
        active   = sum(1 for p in projects if p.get("status") == "active")
        langs    = len({p.get("language") for p in projects if p.get("language")})
        scripts  = sum(len(p.get("scripts") or {}) for p in projects)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(12)
        for val, lbl, color in [
            (str(total),   "Total Projects", C["accent"]),
            (str(active),  "Active",         C["green"]),
            (str(langs),   "Languages",      C["blue"]),
            (str(scripts), "Scripts",        C["yellow"]),
        ]:
            card = QWidget()
            card.setStyleSheet(f"""
                background: {C['surface']}; border-radius: 10px;
                border: 1px solid {C['border']};
            """)
            cv = QVBoxLayout(card)
            cv.setContentsMargins(20, 16, 20, 16)
            num = QLabel(val)
            num.setStyleSheet(f"font-size: 28px; font-weight: 700; color: {color};")
            cv.addWidget(num)
            lbl_w = _label(lbl, sub=True)
            cv.addWidget(lbl_w)
            cards_row.addWidget(card)

        cards_w = QWidget(); cards_w.setStyleSheet("background: transparent;")
        cards_w.setLayout(cards_row)
        self._content_layout.addWidget(cards_w)

        # ── Toolstack breakdown ───────────────────────────────────────────
        tool_counts: Counter = Counter()
        for p in projects:
            for t in (p.get("toolstack") or []):
                tool_counts[t] += 1

        if tool_counts:
            stack_card = QWidget()
            stack_card.setStyleSheet(f"""
                background: {C['surface']}; border-radius: 10px;
                border: 1px solid {C['border']};
            """)
            sv = QVBoxLayout(stack_card)
            sv.setContentsMargins(20, 16, 20, 16)
            sv.addWidget(_label("TOP TOOLSTACK", sub=True))
            sv.addSpacing(10)
            max_c = max(tool_counts.values())
            for tool, cnt in tool_counts.most_common(6):
                row = QHBoxLayout()
                name_lbl = QLabel(tool)
                name_lbl.setStyleSheet(f"color: {C['text']}; min-width: 110px;")
                bar_w = QWidget()
                bar_pct = max(4, round(cnt / max_c * 100))
                bar_w.setStyleSheet(f"""
                    background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                        stop:0 {C['accent']}, stop:1 {C['blue']});
                    border-radius: 3px; min-height: 6px; max-height: 6px;
                    min-width: {bar_pct * 2}px; max-width: {bar_pct * 2}px;
                """)
                cnt_lbl = _label(str(cnt), sub=True)
                cnt_lbl.setFixedWidth(24)
                row.addWidget(name_lbl)
                row.addWidget(bar_w)
                row.addSpacing(8)
                row.addWidget(cnt_lbl)
                row.addStretch()
                sv.addLayout(row)
                sv.addSpacing(6)
            self._content_layout.addWidget(stack_card)

        # ── Recent activity ───────────────────────────────────────────────
        if recent:
            rec_card = QWidget()
            rec_card.setStyleSheet(f"""
                background: {C['surface']}; border-radius: 10px;
                border: 1px solid {C['border']};
            """)
            rv = QVBoxLayout(rec_card)
            rv.setContentsMargins(20, 16, 20, 16)
            rv.addWidget(_label("RECENT ACTIVITY", sub=True))
            rv.addSpacing(10)
            for r in recent:
                row = QHBoxLayout()
                ico = QLabel(TYPE_ICONS.get(r.get("project_type", "other"), "○"))
                ico.setStyleSheet(f"color: {C['accent']}; font-size: 14px; min-width: 20px;")
                name_ = QLabel(r.get("name", ""))
                name_.setStyleSheet(f"color: {C['text']}; font-weight: 600;")
                stat_col = STATUS_COLORS.get(r.get("status", ""), C["dim"])
                stat_ = QLabel(r.get("status", ""))
                stat_.setStyleSheet(f"color: {stat_col}; font-size: 11px; min-width: 60px;")
                ts = _label((r.get("accessed_at", "")[:16] or "").replace("T", " "), sub=True)
                row.addWidget(ico)
                row.addWidget(name_)
                row.addStretch()
                row.addWidget(stat_)
                row.addWidget(ts)
                rv.addLayout(row)
                rv.addSpacing(4)
            self._content_layout.addWidget(rec_card)

        # ── Type breakdown ────────────────────────────────────────────────
        type_counts = Counter(p.get("project_type", "other") for p in projects)
        if type_counts:
            type_card = QWidget()
            type_card.setStyleSheet(f"""
                background: {C['surface']}; border-radius: 10px;
                border: 1px solid {C['border']};
            """)
            tv = QVBoxLayout(type_card)
            tv.setContentsMargins(20, 16, 20, 16)
            tv.addWidget(_label("PROJECT TYPES", sub=True))
            tv.addSpacing(10)
            type_row = QHBoxLayout()
            type_row.setSpacing(8)
            for tp, cnt in type_counts.most_common():
                tc = QWidget()
                tc.setStyleSheet(f"""
                    background: {C['surface2']}; border-radius: 8px;
                    border: 1px solid {C['border']};
                """)
                tcv = QVBoxLayout(tc)
                tcv.setContentsMargins(14, 10, 14, 10)
                n = QLabel(str(cnt))
                n.setStyleSheet(f"font-size: 20px; font-weight: 700; color: {C['accent']};")
                n.setAlignment(Qt.AlignmentFlag.AlignCenter)
                l_ = _label(tp, sub=True)
                l_.setAlignment(Qt.AlignmentFlag.AlignCenter)
                tcv.addWidget(n); tcv.addWidget(l_)
                type_row.addWidget(tc)
            type_row.addStretch()
            tv.addLayout(type_row)
            self._content_layout.addWidget(type_card)

        self._content_layout.addStretch()


# ─────────────────────────────────────────────────────────────────────────────
# Main Window
# ─────────────────────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Shevam")
        self.setMinimumSize(1000, 640)
        self.resize(1200, 760)
        self.setStyleSheet(BASE_STYLE)
        self._build()

    def _build(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Sidebar ───────────────────────────────────────────────────────
        sidebar = QWidget()
        sidebar.setFixedWidth(200)
        sidebar.setStyleSheet(f"""
            background: {C['surface']};
            border-right: 1px solid {C['border']};
        """)
        sv = QVBoxLayout(sidebar)
        sv.setContentsMargins(12, 20, 12, 20)
        sv.setSpacing(4)

        # Brand
        brand = QLabel("◉ shevam")
        brand.setStyleSheet(f"""
            font-size: 16px; font-weight: 800; color: {C['text']};
            letter-spacing: -0.3px; padding: 0 8px 16px 8px;
            border-bottom: 1px solid {C['border']};
        """)
        sv.addWidget(brand)
        sv.addSpacing(12)

        self.stack = QStackedWidget()
        self.nav_buttons: list[NavButton] = []
        pages = [
            ("⊞", "Dashboard",  DashboardPage()),
            ("◉", "Projects",   ProjectsPage()),
        ]
        self._pages = {name: widget for _, name, widget in pages}
        for icon, name, page in pages:
            self.stack.addWidget(page)
            btn = NavButton(icon, name)
            btn.clicked.connect(lambda checked, n=name: self._switch(n))
            self.nav_buttons.append(btn)
            sv.addWidget(btn)
            if name == "Projects":
                page.status_msg.connect(self.statusBar().showMessage)

        sv.addStretch()

        # Refresh all btn at bottom
        ref_btn = NavButton("⟳", "Refresh All")
        ref_btn.clicked.connect(self._refresh_all)
        sv.addWidget(ref_btn)

        root.addWidget(sidebar)
        root.addWidget(self.stack, 1)

        # Status bar
        sb = QStatusBar()
        sb.setStyleSheet(f"""
            background: {C['surface']}; color: {C['textSub']};
            border-top: 1px solid {C['border']}; font-size: 11px;
        """)
        self.setStatusBar(sb)
        sb.showMessage("Ready")

        # Start on Dashboard
        self._switch("Dashboard")

    def _switch(self, name: str):
        for btn in self.nav_buttons:
            btn.setChecked(btn.text().strip().endswith(name))
        widget = self._pages.get(name)
        if widget:
            self.stack.setCurrentWidget(widget)
            if hasattr(widget, "refresh"):
                widget.refresh()

    def _refresh_all(self):
        for page in self._pages.values():
            if hasattr(page, "refresh"):
                page.refresh()
        self.statusBar().showMessage("Refreshed")


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Shevam")
    app.setStyle("Fusion")

    # Dark palette base so native widgets inherit it
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window,          QColor(C["bg"]))
    pal.setColor(QPalette.ColorRole.WindowText,      QColor(C["text"]))
    pal.setColor(QPalette.ColorRole.Base,            QColor(C["surface"]))
    pal.setColor(QPalette.ColorRole.AlternateBase,   QColor(C["surface2"]))
    pal.setColor(QPalette.ColorRole.Text,            QColor(C["text"]))
    pal.setColor(QPalette.ColorRole.Button,          QColor(C["surface2"]))
    pal.setColor(QPalette.ColorRole.ButtonText,      QColor(C["text"]))
    pal.setColor(QPalette.ColorRole.Highlight,       QColor(C["accent"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(C["accentFg"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(C["textDim"]))
    app.setPalette(pal)

    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
