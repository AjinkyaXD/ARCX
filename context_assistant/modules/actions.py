"""
actions.py — Execute system actions based on resolved intents.

Each handler receives an IntentResult and a ContextSnapshot, performs the
requested action, and returns a human-readable response string.
"""

from __future__ import annotations

from importlib.resources import path
import logging
import os
import re
import subprocess
import time
from unittest import result
import webbrowser
from pathlib import Path
from typing import Callable

import pyautogui
import psutil
from pymsgbox import confirm
from streamlit import context

from modules.context import ContextSnapshot
from modules.intent import IntentResult
from modules.git_manager import GitManager, get_remote_url, get_remote_url, is_git_repo

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# App launch maps
# ---------------------------------------------------------------------------

APP_LAUNCH_MAP: dict[str, str] = {
    "notepad":        "notepad",
    "explorer":       "explorer",
    "file explorer":  "explorer",
    "cmd":            "cmd",
    "command prompt": "cmd",
    "powershell":     "powershell",
    "calculator":     "calc",
    "paint":          "mspaint",
}

APP_PATH_CANDIDATES: dict[str, list[str]] = {
    "chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ],
    "google chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ],
    "firefox": [
        r"C:\Program Files\Mozilla Firefox\firefox.exe",
        r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
    ],
    "edge": [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ],
    "microsoft edge": [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ],
    "vs code": [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
        r"C:\Program Files\Microsoft VS Code\Code.exe",
    ],
    "vscode": [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
    ],
    "visual studio code": [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
    ],
    "spotify": [
        os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\Spotify.exe"),
    ],
    "discord": [
        os.path.expandvars(r"%LOCALAPPDATA%\Discord\Update.exe"),
    ],
    "slack": [
        os.path.expandvars(r"%LOCALAPPDATA%\slack\slack.exe"),
    ],
    "word": [
        r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE",
        r"C:\Program Files (x86)\Microsoft Office\root\Office16\WINWORD.EXE",
    ],
    "excel": [
        r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE",
        r"C:\Program Files (x86)\Microsoft Office\root\Office16\EXCEL.EXE",
    ],
}


# ---------------------------------------------------------------------------
# Action executor
# ---------------------------------------------------------------------------

