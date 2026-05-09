"""
skills/system_skills.py — Core OS interaction skills.

Handles: open/close apps, run file, summarize screen, screenshot, what app.
"""

from __future__ import annotations
import logging
import os
import re
import subprocess
import time
import webbrowser
from pathlib import Path

import psutil
from utils.helpers import find_exe, run_silent

logger = logging.getLogger(__name__)

# ─── app launch paths ────────────────────────────────────────────────────────

_SHELL_APPS = {
    "notepad": "notepad", "calculator": "calc", "paint": "mspaint",
    "explorer": "explorer", "file explorer": "explorer",
    "cmd": "cmd", "command prompt": "cmd", "powershell": "powershell",
}

_PATH_APPS = {
    "chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ],
    "google chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ],
    "firefox": [
        r"C:\Program Files\Mozilla Firefox\firefox.exe",
        r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
    ],
    "edge": [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ],
    "vs code": [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
        r"C:\Program Files\Microsoft VS Code\Code.exe",
    ],
    "vscode": [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
    ],
    "spotify": [os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe")],
    "discord": [os.path.expandvars(r"%LOCALAPPDATA%\Discord\Update.exe")],
    "word":    [r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE"],
    "excel":   [r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE"],
}


class SystemSkills:

    def open_app(self, intent, ctx) -> str:
        name = intent.params.get("app_name", "").strip().lower()
        if not name:
            return "Which app would you like me to open?"

        # Try full path first
        exe = find_exe(_PATH_APPS.get(name, []))
        if exe:
            subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return f"Opening {name}."

        # Fall back to shell
        cmd = _SHELL_APPS.get(name, name)
        try:
            subprocess.Popen(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return f"Opening {name}."
        except Exception as exc:
            return f"Couldn't open {name}: {exc}"

    def close_app(self, intent, ctx) -> str:
        name = intent.params.get("app_name", "").strip().lower()
        target = ctx.process_name if not name or name in ("this", "it") else name

        killed = []
        for proc in psutil.process_iter(["name", "pid"]):
            try:
                if target.lower() in proc.info["name"].lower():
                    proc.kill()
                    killed.append(proc.info["name"])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        return f"Closed {', '.join(set(killed))}." if killed else f"No process found matching '{target}'."

    def what_app(self, intent, ctx) -> str:
        if ctx.app and ctx.app != "Unknown":
            return f"Active app is {ctx.app}. Window: {ctx.window_title}."
        return "Couldn't detect the active window."

    def run_file(self, intent, ctx) -> str:
        path = self._find_py_file(ctx)
        if not path:
            return "No Python file detected. Open it in your editor first."
        subprocess.Popen(["python", path], creationflags=subprocess.CREATE_NEW_CONSOLE)
        return f"Running {Path(path).name}."

    def summarize(self, intent, ctx) -> str:
        text = (ctx.screen_text or "").strip()
        if not text:
            return "No readable text on screen."
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 20]
        summary = " ".join(sentences[:3]) if sentences else text[:400]
        return f"About {len(text.split())} words on screen. Summary: {summary}"

    def take_screenshot(self, intent, ctx) -> str:
        import pyautogui
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = Path.home() / "Desktop" / f"arcx_screenshot_{ts}.png"
        pyautogui.screenshot().save(path)
        return f"Screenshot saved to Desktop as arcx_screenshot_{ts}.png"

    def stop(self, intent, ctx) -> str:
        return "__EXIT__"

    def _find_py_file(self, ctx) -> str | None:
        for src in [ctx.window_title, ctx.screen_text or ""]:
            for match in re.findall(r"[\w/\\:\-\.]+\.py", src):
                p = Path(match)
                if p.is_file():
                    return str(p)
                for base in [Path.home(), Path.home() / "Desktop", Path.cwd()]:
                    if (base / p.name).is_file():
                        return str(base / p.name)
        return None
