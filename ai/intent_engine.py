"""
ai/intent_engine.py — Rule-based intent classification.

Maps a spoken transcript to a structured IntentResult using regex rules.
This is the fast, offline path. If confidence is below the threshold
defined in settings.py, the router will escalate to an AI backend.

Adding a new intent = adding one tuple to _RULES. That's it.
"""

from __future__ import annotations
import re
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Result dataclass
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class IntentResult:
    intent:     str
    confidence: float           # 0.0 – 1.0
    params:     dict = field(default_factory=dict)
    raw_text:   str  = ""

    def __str__(self) -> str:
        return f"Intent={self.intent!r}  conf={self.confidence:.2f}  params={self.params}"


# ─────────────────────────────────────────────────────────────────────────────
# Param extractors (reusable across rules)
# ─────────────────────────────────────────────────────────────────────────────

def _p_app(m):   return {"app_name":  (m.group("app")   or "").strip()}
def _p_query(m): return {"query":     (m.group("query") or "").strip()}
def _p_text(m):  return {"text":      (m.group("text")  or "").strip()}
def _p_dir(m):   return {"direction": (m.group("dir")   or "").strip()}
def _p_msg(m):   return {"message":   (m.group("msg")   or "").strip()}


# ─────────────────────────────────────────────────────────────────────────────
# Rules  — (intent_name, confidence, pattern, param_extractor | None)
# Order matters: first match wins. Put specific patterns before general ones.
# ─────────────────────────────────────────────────────────────────────────────

_RULES = [

    # ── exit ──────────────────────────────────────────────────────────────────
    ("stop", 0.98,
     re.compile(r"\b(stop|exit|quit|bye|goodbye|shutdown)\b", re.I), None),

    # ── Git — upload all ──────────────────────────────────────────────────────
    ("git_upload_all", 0.97,
     re.compile(r"\b(upload|push|sync)\s+(all|every)\s*(projects?|repos?)\b", re.I),
     lambda m: {}),

    # ── Git — upload with message ─────────────────────────────────────────────
    ("git_upload_with_message", 0.97,
     re.compile(r"\b(upload|push|commit)\s+.*with\s+(message|commit)\s+(?P<msg>.+)", re.I),
     _p_msg),

    # ── Git — upload this project ─────────────────────────────────────────────
    ("git_upload_project", 0.96,
     re.compile(r"\b(upload|push|sync|deploy)\s+(this|my|the|current)?\s*(project|repo|code|changes?)\b", re.I),
     lambda m: {}),

    # ── Git — status ──────────────────────────────────────────────────────────
    ("git_status", 0.96,
     re.compile(r"\b(git\s+status|what(\'?s|\s+is)\s+my\s+(git\s+)?status|any\s+changes?)\b", re.I),
     lambda m: {}),

    # ── Git — pull ────────────────────────────────────────────────────────────
    ("git_pull", 0.95,
     re.compile(r"\b(pull|get\s+latest|sync\s+from\s+remote)\b", re.I),
     lambda m: {}),

    # ── Git — register project ────────────────────────────────────────────────
    ("git_register", 0.95,
     re.compile(r"\b(register|track|remember)\s+(this|my)?\s*(project|repo|folder)\b", re.I),
     lambda m: {}),

    # ── Git — list projects ───────────────────────────────────────────────────
    ("git_list", 0.95,
     re.compile(r"\b(list|show)\s+(my\s+)?(registered\s+)?projects?\b", re.I),
     lambda m: {}),

    # ── Git — set remote ──────────────────────────────────────────────────────
    ("git_set_remote", 0.96,
     re.compile(r"\b(set|add|change)\s+(remote|origin)\s+(to\s+)?(?P<url>https?://\S+|git@\S+)\b", re.I),
     lambda m: {"remote_url": m.group("url").strip()}),

    # ── Git — expand message ──────────────────────────────────────────────────
    ("git_expand_message", 0.93,
     re.compile(r"\b(expand|improve|suggest)\s+(commit\s+)?(message\s+)?for\s+(?P<msg>.+)", re.I),
     _p_msg),

    # ── open app ──────────────────────────────────────────────────────────────
    ("open_app", 0.95,
     re.compile(r"\b(open|launch|start|fire\s+up)\s+(?P<app>.+)", re.I),
     _p_app),

    # ── close app ─────────────────────────────────────────────────────────────
    ("close_app", 0.90,
     re.compile(r"\b(close|kill|quit)\s+(?P<app>.+)", re.I),
     _p_app),

    # ── what app ──────────────────────────────────────────────────────────────
    ("what_app", 0.70,
     re.compile(r"\b(what(\'?s|\s+is)\s+(open|running|active|currently\s+open)|which\s+(app|window|application))\b", re.I),
     None),

    # ── generic what is question (send to AI) ──────────────────────────────────────
    ("what_is_query", 0.40,
     re.compile(r"\b(what\s+is|tell\s+me\s+about|explain|how\s+(does|do)|why\s+(is|are))\b", re.I),
     None),

    # ── run file ──────────────────────────────────────────────────────────────
    ("run_file", 0.92,
     re.compile(r"\b(run|execute)\s+(this\s+)?(file|script|code)\b", re.I),
     None),

    # ── summarize ─────────────────────────────────────────────────────────────
    ("summarize", 0.90,
     re.compile(r"\b(summar[iy]se?|tldr|brief\s+me)\b", re.I),
     None),

    # ── web search ────────────────────────────────────────────────────────────
    ("search_web", 0.90,
     re.compile(r"\b(search(\s+for)?|google|look\s+up)\s+(?P<query>.+)", re.I),
     _p_query),

    # ── type text ─────────────────────────────────────────────────────────────
    ("type_text", 0.88,
     re.compile(r"\b(type|write|input)\s+(?P<text>.+)", re.I),
     _p_text),

    # ── screenshot ────────────────────────────────────────────────────────────
    ("screenshot", 0.95,
     re.compile(r"\b(take|capture|grab)\s+a?\s*(screenshot|snapshot)\b", re.I),
     None),

    # ── scroll ────────────────────────────────────────────────────────────────
    ("scroll", 0.90,
     re.compile(r"\bscroll\s+(?P<dir>up|down|top|bottom)\b", re.I),
     _p_dir),

    # ── volume ────────────────────────────────────────────────────────────────
    ("volume", 0.90,
     re.compile(r"\b(volume\s+(?P<dir>up|down|mute)|(?P<dir2>mute|unmute))\b", re.I),
     lambda m: {"direction": (m.group("dir") or m.group("dir2") or "").lower()}),
]


