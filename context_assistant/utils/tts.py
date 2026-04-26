"""
utils/tts.py — Offline text-to-speech via pyttsx3.

Wraps the pyttsx3 engine with sensible defaults and thread-safe speak().
"""

from __future__ import annotations

import logging
import threading

logger = logging.getLogger(__name__)

try:
    import pyttsx3
    _TTS_AVAILABLE = True
except ImportError:
    _TTS_AVAILABLE = False
    logger.warning("pyttsx3 not installed; TTS disabled.")


class TTSEngine:
    """Thread-safe wrapper around pyttsx3."""

    def __init__(self, rate: int = 175, volume: float = 0.9, voice_index: int = 0):
        """
        Args:
            rate:        Words per minute (default 175).
            volume:      0.0 – 1.0 (default 0.9).
            voice_index: Index into available voices (0 = first / default).
        """
        self._lock = threading.Lock()
        self._engine = None

        if not _TTS_AVAILABLE:
            return

        try:
            self._engine = pyttsx3.init()
            self._engine.setProperty("rate", rate)
            self._engine.setProperty("volume", volume)

            voices = self._engine.getProperty("voices")
            if voices and voice_index < len(voices):
                self._engine.setProperty("voice", voices[voice_index].id)
        except Exception as exc:
            logger.error("TTS engine init failed: %s", exc)
            self._engine = None

    def speak(self, text: str) -> None:
        """Speak text synchronously (blocks until audio finishes)."""
        print(f"[🔊 ] {text}")
        if not self._engine:
            return
        with self._lock:
            try:
                self._engine.say(text)
                self._engine.runAndWait()
            except Exception as exc:
                logger.error("TTS speak failed: %s", exc)

    def speak_async(self, text: str) -> None:
        """Fire-and-forget speech in a background thread."""
        t = threading.Thread(target=self.speak, args=(text,), daemon=True)
        t.start()

    @property
    def available(self) -> bool:
        return self._engine is not None
