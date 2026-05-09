"""
commands/executor.py — Command dispatcher.

Receives an IntentResult and routes it to the correct skill handler.
This file knows WHAT to call but not HOW each skill works.
Each skill lives in its own file under skills/.
"""

from __future__ import annotations
import logging
from typing import Callable
from ai.intent_engine import IntentResult

logger = logging.getLogger(__name__)


class CommandExecutor:
    """
    Maps intent names to handler functions and dispatches them.
    Handlers are registered at startup — adding a new skill means
    adding one line to the registry dict.
    """

    def __init__(self):
        # Lazy imports — skills load only when executor is created
        from skills.system_skills  import SystemSkills
        from skills.git_skills     import GitSkills
        from skills.browser_skills import BrowserSkills
        from skills.desktop_skills import DesktopSkills

        self._system  = SystemSkills()
        self._git     = GitSkills()
        self._browser = BrowserSkills()
        self._desktop = DesktopSkills()

        # ── intent → handler mapping ──────────────────────────────────────
        # Each handler signature: (IntentResult, context) -> str
        self._registry: dict[str, Callable] = {

            # system
            "stop":        self._system.stop,
            "what_app":    self._system.what_app,
            "run_file":    self._system.run_file,
            "summarize":   self._system.summarize,
            "screenshot":  self._system.take_screenshot,
            "scroll":      self._desktop.scroll,
            "volume":      self._desktop.volume,
            "type_text":   self._desktop.type_text,

            # apps
            "open_app":    self._system.open_app,
            "close_app":   self._system.close_app,

            # browser / web
            "search_web":  self._browser.search,

            # git
            "git_upload_project":    self._git.upload_project,
            "git_upload_all":        self._git.upload_all,
            "git_upload_with_message": self._git.upload_with_message,
            "git_status":            self._git.status,
            "git_pull":              self._git.pull,
            "git_register":          self._git.register,
            "git_list":              self._git.list_projects,
            "git_set_remote":        self._git.set_remote,
            "git_expand_message":    self._git.expand_message,
        }

    def execute(self, intent: IntentResult, context) -> str:
        """
        Dispatch intent to its handler.
        Always returns a string (spoken response).
        """
        handler = self._registry.get(intent.intent)

        if handler is None:
            return self._unknown(intent)

        try:
            response = handler(intent, context)
            logger.info("Executed %r → %r", intent.intent, response[:80] if response else "")
            return response or ""
        except Exception as exc:
            logger.error("Handler %r raised: %s", intent.intent, exc, exc_info=True)
            return f"Something went wrong while trying to {intent.intent.replace('_', ' ')}."

    def _unknown(self, intent: IntentResult) -> str:
        logger.info("Unknown intent: %r", intent.raw_text)
        return (
            f"I didn't understand: \"{intent.raw_text}\". "
            "Try: 'upload this project', 'open chrome', "
            "'what's my git status', or 'search for Python tutorials'."
        )
