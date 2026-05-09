"""
utils/helpers.py — Small utility functions used across ARCX.

Nothing domain-specific here — pure helpers any module can import.
"""

from __future__ import annotations
import os
import re
import subprocess
import sys
from pathlib import Path


def expand_path(path: str) -> str:
    """Expand environment variables and ~ in a path string."""
    return str(Path(os.path.expandvars(path)).expanduser())


def is_windows() -> bool:
    return sys.platform == "win32"


def run_silent(cmd: list[str], cwd: str | None = None, timeout: int = 30):
    """
    Run a subprocess with no visible console window on Windows.
    Returns (returncode, stdout, stderr).
    """
    flags = subprocess.CREATE_NO_WINDOW if is_windows() else 0
    result = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=flags,
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def clean_text(text: str) -> str:
    """Strip non-printable characters and collapse whitespace."""
    text = re.sub(r"[^\x20-\x7E\n]", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def truncate(text: str, max_chars: int = 200) -> str:
    """Truncate a string for safe display/logging."""
    return text if len(text) <= max_chars else text[:max_chars] + "…"


def find_exe(candidates: list[str]) -> str | None:
    """
    Return the first path in *candidates* that points to a real file.
    Expands environment variables automatically.
    """
    for path in candidates:
        expanded = expand_path(path)
        if Path(expanded).is_file():
            return expanded
    return None


def input_safe(prompt: str, default: str = "") -> str:
    """
    Input that handles KeyboardInterrupt gracefully.
    Returns *default* if the user presses Ctrl+C.
    """
    try:
        value = input(prompt).strip()
        return value if value else default
    except KeyboardInterrupt:
        print()
        return default
