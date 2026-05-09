"""
main.py — ARCX entry point.

Usage:
    python main.py                  # full mode with wake word
    python main.py --no-wake-word   # listen continuously, no wake word
    python main.py --no-tts         # print responses only, no voice
    python main.py --once           # single command then exit (testing)
    python main.py --debug          # verbose logging
"""

from __future__ import annotations
import argparse
import sys
import os

# ── make ARCX/ importable from any working directory ─────────────────────────
sys.path.insert(0, os.path.dirname(__file__))

from utils.logger import setup_logging
from config import settings

# ── bootstrap logging before any other imports ───────────────────────────────
setup_logging(
    level       = settings.LOG_LEVEL,
    log_to_file = settings.LOG_TO_FILE,
    log_file    = settings.LOG_FILE,
    max_bytes   = settings.LOG_MAX_BYTES,
    backup_count= settings.LOG_BACKUP_COUNT,
)

from core.assistant import ARCXAssistant


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="ARCX",
        description="Context-Aware Voice Assistant",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--no-wake-word", action="store_true",
                   help="Skip wake word — listen continuously.")
    p.add_argument("--no-tts",       action="store_true",
                   help="Disable text-to-speech output.")
    p.add_argument("--no-ocr",       action="store_true",
                   help="Disable OCR screen reading.")
    p.add_argument("--once",         action="store_true",
                   help="Handle one command then exit.")
    p.add_argument("--debug",        action="store_true",
                   help="Enable DEBUG logging.")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()

    if args.debug:
        import logging
        logging.getLogger().setLevel(logging.DEBUG)

    if args.no_tts:
        settings.TTS_ENABLED = False

    if args.no_ocr:
        settings.OCR_ENABLED = False

    assistant = ARCXAssistant(
        use_wake_word = not args.no_wake_word,
        single_shot   = args.once,
    )
    assistant.run()
