"""
voice/wake_listener.py — Continuous low-CPU wake word detection for ARCX.

Architecture
───────────────────────────────────────────────────────────────────
  Background thread reads raw 16-bit PCM audio from the microphone
  in small chunks (~80ms).  Each chunk is fed to OpenWakeWord's
  neural-net scorer.  When any enabled model's score crosses its
  threshold, the activation callback fires.

  This runs completely separately from the STT pipeline in
  voice/listener.py — STT is only invoked AFTER activation.

CPU usage
───────────────────────────────────────────────────────────────────
  OpenWakeWord uses TensorFlow Lite (quantised INT8 models).
  Typical idle CPU: 1-3% on a mid-range laptop.
  The STT pipeline (which is heavier) is completely silent until
  the wake word is heard.

Two modes
───────────────────────────────────────────────────────────────────
  1. OWW mode   — OpenWakeWord neural net (preferred, very accurate)
  2. Phonetic   — STT + keyword matching (fallback if OWW not installed)

Only new files touched:
  • data/wake_words.json    (config)
  • voice/wake_listener.py  (this file)
  • voice/wake_word.py      (updated to use this)
"""

from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)

# ── paths ─────────────────────────────────────────────────────────────────────
_CONFIG_PATH = Path(__file__).resolve().parent.parent / "data" / "wake_words.json"

# ── optional imports ──────────────────────────────────────────────────────────
try:
    import numpy as np
    _NUMPY = True
except ImportError:
    _NUMPY = False

try:
    import pyaudio
    _PYAUDIO = True
except ImportError:
    _PYAUDIO = False

try:
    from openwakeword.model import Model as OWWModel
    _OWW = True
except ImportError:
    _OWW = False


# ─────────────────────────────────────────────────────────────────────────────
# Config loader
# ─────────────────────────────────────────────────────────────────────────────

class WakeWordConfig:
    """Parses and exposes data/wake_words.json."""

    def __init__(self, path: Path = _CONFIG_PATH):
        if not path.exists():
            raise FileNotFoundError(f"Wake word config not found: {path}")

        raw = json.loads(path.read_text(encoding="utf-8"))

        self.all_words: list[dict]  = raw.get("wake_words", [])
        self.enabled:   list[dict]  = [w for w in self.all_words if w.get("enabled")]
        cfg                         = raw.get("settings", {})

        self.cooldown_seconds:   float = float(cfg.get("detection_cooldown_seconds", 2.0))
        self.audio_chunk_ms:     int   = int(cfg.get("audio_chunk_ms", 80))
        self.sample_rate:        int   = int(cfg.get("sample_rate", 16000))
        self.channels:           int   = int(cfg.get("channels", 1))
        self.fallback_to_phonetic: bool = bool(cfg.get("fallback_to_phonetic", True))

        # Derived
        self.chunk_size = int(self.sample_rate * self.audio_chunk_ms / 1000)

    def oww_models(self) -> list[dict]:
        """Enabled words that have a real OWW model name."""
        return [w for w in self.enabled if w.get("model")]

    def phonetic_words(self) -> list[dict]:
        """All enabled words (used in phonetic fallback mode)."""
        return self.enabled

    def all_phonetic_hints(self) -> set[str]:
        """Flat set of all phonetic hints across all enabled words."""
        hints: set[str] = set()
        for w in self.enabled:
            hints.update(w.get("phonetic_hints", []))
        return hints

    def display_names(self) -> list[str]:
        return [w["display"] for w in self.enabled]

    def threshold_for(self, model_name: str) -> float:
        for w in self.enabled:
            if w.get("model") == model_name:
                return float(w.get("threshold", 0.5))
        return 0.5


# ─────────────────────────────────────────────────────────────────────────────
# OpenWakeWord engine  (preferred path)
# ─────────────────────────────────────────────────────────────────────────────

