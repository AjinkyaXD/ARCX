# 🎙️ Context-Aware Voice Assistant

A fully offline-compatible voice assistant for Windows that understands **what you're doing** on your PC and acts accordingly — no cloud AI required.

---

## 📁 Project Structure

```
context_assistant/
│
├── main.py                  # Entry point & orchestration loop
├── requirements.txt
├── README.md
│
├── modules/
│   ├── __init__.py
│   ├── speech.py            # Microphone capture → transcript
│   ├── context.py           # Active window, processes, OCR
│   ├── intent.py            # Rule-based intent classification
│   └── actions.py           # System action execution
│
└── utils/
    ├── __init__.py
    ├── tts.py               # pyttsx3 text-to-speech wrapper
    └── logger.py            # Centralised logging config
```

---

## ⚡ Quick Start

### 1. Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.10+ | [python.org](https://www.python.org) |
| Tesseract OCR | [UB Mannheim build](https://github.com/UB-Mannheim/tesseract/wiki) — add to PATH |
| Working microphone | Built-in or USB |

### 2. Install Python dependencies

```bash
cd context_assistant
pip install -r requirements.txt
```

### 3. Run

```bash
# Default: TTS + OCR enabled, continuous listening
python main.py

# Disable TTS (print-only responses)
python main.py --no-tts

# Disable OCR (faster, no Tesseract required)
python main.py --no-ocr

# Single command mode (listen once, then exit)
python main.py --once
```

---

## 🎤 Voice Commands

| Say | Action |
|---|---|
| `"open chrome"` | Launches Google Chrome |
| `"open notepad"` | Launches Notepad |
| `"close this"` | Kills the active process |
| `"what app is open"` | Reports active window & app |
| `"summarize this"` | OCR screenshot → brief summary |
| `"run this file"` | Runs detected .py file in new console |
| `"search for Python tutorials"` | Opens Google search in browser |
| `"type hello world"` | Types text into the focused window |
| `"take a screenshot"` | Saves PNG to Desktop |
| `"scroll down"` | Scrolls active window |
| `"volume up"` / `"mute"` | Adjusts system volume |
| `"stop"` / `"exit"` | Gracefully exits the assistant |

---

## ⚙️ Configuration

All tuneable parameters live in their respective class constructors:

| File | Class | Key Parameters |
|---|---|---|
| `speech.py` | `SpeechListener` | `timeout`, `phrase_limit`, `language` |
| `context.py` | `ContextDetector` | `ocr_enabled`, `max_processes` |
| `intent.py` | `IntentClassifier` | Add/edit rules in `_RULES` list |
| `utils/tts.py` | `TTSEngine` | `rate`, `volume`, `voice_index` |

---

## 🐛 Troubleshooting

**`OSError: [Errno -9996]`** — No microphone found. Check audio device settings.

**Tesseract not found** — Install from link above and ensure `tesseract` is on your system PATH, or run with `--no-ocr`.

**`ImportError: No module named 'win32gui'`** — Run `pip install pywin32` then `python -m pywin32_postinstall -install` as Administrator.

**Speech not recognised** — Ensure internet access (Google STT used by default). For offline STT, swap `recognize_google` for `recognize_sphinx` in `speech.py` and install `pocketsphinx`.

---

## 🔮 Future Improvements

### Near-term (no LLM needed)
- **Wake word detection** (`pvporcupine` / `snowboy`) so the mic is always-on
- **Hotkey fallback** — press a key instead of using voice
- **Config file** (`config.yaml`) to centralise all settings
- **Custom app aliases** — user-editable APP_LAUNCH_MAP via JSON

### AI Integration (Phase 2)
- **Local LLM** (`llama.cpp` + `llama-cpp-python`) for free-form commands
- **OpenAI / Anthropic API** (optional, cloud) for complex summarisation
- **Whisper** (`openai-whisper`) for fully offline, high-accuracy STT
- **Semantic intent matching** with `sentence-transformers` for fuzzy commands
- **Memory / conversation history** for multi-turn interactions
- **Vision** — replace OCR with a multimodal model (GPT-4o, Claude 3) for richer screen understanding
