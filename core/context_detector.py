"""
core/context_detector.py — System context detection.

Detects active window, running processes, and optionally reads
screen text via OCR. Returns a ContextSnapshot dataclass.
"""

from __future__ import annotations
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

import psutil
import pyautogui
from PIL import Image
from config import settings

logger = logging.getLogger(__name__)

# Optional deps
try:
    import win32gui, win32process
    _WIN32 = True
except ImportError:
    _WIN32 = False

try:
    import pytesseract
    if settings.TESSERACT_PATH:
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_PATH
    _OCR = True
except ImportError:
    _OCR = False


@dataclass
class ContextSnapshot:
    app:               str       = "Unknown"
    window_title:      str       = "Unknown"
    process_name:      str       = "Unknown"
    running_processes: list[str] = field(default_factory=list)
    screen_text:       str       = ""
    screenshot:        Optional[Image.Image] = None

    def to_dict(self) -> dict:
        return {
            "app": self.app, "window_title": self.window_title,
            "process_name": self.process_name,
            "screen_text": self.screen_text[:300],
        }


_APP_NAMES = {
    "chrome.exe": "Google Chrome", "firefox.exe": "Firefox",
    "code.exe": "VS Code", "notepad.exe": "Notepad",
    "explorer.exe": "Windows Explorer", "python.exe": "Python",
    "cmd.exe": "Command Prompt", "powershell.exe": "PowerShell",
    "msedge.exe": "Microsoft Edge", "slack.exe": "Slack",
    "discord.exe": "Discord",
}


class ContextDetector:

    def __init__(self):
        self.ocr_enabled = settings.OCR_ENABLED and _OCR

    def get_context(self, capture_screen: bool = True) -> ContextSnapshot:
        snap = ContextSnapshot()
        snap.window_title, snap.process_name = self._active_window()
        snap.app = _APP_NAMES.get(snap.process_name.lower(), snap.process_name or "Unknown")
        snap.running_processes = self._processes()

        if capture_screen and self.ocr_enabled:   # ← added self.ocr_enabled check
            snap.screenshot = self._screenshot()
            if snap.screenshot and self.ocr_enabled:
                snap.screen_text = self._ocr(snap.screenshot)

        return snap

    def _active_window(self) -> tuple[str, str]:
        if _WIN32:
            try:
                hwnd = win32gui.GetForegroundWindow()
                title = win32gui.GetWindowText(hwnd) or "Unknown"
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                return title, psutil.Process(pid).name()
            except Exception:
                pass
        try:
            import pygetwindow as gw
            w = gw.getActiveWindow()
            if w:
                return w.title, "Unknown"
        except Exception:
            pass
        return "Unknown", "Unknown"

    def _processes(self) -> list[str]:
        names: set[str] = set()
        for p in psutil.process_iter(["name"]):
            try:
                if p.info["name"]:
                    names.add(p.info["name"].lower())
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return sorted(names)[:40]

    def _screenshot(self) -> Optional[Image.Image]:
        try:
            return pyautogui.screenshot()
        except Exception as exc:
            logger.error("Screenshot failed: %s", exc)
            return None

    def _ocr(self, img: Image.Image) -> str:
        try:
            raw = pytesseract.image_to_string(img)
            clean = re.sub(r"[^\x20-\x7E\n]", "", raw)
            return re.sub(r"\n{3,}", "\n\n", clean).strip()
        except Exception:
            # Silently disable OCR if Tesseract isn't available
            self.ocr_enabled = False
            return ""
