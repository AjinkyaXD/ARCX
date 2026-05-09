"""
skills/desktop_skills.py — Desktop automation skills (scroll, volume, type).
"""

from __future__ import annotations
import logging
import time
import pyautogui

logger = logging.getLogger(__name__)


class DesktopSkills:

    def scroll(self, intent, ctx) -> str:
        direction = intent.params.get("direction", "down").lower()
        actions = {
            "down":   lambda: pyautogui.scroll(-5),
            "up":     lambda: pyautogui.scroll(5),
            "top":    lambda: pyautogui.hotkey("ctrl", "home"),
            "bottom": lambda: pyautogui.hotkey("ctrl", "end"),
        }
        fn = actions.get(direction)
        if fn:
            fn()
            return f"Scrolled {direction}."
        return f"Unknown scroll direction: {direction}."

    def volume(self, intent, ctx) -> str:
        direction = intent.params.get("direction", "").lower()
        if direction == "up":
            pyautogui.press("volumeup", presses=5)
            return "Volume increased."
        elif direction == "down":
            pyautogui.press("volumedown", presses=5)
            return "Volume decreased."
        elif direction in ("mute", "unmute"):
            pyautogui.press("volumemute")
            return "Volume toggled."
        return "Say volume up, volume down, or mute."

    def type_text(self, intent, ctx) -> str:
        text = intent.params.get("text", "").strip()
        if not text:
            return "What text would you like me to type?"
        time.sleep(0.5)
        pyautogui.typewrite(text, interval=0.05)
        return f"Typed: {text}"
