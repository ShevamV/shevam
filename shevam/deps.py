"""
shevam/deps.py — Dependency checker.
Run before anything else to give the user a clear install message.
"""
from __future__ import annotations
import sys

REQUIRED = {
    "typer":   "typer[all]>=0.12.0",
    "textual": "textual>=0.60.0",
    "rich":    "rich>=13.0.0",
}

def check() -> None:
    missing = []
    for mod, spec in REQUIRED.items():
        try:
            __import__(mod)
        except ImportError:
            missing.append(spec)
    if missing:
        print("\n  ✗  Shevam is missing required packages.\n")
        print("  Install with:\n")
        print(f"    pip install {' '.join(missing)}\n")
        sys.exit(1)
