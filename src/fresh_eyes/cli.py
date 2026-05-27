"""CLI entry point: parses flags, orchestrates diff + review + marker write."""

from __future__ import annotations

import argparse
import sys

from . import __version__, diff, reviewers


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
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--full",
        action="store_true",
        help="Diff entire branch against the default branch (auto-detected)",
    )
    group.add_argument(
        "--staged",
        action="store_true",
        help="Review staged changes (does not update the marker)",
    )
    group.add_argument(
        "--all",
        action="store_true",
        help="Review the entire codebase from scratch (one-time baseline; advances marker)",
    )
    group.add_argument(
        "--reset",
        action="store_true",
        help="Interactively reset the marker to a new baseline",
    )
    group.add_argument(
        "--init",
        action="store_true",
        help="Enable fresh-eyes in this repo",
    )
    group.add_argument(
        "--disable",
        action="store_true",
        help="Disable fresh-eyes in this repo",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    try:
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

        if args.reset:
            branch = diff.current_branch()
            new_hash = diff.reset_interactive()
            if new_hash is None:
                print("Aborted.")
                return 0
            diff.write_marker(branch, new_hash)
            print(f"Marker reset to {new_hash[:7]} on branch '{branch}'.")
            return 0

        head_at_start = diff.head_hash()
        branch = diff.current_branch()
        mode = (
            "full" if args.full
            else "all" if args.all
            else "staged" if args.staged
            else "normal"
        )
        marker = diff.read_marker(branch) if mode == "normal" else None

        try:
            diff_text = diff.compute_diff(mode, head_at_start, marker)
        except diff.MissingCommitError as e:
            short = e.commit_hash[:7]
            print(
                f"ERROR: Last reviewed commit {short} no longer exists.\n"
                "This can happen after a rebase or force push.\n"
                "Run `fresh-eyes --reset` to fix this manually, then retry.",
                file=sys.stderr,
            )
            return 1

        if not diff_text.strip():
            print("No reviewable changes.")
            return 0

        summary = diff.summarize_diff(mode, head_at_start, marker, diff_text)

        if diff.size_exceeded(diff_text):
            print(f"Diff too large to review: {summary}. Skipping.")
            print("Consider using --full on a smaller branch, or reviewing in chunks.")
            return 0

        print(f"Reviewing: {summary}\n", flush=True)

        body = reviewers.review_with_gemini(diff_text)
        print(reviewers.format_output(reviewers.GEMINI_LABEL, body))

        if mode in ("normal", "full", "all"):
            diff.write_marker(branch, head_at_start)

        return 0

    except reviewers.MissingKeyError as e:
        print(
            f"ERROR: {e.env_var} is not set. "
            "Export your Gemini API key and try again.",
            file=sys.stderr,
        )
        return 2
    except diff.GitError as e:
        print(f"ERROR: git command failed: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
