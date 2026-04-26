"""
intent.py — Rule-based intent detection.

Classifies a raw transcript into a structured IntentResult using keyword
patterns and optional context signals.  No external APIs or ML models needed.
"""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class IntentResult:
    intent: str
    confidence: float
    params: dict = field(default_factory=dict)
    raw_text: str = ""

    def __str__(self) -> str:
        return (
            f"Intent={self.intent!r}  "
            f"confidence={self.confidence:.2f}  "
            f"params={self.params}"
        )


def _app_param(m):
    app = (m.group("app") or "").strip()
    return {"app_name": app} if app else {}

def _query_param(m):
    q = (m.group("query") or "").strip()
    return {"query": q} if q else {}

def _text_param(m):
    t = (m.group("text") or "").strip()
    return {"text": t} if t else {}

def _dir_param(m):
    d = (m.group("dir") or "").strip()
    return {"direction": d} if d else {}


_RULES = [

    # stop / exit
    (
        "stop", 0.98,
        re.compile(r"\b(stop|exit|quit|bye|goodbye|shut ?down)\b(\s+(assistant|listening|voice|app))?", re.IGNORECASE),
        None,
    ),

    # ── Git Manager intents (high priority — before open_app etc.) ─────────

    # upload ALL projects
    (
        "git_upload_all", 0.97,
        re.compile(
            r"\b(upload|push|sync|commit(\s+and\s+push)?)\s+(all|every|all\s+my|every\s+my)?\s*(projects?|repos?|repositories)\b",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),

    # upload with explicit message
    (
        "git_upload_with_message", 0.97,
        re.compile(
            r"\b(upload|push|commit(\s+and\s+push)?|save)\s+(this|the|my|current)?\s*(project|repo|code|changes?)?\s*with\s+(message|commit)\s+(?P<message>.+)",
            re.IGNORECASE,
        ),
        lambda m: {"message": m.group("message").strip()},
    ),

    # upload THIS project
    (
        "git_upload_project", 0.96,
        re.compile(
            r"\b(upload|push|sync|deploy|send)\s+(this|the|my|current)?\s*(project|repo|code|changes?|work)\b(\s+to\s+(github|git|remote))?",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),

    # git status
    (
        "git_status_check", 0.96,
        re.compile(
            r"\b(what(\'?s|\s+is)\s+my\s+(git\s+)?status|git\s+status|show\s+(me\s+)?(git\s+)?status|any\s+(un)?committed\s+changes?|what\s+(changed|files?\s+changed))\b",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),

    # set remote URL
    (
        "git_set_remote_url", 0.96,
        re.compile(
            r"\b(set|add|change|update)\s+(remote|origin|the\s+remote)\s*(url\s+)?(to\s+)?(?P<url>https?://\S+|git@\S+)\b",
            re.IGNORECASE,
        ),
        lambda m: {"remote_url": m.group("url").strip()},
    ),

    # register project
    (
        "git_register_project", 0.95,
        re.compile(
            r"\b(register|add|track|remember)\s+(this|the|my|current)?\s*(project|repo|folder|directory)\b",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),

    # list projects
    (
        "git_list_projects", 0.95,
        re.compile(
            r"\b(list|show|what\s+are)\s+(my\s+)?(registered|tracked|known)?\s*projects?\b|\bshow\s+(all\s+)?projects?\b",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),

    # pull project
    (
        "git_pull_project", 0.95,
        re.compile(
            r"\b(pull|fetch|sync\s+from|get\s+latest|update\s+(this\s+)?project)\b",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),

    # expand commit message
    (
        "git_expand_message", 0.93,
        re.compile(
            r"\b(expand|improve|suggest|generate|write)\s+(a\s+)?(commit\s+)?(message\s+)?for\s+(?P<raw>.+)",
            re.IGNORECASE,
        ),
        lambda m: {"raw_message": m.group("raw").strip()},
    ),

    # ── Original system intents ────────────────────────────────────────────

    (
        "open_app", 0.95,
        re.compile(r"\b(open|launch|start|run|fire up)\s+(?P<app>.+)", re.IGNORECASE),
        _app_param,
    ),

    (
        "close_app", 0.90,
        re.compile(r"\b(close|kill|quit|exit)\s+(?P<app>.+)", re.IGNORECASE),
        _app_param,
    ),

    (
        "what_app", 0.95,
        re.compile(
            r"\b(what(\'?s|\s+is)\s+(open|running|active|this|the\s+app)|which\s+(app|window|program)|tell\s+me\s+(the|what)\s+app)",
            re.IGNORECASE,
        ),
        None,
    ),

    (
        "run_file", 0.92,
        re.compile(r"\b(run|execute|play|start)\s+(this\s+)?(file|script|code|program)", re.IGNORECASE),
        None,
    ),

    (
        "summarize", 0.90,
        re.compile(r"\b(summar[iy]se?|give\s+me\s+a\s+summary|brief\s+me|tldr|tl;?dr)", re.IGNORECASE),
        None,
    ),

    (
        "search_web", 0.90,
        re.compile(r"\b(search(\s+for)?|google|look\s+up|find)\s+(?P<query>.+)", re.IGNORECASE),
        _query_param,
    ),

    (
        "type_text", 0.88,
        re.compile(r"\b(type|write|input|enter)\s+(?P<text>.+)", re.IGNORECASE),
        _text_param,
    ),

    (
        "take_screenshot", 0.95,
        re.compile(r"\b(take|capture|grab)\s+a?\s*(screen ?shot|screen ?capture|snapshot)", re.IGNORECASE),
        None,
    ),

    (
        "scroll", 0.90,
        re.compile(r"\bscroll\s+(?P<dir>up|down|top|bottom|left|right)", re.IGNORECASE),
        _dir_param,
    ),

    (
        "volume", 0.90,
        re.compile(r"\b(volume\s+(?P<dir>up|down|mute)|(?P<dir2>mute|unmute)\s+volume?)", re.IGNORECASE),
        lambda m: {"direction": (m.group("dir") or m.group("dir2") or "").lower()},
    ),
]


class IntentClassifier:
    """Matches a transcript against ordered keyword rules."""

    def classify(self, text: str, context=None) -> IntentResult:
        if not text or not text.strip():
            return IntentResult(intent="unknown", confidence=0.0, raw_text=text)

        clean = text.lower().strip()

        for intent_name, base_conf, pattern, extractor in _RULES:
            m = pattern.search(clean)
            if m:
                params = extractor(m) if extractor else {}
                confidence = self._adjust_confidence(base_conf, intent_name, params, context)
                result = IntentResult(intent=intent_name, confidence=confidence, params=params, raw_text=text)
                logger.info("Matched: %s", result)
                return result

        logger.info("No intent matched for: %r", text)
        return IntentResult(intent="unknown", confidence=0.0, raw_text=text)

    def _adjust_confidence(self, base: float, intent: str, params: dict, context) -> float:
        if context is None:
            return base

        boost = 0.0

        if intent == "run_file":
            if ".py" in context.window_title.lower():
                boost += 0.03
            if "python" in context.app.lower() or "code" in context.app.lower():
                boost += 0.02

        elif intent == "summarize":
            if len(context.screen_text) > 100:
                boost += 0.04

        elif intent == "open_app":
            app_name = params.get("app_name", "").lower()
            if app_name and any(app_name in p for p in context.running_processes):
                boost -= 0.02

        elif intent in ("git_upload_project", "git_upload_all", "git_status_check", "git_upload_with_message"):
            app_lower = getattr(context, "app", "").lower()
            if any(k in app_lower for k in ("code", "terminal", "powershell", "cmd")):
                boost += 0.02

        return min(1.0, base + boost)