class OWWEngine:
    """
    Runs OpenWakeWord in a background thread.
    Feeds raw PCM audio frames to the model and fires the callback
    when any enabled model's score exceeds its threshold.
    """

    def __init__(self, config: WakeWordConfig, on_detected: Callable[[str], None]):
        """
        Args:
            config:       Parsed WakeWordConfig.
            on_detected:  Callback(wake_word_name) fired on detection.
        """
        self.config      = config
        self.on_detected = on_detected
        self._stop_event = threading.Event()
        self._thread:   Optional[threading.Thread] = None
        self._model:    Optional[OWWModel] = None
        self._audio:    Optional[pyaudio.PyAudio] = None
        self._cooldown  = 0.0  # timestamp of last detection

    def start(self) -> bool:
        """
        Load models and start the background audio thread.
        Returns True on success, False if OWW/pyaudio unavailable.
        """
        if not _OWW:
            logger.warning("OpenWakeWord not installed — cannot start OWW engine.")
            return False
        if not _PYAUDIO:
            logger.warning("PyAudio not installed — cannot start OWW engine.")
            return False
        if not _NUMPY:
            logger.warning("NumPy not installed — cannot start OWW engine.")
            return False

        model_names = [w["model"] for w in self.config.oww_models()]
        if not model_names:
            logger.warning("No OWW models enabled in wake_words.json.")
            return False

        try:
            # Load the OWW model bundle
            self._model = OWWModel(
                wakeword_models=model_names,
                inference_framework="tflite",  # quantised = low CPU
            )
            logger.info("OWW models loaded: %s", model_names)
        except Exception as exc:
            logger.error("Failed to load OWW models: %s", exc)
            return False

        try:
            self._audio = pyaudio.PyAudio()
        except Exception as exc:
            logger.error("PyAudio init failed: %s", exc)
            return False

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._audio_loop,
            name="arcx-wake-oww",
            daemon=True,
        )
        self._thread.start()
        logger.info("OWW background thread started.")
        return True

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3)
        if self._audio:
            try:
                self._audio.terminate()
            except Exception:
                pass

    def _audio_loop(self) -> None:
        """Background thread: reads mic frames → scores → fires callback."""
        try:
            stream = self._audio.open(
                format            = pyaudio.paInt16,
                channels          = self.config.channels,
                rate              = self.config.sample_rate,
                input             = True,
                frames_per_buffer = self.config.chunk_size,
            )
        except Exception as exc:
            logger.error("Could not open audio stream: %s", exc)
            return

        logger.debug("OWW audio loop running — chunk=%d samples", self.config.chunk_size)

        try:
            while not self._stop_event.is_set():
                try:
                    raw = stream.read(
                        self.config.chunk_size,
                        exception_on_overflow=False,
                    )
                except OSError as exc:
                    logger.warning("Audio read error: %s", exc)
                    continue

                # Convert bytes → int16 numpy array
                audio_data = np.frombuffer(raw, dtype=np.int16)

                # Run inference
                scores = self._model.predict(audio_data)

                # Check each model's score against its threshold
                for model_name, score in scores.items():
                    threshold = self.config.threshold_for(model_name)
                    if score >= threshold:
                        now = time.monotonic()
                        if now - self._cooldown >= self.config.cooldown_seconds:
                            self._cooldown = now
                            logger.info(
                                "OWW detected %r  score=%.3f  threshold=%.2f",
                                model_name, score, threshold,
                            )
                            self.on_detected(model_name)
        finally:
            stream.stop_stream()
            stream.close()


# ─────────────────────────────────────────────────────────────────────────────
# Phonetic fallback engine  (no OWW required)
# ─────────────────────────────────────────────────────────────────────────────

class PhoneticEngine:
    """
    Fallback when OpenWakeWord is not installed.

    Uses the existing STT listener in short bursts to check for
    phonetic hints of the wake word.  Heavier than OWW but requires
    zero extra dependencies.
    """

    def __init__(self, config: WakeWordConfig, on_detected: Callable[[str], None]):
        self.config      = config
        self.on_detected = on_detected
        self._stop_event = threading.Event()
        self._thread:   Optional[threading.Thread] = None
        self._hints      = config.all_phonetic_hints()
        self._cooldown   = 0.0

    def start(self) -> bool:
        # Import here to avoid circular imports
        try:
            import speech_recognition as sr
            self._sr   = sr
            self._rec  = sr.Recognizer()
            self._rec.energy_threshold = 300
            self._rec.pause_threshold  = 0.5
            self._rec.dynamic_energy_threshold = True
        except ImportError:
            logger.error("SpeechRecognition not installed.")
            return False

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._listen_loop,
            name="arcx-wake-phonetic",
            daemon=True,
        )
        self._thread.start()
        logger.info("Phonetic fallback engine started. Hints: %s", self._hints)
        return True

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _listen_loop(self) -> None:
        """Short-burst listen loop — phrase_limit=2s keeps CPU low."""
        sr = self._sr
        while not self._stop_event.is_set():
            try:
                with sr.Microphone() as source:
                    self._rec.adjust_for_ambient_noise(source, duration=0.3)
                    try:
                        audio = self._rec.listen(
                            source,
                            timeout=None,          # never time out waiting
                            phrase_time_limit=2,   # max 2s per chunk
                        )
                    except sr.WaitTimeoutError:
                        continue

                try:
                    text = self._rec.recognize_google(audio).lower().strip()
                    logger.debug("Phonetic heard: %r", text)
                    self._check(text)
                except sr.UnknownValueError:
                    pass
                except sr.RequestError as exc:
                    logger.warning("STT service error: %s", exc)
                    time.sleep(2)

            except Exception as exc:
                logger.error("Phonetic loop error: %s", exc)
                time.sleep(1)

    def _check(self, text: str) -> None:
        """Fire callback if any hint appears in the transcript."""
        words = text.lower().split()
        for hint in self._hints:
            # Match whole words for short hints, substring for multi-word
            hint_words = hint.split()
            if len(hint_words) == 1:
                match = hint in words
            else:
                match = hint in text
            if match:
                now = time.monotonic()
                if now - self._cooldown >= self.config.cooldown_seconds:
                    self._cooldown = now
                    logger.info("Phonetic wake word detected: %r in %r", hint, text)
                    self.on_detected(hint)
                return


