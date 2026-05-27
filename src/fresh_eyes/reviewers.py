"""Reviewer API calls and output formatting."""

from __future__ import annotations

import os

from openai import OpenAI


GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_LABEL = "Gemini 2.5 Flash"


REVIEW_PROMPT = """You are a senior engineer doing a code review. You are NOT the author.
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

Diff:
<diff>
{diff}
</diff>
"""


class MissingKeyError(Exception):
    def __init__(self, env_var: str):
        super().__init__(env_var)
        self.env_var = env_var


def review_with_gemini(diff_text: str) -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise MissingKeyError("GEMINI_API_KEY")
    client = OpenAI(api_key=key, base_url=GEMINI_BASE_URL)
    response = client.chat.completions.create(
        model=GEMINI_MODEL,
        messages=[{"role": "user", "content": REVIEW_PROMPT.format(diff=diff_text)}],
    )
    return response.choices[0].message.content or ""


def format_output(label: str, body: str) -> str:
    return f"## {label}\n\n{body.strip()}\n"
