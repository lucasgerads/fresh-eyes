"""Git diff computation, marker management, and noise filtering."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


NOISE_EXCLUDES = [
    ":(exclude)*.lock",
    ":(exclude)package-lock.json",
    ":(exclude)yarn.lock",
    ":(exclude)pnpm-lock.yaml",
    ":(exclude)uv.lock",
    ":(exclude)poetry.lock",
    ":(exclude)*.min.js",
    ":(exclude)*.min.css",
    ":(exclude)dist/**",
    ":(exclude)build/**",
]


class MissingCommitError(Exception):
    def __init__(self, commit_hash: str):
        super().__init__(commit_hash)
        self.commit_hash = commit_hash


class GitError(Exception):
    pass


def _git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise GitError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout


def current_branch() -> str:
    return _git("rev-parse", "--abbrev-ref", "HEAD").strip()


def head_hash() -> str:
    return _git("rev-parse", "HEAD").strip()


def _git_dir() -> Path:
    return Path(_git("rev-parse", "--git-dir").strip())


def marker_path(branch: str) -> Path:
    # Slashes in branch names (e.g. "feat/foo") flatten to underscores so the filename stays one segment.
    safe = branch.replace("/", "_")
    return _git_dir() / f"fresh_eyes_last_{safe}"


def enabled_marker_path() -> Path:
    return _git_dir() / "fresh_eyes_enabled"


def is_enabled() -> bool:
    return enabled_marker_path().exists()


def enable() -> None:
    enabled_marker_path().touch()


def disable() -> bool:
    p = enabled_marker_path()
    if p.exists():
        p.unlink()
        return True
    return False


def read_marker(branch: str) -> str | None:
    p = marker_path(branch)
    if not p.exists():
        return None
    return p.read_text().strip() or None


def write_marker(branch: str, commit_hash: str) -> None:
    marker_path(branch).write_text(commit_hash + "\n")


def default_branch() -> str:
    try:
        out = _git("symbolic-ref", "refs/remotes/origin/HEAD").strip()
        return out.rsplit("/", 1)[-1]
    except GitError:
        return "main"


def _commit_exists(commit_hash: str) -> bool:
    result = subprocess.run(
        ["git", "cat-file", "-t", commit_hash],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0 and result.stdout.strip() == "commit"


def compute_diff(mode: str, head_at_start: str, marker: str | None) -> str:
    if mode == "full":
        base = default_branch()
        args = ["diff", base, head_at_start, "--", *NOISE_EXCLUDES]
    elif mode == "all":
        args = ["diff", EMPTY_TREE_SHA, head_at_start, "--", *NOISE_EXCLUDES]
    elif mode == "staged":
        args = ["diff", "--cached", "--", *NOISE_EXCLUDES]
    elif mode == "normal":
        if marker is None:
            args = ["diff", f"{head_at_start}~1", head_at_start, "--", *NOISE_EXCLUDES]
        else:
            if not _commit_exists(marker):
                raise MissingCommitError(marker)
            args = ["diff", marker, head_at_start, "--", *NOISE_EXCLUDES]
    else:
        raise ValueError(f"unknown mode: {mode}")
    return _git(*args)


def size_exceeded(diff_text: str) -> bool:
    return (len(diff_text) / 4) > 100_000


def _count_diff_files(diff_text: str) -> int:
    return sum(1 for line in diff_text.splitlines() if line.startswith("diff --git "))


def _count_commits(rev_range: str) -> int:
    try:
        return int(_git("rev-list", "--count", rev_range).strip())
    except (GitError, ValueError):
        return 0


def _plural(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def _format_tokens(chars: int) -> str:
    est = chars // 4
    if est < 1000:
        return f"{est} tokens"
    return f"{est / 1000:.1f}k tokens"


def summarize_diff(
    mode: str, head_at_start: str, marker: str | None, diff_text: str
) -> str:
    head_short = head_at_start[:7]
    files = _count_diff_files(diff_text)
    tokens = _format_tokens(len(diff_text))

    if mode == "staged":
        return f"staged changes ({_plural(files, 'file')}, ~{tokens})"

    if mode == "all":
        return f"entire codebase at {head_short} ({_plural(files, 'file')}, ~{tokens})"

    if mode == "full":
        base = default_branch()
        commits = _count_commits(f"{base}..{head_at_start}")
        return (
            f"{base}..{head_short} "
            f"({_plural(commits, 'commit')}, {_plural(files, 'file')}, ~{tokens})"
        )

    # normal mode
    if marker is None:
        range_str = f"HEAD~1..{head_short}"
        commits = 1
    else:
        range_str = f"{marker[:7]}..{head_short}"
        commits = _count_commits(f"{marker}..{head_at_start}")
    return (
        f"{range_str} "
        f"({_plural(commits, 'commit')}, {_plural(files, 'file')}, ~{tokens})"
    )


def reset_interactive() -> str | None:
    print("⚠️  Resetting last reviewed commit.")
    print("Options:")
    print("  1) Use HEAD~1 (previous commit)")
    print("  2) Enter a commit hash manually")
    print("  3) Abort")
    choice = input("\nChoice [1/2/3]: ").strip()
    if choice == "1":
        try:
            return _git("rev-parse", "HEAD~1").strip()
        except GitError as e:
            print(f"ERROR: could not resolve HEAD~1: {e}", file=sys.stderr)
            return None
    if choice == "2":
        h = input("Enter commit hash: ").strip()
        if not _commit_exists(h):
            print(f"ERROR: commit {h} not found.", file=sys.stderr)
            return None
        return _git("rev-parse", h).strip()
    return None
