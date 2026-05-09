"""
voice/wake_word.py — Wake word detector (updated to use ContinuousWakeListener).

Public interface is unchanged — assistant.py calls:
    detector = WakeWordDetector()
    detector.wait_for_wake_word()

Internally this now delegates to ContinuousWakeListener which:
  - Runs a background thread at near-zero CPU
  - Uses OpenWakeWord neural net if installed
  - Falls back to phonetic STT matching automatically
  - Reads all config from data/wake_words.json
"""

from __future__ import annotations
import logging
from voice.wake_listener import ContinuousWakeListener
from config import settings

logger = logging.getLogger(__name__)


class WakeWordDetector:
    """
    Drop-in replacement for the old WakeWordDetector.
    assistant.py calls this exactly as before — nothing else changes.

    The heavy lifting is in ContinuousWakeListener / wake_listener.py.
    """

    def __init__(self):
        self._listener = ContinuousWakeListener()
        self._started  = False

    def wait_for_wake_word(self) -> bool:
        """
        Block until the wake word is detected.
        Starts the background engine on first call (lazy init).
        Returns True when detected.
        """
        if not self._started:
            self._listener.start()
            self._started = True

        print(f"[😴 ] Waiting for: {', '.join(self._listener.enabled_words)}…")
        name = self._listener.wait()
        print(f"\n[🟢 ] Wake word detected: \"{name}\" — listening for command…\n")
        return True

    def stop(self) -> None:
        """Clean up background thread."""
        if self._started:
            self._listener.stop()
            self._started = False
