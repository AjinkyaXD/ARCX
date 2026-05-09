"""
git_manager.py — Advanced Git Automation Module for ARCX Voice Assistant.

All Git operations run via subprocess (no terminal simulation, no pyautogui).
Supports single-project and multi-project workflows, smart commit messages,
and full context-aware project detection.

Public API:
    GitManager.upload_project(path, message, remote_url)
    GitManager.upload_all_projects()
    GitManager.get_status(path)
    GitManager.smart_commit_message(raw)
    GitManager.detect_project_from_context(context)
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Config file location  (~/.arcx_projects.json)
# ─────────────────────────────────────────────────────────────────────────────
from config import settings
CONFIG_PATH = settings.PROJECTS_DB


# ─────────────────────────────────────────────────────────────────────────────
# Data models
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class GitResult:
    """Structured result from any Git operation."""
    success: bool
    message: str                          # Human-readable summary
    details: str = ""                     # Raw stdout/stderr (for logging)
    project: str = ""                     # Project folder name

    def __str__(self) -> str:
        status = "✅" if self.success else "❌"
        return f"{status} [{self.project}] {self.message}"


@dataclass
class ProjectConfig:
    """Single project entry stored in the config file."""
    path: str
    alias: str = ""                       # Friendly name, e.g. "my-api"
    remote_url: str = ""
    default_branch: str = "main"
    auto_push: bool = True
    last_pushed: str = ""

    def display_name(self) -> str:
        return self.alias or Path(self.path).name


# ─────────────────────────────────────────────────────────────────────────────
# Smart commit message engine
# ─────────────────────────────────────────────────────────────────────────────

class CommitMessageExpander:
    """
    Rule-based commit message expansion.
    Turns vague phrases into conventional-commit style messages.
    No external APIs needed.
    """

    # (pattern, expanded_template)
    # {msg} = original message stripped of matched prefix
    _RULES: list[tuple[re.Pattern, str]] = [
        (re.compile(r"^fix(ed|ing)?\s+bug", re.I),
         "fix: resolve bug in application logic"),
        (re.compile(r"^fix(ed|ing)?\s+error", re.I),
         "fix: correct error handling"),
        (re.compile(r"^fix(ed|ing)?$", re.I),
         "fix: apply patch for reported issue"),
        (re.compile(r"^fix\s+(?P<rest>.+)", re.I),
         "fix: {rest}"),

        (re.compile(r"^add(ed|ing)?\s+feature", re.I),
         "feat: implement new feature"),
        (re.compile(r"^add(ed|ing)?\s+(?P<rest>.+)", re.I),
         "feat: add {rest}"),
        (re.compile(r"^new\s+(?P<rest>.+)", re.I),
         "feat: introduce {rest}"),

        (re.compile(r"^updat(e|ed|ing)\s+(?P<rest>.+)", re.I),
         "chore: update {rest}"),
        (re.compile(r"^updat(e|ed|ing)?$", re.I),
         "chore: apply general updates"),

        (re.compile(r"^refactor(ed|ing)?\s+(?P<rest>.+)", re.I),
         "refactor: restructure {rest} for clarity"),
        (re.compile(r"^refactor(ed|ing)?$", re.I),
         "refactor: improve code structure"),

        (re.compile(r"^clean(ed|ing)?\s*(up)?", re.I),
         "style: clean up code and remove unused items"),

        (re.compile(r"^test(ed|ing|s)?\s+(?P<rest>.+)", re.I),
         "test: add tests for {rest}"),
        (re.compile(r"^test(ed|ing|s)?$", re.I),
         "test: add and update test coverage"),

        (re.compile(r"^doc(s|umented|umenting)?\s*(?P<rest>.*)", re.I),
         "docs: update documentation {rest}"),

        (re.compile(r"^(initial|first|init)\s*(commit)?", re.I),
         "chore: initial project commit"),

        (re.compile(r"^wip\s*(?P<rest>.*)", re.I),
         "wip: work in progress — {rest}"),

        (re.compile(r"^(minor|small)\s+(?P<rest>.+)", re.I),
         "fix: minor improvement to {rest}"),

        (re.compile(r"^bump\s+version", re.I),
         "chore: bump version number"),

        (re.compile(r"^merge\s+(?P<rest>.+)", re.I),
         "merge: integrate {rest}"),

        (re.compile(r"^revert\s+(?P<rest>.+)", re.I),
         "revert: undo changes to {rest}"),

        (re.compile(r"^perf(ormance)?\s+(?P<rest>.+)", re.I),
         "perf: optimise {rest} for better performance"),

        (re.compile(r"^security\s+(?P<rest>.+)", re.I),
         "security: patch vulnerability in {rest}"),
    ]

    def expand(self, raw: str) -> str:
        """
        Expand a vague commit message into a conventional-commit style string.

        Examples:
            "fix bug"         → "fix: resolve bug in application logic"
            "add login page"  → "feat: add login page"
            "update readme"   → "chore: update readme"
            "my custom msg"   → "my custom msg"  (returned as-is if no rule matches)
        """
        text = raw.strip()
        if not text:
            return f"chore: update project — {datetime.now().strftime('%Y-%m-%d %H:%M')}"

        for pattern, template in self._RULES:
            m = pattern.match(text)
            if m:
                groups = m.groupdict()
                rest = groups.get("rest", "").strip()
                expanded = template.replace("{rest}", rest).strip(" —")
                # Capitalise first letter after the colon prefix
                if ": " in expanded:
                    prefix, body = expanded.split(": ", 1)
                    body = body.strip()
                    if body:
                        body = body[0].upper() + body[1:]
                    expanded = f"{prefix}: {body}" if body else prefix
                logger.info("Expanded commit: %r → %r", text, expanded)
                return expanded

        # No rule matched — return as-is (user message may already be good)
        return text


# ─────────────────────────────────────────────────────────────────────────────
# Project registry (read/write ~/.arcx_projects.json)
# ─────────────────────────────────────────────────────────────────────────────

class ProjectRegistry:
    """Persists known project directories to a JSON config file."""

    def __init__(self, config_path: Path = CONFIG_PATH):
        self.config_path = config_path
        self._projects: dict[str, ProjectConfig] = {}
        self._load()

    # ── persistence ──────────────────────────────────────────────────────────

    def _load(self) -> None:
        if not self.config_path.exists():
            self._projects = {}
            return
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            self._projects = {
                k: ProjectConfig(**v) for k, v in raw.items()
            }
            logger.info("Loaded %d projects from registry", len(self._projects))
        except Exception as exc:
            logger.error("Failed to load project registry: %s", exc)
            self._projects = {}

    def _save(self) -> None:
        try:
            data = {k: v.__dict__ for k, v in self._projects.items()}
            self.config_path.write_text(
                json.dumps(data, indent=2), encoding="utf-8"
            )
        except Exception as exc:
            logger.error("Failed to save project registry: %s", exc)

    # ── public API ───────────────────────────────────────────────────────────

    def all(self) -> list[ProjectConfig]:
        return list(self._projects.values())

    def get(self, path: str) -> Optional[ProjectConfig]:
        return self._projects.get(str(Path(path).resolve()))

    def add(self, cfg: ProjectConfig) -> None:
        key = str(Path(cfg.path).resolve())
        cfg.path = key
        self._projects[key] = cfg
        self._save()
        logger.info("Registered project: %s", key)

    def update(self, cfg: ProjectConfig) -> None:
        self.add(cfg)  # same operation

    def remove(self, path: str) -> bool:
        key = str(Path(path).resolve())
        if key in self._projects:
            del self._projects[key]
            self._save()
            return True
        return False

    def list_paths(self) -> list[str]:
        return [p.path for p in self._projects.values()]


# ─────────────────────────────────────────────────────────────────────────────
# Low-level Git subprocess runner
# ─────────────────────────────────────────────────────────────────────────────

class GitRunner:
    """Thin wrapper around subprocess for safe Git command execution."""

    @staticmethod
    def run(
        args: list[str],
        cwd: str,
        timeout: int = 60,
    ) -> tuple[bool, str, str]:
        """
        Run a git command in *cwd*.

        Returns:
            (success, stdout, stderr)
        """
        cmd = ["git"] + args
        logger.debug("Git cmd: %s  cwd=%s", " ".join(cmd), cwd)
        try:
            result = subprocess.run(
                cmd,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
                # Prevent Windows from opening a console window
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
            success = result.returncode == 0
            if not success:
                logger.warning(
                    "Git non-zero exit %d: %s", result.returncode, result.stderr.strip()
                )
            return success, result.stdout.strip(), result.stderr.strip()
        except subprocess.TimeoutExpired:
            logger.error("Git command timed out: %s", " ".join(cmd))
            return False, "", "Command timed out after 60 seconds."
        except FileNotFoundError:
            logger.error("Git executable not found on PATH.")
            return False, "", "Git is not installed or not on PATH."
        except Exception as exc:
            logger.error("Unexpected error running git: %s", exc)
            return False, "", str(exc)


# ─────────────────────────────────────────────────────────────────────────────
# Core Git operations
# ─────────────────────────────────────────────────────────────────────────────

def is_git_repo(path: str) -> bool:
    """Return True if *path* is inside a Git repository."""
    ok, _, _ = GitRunner.run(["rev-parse", "--is-inside-work-tree"], cwd=path)
    return ok


def get_repo_root(path: str) -> Optional[str]:
    """Return the root directory of the Git repo containing *path*."""
    ok, stdout, _ = GitRunner.run(["rev-parse", "--show-toplevel"], cwd=path)
    return stdout if ok else None


def init_repo(path: str, remote_url: str = "") -> GitResult:
    """
    Initialise a new Git repo at *path* and optionally add a remote.
    Safe to call on an already-initialised repo.
    """
    project = Path(path).name
    ok, out, err = GitRunner.run(["init", "-b", "main"], cwd=path)
    if not ok:
        # Older git without -b flag
        ok, out, err = GitRunner.run(["init"], cwd=path)
    if not ok:
        return GitResult(False, f"Failed to initialise repo: {err}", err, project)

    if remote_url:
        # Remove existing origin before adding (avoids "already exists" error)
        GitRunner.run(["remote", "remove", "origin"], cwd=path)
        ok2, _, err2 = GitRunner.run(["remote", "add", "origin", remote_url], cwd=path)
        if not ok2:
            return GitResult(
                False, f"Repo initialised but could not set remote: {err2}", err2, project
            )
        return GitResult(True, f"Repo initialised and remote set to {remote_url}.", out, project)

    return GitResult(True, "Repo initialised successfully.", out, project)


def get_status(path: str) -> GitResult:
    """Return a human-readable git status for the project at *path*."""
    project = Path(path).name
    if not is_git_repo(path):
        return GitResult(False, f"{project} is not a Git repository.", project=project)

    ok, out, err = GitRunner.run(["status", "--short"], cwd=path)
    if not ok:
        return GitResult(False, f"Could not get status: {err}", err, project)

    if not out:
        return GitResult(True, f"{project}: Working tree is clean. Nothing to commit.", project=project)

    lines = out.splitlines()
    staged    = [l for l in lines if l and l[0] in ("A", "M", "D", "R")]
    unstaged  = [l for l in lines if l and l[1] in ("M", "D") and l[0] == " "]
    untracked = [l for l in lines if l.startswith("?")]

    parts = []
    if staged:
        parts.append(f"{len(staged)} staged file(s)")
    if unstaged:
        parts.append(f"{len(unstaged)} modified file(s)")
    if untracked:
        parts.append(f"{len(untracked)} untracked file(s)")

    summary = ", ".join(parts) if parts else "changes detected"
    return GitResult(True, f"{project}: {summary}.", out, project)


def has_changes(path: str) -> bool:
    """Return True if the repo has any uncommitted or untracked changes."""
    if not is_git_repo(path):
        return False
    ok, out, _ = GitRunner.run(["status", "--short"], cwd=path)
    return ok and bool(out.strip())


def get_current_branch(path: str) -> str:
    """Return the current branch name, defaulting to 'main'."""
    ok, out, _ = GitRunner.run(["rev-parse", "--abbrev-ref", "HEAD"], cwd=path)
    return out.strip() if ok and out.strip() else "main"


def get_remote_url(path: str) -> Optional[str]:
    """Return the push URL for origin, or None."""
    ok, out, _ = GitRunner.run(["remote", "get-url", "origin"], cwd=path)
    return out.strip() if ok else None


def add_commit_push(
    path: str,
    message: str,
    branch: str = "",
    force: bool = False,
) -> GitResult:
    """
    Full add → commit → push pipeline for a single project.

    Args:
        path:    Absolute path to the project root (must be a git repo).
        message: Commit message (will be auto-expanded if vague).
        branch:  Branch to push to. Auto-detected if empty.
        force:   Whether to force-push (use with caution).

    Returns:
        GitResult summarising the outcome.
    """
    project = Path(path).name
    expander = CommitMessageExpander()
    final_message = expander.expand(message)

    # ── 1. git add . ──────────────────────────────────────────────────────
    ok, _, err = GitRunner.run(["add", "."], cwd=path)
    if not ok:
        return GitResult(False, f"git add failed: {err}", err, project)
    logger.info("[%s] Staged all changes.", project)

    # ── 2. git commit ─────────────────────────────────────────────────────
    ok, out, err = GitRunner.run(["commit", "-m", final_message], cwd=path)
    if not ok:
        if "nothing to commit" in err.lower() or "nothing to commit" in out.lower():
            return GitResult(True, f"{project}: Nothing new to commit.", out, project)
        return GitResult(False, f"git commit failed: {err}", err, project)
    logger.info("[%s] Committed: %s", project, final_message)

    # ── 3. git push ───────────────────────────────────────────────────────
    remote = get_remote_url(path)
    if not remote:
        return GitResult(
            False,
            f"{project}: Committed locally but no remote is configured. "
            "Say 'set remote for this project' and provide your GitHub URL.",
            project=project,
        )

    branch = branch or get_current_branch(path)
    push_args = ["push", "-u", "origin", branch]
    if force:
        push_args.append("--force")

    ok, out, err = GitRunner.run(push_args, cwd=path, timeout=90)
    if not ok:
        return GitResult(
            False,
            _interpret_push_error(err, project),
            err,
            project,
        )

    logger.info("[%s] Pushed to origin/%s", project, branch)
    return GitResult(
        True,
        f"{project}: Uploaded successfully. Commit: \"{final_message}\"",
        out,
        project,
    )


def set_remote(path: str, remote_url: str) -> GitResult:
    """Set or replace the origin remote for the repo at *path*."""
    project = Path(path).name
    GitRunner.run(["remote", "remove", "origin"], cwd=path)  # ignore error if no existing remote
    ok, _, err = GitRunner.run(["remote", "add", "origin", remote_url], cwd=path)
    if not ok:
        return GitResult(False, f"Could not set remote: {err}", err, project)
    return GitResult(True, f"Remote origin set to {remote_url}.", project=project)


# ─────────────────────────────────────────────────────────────────────────────
# Error interpreter
# ─────────────────────────────────────────────────────────────────────────────

def _interpret_push_error(stderr: str, project: str) -> str:
    """Convert raw git push errors into user-friendly voice responses."""
    s = stderr.lower()

    if "authentication failed" in s or "invalid username" in s:
        return (
            f"{project}: Authentication failed. "
            "Make sure your GitHub credentials are saved in Windows Credential Manager, "
            "or set up SSH keys."
        )
    if "rejected" in s and "non-fast-forward" in s:
        return (
            f"{project}: Push rejected because remote has newer commits. "
            "Say 'git pull this project' first, then try uploading again."
        )
    if "rejected" in s:
        return (
            f"{project}: Push was rejected by GitHub. "
            "The remote may have changes not present locally."
        )
    if "repository not found" in s or "does not exist" in s:
        return (
            f"{project}: Repository not found on GitHub. "
            "Check that the remote URL is correct and the repo exists."
        )
    if "no upstream branch" in s or "no such remote" in s:
        return (
            f"{project}: No remote configured. "
            "Say 'set remote for this project' and give me your GitHub repo URL."
        )
    if "timed out" in s or "could not resolve" in s:
        return (
            f"{project}: Network error. "
            "Check your internet connection and try again."
        )
    if "nothing to commit" in s or "up to date" in s:
        return f"{project}: Already up to date. No changes to push."

    return f"{project}: Push failed — {stderr[:120]}"


# ─────────────────────────────────────────────────────────────────────────────
# High-level GitManager (used by actions.py)
# ─────────────────────────────────────────────────────────────────────────────

class GitManager:
    """
    Orchestrates all voice-triggered Git workflows.
    This is the only class that actions.py needs to import.
    """

    def __init__(self):
        self.registry = ProjectRegistry()
        self.expander = CommitMessageExpander()

    # ── Project detection ────────────────────────────────────────────────────

    def detect_project_from_context(self, context) -> Optional[str]:
        """
        Try to identify the current project directory from system context.

        Strategy (in order):
          1. Parse VS Code window title  ("filename.py — project — Visual Studio Code")
          2. Parse terminal window title for a cd path
          3. Scan registered projects and match against window title keywords
          4. Return None if detection fails
        """
        title = getattr(context, "window_title", "") or ""
        app   = getattr(context, "app", "") or ""

        # ── VS Code title format: "file.py - folder - Visual Studio Code" ──
        if "visual studio code" in app.lower() or "code" in app.lower():
            path = self._parse_vscode_title(title)
            if path:
                logger.info("Project detected from VS Code title: %s", path)
                return path

        # ── Terminal / PowerShell / CMD ─────────────────────────────────────
        if any(t in app.lower() for t in ("terminal", "powershell", "cmd", "command")):
            path = self._parse_terminal_title(title)
            if path:
                logger.info("Project detected from terminal title: %s", path)
                return path

        # ── Fall back: match registered projects to window title text ───────
        for cfg in self.registry.all():
            proj_name = Path(cfg.path).name.lower()
            if proj_name in title.lower():
                logger.info("Project matched via registry: %s", cfg.path)
                return cfg.path

        logger.warning("Could not detect project from context.")
        return None

    def _parse_vscode_title(self, title: str) -> Optional[str]:
        """
        VS Code window titles follow patterns like:
          "main.py — my_project — Visual Studio Code"
          "● index.js - frontend-app - Visual Studio Code"
        Extract the folder segment and resolve it to a real path.
        """
        # Remove leading dot (unsaved indicator) and split on em-dash or regular dash
        clean = re.sub(r"^[●•]\s*", "", title)
        parts = re.split(r"\s[—–\-]\s", clean)
        # parts[-1] is usually "Visual Studio Code", parts[-2] is the folder
        if len(parts) >= 2:
            folder_hint = parts[-2].strip()
            resolved = self._resolve_folder_hint(folder_hint)
            if resolved:
                return resolved
        return None

    def _parse_terminal_title(self, title: str) -> Optional[str]:
        """
        Terminal titles sometimes show the cwd, e.g.:
          "C:\\Users\\umesh\\Desktop\\myproject"
          "PS C:\\projects\\webapp>"
        """
        # Look for a Windows absolute path
        m = re.search(r"([A-Za-z]:\\[^\s>\"']+)", title)
        if m:
            candidate = m.group(1).rstrip("\\>")
            p = Path(candidate)
            if p.is_dir():
                return str(p)
        return None

    def _resolve_folder_hint(self, hint: str) -> Optional[str]:
        """
        Given a folder name hint (e.g. "my_project"), try to find its
        absolute path by checking common locations.
        """
        common_roots = [
            Path.home() / "Desktop",
            Path.home() / "Documents",
            Path.home() / "Projects",
            Path.home(),
            Path("C:/projects"),
            Path("C:/dev"),
            Path("C:/Users") / os.environ.get("USERNAME", "") / "source" / "repos",
        ]
        # First check if it's already an absolute path
        p = Path(hint)
        if p.is_dir():
            return str(p)

        # Search common roots
        for root in common_roots:
            candidate = root / hint
            if candidate.is_dir():
                return str(candidate)

        # Check registry for a matching alias
        for cfg in self.registry.all():
            if cfg.alias.lower() == hint.lower() or Path(cfg.path).name.lower() == hint.lower():
                return cfg.path

        return None

    # ── Voice command handlers ────────────────────────────────────────────────

    def upload_project(
        self,
        path: str,
        message: str = "update",
        remote_url: str = "",
    ) -> GitResult:
        """
        Full upload workflow for a single project.

        Steps:
          1. Validate path
          2. Init repo if needed (using remote_url)
          3. Set remote if provided
          4. Check for changes
          5. Add, commit (smart message), push
          6. Update registry
        """
        project = Path(path).name

        # Validate directory
        if not Path(path).is_dir():
            return GitResult(False, f"Directory not found: {path}", project=project)

        # Init repo if needed
        if not is_git_repo(path):
            if not remote_url:
                return GitResult(
                    False,
                    f"{project} is not a Git repository and no remote URL was provided. "
                    "Please tell me the GitHub repo URL first.",
                    project=project,
                )
            init_result = init_repo(path, remote_url)
            if not init_result.success:
                return init_result
        elif remote_url:
            # Repo exists but user provided a new/different remote
            set_remote(path, remote_url)

        # Check for changes
        if not has_changes(path):
            return GitResult(
                True,
                f"{project}: No changes detected. Working tree is already clean.",
                project=project,
            )

        # Run the pipeline
        result = add_commit_push(path, message)

        # Update registry with last-pushed timestamp
        cfg = self.registry.get(path) or ProjectConfig(path=path)
        cfg.last_pushed = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if remote_url:
            cfg.remote_url = remote_url
        self.registry.update(cfg)

        return result

    def upload_all_projects(self, message: str = "update") -> list[GitResult]:
        """
        Loop through all registered projects and push any with changes.

        Returns a list of GitResult (one per project, skipped projects excluded).
        """
        projects = self.registry.all()
        if not projects:
            return [GitResult(
                False,
                "No projects are registered. Say 'register this project' to add one.",
            )]

        results: list[GitResult] = []
        skipped = 0

        for cfg in projects:
            path = cfg.path
            project_name = cfg.display_name()

            if not Path(path).is_dir():
                results.append(GitResult(
                    False, f"{project_name}: Directory no longer exists ({path}).",
                    project=project_name,
                ))
                continue

            if not is_git_repo(path):
                results.append(GitResult(
                    False, f"{project_name}: Not a Git repository. Skipping.",
                    project=project_name,
                ))
                continue

            if not has_changes(path):
                logger.info("[%s] No changes — skipping.", project_name)
                skipped += 1
                continue

            result = add_commit_push(path, message, branch=cfg.default_branch)
            results.append(result)

            # Update registry
            cfg.last_pushed = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.registry.update(cfg)

        if not results:
            return [GitResult(
                True,
                f"All {skipped} registered project(s) are already up to date. Nothing to push.",
            )]

        return results

    def get_project_status(self, path: str) -> GitResult:
        """Get a detailed status summary for the project at *path*."""
        project = Path(path).name
        if not Path(path).is_dir():
            return GitResult(False, f"Directory not found: {path}", project=project)

        if not is_git_repo(path):
            return GitResult(False, f"{project} is not a Git repository.", project=project)

        status = get_status(path)
        branch = get_current_branch(path)
        remote = get_remote_url(path) or "none"

        # Count ahead/behind
        behind_msg = ""
        ok, ahead_behind, _ = GitRunner.run(
            ["rev-list", "--left-right", "--count", f"origin/{branch}...HEAD"],
            cwd=path,
        )
        if ok and ahead_behind:
            parts = ahead_behind.split()
            if len(parts) == 2:
                behind, ahead = parts
                if int(ahead) > 0:
                    behind_msg = f" | {ahead} commit(s) ahead of remote."
                elif int(behind) > 0:
                    behind_msg = f" | {behind} commit(s) behind remote."

        full_msg = (
            f"{project} on branch '{branch}' — remote: {remote}. "
            f"{status.message}{behind_msg}"
        )
        return GitResult(status.success, full_msg, status.details, project)

    def register_project(self, path: str, alias: str = "", remote_url: str = "") -> GitResult:
        """Add a project to the persistent registry."""
        project = Path(path).name
        if not Path(path).is_dir():
            return GitResult(False, f"Directory not found: {path}", project=project)
        cfg = ProjectConfig(
            path=str(Path(path).resolve()),
            alias=alias or project,
            remote_url=remote_url,
        )
        self.registry.add(cfg)
        return GitResult(True, f"Registered project: {cfg.display_name()} ({path})", project=project)

    def list_projects(self) -> GitResult:
        """Return a human-readable list of all registered projects."""
        projects = self.registry.all()
        if not projects:
            return GitResult(True, "No projects registered yet. Say 'register this project' to add one.")
        names = [f"{cfg.display_name()} ({cfg.path})" for cfg in projects]
        listing = "; ".join(names)
        return GitResult(True, f"Registered projects: {listing}", project="registry")

    def pull_project(self, path: str) -> GitResult:
        """Pull latest changes from remote for the project at *path*."""
        project = Path(path).name
        if not is_git_repo(path):
            return GitResult(False, f"{project} is not a Git repository.", project=project)
        ok, out, err = GitRunner.run(["pull"], cwd=path, timeout=60)
        if not ok:
            return GitResult(False, f"{project}: Pull failed — {err[:100]}", err, project)
        msg = "Already up to date." if "already up to date" in out.lower() else "Pulled latest changes."
        return GitResult(True, f"{project}: {msg}", out, project)

    def smart_commit_message(self, raw: str) -> str:
        """Expand a raw voice message into a proper commit message."""
        return self.expander.expand(raw)

    def format_results_for_voice(self, results: list[GitResult]) -> str:
        """Convert a list of GitResults into a single speakable string."""
        if not results:
            return "No results."

        success = [r for r in results if r.success]
        failed  = [r for r in results if not r.success]

        parts = []
        if success:
            names = ", ".join(r.project for r in success if r.project)
            parts.append(f"{len(success)} project(s) uploaded successfully: {names}.")
        if failed:
            names = ", ".join(r.project for r in failed if r.project)
            parts.append(f"{len(failed)} failed: {names}.")
            # Speak first error detail
            parts.append(failed[0].message)

        return " ".join(parts)
