"""
speech.py — Microphone capture and speech-to-text conversion.

Uses the SpeechRecognition library with Google's free web API (no key needed
for basic usage) and falls back to a simple offline message when unavailable.
"""

import logging
import speech_recognition as sr

logger = logging.getLogger(__name__)


class SpeechListener:
    """Wraps SpeechRecognition for continuous or one-shot listening."""

    def __init__(self, language: str = "en-US", timeout: int = 5, phrase_limit: int = 10):
        """
        Args:
            language:     BCP-47 language tag for recognition.
            timeout:      Seconds to wait for speech to begin before giving up.
            phrase_limit: Maximum seconds to record a single phrase.
        """
        self.language = language
        self.timeout = timeout
        self.phrase_limit = phrase_limit
        self.recognizer = sr.Recognizer()
        self.recognizer.pause_threshold = 0.8   # shorter pause = faster response
        self.recognizer.energy_threshold = 300  # adjusts for ambient noise

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def listen_once(self) -> str | None:
        """
        Open the microphone, capture one phrase, and return the transcript.

        Returns:
            Transcribed text (lower-cased, stripped) or None on failure.
        """
        with sr.Microphone() as source:
            print("[🎙️ ] Adjusting for ambient noise…")
            self.recognizer.adjust_for_ambient_noise(source, duration=1)
            print("[🎙️ ] Listening… (speak now)")

            try:
                audio = self.recognizer.listen(
                    source,
                    timeout=self.timeout,
                    phrase_time_limit=self.phrase_limit,
                )
            except sr.WaitTimeoutError:
                logger.warning("No speech detected within timeout window.")
                print("[⚠️ ] No speech detected. Please try again.")
                return None

        return self._transcribe(audio)

    def listen_continuous(self):
        """
        Generator that yields transcripts indefinitely until KeyboardInterrupt.
        Usage:
            for text in listener.listen_continuous():
                handle(text)
        """
        print("[🔁 ] Continuous listening started. Press Ctrl+C to stop.")
        while True:
            result = self.listen_once()
            if result:
                yield result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _transcribe(self, audio: sr.AudioData) -> str | None:
        """Send captured audio to Google's free STT endpoint."""
        try:
            text = self.recognizer.recognize_google(audio, language=self.language)
            transcript = text.lower().strip()
            logger.info("Transcript: %s", transcript)
            print(f"[💬 ] You said: \"{transcript}\"")
            return transcript
        except sr.UnknownValueError:
            logger.warning("Speech was unintelligible.")
            print("[⚠️ ] Could not understand audio. Please speak clearly.")
            return None
        except sr.RequestError as exc:
            logger.error("STT service error: %s", exc)
            print(f"[❌ ] Speech recognition service unavailable: {exc}")
            return None
