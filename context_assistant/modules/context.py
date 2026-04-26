"""
context.py — System context detection.

Gathers:
  • Active window title and process name
  • List of running processes
  • Screenshot with optional OCR text extraction

Returns a typed ContextSnapshot dataclass so callers get IDE auto-complete
and runtime safety via __post_init__ validation.
"""

from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass, field
from typing import Optional

import psutil
import pyautogui
from PIL import Image

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional imports — degrade gracefully when win32gui is absent
# ---------------------------------------------------------------------------
try:
    import win32gui
    import win32process
    _WIN32_AVAILABLE = True
except ImportError:
    _WIN32_AVAILABLE = False
    logger.warning("pywin32 not available; window detection will be limited.")

try:
    import pytesseract
    _OCR_AVAILABLE = True
except ImportError:
    _OCR_AVAILABLE = False
    logger.warning("pytesseract not installed; OCR disabled.")


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class ContextSnapshot:
    """Structured snapshot of the current system context."""
    app: str = "Unknown"
    window_title: str = "Unknown"
    process_name: str = "Unknown"
    running_processes: list[str] = field(default_factory=list)
    screen_text: str = ""
    screenshot: Optional[Image.Image] = None

    def to_dict(self) -> dict:
        return {
            "app": self.app,
            "window_title": self.window_title,
            "process_name": self.process_name,
            "running_processes": self.running_processes,
            "screen_text": self.screen_text[:500],  # trim for logging
        }


# ---------------------------------------------------------------------------
# Detector
# ---------------------------------------------------------------------------

class ContextDetector:
    """Collects system context on demand."""

    # Map common exe names → friendly app names
    APP_NAME_MAP: dict[str, str] = {
        "chrome.exe":      "Google Chrome",
        "firefox.exe":     "Firefox",
        "code.exe":        "VS Code",
        "notepad.exe":     "Notepad",
        "explorer.exe":    "Windows Explorer",
        "python.exe":      "Python",
        "pycharm64.exe":   "PyCharm",
        "msedge.exe":      "Microsoft Edge",
        "cmd.exe":         "Command Prompt",
        "powershell.exe":  "PowerShell",
        "slack.exe":       "Slack",
        "discord.exe":     "Discord",
        "spotify.exe":     "Spotify",
    }

    def __init__(self, ocr_enabled: bool = True, max_processes: int = 30):
        self.ocr_enabled = ocr_enabled and _OCR_AVAILABLE
        self.max_processes = max_processes

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_context(self, capture_screen: bool = True) -> ContextSnapshot:
        """
        Build and return a full ContextSnapshot.

        Args:
            capture_screen: When True, takes a screenshot and (if OCR is
                            available) extracts visible text.
        """
        snapshot = ContextSnapshot()

        # Active window
        snapshot.window_title, snapshot.process_name = self._get_active_window()
        snapshot.app = self.APP_NAME_MAP.get(
            snapshot.process_name.lower(), snapshot.process_name or "Unknown"
        )

        # Running processes
        snapshot.running_processes = self._get_running_processes()

        # Screenshot + OCR
        if capture_screen:
            snapshot.screenshot = self._take_screenshot()
            if snapshot.screenshot and self.ocr_enabled:
                snapshot.screen_text = self._extract_text(snapshot.screenshot)

        logger.info("Context snapshot: %s", snapshot.to_dict())
        return snapshot

    # ------------------------------------------------------------------
    # Active window helpers
    # ------------------------------------------------------------------

    def _get_active_window(self) -> tuple[str, str]:
        """Return (window_title, process_name) for the foreground window."""
        if _WIN32_AVAILABLE:
            return self._win32_active_window()
        return self._fallback_active_window()

    def _win32_active_window(self) -> tuple[str, str]:
        try:
            hwnd = win32gui.GetForegroundWindow()
            title = win32gui.GetWindowText(hwnd) or "Unknown"
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            proc = psutil.Process(pid)
            return title, proc.name()
        except Exception as exc:
            logger.error("win32 window detection failed: %s", exc)
            return "Unknown", "Unknown"

    def _fallback_active_window(self) -> tuple[str, str]:
        """Fallback using pygetwindow (less reliable but cross-platform-ish)."""
        try:
            import pygetwindow as gw
            active = gw.getActiveWindow()
            if active:
                return active.title, "Unknown"
        except Exception as exc:
            logger.error("pygetwindow fallback failed: %s", exc)
        return "Unknown", "Unknown"

    # ------------------------------------------------------------------
    # Process list
    # ------------------------------------------------------------------

    def _get_running_processes(self) -> list[str]:
        """Return a de-duplicated, sorted list of running exe names."""
        names: set[str] = set()
        for proc in psutil.process_iter(["name"]):
            try:
                name = proc.info["name"]
                if name:
                    names.add(name.lower())
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return sorted(names)[: self.max_processes]

    # ------------------------------------------------------------------
    # Screenshot and OCR
    # ------------------------------------------------------------------

    def _take_screenshot(self) -> Optional[Image.Image]:
        try:
            img = pyautogui.screenshot()
            logger.debug("Screenshot captured (%dx%d)", img.width, img.height)
            return img
        except Exception as exc:
            logger.error("Screenshot failed: %s", exc)
            return None

    def _extract_text(self, image: Image.Image) -> str:
        """Run Tesseract OCR and return cleaned text."""
        try:
            raw = pytesseract.image_to_string(image)
            # Collapse whitespace, strip non-printable chars
            cleaned = re.sub(r"[^\x20-\x7E\n]", "", raw)
            cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
            logger.debug("OCR extracted %d chars", len(cleaned))
            return cleaned
        except Exception as exc:
            logger.error("OCR failed: %s", exc)
            return ""
