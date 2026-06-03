"""Reviewer registry, parallel dispatch, and output formatting."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from openai import OpenAI

from . import config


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


@dataclass(frozen=True)
class Reviewer:
    name: str          # CLI slug: "gemini" | "mistral" | "deepseek"
    label: str         # Human header in output
    env_var: str       # API key env var
    base_url: str      # OpenAI-compatible endpoint
    model_env_var: str # Env var that can override default_model
    default_model: str


REVIEWERS: list[Reviewer] = [
    Reviewer(
        name="gemini",
        label="Gemini 2.5 Flash",
        env_var="GEMINI_API_KEY",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        model_env_var="FRESH_EYES_GEMINI_MODEL",
        default_model="gemini-2.5-flash",
    ),
    Reviewer(
        name="mistral",
        label="Mistral Medium 3.5",
        env_var="MISTRAL_API_KEY",
        base_url="https://api.mistral.ai/v1/",
        model_env_var="FRESH_EYES_MISTRAL_MODEL",
        default_model="mistral-medium-latest",
    ),
    Reviewer(
        name="deepseek",
        label="DeepSeek V3",
        env_var="DEEPSEEK_API_KEY",
        base_url="https://api.deepseek.com/v1/",
        model_env_var="FRESH_EYES_DEEPSEEK_MODEL",
        default_model="deepseek-chat",
    ),
]


REVIEWER_NAMES = [r.name for r in REVIEWERS]


class MissingKeyError(Exception):
    def __init__(self, env_var: str):
        super().__init__(env_var)
        self.env_var = env_var


def _by_name(name: str) -> Reviewer:
    for r in REVIEWERS:
        if r.name == name:
            return r
    raise ValueError(f"unknown reviewer: {name}")


def enabled_reviewers(only: str | None) -> list[Reviewer]:
    """Resolve which reviewers to run.

    If `only` is given, return just that reviewer (raise MissingKeyError if its
    key is absent). `--only` overrides the config `enabled` flag but still needs
    a key. Otherwise return every reviewer that is enabled in config and has a
    resolvable key (env var or secrets.toml).
    """
    if only:
        r = _by_name(only)
        if not config.resolve_key(r.name, r.env_var):
            raise MissingKeyError(r.env_var)
        return [r]
    return [
        r
        for r in REVIEWERS
        if config.is_enabled_in_config(r.name) and config.resolve_key(r.name, r.env_var)
    ]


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


def run_one(reviewer: Reviewer, prompt: str) -> tuple[str, str]:
    """Call a single reviewer. Returns (label, body). Failure is captured into
    the body so one bad API does not kill the whole run."""
    try:
        key = config.resolve_key(reviewer.name, reviewer.env_var)
        model = config.resolve_model(
            reviewer.name, reviewer.model_env_var, reviewer.default_model
        )
        client = OpenAI(api_key=key, base_url=reviewer.base_url)
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
        )
        body = response.choices[0].message.content or ""
        return reviewer.label, body
    except Exception as exc:
        return reviewer.label, f"_Reviewer failed: {exc}_"


def run_all(reviewers: list[Reviewer], prompt: str) -> list[tuple[str, str]]:
    """Run reviewers in parallel. Results returned in REVIEWERS registration order."""
    if not reviewers:
        return []
    with ThreadPoolExecutor(max_workers=len(reviewers)) as ex:
        results = list(ex.map(lambda r: run_one(r, prompt), reviewers))
    return results


def format_output(label: str, body: str) -> str:
    return f"## {label}\n\n{body.strip()}\n"
