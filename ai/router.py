"""
ai/router.py — Dual-mode AI router for ARCX.

Every user query enters here and exits as either:
  • An IntentResult  → goes to CommandExecutor → system action
  • A ConversationResult → goes directly to Speaker → voice response

Two modes:
─────────────────────────────────────────────────────
  COMMAND MODE        CONVERSATION MODE
  ─────────────────   ──────────────────────────────
  "open chrome"       "what is the integral of x?"
  "upload project"    "explain quicksort"
  "git status"        "how do I reverse a list?"
  "scroll down"       "tell me a joke"
─────────────────────────────────────────────────────

Decision flow:
  transcript
      │
      ▼
  IntentEngine.classify()  ← fast, offline, always runs
      │
      ▼
  ModeDetector.detect()    ← hard signals + confidence threshold
      │
      ├─ COMMAND ──► IntentResult  (returned to assistant.py)
      │
      └─ CONVERSATION ──► ConversationPipeline.respond()
                               │
                               ├─ Ollama  (local, offline)
                               ├─ OpenAI  (cloud fallback)
                               └─ Fallback (no AI needed)

assistant.py checks the return type:
  isinstance(result, IntentResult)      → execute command
  isinstance(result, ConversationResult) → speak the text directly
"""

from __future__ import annotations
import logging
from typing import Union

from ai.intent_engine  import IntentEngine, IntentResult
from ai.mode_detector  import ModeDetector, Mode
from ai.conversation   import ConversationPipeline, ConversationResult
from config import settings

logger = logging.getLogger(__name__)

# Public type alias so assistant.py can type-hint cleanly
RouterResult = Union[IntentResult, ConversationResult]


class AIRouter:
    """
    Single entry point for all query processing.

    Usage:
        router = AIRouter()
        result = router.process("what is recursion?", context)

        if isinstance(result, ConversationResult):
            speaker.say(result.text)
        else:
            response = executor.execute(result, context)
            speaker.say(response)
    """

    def __init__(self):
        self.intent_engine = IntentEngine()
        self.mode_detector = ModeDetector(
            command_threshold=settings.COMMAND_CONFIDENCE_THRESHOLD
        )
        self.conversation  = ConversationPipeline(
            max_history=settings.CONVERSATION_MAX_HISTORY
        )

    def process(self, text: str, context=None) -> RouterResult:
        """
        Classify text and return either an IntentResult or ConversationResult.

        Args:
            text:    Transcribed user speech.
            context: ContextSnapshot from the context detector.

        Returns:
            IntentResult      if this is a system command.
            ConversationResult if this is a conversational query.
        """
        if not text or not text.strip():
            return IntentResult("unknown", 0.0, raw_text="")

        # ── Step 1: Run intent engine (always fast, always offline) ──────────
        intent = self.intent_engine.classify(text, context)
        logger.debug("Intent engine: %s", intent)

        # ── Step 2: Detect mode ───────────────────────────────────────────────
        mode, reason = self.mode_detector.detect(text, intent.confidence)
        logger.info(
            "Mode=%s  reason=%r  text=%r",
            mode.value, reason, text[:60],
        )
        _print_mode_indicator(mode, reason, intent.confidence)

        # ── Step 3: Route ─────────────────────────────────────────────────────
        if mode == Mode.COMMAND:
            return intent

        # CONVERSATION mode — send to AI pipeline
        result = self.conversation.respond(text)
        logger.info("Conversation via %s", result.source)
        return result

    def clear_conversation(self) -> None:
        """Reset conversation history (e.g. on 'new topic' command)."""
        self.conversation.clear_history()
        logger.info("Conversation history cleared.")


# ─────────────────────────────────────────────────────────────────────────────
# Console indicator
# ─────────────────────────────────────────────────────────────────────────────

def _print_mode_indicator(mode: Mode, reason: str, confidence: float) -> None:
    if mode == Mode.COMMAND:
        print(f"[⚡ MODE] COMMAND  (conf={confidence:.2f}, {reason})")
    else:
        print(f"[💭 MODE] CONVERSATION  ({reason})")
