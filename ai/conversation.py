"""
ai/conversation.py — Conversational AI pipeline for ARCX.

Handles everything that is NOT a system command:
  • General questions  ("what is photosynthesis?")
  • Math / reasoning   ("what is the integral of x squared?")
  • Coding help        ("how do I reverse a list in Python?")
  • Casual chat        ("tell me a joke")
  • Explanations       ("explain recursion like I'm five")

Backend priority:
  1. Ollama (local, offline, preferred)
  2. OpenAI (cloud fallback, requires key)
  3. Rule-based echo (last resort — always works, no AI needed)

Maintains a short conversation history so follow-up questions work:
  User: "explain quicksort"
  ARCX: "Quicksort is a divide-and-conquer algorithm…"
  User: "give me a Python example"   ← knows "Python example" = quicksort
"""

from __future__ import annotations

import json
import logging
import textwrap
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from typing import Optional

from config import settings

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Conversation turn
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Turn:
    role:    str   # "user" or "assistant"
    content: str


@dataclass
class ConversationResult:
    text:     str            # the response to speak/display
    source:   str            # "ollama" | "openai" | "fallback"
    success:  bool  = True
    history:  list  = field(default_factory=list)

    def __str__(self) -> str:
        return f"[{self.source.upper()}] {self.text[:120]}"


# ─────────────────────────────────────────────────────────────────────────────
# System prompt — defines ARCX's conversational personality
# ─────────────────────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are ARCX, a helpful voice assistant running on a Windows PC.

Your role in this mode is conversational AI — answering questions, explaining concepts,
helping with code, math, reasoning, and general knowledge.

