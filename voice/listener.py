"""
voice/listener.py — Microphone capture and speech-to-text.

Responsible for ONE thing: turning microphone audio into a text string.
It does not know about wake words, intents, or actions.
"""

from __future__ import annotations
import logging
import speech_recognition as sr
from config import settings

logger = logging.getLogger(__name__)


class Listener:
    """
    Wraps SpeechRecognition for single-shot and continuous listening.
    The timeout and phrase_limit come from settings.py so you never
    have to touch this file to tune behaviour.
    """

    def __init__(self):
        self.recognizer = sr.Recognizer()
        self.recognizer.energy_threshold = settings.ENERGY_THRESHOLD
        self.recognizer.pause_threshold  = settings.PAUSE_THRESHOLD
        self.recognizer.dynamic_energy_threshold = settings.DYNAMIC_ENERGY

    # ── public API ───────────────────────────────────────────────────────────

    def listen(self, timeout: int | None = None, phrase_limit: int | None = None) -> str | None:
        """
        Open mic, capture one phrase, return transcript or None.

        Args:
            timeout:      Seconds to wait for speech to begin.
            phrase_limit: Max seconds to record.
        """
        t = timeout      if timeout      is not None else settings.COMMAND_TIMEOUT
        p = phrase_limit if phrase_limit is not None else settings.COMMAND_PHRASE_LIMIT

        with sr.Microphone() as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
            try:
                audio = self.recognizer.listen(source, timeout=t, phrase_time_limit=p)
            except sr.WaitTimeoutError:
                logger.debug("Mic timeout — no speech detected.")
                return None

        return self._transcribe(audio)

    def listen_continuous(self):
        """
        Generator — yields transcripts forever.
        Usage:
            for text in listener.listen_continuous():
                process(text)
        """
        while True:
            result = self.listen(timeout=0)  # 0 = wait forever
            if result:
                yield result

    # ── internal ─────────────────────────────────────────────────────────────

    def _transcribe(self, audio: sr.AudioData) -> str | None:
        try:
            text = self.recognizer.recognize_google(
                audio, language=settings.SPEECH_LANGUAGE
            )
            transcript = text.lower().strip()
            logger.info("Heard: %r", transcript)
            return transcript
        except sr.UnknownValueError:
            logger.debug("Audio unintelligible.")
            return None
        except sr.RequestError as exc:
            logger.error("STT service error: %s", exc)
            print(f"[❌] Speech service unavailable: {exc}")
            return None
