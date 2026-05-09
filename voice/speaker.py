"""
voice/speaker.py — Text-to-speech output.

Wraps pyttsx3 with thread-safety and a clean on/off toggle.
Only this file touches pyttsx3 — no other module does TTS directly.
"""

from __future__ import annotations
import logging
import threading
from config import settings

logger = logging.getLogger(__name__)

try:
    import pyttsx3
    _AVAILABLE = True
except ImportError:
    _AVAILABLE = False
    logger.warning("pyttsx3 not installed — TTS disabled.")


class Speaker:
    """Thread-safe TTS. Speaks and also prints so you always see the output."""

    def __init__(self):
        self._engine = None
        self._lock   = threading.Lock()
        self.enabled = settings.TTS_ENABLED

        if not _AVAILABLE or not self.enabled:
            return

        try:
            self._engine = pyttsx3.init()
            self._engine.setProperty("rate",   settings.TTS_RATE)
            self._engine.setProperty("volume", settings.TTS_VOLUME)
            voices = self._engine.getProperty("voices")
            if voices and settings.TTS_VOICE_INDEX < len(voices):
                self._engine.setProperty("voice", voices[settings.TTS_VOICE_INDEX].id)
            logger.info("TTS engine ready.")
        except Exception as exc:
            logger.error("TTS init failed: %s", exc)
            self._engine = None

    # ── public API ───────────────────────────────────────────────────────────

    def say(self, text: str) -> None:
        """Speak *text* synchronously and print it."""
        print(f"\n[💬 {settings.ASSISTANT_NAME}] {text}\n")
        if not self._engine:
            return
        with self._lock:
            try:
                self._engine.say(text)
                self._engine.runAndWait()
            except Exception as exc:
                logger.error("TTS speak error: %s", exc)

    def say_async(self, text: str) -> None:
        """Fire-and-forget speech."""
        threading.Thread(target=self.say, args=(text,), daemon=True).start()

    def mute(self) -> None:
        self.enabled = False
        self._engine = None

    @property
    def available(self) -> bool:
        return self._engine is not None
