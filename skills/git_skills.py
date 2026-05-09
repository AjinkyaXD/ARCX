"""
skills/git_skills.py — Voice-triggered Git skill handlers.

Thin layer between CommandExecutor and GitManager.
Each method handles one voice intent and returns a spoken string.
All actual Git logic lives in core/git_manager.py.
"""

from __future__ import annotations
import logging
from pathlib import Path
from utils.helpers import input_safe

logger = logging.getLogger(__name__)


class GitSkills:

    def __init__(self):
        # Import here so GitManager doesn't load unless Git skills are used
        from core.git_manager import GitManager, is_git_repo, get_remote_url, set_remote
        self.git         = GitManager()
        self._is_repo    = is_git_repo
        self._get_remote = get_remote_url
        self._set_remote = set_remote

    # ── upload this project ───────────────────────────────────────────────────

    def upload_project(self, intent, ctx) -> str:
        path = self.git.detect_project_from_context(ctx)

        if not path:
            print("\n[📁 ] Could not auto-detect project folder.")
            path = input_safe("      Enter the full project path: ")
            if not path or not Path(path).is_dir():
                return "Invalid path. Upload cancelled."

        print(f"\n[📂 ] Project detected: {path}")
        remote_url = self._prompt_for_remote_if_needed(path)
        if remote_url is None:
            return "Upload cancelled — no remote URL provided."

        message = input_safe("      Commit message (Enter = 'update'): ", default="update")
        expanded = self.git.smart_commit_message(message)
        print(f"[🧠 ] Expanded: \"{expanded}\"")

        confirm = input_safe("      Proceed? (y/n): ", default="y").lower()
        if confirm not in ("y", "yes"):
            return "Upload cancelled."

        print(f"\n[🚀 ] Uploading {Path(path).name}…")
        result = self.git.upload_project(path, message=message, remote_url=remote_url)
        _print_result(result)
        return result.message

    # ── upload with message (from voice) ─────────────────────────────────────

    def upload_with_message(self, intent, ctx) -> str:
        raw_message = intent.params.get("message", "update").strip()
        path = self.git.detect_project_from_context(ctx)

        if not path:
            print("\n[📁 ] Could not auto-detect project.")
            path = input_safe("      Enter the full project path: ")
            if not path or not Path(path).is_dir():
                return "Invalid path. Upload cancelled."

        remote_url = self._prompt_for_remote_if_needed(path)
        if remote_url is None:
            return "Upload cancelled — no remote URL provided."

        expanded = self.git.smart_commit_message(raw_message)
        print(f"\n[🚀 ] Uploading with message: \"{expanded}\"")
        result = self.git.upload_project(path, message=raw_message, remote_url=remote_url)
        _print_result(result)
        return result.message

    # ── upload ALL registered projects ────────────────────────────────────────

    def upload_all(self, intent, ctx) -> str:
        print("\n[🚀 ] Uploading all registered projects…")
        results = self.git.upload_all_projects(message="update")
        for r in results:
            _print_result(r)
        return self.git.format_results_for_voice(results)

    # ── status ────────────────────────────────────────────────────────────────

    def status(self, intent, ctx) -> str:
        path = self.git.detect_project_from_context(ctx)
        if not path:
            print("\n[📁 ] Could not auto-detect project.")
            path = input_safe("      Enter the full project path: ")
            if not path or not Path(path).is_dir():
                return "Invalid path."
        result = self.git.get_project_status(path)
        _print_result(result)
        return result.message

    # ── pull ──────────────────────────────────────────────────────────────────

    def pull(self, intent, ctx) -> str:
        path = self.git.detect_project_from_context(ctx)
        if not path:
            path = input_safe("      Enter the full project path: ")
            if not path or not Path(path).is_dir():
                return "Invalid path."
        result = self.git.pull_project(path)
        _print_result(result)
        return result.message

    # ── register ──────────────────────────────────────────────────────────────

    def register(self, intent, ctx) -> str:
        path = self.git.detect_project_from_context(ctx)
        if not path:
            path = input_safe("      Enter the full project path to register: ")
        if not path or not Path(path).is_dir():
            return "Invalid path. Could not register project."
        result = self.git.register_project(path)
        _print_result(result)
        return result.message

    # ── list ──────────────────────────────────────────────────────────────────

    def list_projects(self, intent, ctx) -> str:
        result = self.git.list_projects()
        return result.message

    # ── set remote ────────────────────────────────────────────────────────────

    def set_remote(self, intent, ctx) -> str:
        url = intent.params.get("remote_url", "").strip()
        if not url:
            url = input_safe("      Enter the GitHub repo URL: ")
        if not url:
            return "No URL provided."

        path = self.git.detect_project_from_context(ctx)
        if not path:
            path = input_safe("      Enter the full project path: ")
        if not path:
            return "No path provided."

        result = self._set_remote(path, url)
        _print_result(result)
        return result.message

    # ── expand message ────────────────────────────────────────────────────────

    def expand_message(self, intent, ctx) -> str:
        raw = intent.params.get("message", "").strip()
        if not raw:
            return "Please provide a commit message to expand."
        expanded = self.git.smart_commit_message(raw)
        return f"Your commit message would be: {expanded}"

    # ── helper ────────────────────────────────────────────────────────────────

    def _prompt_for_remote_if_needed(self, path: str) -> str | None:
        """
        Returns the remote URL to use, or None if user cancels.
        If a valid remote already exists, returns empty string (no change needed).
        """
        if not self._is_repo(path):
            print(f"[⚠️ ] {Path(path).name} is not a Git repository.")
            print("[🌐 ] Create an empty repo on GitHub, then paste the URL here.")
            url = input_safe("      GitHub URL: ")
            return url if url else None

        existing = self._get_remote(path)
        if not existing:
            print(f"[⚠️ ] No remote origin set for {Path(path).name}.")
            url = input_safe("      GitHub URL: ")
            return url if url else None

        return ""   # empty string = "use existing remote, don't change it"


# ── console helper ───────────────────────────────────────────────────────────

def _print_result(result) -> None:
    icon = "✅" if result.success else "❌"
    print(f"\n{icon} [GIT] {result.message}")
    if result.details and not result.success:
        for line in result.details.strip().splitlines()[:3]:
            print(f"       {line}")
    print()
