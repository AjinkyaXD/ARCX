"""
config/settings.py — Single source of truth for all ARCX settings.

Every module reads from this file. To change behaviour, change it here.
No magic strings scattered across the codebase.
"""

from __future__ import annotations
from pathlib import Path

# ─────────────────────────────────────────────────────────────────────────────
# Paths
# ─────────────────────────────────────────────────────────────────────────────

ROOT_DIR     = Path(__file__).resolve().parent.parent   # ARCX/
DATA_DIR     = ROOT_DIR / "data"
LOGS_DIR     = ROOT_DIR / "logs"
PROJECTS_DB  = Path.home() / ".arcx_projects.json"     # persists across installs

# ─────────────────────────────────────────────────────────────────────────────
# Wake word
# ─────────────────────────────────────────────────────────────────────────────

WAKE_WORD            = "arcx"          # say this to activate the assistant
WAKE_WORD_TIMEOUT    = 0               # 0 = listen forever for wake word
COMMAND_TIMEOUT      = 6              # seconds to wait for command after wake
COMMAND_PHRASE_LIMIT = 12             # max seconds per spoken phrase

# ─────────────────────────────────────────────────────────────────────────────
# Speech / microphone
# ─────────────────────────────────────────────────────────────────────────────

SPEECH_LANGUAGE      = "en-US"
ENERGY_THRESHOLD     = 300            # mic sensitivity (higher = less sensitive)
PAUSE_THRESHOLD      = 0.8            # seconds of silence = end of phrase
DYNAMIC_ENERGY       = True           # auto-adjust energy threshold

# ─────────────────────────────────────────────────────────────────────────────
# Text-to-speech
# ─────────────────────────────────────────────────────────────────────────────

TTS_ENABLED          = True
TTS_RATE             = 175            # words per minute
TTS_VOLUME           = 0.9            # 0.0 – 1.0
TTS_VOICE_INDEX      = 0              # 0 = first system voice

# ─────────────────────────────────────────────────────────────────────────────
# AI / model routing
# ─────────────────────────────────────────────────────────────────────────────

# Which AI backend to use for free-form / complex commands
# Options: "rules"  → fast rule-based only (no AI, always works offline)
#          "ollama" → local Ollama LLM (requires Ollama installed)
#          "openai" → OpenAI API (requires API key + internet)
AI_BACKEND           = "rules"

# Ollama settings (used only when AI_BACKEND = "ollama")
OLLAMA_BASE_URL      = "http://localhost:11434"
OLLAMA_MODEL         = "llama3:latest"        # any model you have pulled

# OpenAI settings (used only when AI_BACKEND = "openai")
OPENAI_API_KEY       = ""             # set via environment variable OPENAI_API_KEY
OPENAI_MODEL         = "gpt-4o-mini"

# Rule-based intent confidence threshold — below this = route to AI
AI_FALLBACK_THRESHOLD = 0.5

# ─────────────────────────────────────────────────────────────────────────────
# OCR / screen reading
# ─────────────────────────────────────────────────────────────────────────────

OCR_ENABLED          = True
# If Tesseract is not on PATH, set the full path here:
TESSERACT_PATH       = ""             # e.g. r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# ─────────────────────────────────────────────────────────────────────────────
# Git automation
# ─────────────────────────────────────────────────────────────────────────────

GIT_DEFAULT_BRANCH   = "main"
GIT_PUSH_TIMEOUT     = 90            # seconds before push is considered failed
GIT_COMMIT_TIMEOUT   = 30

# ─────────────────────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────────────────────

LOG_LEVEL            = "INFO"         # DEBUG | INFO | WARNING | ERROR
LOG_TO_FILE          = True
LOG_FILE             = LOGS_DIR / "arcx.log"
LOG_MAX_BYTES        = 1_000_000      # 1 MB before rotation
LOG_BACKUP_COUNT     = 3

# ─────────────────────────────────────────────────────────────────────────────
# Assistant personality
# ─────────────────────────────────────────────────────────────────────────────

ASSISTANT_NAME       = "ARCX"
GREETING             = f"{ASSISTANT_NAME} is ready. Say '{WAKE_WORD}' to activate."
GOODBYE              = "Goodbye. ARCX shutting down."
NOT_UNDERSTOOD       = "I didn't catch that. Please try again."

# ─────────────────────────────────────────────────────────────────────────────
# Dual-mode routing  (added for Command / Conversation split)
# ─────────────────────────────────────────────────────────────────────────────

# Intent confidence >= this value → treat as COMMAND, skip conversation
# Intent confidence <  this value → treat as CONVERSATION, send to AI
COMMAND_CONFIDENCE_THRESHOLD = 0.85

# Max conversation turns kept in memory (each turn = 1 user + 1 assistant msg)
CONVERSATION_MAX_HISTORY = 10

# Print which mode was chosen on every query (useful for tuning thresholds)
SHOW_MODE_INDICATOR = True
