"""
core/assistant.py — ARCX main orchestrator (dual-mode).

Data flow:
  WakeWord → Listener → AIRouter ──► COMMAND ──► CommandExecutor → Speaker
                            │
                            └────► CONVERSATION ──────────────────► Speaker
"""

from __future__ import annotations
import logging
import sys
import time

from config import settings
from voice.wake_word       import WakeWordDetector
from voice.listener        import Listener
from voice.speaker         import Speaker
from ai.router             import AIRouter
from ai.conversation       import ConversationResult
from ai.intent_engine      import IntentResult
from commands.executor     import CommandExecutor
from core.context_detector import ContextDetector

logger = logging.getLogger(__name__)

BANNER = r"""
    ___    ____   ______  _  __
   /   |  / __ \ / ____/ | |/ /
  / /| | / /_/ // /      |   /
 / ___ |/ _, _// /___   /   |
/_/  |_/_/ |_| \____/  /_/|_|

  Context-Aware Voice Assistant  •  v2.1  •  Dual-Mode
"""


class ARCXAssistant:

    def __init__(self, use_wake_word: bool = True, single_shot: bool = False):
        self.use_wake_word = use_wake_word
        self.single_shot   = single_shot

        print(BANNER)
        print("[⚙️ ] Initialising ARCX…\n")

        self.speaker  = Speaker()
        self.detector = ContextDetector()
        self.listener = Listener()
        self.wakeword = WakeWordDetector()
        self.router   = AIRouter()
        self.executor = CommandExecutor()

        print("[✅ ] All systems ready.")
        print(f"[🧠 ] AI backend : {settings.AI_BACKEND.upper()}")
        print(f"[⚡ ] Cmd threshold : {settings.COMMAND_CONFIDENCE_THRESHOLD}\n")

    # ── main loop ─────────────────────────────────────────────────────────────

    def run(self) -> None:
        self._say(settings.GREETING)

        try:
            # Wake word fires once at the very start
            if self.use_wake_word:
                self.wakeword.wait_for_wake_word()
                self._say("I'm listening.")

            while True:
                # ── Listen ────────────────────────────────────────────────
                print("[🎙️ ] Listening…")
                text = self.listener.listen(
                    timeout=settings.COMMAND_TIMEOUT,
                    phrase_limit=settings.COMMAND_PHRASE_LIMIT,
                )

                if not text:
                    print("[⏳ ] No speech detected — still listening…")
                    continue

                print(f"\n[🗣️ ] You said: \"{text}\"")

                # ── Context ───────────────────────────────────────────────
                context = self.detector.get_context(capture_screen=True)

                # ── Route ─────────────────────────────────────────────────
                result = self.router.process(text, context)

                # ── Dispatch based on result type ─────────────────────────
                if isinstance(result, ConversationResult):
                    # AI answered directly — just speak it
                    print(f"[💬 ] [{result.source.upper()}] {result.text[:80]}…")
                    self._say(result.text)

                elif isinstance(result, IntentResult):
                    # System command — execute it
                    print(f"[🧠 ] {result}")
                    response = self.executor.execute(result, context)

                    if response == "__EXIT__":
                        self._say(settings.GOODBYE)
                        sys.exit(0)

                    if response:
                        self._say(response)

                if self.single_shot:
                    break

                time.sleep(0.2)

        except KeyboardInterrupt:
            print("\n[👋 ] Shutting down.")
            self._say(settings.GOODBYE)
            sys.exit(0)

    def _say(self, message: str) -> None:
        self.speaker.say(message)