# ─────────────────────────────────────────────────────────────────────────────
# Public API — ContinuousWakeListener
# ─────────────────────────────────────────────────────────────────────────────

class ContinuousWakeListener:
    """
    Single entry point for the wake-word subsystem.

    Automatically chooses OWW (neural) or phonetic fallback based on
    what's installed.  Fires a callback when the wake word is detected.

    Usage — callback style (non-blocking):
        def on_wake(name):
            print(f"Activated by: {name}")

        listener = ContinuousWakeListener(on_activated=on_wake)
        listener.start()
        # ... rest of your program keeps running ...
        listener.stop()

    Usage — blocking style (replaces old wait_for_wake_word):
        listener = ContinuousWakeListener()
        listener.wait()   # blocks until first detection, then returns
    """

    def __init__(
        self,
        config_path: Path = _CONFIG_PATH,
        on_activated: Optional[Callable[[str], None]] = None,
    ):
        self.config      = WakeWordConfig(config_path)
        self._on_activated = on_activated
        self._engine: Optional[OWWEngine | PhoneticEngine] = None
        self._detected_event = threading.Event()
        self._detected_name  = ""
        self.mode            = "none"

    # ── lifecycle ─────────────────────────────────────────────────────────────

    def start(self) -> None:
        """
        Start background listening.
        Automatically picks OWW if available, phonetic otherwise.
        """
        names = self.config.display_names()
        if not names:
            raise RuntimeError(
                "No wake words are enabled in data/wake_words.json. "
                "Set at least one word's 'enabled' field to true."
            )

        print(f"[🎯 ] Wake words active: {', '.join(names)}")

        # Try OWW first
        if _OWW and _PYAUDIO and _NUMPY and self.config.oww_models():
            engine = OWWEngine(self.config, self._handle_detection)
            if engine.start():
                self._engine = engine
                self.mode    = "oww"
                logger.info("Using OpenWakeWord engine.")
                print("[🧠 ] Engine: OpenWakeWord (neural net, low CPU)")
                return

        # Fall back to phonetic
        if self.config.fallback_to_phonetic:
            engine = PhoneticEngine(self.config, self._handle_detection)
            if engine.start():
                self._engine = engine
                self.mode    = "phonetic"
                logger.info("Using phonetic fallback engine.")
                print("[🔤 ] Engine: Phonetic STT fallback")
                return

        raise RuntimeError(
            "Could not start any wake word engine.\n"
            "Install OpenWakeWord:  pip install openwakeword pyaudio numpy\n"
            "Or ensure SpeechRecognition is installed for phonetic fallback."
        )

    def stop(self) -> None:
        """Stop background listening."""
        if self._engine:
            self._engine.stop()
            self._engine = None
        logger.info("Wake listener stopped.")

    # ── blocking helper ───────────────────────────────────────────────────────

    def wait(self) -> str:
        """
        Block until the wake word fires, then return the detected name.
        The engine keeps running — subsequent calls will wait for the next detection.
        """
        self._detected_event.clear()
        self._detected_event.wait()   # sleeps at ~0% CPU until fired
        return self._detected_name

    # ── internal ──────────────────────────────────────────────────────────────

    def _handle_detection(self, name: str) -> None:
        """Called from background thread on detection."""
        self._detected_name = name
        self._detected_event.set()
        if self._on_activated:
            self._on_activated(name)

    # ── convenience properties ────────────────────────────────────────────────

    @property
    def is_running(self) -> bool:
        return self._engine is not None

    @property
    def enabled_words(self) -> list[str]:
        return self.config.display_names()