class ActionExecutor:
    """Routes IntentResult to the appropriate handler method."""

    def __init__(self):
        self.git = GitManager()

        self._handlers: dict[str, Callable[[IntentResult, ContextSnapshot], str]] = {
            # ── system ────────────────────────────────────────────────────
            "open_app":              self.open_app,
            "close_app":             self.close_app,
            "what_app":              self.what_app,
            "run_file":              self.run_file,
            "summarize":             self.summarize,
            "search_web":            self.search_web,
            "type_text":             self.type_text,
            "take_screenshot":       self.take_screenshot,
            "scroll":                self.scroll,
            "volume":                self.volume,
            "stop":                  self.stop,
            "unknown":               self.unknown,
            # ── Git Manager ───────────────────────────────────────────────
            "git_upload_project":    self._git_upload_project,
            "git_upload_all":        self._git_upload_all,
            "git_upload_with_message": self._git_upload_with_message,
            "git_status_check":      self._git_status_check,
            "git_register_project":  self._git_register_project,
            "git_list_projects":     self._git_list_projects,
            "git_pull_project":      self._git_pull_project,
            "git_set_remote_url":    self._git_set_remote_url,
            "git_expand_message":    self._git_expand_message,
        }

    def execute(self, intent: IntentResult, context: ContextSnapshot) -> str:
        handler = self._handlers.get(intent.intent, self.unknown)
        try:
            response = handler(intent, context)
        except Exception as exc:
            logger.error("Action %r raised: %s", intent.intent, exc, exc_info=True)
            response = f"Sorry, I encountered an error: {exc}"
        logger.info("Response: %s", response)
        return response

    # =========================================================================
    # System action handlers
    # =========================================================================

    def open_app(self, intent: IntentResult, context: ContextSnapshot) -> str:
        raw_name = intent.params.get("app_name", "").strip().lower()
        if not raw_name:
            return "Which app would you like me to open?"

        for path in APP_PATH_CANDIDATES.get(raw_name, []):
            expanded = os.path.expandvars(path)
            if os.path.isfile(expanded):
                try:
                    subprocess.Popen([expanded], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    logger.info("Opened via full path: %s", expanded)
                    return f"Opening {raw_name}."
                except Exception as exc:
                    logger.error("Full-path launch failed: %s", exc)

        shell_cmd = APP_LAUNCH_MAP.get(raw_name, raw_name)
        try:
            subprocess.Popen(shell_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return f"Opening {raw_name}."
        except Exception as exc:
            logger.error("Shell launch failed for %r: %s", shell_cmd, exc)
            return f"I couldn't open {raw_name}. Add its path to APP_PATH_CANDIDATES in actions.py."

    def close_app(self, intent: IntentResult, context: ContextSnapshot) -> str:
        target = intent.params.get("app_name", "").strip().lower()
        if not target or target in ("this", "it", "the app", "app"):
            target_proc = context.process_name
        else:
            target_proc = APP_LAUNCH_MAP.get(target, target)

        killed = []
        for proc in psutil.process_iter(["name", "pid"]):
            try:
                if target_proc.lower() in proc.info["name"].lower():
                    proc.kill()
                    killed.append(proc.info["name"])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        if killed:
            return f"Closed {', '.join(set(killed))}."
        return f"No running process found matching '{target_proc}'."

    def what_app(self, intent: IntentResult, context: ContextSnapshot) -> str:
        app = context.app
        title = context.window_title
        if app and app != "Unknown":
            return f"The active application is {app}. Window title: {title}."
        return "I couldn't detect the active window."

    def run_file(self, intent: IntentResult, context: ContextSnapshot) -> str:
        py_path = self._find_python_file_in_context(context)
        if not py_path:
            return "I couldn't identify a Python file to run. Open it in your editor first."
        if not Path(py_path).is_file():
            return f"Found '{py_path}' but it doesn't exist on disk."
        try:
            subprocess.Popen(["python", py_path], creationflags=subprocess.CREATE_NEW_CONSOLE)
            return f"Running {Path(py_path).name} in a new console."
        except Exception as exc:
            return f"Failed to run the file: {exc}"

    def summarize(self, intent: IntentResult, context: ContextSnapshot) -> str:
        text = context.screen_text.strip()
        if not text:
            return "No readable text on screen. OCR may be disabled."
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 20]
        summary = " ".join(sentences[:3]) if sentences else text[:400]
        word_count = len(text.split())
        return f"Found approximately {word_count} words. Summary: {summary}"

    def search_web(self, intent: IntentResult, context: ContextSnapshot) -> str:
        query = intent.params.get("query", "").strip()
        if not query:
            return "What would you like me to search for?"
        url = f"https://www.google.com/search?q={query.replace(' ', '+')}"
        webbrowser.open(url)
        return f"Searching Google for: {query}."

    def type_text(self, intent: IntentResult, context: ContextSnapshot) -> str:
        text = intent.params.get("text", "").strip()
        if not text:
            return "What text would you like me to type?"
        time.sleep(0.5)
        pyautogui.typewrite(text, interval=0.05)
        return f"Typed: {text}"

    def take_screenshot(self, intent: IntentResult, context: ContextSnapshot) -> str:
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        save_path = Path.home() / "Desktop" / f"screenshot_{timestamp}.png"
        try:
            img = pyautogui.screenshot()
            img.save(save_path)
            return f"Screenshot saved to {save_path}."
        except Exception as exc:
            return f"Screenshot failed: {exc}"

    def scroll(self, intent: IntentResult, context: ContextSnapshot) -> str:
        direction = intent.params.get("direction", "down").lower()
        mapping = {
            "down":   lambda: pyautogui.scroll(-5),
            "up":     lambda: pyautogui.scroll(5),
            "top":    lambda: pyautogui.hotkey("ctrl", "home"),
            "bottom": lambda: pyautogui.hotkey("ctrl", "end"),
        }
        action = mapping.get(direction)
        if action:
            action()
            return f"Scrolled {direction}."
        return f"Unknown scroll direction: {direction}."

    def volume(self, intent: IntentResult, context: ContextSnapshot) -> str:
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

    def stop(self, intent: IntentResult, context: ContextSnapshot) -> str:
        return "__EXIT__"

    def unknown(self, intent: IntentResult, context: ContextSnapshot) -> str:
        return (
            f"I didn't understand: \"{intent.raw_text}\". "
            "Try: 'upload this project', 'what's my git status', "
            "'upload all projects', or 'open chrome'."
        )

    # =========================================================================
    # Git Manager handlers
    # =========================================================================

    def _git_upload_project(self, intent: IntentResult, context: ContextSnapshot) -> str:
        """Detect project, prompt for missing info in terminal, then upload."""
        from modules.git_manager import is_git_repo, get_remote_url

        path = self.git.detect_project_from_context(context)

    # ── Step 1: Ask for path if not detected ──────────────────────────
        if not path:
            print("\n[📁 ] Could not auto-detect project folder.")
            path = input("      Enter the full project path: ").strip().strip('"')
        if not path or not Path(path).is_dir():
            return "Invalid path. Please try again."

        print(f"\n[📂 ] Project: {path}")

    # ── Step 2: Ask for remote URL if not a repo or has no remote ─────
        remote_url = ""
        if not is_git_repo(path):
            print("[⚠️ ] This folder is not a Git repository.")
            print("[🌐 ] Paste your GitHub repo URL below (create an empty repo on GitHub first).")
            remote_url = input("      GitHub URL: ").strip()
            if not remote_url:
                return "No URL provided. Skipping upload."
            else:
                existing_remote = get_remote_url(path)
            if not existing_remote:
                print("[⚠️ ] No remote origin is set for this repo.")
                print("[🌐 ] Paste your GitHub repo URL below.")
                remote_url = input("      GitHub URL: ").strip()
                if not remote_url:
                    return "No URL provided. Skipping upload."

    # ── Step 3: Ask for commit message ────────────────────────────────
        print("[✏️ ] Enter a commit message (or press Enter to use 'update'):")
        raw_message = input("      Commit message: ").strip()
        if not raw_message:
            raw_message = "update"

    # ── Step 4: Preview expanded message and confirm ──────────────────
        expanded = self.git.smart_commit_message(raw_message)
        print(f"\n[🧠 ] Expanded commit message: \"{expanded}\"")
        confirm = input("      Proceed? (y/n): ").strip().lower()
        if confirm not in ("y", "yes", ""):
            return "Upload cancelled."

    # ── Step 5: Run the pipeline ──────────────────────────────────────
        print(f"\n[🚀 ] Uploading {Path(path).name}...")
        result = self.git.upload_project(path, message=raw_message, remote_url=remote_url)
        _log_git_result(result)
        return result.message

    def _git_upload_with_message(self, intent: IntentResult, context: ContextSnapshot) -> str:
        """Upload project with a user-supplied commit message (auto-expanded)."""
        from modules.git_manager import is_git_repo, get_remote_url

        raw_message = intent.params.get("message", "update").strip()
        path = self.git.detect_project_from_context(context)

        if not path:
            print("\n[📁 ] Could not auto-detect project folder.")
            path = input("      Enter the full project path: ").strip().strip('"')
            if not path or not Path(path).is_dir():
                return "Invalid path. Please try again."

        remote_url = ""
        if not is_git_repo(path):
            print(f"\n[⚠️ ] {Path(path).name} is not a Git repository.")
            remote_url = input("      GitHub URL: ").strip()
            if not remote_url:
                return "No URL provided. Skipping upload."
        else:
            existing_remote = get_remote_url(path)
            if not existing_remote:
                print(f"\n[⚠️ ] No remote set for {Path(path).name}.")
                remote_url = input("      GitHub URL: ").strip()
                if not remote_url:
                    return "No URL provided. Skipping upload."

        expanded = self.git.smart_commit_message(raw_message)
        print(f"\n[🚀 ] Uploading with message: \"{expanded}\"")
        result = self.git.upload_project(path, message=raw_message, remote_url=remote_url)
        _log_git_result(result)
        return result.message

    def _git_upload_all(self, intent: IntentResult, context: ContextSnapshot) -> str:
        """Loop through all registered projects and push any with changes."""
        results = self.git.upload_all_projects(message="update")
        for r in results:
            _log_git_result(r)
        return self.git.format_results_for_voice(results)

    def _git_status_check(self, intent: IntentResult, context: ContextSnapshot) -> str:
        """Detect project and return git status."""
        path = self.git.detect_project_from_context(context)
        if not path:
            return (
                "I couldn't detect your project. "
                "Focus your VS Code window and try again."
            )
        result = self.git.get_project_status(path)
        _log_git_result(result)
        return result.message

    def _git_register_project(self, intent: IntentResult, context: ContextSnapshot) -> str:
        """Register the current project in the persistent registry."""
        path = self.git.detect_project_from_context(context)
        if not path:
            return (
                "I couldn't detect your project folder. "
                "Make sure VS Code is open with the project as the active window."
            )
        result = self.git.register_project(path)
        _log_git_result(result)
        return result.message

    def _git_list_projects(self, intent: IntentResult, context: ContextSnapshot) -> str:
        result = self.git.list_projects()
        return result.message

    def _git_pull_project(self, intent: IntentResult, context: ContextSnapshot) -> str:
        path = self.git.detect_project_from_context(context)
        if not path:
            return "I couldn't detect your project. Focus VS Code and try again."
        result = self.git.pull_project(path)
        _log_git_result(result)
        return result.message

    def _git_set_remote_url(self, intent: IntentResult, context: ContextSnapshot) -> str:
        """Set or replace the remote origin URL for the current project."""
        remote_url = intent.params.get("remote_url", "").strip()
        if not remote_url:
            return "Please provide the full GitHub repository URL."

        path = self.git.detect_project_from_context(context)
        if not path:
            return "I couldn't detect your project. Focus VS Code and try again."

        from modules.git_manager import set_remote
        result = set_remote(path, remote_url)
        _log_git_result(result)
        return result.message

    def _git_expand_message(self, intent: IntentResult, context: ContextSnapshot) -> str:
        """Preview what a vague commit message expands to."""
        raw = intent.params.get("raw_message", "").strip()
        if not raw:
            return "Please provide a commit message to expand."
        expanded = self.git.smart_commit_message(raw)
        return f"Your commit message would be: {expanded}"

    # =========================================================================
    # Internal helpers
    # =========================================================================

    def _find_python_file_in_context(self, context: ContextSnapshot) -> str | None:
        candidates: list[str] = []
        title_matches = re.findall(r"[\w/\\:\-\.]+\.py", context.window_title)
        candidates.extend(title_matches)
        if context.screen_text:
            ocr_matches = re.findall(r"[A-Za-z]?:?[/\\]?[\w/\\\-\.]+\.py", context.screen_text)
            candidates.extend(ocr_matches)
        for candidate in candidates:
            p = Path(candidate)
            if p.is_file():
                return str(p)
            for base in [Path.home(), Path.home() / "Desktop", Path.cwd()]:
                full = base / p.name
                if full.is_file():
                    return str(full)
        return None


# ---------------------------------------------------------------------------
# Logging helper
# ---------------------------------------------------------------------------

def _log_git_result(result) -> None:
    """Pretty-print a GitResult to the console with colour-coded prefix."""
    icon = "✅" if result.success else "❌"
    print(f"\n{icon} [GIT] {result.message}")
    if result.details and not result.success:
        # Show first 3 lines of error detail
        lines = result.details.strip().splitlines()[:3]
        for line in lines:
            print(f"       {line}")
    print()
