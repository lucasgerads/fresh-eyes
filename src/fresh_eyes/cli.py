"""CLI entry point: parses flags, orchestrates diff + review."""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from . import __version__, config, diff, reviewers


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fresh-eyes",
        description="Independent AI peer review of git diffs.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"fresh-eyes {__version__}",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--full",
        action="store_true",
        help="Diff entire branch against the default branch (auto-detected)",
    )
    mode_group.add_argument(
        "--staged",
        action="store_true",
        help="Review staged changes",
    )
    mode_group.add_argument(
        "--all",
        action="store_true",
        help="Review the entire codebase from scratch (one-time baseline)",
    )
    mode_group.add_argument(
        "--since",
        metavar="COMMIT",
        help="Diff from COMMIT to HEAD. Accepts any ref git can resolve (SHA, HEAD~3, branch, tag).",
    )
    mode_group.add_argument(
        "--init",
        action="store_true",
        help="Enable fresh-eyes in this repo",
    )
    mode_group.add_argument(
        "--disable",
        action="store_true",
        help="Disable fresh-eyes in this repo",
    )
    mode_group.add_argument(
        "--set-key",
        metavar="REVIEWER",
        choices=reviewers.REVIEWER_NAMES,
        help=f"Store an API key for a reviewer ({', '.join(reviewers.REVIEWER_NAMES)}) "
        "in ~/.config/fresh-eyes/secrets.toml (mode 600). Prompts for the key.",
    )

    context_group = parser.add_mutually_exclusive_group()
    context_group.add_argument(
        "--context",
        metavar="TEXT",
        help="Describe what the change is supposed to do. Anchors the review to the author's stated intent.",
    )
    context_group.add_argument(
        "--context-file",
        metavar="PATH",
        help="Read intent context from a file (relative to CWD). Useful for spec docs.",
    )

    parser.add_argument(
        "--diff-only",
        action="store_true",
        help="Send only the diff hunks (no full file content). Lower signal, fewer tokens. By default, the post-change content of every changed file is attached.",
    )
    parser.add_argument(
        "--only",
        metavar="REVIEWER",
        choices=reviewers.REVIEWER_NAMES,
        help=f"Run only the named reviewer ({', '.join(reviewers.REVIEWER_NAMES)}). Overrides key-presence selection.",
    )
    return parser


def _resolve_context(args: argparse.Namespace) -> tuple[str | None, int]:
    """Return (intent_text, exit_code). exit_code is 0 unless the file read failed."""
    if args.context:
        return args.context, 0
    if args.context_file:
        path = Path(args.context_file)
        if not path.is_file():
            print(f"ERROR: context file not found: {args.context_file}", file=sys.stderr)
            return None, 1
        return path.read_text(), 0
    return None, 0


def _gather_full_files(
    mode: str, head_at_start: str, since_hash: str | None
) -> list[tuple[str, str]]:
    """Read the post-change content of every changed file. Skips deletions and --all."""
    if mode == "all":
        return []
    paths = diff.changed_files(mode, head_at_start, since_hash)
    ref = ":" if mode == "staged" else head_at_start
    out: list[tuple[str, str]] = []
    for p in paths:
        content = diff.read_file_at(ref, p)
        if content is None:
            continue
        out.append((p, content))
    return out


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    try:
        if args.set_key:
            key = getpass.getpass(f"Enter API key for {args.set_key} (input hidden): ").strip()
            if not key:
                print("ERROR: no key entered.", file=sys.stderr)
                return 1
            path = config.set_key(args.set_key, key)
            print(f"Saved {args.set_key} key to {path} (mode 600).")
            return 0

        if args.init:
            diff.enable()
            print("fresh-eyes enabled in this repo.")
            return 0

        if args.disable:
            if diff.disable():
                print("fresh-eyes disabled in this repo.")
            else:
                print("fresh-eyes was not enabled in this repo.")
            return 0

        if not diff.is_enabled():
            print(
                "fresh-eyes is not enabled in this repo.\n"
                "Run `fresh-eyes --init` to enable peer review here."
            )
            return 0

        head_at_start = diff.head_hash()

        if args.full:
            mode = "full"
            since_hash = None
        elif args.all:
            mode = "all"
            since_hash = None
        elif args.staged:
            mode = "staged"
            since_hash = None
        else:
            mode = "since"
            since_ref = args.since or "HEAD~1"
            if not diff.commit_exists(since_ref):
                print(f"ERROR: commit {since_ref} not found.", file=sys.stderr)
                return 1
            since_hash = diff.resolve_commit(since_ref)

        intent, ctx_exit = _resolve_context(args)
        if ctx_exit != 0:
            return ctx_exit

        diff_text = diff.compute_diff(mode, head_at_start, since_hash)

        if not diff_text.strip():
            print("No reviewable changes.")
            return 0

        summary = diff.summarize_diff(mode, head_at_start, diff_text, since_hash)

        files = [] if args.diff_only else _gather_full_files(mode, head_at_start, since_hash)
        prompt = reviewers.build_prompt(diff_text, intent=intent, files=files)

        if diff.size_exceeded(prompt):
            print(f"Review payload too large to send: {summary}. Skipping.")
            print("Consider narrowing the range with --since, adding --diff-only, or reviewing in chunks.")
            return 0

        active = reviewers.enabled_reviewers(args.only)
        if not active:
            print(
                "ERROR: no reviewer API keys found. Set a key via env var "
                "(GEMINI_API_KEY, MISTRAL_API_KEY, DEEPSEEK_API_KEY) or "
                "~/.config/fresh-eyes/secrets.toml (fresh-eyes --set-key <reviewer>).",
                file=sys.stderr,
            )
            return 2

        extras = []
        if intent:
            extras.append("with intent context")
        if args.diff_only:
            extras.append("diff hunks only")
        if len(active) > 1:
            extras.append(f"{len(active)} reviewers")
        suffix = f" ({', '.join(extras)})" if extras else ""
        print(f"Reviewing: {summary}{suffix}\n", flush=True)

        for label, body in reviewers.run_all(active, prompt):
            print(reviewers.format_output(label, body))

        return 0

    except reviewers.MissingKeyError as e:
        print(
            f"ERROR: no key for that reviewer. Set {e.env_var} or run "
            f"`fresh-eyes --set-key <reviewer>`.",
            file=sys.stderr,
        )
        return 2
    except config.ConfigError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    except diff.GitError as e:
        print(f"ERROR: git command failed: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
