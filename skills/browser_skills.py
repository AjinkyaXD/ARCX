"""
skills/browser_skills.py — Web and browser related skills.
"""

from __future__ import annotations
import webbrowser
import logging

logger = logging.getLogger(__name__)


class BrowserSkills:

    def search(self, intent, ctx) -> str:
        query = intent.params.get("query", "").strip()
        if not query:
            return "What would you like me to search for?"
        url = "https://www.google.com/search?q=" + query.replace(" ", "+")
        webbrowser.open(url)
        return f"Searching Google for: {query}."

    def open_url(self, intent, ctx) -> str:
        url = intent.params.get("url", "").strip()
        if not url:
            return "Please provide a URL."
        if not url.startswith("http"):
            url = "https://" + url
        webbrowser.open(url)
        return f"Opening {url}."
