"""Reviewer API calls and output formatting."""

from __future__ import annotations

import os

from openai import OpenAI


GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_LABEL = "Gemini 2.5 Flash"


SYSTEM_INSTRUCTIONS = """You are a senior engineer doing a code review. You are NOT the author.
Be skeptical. Look for:
- Logic errors and edge cases
- Security issues
- API misuse or incorrect assumptions
- Things that will break silently
- Missing error handling
- Anything safety-critical (especially: interrupt handlers, volatile qualifiers,
  fixed-point arithmetic overflow, unhandled fault states)

Output specific findings only. Reference the actual line or function.
Do not give generic praise. Do not invent issues not visible in the diff.
"""


class MissingKeyError(Exception):
    def __init__(self, env_var: str):
        super().__init__(env_var)
        self.env_var = env_var


def build_prompt(
    diff_text: str,
    intent: str | None = None,
    files: list[tuple[str, str]] | None = None,
) -> str:
    """Assemble the full reviewer prompt.

    intent: free-form prose describing what the change is supposed to do.
    files: list of (path, content) tuples for full-file context.
    """
    parts = [SYSTEM_INSTRUCTIONS]

    if intent:
        parts.append(
            "## What the change is trying to do\n"
            "The author describes this change as:\n\n"
            f"{intent.strip()}\n\n"
            "Use this as context for the author's stated goal, but still surface "
            "issues that fall outside this scope — security, edge cases, hidden "
            "regressions, etc."
        )

    parts.append(f"## Diff\n<diff>\n{diff_text}\n</diff>")

    if files:
        body = ["## Full content of changed files (post-change)\n"
                "Reference these for callers, types, and surrounding code not "
                "visible in the diff."]
        for path, content in files:
            body.append(f"\n### `{path}`\n```\n{content}\n```")
        parts.append("\n".join(body))

    return "\n\n".join(parts)


def review_with_gemini(prompt: str) -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise MissingKeyError("GEMINI_API_KEY")
    client = OpenAI(api_key=key, base_url=GEMINI_BASE_URL)
    response = client.chat.completions.create(
        model=GEMINI_MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content or ""


def format_output(label: str, body: str) -> str:
    return f"## {label}\n\n{body.strip()}\n"