Rules:
- Keep responses concise and natural for voice output (2-4 sentences for simple questions)
- For code, give short working examples
- For math, state the answer clearly then explain
- Never start with "Certainly!" or "Of course!" — just answer directly
- If you don't know something, say so honestly
- You are speaking out loud, so avoid markdown, bullet points, or special characters
- Use plain prose that sounds natural when read aloud
"""


# ─────────────────────────────────────────────────────────────────────────────
# Ollama conversational client
# ─────────────────────────────────────────────────────────────────────────────

class OllamaConversation:
    """
    Streams a response from a local Ollama model.
    Uses the /api/chat endpoint (supports multi-turn history).
    """

    def __init__(self):
        self.url   = f"{settings.OLLAMA_BASE_URL}/api/chat"
        self.model = settings.OLLAMA_MODEL

    def is_available(self) -> bool:
        """Ping Ollama to check if it is running."""
        try:
            urllib.request.urlopen(
                f"{settings.OLLAMA_BASE_URL}/api/tags", timeout=2
            )
            return True
        except Exception:
            return False

    def chat(self, history: list[Turn], timeout: int = 30) -> str | None:
        """
        Send a conversation history and return the assistant reply.

        Args:
            history: List of Turn objects (alternating user/assistant).
            timeout: Seconds before giving up.

        Returns:
            Reply string, or None on failure.
        """
        messages = [{"role": "system", "content": _SYSTEM_PROMPT}]
        for turn in history:
            messages.append({"role": turn.role, "content": turn.content})

        payload = json.dumps({
            "model":    self.model,
            "messages": messages,
            "stream":   False,
            "options": {
                "temperature": 0.7,
                "num_predict": 300,   # limit output length for voice
            },
        }).encode()

        req = urllib.request.Request(
            self.url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            print("[⏳ ] Waiting for Ollama response (may take ~60s on first load)…")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read())
            reply = data.get("message", {}).get("content", "").strip()
            logger.info("Ollama reply (%d chars)", len(reply))
            return reply if reply else None
        except urllib.error.URLError as exc:
            logger.warning("Ollama unavailable: %s", exc)
            return None
        except Exception as exc:
            logger.error("Ollama chat error: %s", exc)
            return None

# ─────────────────────────────────────────────────────────────────────────────
# OpenAI conversational client
# ─────────────────────────────────────────────────────────────────────────────

class OpenAIConversation:
    """Cloud fallback when Ollama is not running."""

    def __init__(self):
        import os
        self.api_key = settings.OPENAI_API_KEY or os.environ.get("OPENAI_API_KEY", "")
        self.model   = settings.OPENAI_MODEL

    def is_available(self) -> bool:
        return bool(self.api_key)

    def chat(self, history: list[Turn], timeout: int = 20) -> str | None:
        if not self.api_key:
            return None

        messages = [{"role": "system", "content": _SYSTEM_PROMPT}]
        for turn in history:
            messages.append({"role": turn.role, "content": turn.content})

        payload = json.dumps({
            "model":       self.model,
            "messages":    messages,
            "max_tokens":  300,
            "temperature": 0.7,
        }).encode()

        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=payload,
            headers={
                "Content-Type":  "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read())
            return data["choices"][0]["message"]["content"].strip()
        except Exception as exc:
            logger.error("OpenAI chat error: %s", exc)
            return None


# ─────────────────────────────────────────────────────────────────────────────
# Rule-based fallback (no AI required)
# ─────────────────────────────────────────────────────────────────────────────

class FallbackConversation:
    """
    Zero-dependency last resort when no AI backend is available.
    Handles the most common question types with canned but useful responses.
    """

    def chat(self, text: str) -> str:
        t = text.lower()

        if any(w in t for w in ("hello", "hi", "hey", "how are you")):
            return "Hello! I'm ARCX. I'm running in offline mode right now, so my conversational abilities are limited. You can still use all voice commands."

        if any(w in t for w in ("what can you do", "help", "capabilities")):
            return (
                "I can open apps, control your desktop, upload projects to GitHub, "
                "check git status, search the web, and more. "
                "For AI conversations, install Ollama and pull a model."
            )

        if "time" in t and any(w in t for w in ("what", "current", "now")):
            from datetime import datetime
            return f"The current time is {datetime.now().strftime('%I:%M %p')}."

        if "date" in t and any(w in t for w in ("what", "today", "current")):
            from datetime import datetime
            return f"Today is {datetime.now().strftime('%A, %B %d, %Y')}."

        if any(w in t for w in ("thank", "thanks")):
            return "You're welcome!"

        if any(w in t for w in ("joke", "funny", "laugh")):
            return "Why do programmers prefer dark mode? Because light attracts bugs!"

        if "ollama" in t or "install" in t:
            return (
                "To enable AI conversations, install Ollama from ollama.ai, "
                f"then run: ollama pull {settings.OLLAMA_MODEL}. "
                "Finally set AI_BACKEND to ollama in config/settings.py."
            )

        # Generic unknown
        return (
            f"I heard: {text}. "
            "I'm in offline fallback mode. "
            "Install Ollama to enable full AI conversations."
        )


# ─────────────────────────────────────────────────────────────────────────────
# ConversationPipeline — public API used by the router
# ─────────────────────────────────────────────────────────────────────────────

class ConversationPipeline:
    """
    Main entry point for conversational mode.

    Maintains conversation history across turns.
    Automatically picks the best available backend.

    Usage:
        pipeline = ConversationPipeline()
        response = pipeline.respond("what is the integral of x squared?")
        print(response.text)   # "The integral of x squared is x cubed over 3, plus a constant C."
    """

    def __init__(self, max_history: int = 10):
        self.max_history = max_history
        self._history:  list[Turn] = []
        self._ollama    = OllamaConversation()
        self._openai    = OpenAIConversation()
        self._fallback  = FallbackConversation()

    def respond(self, user_text: str) -> ConversationResult:
        """
        Process a conversational query and return a ConversationResult.
        Tries Ollama → OpenAI → fallback in order.
        """
        # Add user turn to history
        self._history.append(Turn("user", user_text))
        self._trim_history()

        # ── Try Ollama ────────────────────────────────────────────────────────
        if settings.AI_BACKEND in ("ollama", "rules") and self._ollama.is_available():
            reply = self._ollama.chat(self._history)
            if reply:
                self._history.append(Turn("assistant", reply))
                logger.info("Conversation via Ollama.")
                return ConversationResult(
                    text    = self._clean_for_voice(reply),
                    source  = "ollama",
                    history = list(self._history),
                )

        # ── Try OpenAI ────────────────────────────────────────────────────────
        if settings.AI_BACKEND in ("openai", "rules") and self._openai.is_available():
            reply = self._openai.chat(self._history)
            if reply:
                self._history.append(Turn("assistant", reply))
                logger.info("Conversation via OpenAI.")
                return ConversationResult(
                    text    = self._clean_for_voice(reply),
                    source  = "openai",
                    history = list(self._history),
                )

        # ── Fallback ──────────────────────────────────────────────────────────
        logger.info("Conversation via fallback (no AI backend available).")
        reply = self._fallback.chat(user_text)
        self._history.append(Turn("assistant", reply))
        return ConversationResult(
            text    = reply,
            source  = "fallback",
            success = False,
            history = list(self._history),
        )

    def clear_history(self) -> None:
        """Reset conversation context."""
        self._history.clear()
        logger.info("Conversation history cleared.")

    # ── internal ──────────────────────────────────────────────────────────────

    def _trim_history(self) -> None:
        """Keep only the last N turns to avoid context overflow."""
        if len(self._history) > self.max_history * 2:
            # Keep system context but trim oldest turns
            self._history = self._history[-(self.max_history * 2):]

    def _clean_for_voice(self, text: str) -> str:
        """
        Remove markdown formatting so TTS reads cleanly.
        Converts:  **bold** → bold,  `code` → code,  # heading → heading
        """
        import re
        # Remove markdown bold/italic
        text = re.sub(r"\*{1,3}(.+?)\*{1,3}", r"\1", text)
        # Remove inline code backticks
        text = re.sub(r"`(.+?)`", r"\1", text)
        # Remove code blocks entirely — replace with brief note
        text = re.sub(r"```[\s\S]*?```", "[code example]", text)
        # Remove heading markers
        text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
        # Remove bullet points — convert to natural pauses
        text = re.sub(r"^\s*[-*•]\s+", "", text, flags=re.MULTILINE)
        # Collapse multiple newlines
        text = re.sub(r"\n{2,}", ". ", text)
        text = re.sub(r"\n", " ", text)
        # Collapse multiple spaces
        text = re.sub(r" {2,}", " ", text)
        return text.strip()
