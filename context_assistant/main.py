"""
main.py — Context-Aware Voice Assistant entry point.

Orchestrates the full pipeline:
    Microphone → SpeechListener
        → IntentClassifier (with ContextSnapshot)
            → ActionExecutor
                → TTSEngine response

Run:
    python main.py [--no-tts] [--no-ocr] [--once]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

# Bootstrap logging before importing project modules
from utils.logger import setup_logging
setup_logging()

from modules.speech import SpeechListener
from modules.context import ContextDetector
from modules.intent import IntentClassifier
from modules.actions import ActionExecutor
from utils.tts import TTSEngine

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# ASCII banner
# ---------------------------------------------------------------------------

BANNER = r"""
  ____            _            _     _____           _     
 / ___|___  _ __ | |_ _____  _| |_  |_   _|__   ___ | |___ 
| |   / _ \| '_ \| __/ _ \ \/ / __|   | |/ _ \ / _ \| / __|
| |__| (_) | | | | ||  __/>  <| |_    | | (_) | (_) | \__ \
 \____\___/|_| |_|\__\___/_/\_\\__|   |_|\___/ \___/|_|___/
                                                             
        Context-Aware Voice Assistant  •  Python Edition
"""


# ---------------------------------------------------------------------------
# Assistant class
# ---------------------------------------------------------------------------

class VoiceAssistant:
    """
    Wires together all modules and manages the main listen→act loop.
    """

    def __init__(
        self,
        enable_tts: bool = True,
        enable_ocr: bool = True,
        single_shot: bool = False,
    ):
        self.single_shot = single_shot

        print(BANNER)
        print("[⚙️ ] Initialising modules…")

        self.tts = TTSEngine()
        if not enable_tts:
            self.tts._engine = None  # disable TTS; responses print only

        self.listener = SpeechListener(timeout=6, phrase_limit=12)
        self.detector = ContextDetector(ocr_enabled=enable_ocr)
        self.classifier = IntentClassifier()
        self.executor = ActionExecutor()

        print("[✅ ] All modules ready.\n")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self) -> None:
        greeting = "Voice assistant is ready. Say a command."
        self._respond(greeting)

        try:
            while True:
                text = self.listener.listen_once()

                if not text:
                    # No speech detected — loop back and wait again
                    continue

                # 1. Capture system context (screenshot + OCR can be slow,
                #    so we do it *after* the user has spoken)
                print("[🔍 ] Analysing system context…")
                context = self.detector.get_context(capture_screen=True)

                # 2. Classify intent
                intent = self.classifier.classify(text, context)
                print(f"[🧠 ] {intent}")

                # 3. Execute action
                response = self.executor.execute(intent, context)

                # 4. Check for exit sentinel
                if response == "__EXIT__":
                    self._respond("Goodbye!")
                    sys.exit(0)

                # 5. Respond
                self._respond(response)

                if self.single_shot:
                    break

                # Brief pause before next listen cycle
                time.sleep(0.3)

        except KeyboardInterrupt:
            print("\n[👋 ] Interrupted by user. Goodbye!")
            sys.exit(0)

    # ------------------------------------------------------------------
    # Response helper
    # ------------------------------------------------------------------

    def _respond(self, message: str) -> None:
        """Print and optionally speak a response."""
        print(f"\n[💡 ] {message}\n")
        self.tts.speak(message)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Context-Aware Voice Assistant",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--no-tts",
        action="store_true",
        help="Disable text-to-speech (print responses only).",
    )
    parser.add_argument(
        "--no-ocr",
        action="store_true",
        help="Disable OCR screen text extraction (faster startup).",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Listen for a single command, then exit.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    assistant = VoiceAssistant(
        enable_tts=not args.no_tts,
        enable_ocr=not args.no_ocr,
        single_shot=args.once,
    )
    assistant.run()
