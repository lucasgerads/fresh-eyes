"""Git diff computation, activation gate, and noise filtering."""

from __future__ import annotations

import subprocess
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


def default_branch() -> str:
    try:
        out = _git("symbolic-ref", "refs/remotes/origin/HEAD").strip()
        return out.rsplit("/", 1)[-1]
    except GitError:
        return "main"


def commit_exists(commit_hash: str) -> bool:
    result = subprocess.run(
        ["git", "cat-file", "-t", commit_hash],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0 and result.stdout.strip() == "commit"


def resolve_commit(ref: str) -> str:
    return _git("rev-parse", ref).strip()


def changed_files(mode: str, head_at_start: str, since_hash: str | None) -> list[str]:
    if mode == "staged":
        args = ["diff", "--cached", "--name-only", "--", *NOISE_EXCLUDES]
    elif mode == "full":
        args = ["diff", "--name-only", default_branch(), head_at_start, "--", *NOISE_EXCLUDES]
    elif mode == "since":
        assert since_hash is not None
        args = ["diff", "--name-only", since_hash, head_at_start, "--", *NOISE_EXCLUDES]
    else:
        return []
    out = _git(*args)
    return [line for line in out.splitlines() if line.strip()]


def read_file_at(ref: str, path: str) -> str | None:
    """Read file content at a git ref. ref=':' reads from the index.
    Skip deleted files, binary blobs and text that cannot be read as UTF-8."""
    spec = f":{path}" if ref == ":" else f"{ref}:{path}"
    result = subprocess.run(
        ["git", "show", spec],
        capture_output=True,
    )
    if result.returncode != 0 or b"\x00" in result.stdout:
        return None
    try:
        return result.stdout.decode("utf-8")
    except UnicodeDecodeError:
        return None


def compute_diff(
    mode: str, head_at_start: str, since_hash: str | None = None
) -> str:
    if mode == "full":
        base = default_branch()
        args = ["diff", base, head_at_start, "--", *NOISE_EXCLUDES]
    elif mode == "all":
        args = ["diff", EMPTY_TREE_SHA, head_at_start, "--", *NOISE_EXCLUDES]
    elif mode == "staged":
        args = ["diff", "--cached", "--", *NOISE_EXCLUDES]
    elif mode == "since":
        if since_hash is None:
            raise ValueError("since mode requires since_hash")
        args = ["diff", since_hash, head_at_start, "--", *NOISE_EXCLUDES]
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
    mode: str, head_at_start: str, diff_text: str, since_hash: str | None = None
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

    if mode == "since":
        # Also covers the bare default, which resolves to HEAD~1 in the CLI.
        if since_hash is None:
            raise ValueError("since mode requires since_hash")
        since_short = since_hash[:7]
        commits = _count_commits(f"{since_hash}..{head_at_start}")
        return (
            f"{since_short}..{head_short} "
            f"({_plural(commits, 'commit')}, {_plural(files, 'file')}, ~{tokens})"
        )

    raise ValueError(f"unknown mode: {mode}")
