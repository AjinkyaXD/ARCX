"""
ai/mode_detector.py — Query mode classifier.

Answers one question before anything else runs:
    "Is this a COMMAND or a CONVERSATION?"

This is the gatekeeper. It runs BEFORE the intent engine so that
"what is the integral of x?" never reaches the command pipeline.

Decision logic (in order):
  1. Hard command signals  → COMMAND   (e.g. starts with "open", "upload", "run")
  2. Hard conversation signals → CONVERSATION (e.g. "what is", "explain", "how do")
  3. Intent engine score  → if confidence >= COMMAND_THRESHOLD → COMMAND
  4. Ambiguous            → CONVERSATION (safe default — better to chat than misfire)
"""

from __future__ import annotations

import re
import logging
from enum import Enum

logger = logging.getLogger(__name__)


class Mode(str, Enum):
    COMMAND      = "command"
    CONVERSATION = "conversation"


# ─────────────────────────────────────────────────────────────────────────────
# Hard-coded signal lists
# These patterns are checked BEFORE the intent engine runs.
# They are intentionally simple — short, unambiguous phrases only.
# ─────────────────────────────────────────────────────────────────────────────

# Phrases that almost certainly mean a system command
_COMMAND_SIGNALS = re.compile(
    r"^("
    r"open\s+\w+"
    r"|close\s+\w+"
    r"|launch\s+\w+"
    r"|upload\s+(this|all|my|the)"
    r"|push\s+(this|all|my|the)"
    r"|git\s+(status|push|pull|init|add|commit|clone|log)"
    r"|run\s+(this\s+)?(file|script|code)"
    r"|take\s+a\s+screenshot"
    r"|scroll\s+(up|down|top|bottom)"
    r"|volume\s+(up|down|mute)"
    r"|search\s+(for\s+)?.+"
    r"|type\s+.+"
    r"|stop$|exit$|quit$|bye$"
    r"|register\s+(this|my)?\s*(project|repo)"
    r"|list\s+(my\s+)?projects"
    r")",
    re.IGNORECASE,
)

# Phrases that almost certainly mean a conversational question
_CONVERSATION_SIGNALS = re.compile(
    r"^("
    r"what\s+is\s+(?!my\s+(git|status))"   # "what is X" but NOT "what is my git status"
    r"|what\s+are\s+"
    r"|what\s+does\s+"
    r"|what\s+was\s+"
    r"|how\s+(do|does|did|can|should|would|to)\s+"
    r"|how\s+does\s+"
    r"|why\s+(is|are|does|do|did|would|should)\s+"
    r"|explain\s+"
    r"|tell\s+me\s+(about|why|how|what)"
    r"|can\s+you\s+(explain|tell|help|show|write|give)"
    r"|define\s+"
    r"|difference\s+between\s+"
    r"|compare\s+"
    r"|write\s+(me\s+)?(a\s+)?(poem|story|essay|code|function|class|script|example)"
    r"|give\s+me\s+(a\s+)?(example|list|summary|idea|suggestion)"
    r"|who\s+(is|was|are|were)\s+"
    r"|when\s+(is|was|did|does)\s+"
    r"|where\s+(is|was|are|were)\s+"
    r"|help\s+me\s+(with|understand|fix|debug|write|learn)"
    r"|i\s+(need|want|have)\s+"
    r"|is\s+(it|there|this|that)\s+"
    r"|calculate\s+"
    r"|solve\s+"
    r"|integrate\s+"
    r"|derivative\s+of\s+"
    r"|translate\s+"
    r"|summarize\s+(the\s+)?(article|text|page|document|paper|book)"
    r"|debug\s+(this|my)\s+(code|error|bug)"
    r"|fix\s+(this|my)\s+(code|error|bug)"
    r")",
    re.IGNORECASE,
)

# Words that strongly suggest a question even without explicit question words
_QUESTION_WORDS = re.compile(
    r"\b(integral|derivative|algorithm|recursion|complexity|fibonacci|"
    r"photosynthesis|quantum|relativity|theorem|hypothesis|"
    r"syntax|semantics|paradigm|architecture|"
    r"difference\s+between|pros\s+and\s+cons|advantages|disadvantages)\b",
    re.IGNORECASE,
)


# ─────────────────────────────────────────────────────────────────────────────
# ModeDetector
# ─────────────────────────────────────────────────────────────────────────────

class ModeDetector:
    """
    Classifies a transcript as COMMAND or CONVERSATION.

    Args:
        command_threshold: Intent engine confidence above this → COMMAND.
                           Set in config/settings.py as COMMAND_CONFIDENCE_THRESHOLD.
    """

    def __init__(self, command_threshold: float = 0.85):
        self.command_threshold = command_threshold

    def detect(self, text: str, intent_confidence: float = 0.0) -> tuple[Mode, str]:
        """
        Determine the mode for a given transcript.

        Args:
            text:               The raw transcript.
            intent_confidence:  Confidence from the intent engine (0–1).

        Returns:
            (Mode, reason_string)   — reason is for logging/display.
        """
        clean = text.strip().lower()

        # ── 1. Hard command signal ────────────────────────────────────────────
        if _COMMAND_SIGNALS.search(clean):
            return Mode.COMMAND, "hard command signal"

        # ── 2. Hard conversation signal ───────────────────────────────────────
        if _CONVERSATION_SIGNALS.search(clean):
            return Mode.CONVERSATION, "hard conversation signal"

        # ── 3. Domain-specific question words ─────────────────────────────────
        if _QUESTION_WORDS.search(clean):
            return Mode.CONVERSATION, "domain question keyword"

        # ── 4. Ends with a question mark (typed input) ────────────────────────
        if text.strip().endswith("?"):
            return Mode.CONVERSATION, "ends with question mark"

        # ── 5. Intent engine confidence ───────────────────────────────────────
        if intent_confidence >= self.command_threshold:
            return Mode.COMMAND, f"intent confidence {intent_confidence:.2f} >= {self.command_threshold}"

        # ── 6. Default: treat as conversation ─────────────────────────────────
        return Mode.CONVERSATION, f"low confidence {intent_confidence:.2f} — defaulting to conversation"

    def is_command(self, text: str, intent_confidence: float = 0.0) -> bool:
        mode, _ = self.detect(text, intent_confidence)
        return mode == Mode.COMMAND

    def is_conversation(self, text: str, intent_confidence: float = 0.0) -> bool:
        mode, _ = self.detect(text, intent_confidence)
        return mode == Mode.CONVERSATION