# ─────────────────────────────────────────────────────────────────────────────
# Classifier
# ─────────────────────────────────────────────────────────────────────────────

class IntentEngine:
    """
    Classifies a transcript using ordered regex rules.
    Fast, offline, zero dependencies beyond stdlib re.
    """

    def classify(self, text: str, context=None) -> IntentResult:
        if not text or not text.strip():
            return IntentResult("unknown", 0.0, raw_text=text or "")

        clean = text.lower().strip()

        for intent_name, base_conf, pattern, extractor in _RULES:
            m = pattern.search(clean)
            if m:
                params = extractor(m) if extractor else {}
                conf   = self._boost(base_conf, intent_name, params, context)
                result = IntentResult(intent_name, conf, params, text)
                logger.info("Intent: %s", result)
                return result

        return IntentResult("unknown", 0.0, raw_text=text)

    def _boost(self, base: float, intent: str, params: dict, ctx) -> float:
        """Context-aware confidence adjustment."""
        if ctx is None:
            return base
        boost = 0.0
        app = getattr(ctx, "app", "").lower()
        title = getattr(ctx, "window_title", "").lower()

        if intent == "run_file" and (".py" in title or "code" in app):
            boost += 0.03
        elif intent == "summarize" and len(getattr(ctx, "screen_text", "")) > 100:
            boost += 0.04
        elif intent in ("git_upload_project", "git_status", "git_upload_all"):
            if any(k in app for k in ("code", "terminal", "powershell", "cmd")):
                boost += 0.02
        return min(1.0, base + boost)
