## Fresh Eyes

Run an independent AI peer review of recent changes using a separate model.

Steps:
1. Decide the right scope and context based on the conversation, then run `fresh-eyes` in the terminal with the appropriate flags. The CLI takes flags only — any prose in `$ARGUMENTS` is context for *your* synthesis in step 5, not a CLI argument.

   **Scope flags** (pick one based on what the user is asking to review):
   - Default (no flag) → `HEAD~1..HEAD`, the last commit only.
   - `--since <commit>` → from any ref to HEAD. Accepts SHA, branch name, tag, `HEAD~N`. When the user says something like "review my last three commits" or "review what I did since starting this feature", check `git log --oneline` and pick the right baseline.
   - `--full` → entire branch vs the default branch.
   - `--all` → entire codebase; one-time baseline.
   - `--staged` → staged changes (pre-commit review).

   **Context flags** (use when they raise review signal):
   - `--context "..."` → tell the reviewer what the change is supposed to do. Use this when you know the author's stated goal (a task description, a spec, a bug to fix). The reviewer will grade "does the diff actually accomplish this?" while still surfacing unrelated issues.
   - `--context-file PATH` → same as `--context` but read from a file. Useful for longer specs.
   - `--full-files` → attach the full post-change content of every changed file. Use when the diff hunks alone are likely missing important context (callers, types, related helpers in the same file). Costs more tokens.

2. If you see "fresh-eyes is not enabled in this repo" — ask the user if they want to enable peer review here. If yes, run `fresh-eyes --init` and re-run. If no, skip the rest.
3. Read the output. Each `## <Model Name>` header introduces one reviewer's raw findings; the tool does not synthesize.
4. Synthesize across reviewers (skeptical, not yes-man):
   - If multiple reviewers flagged the same issue: high confidence, always raise it.
   - If only one reviewer flagged an issue: include but note it's a single-reviewer finding.
   - Discard vague or non-specific findings not grounded in the actual diff.
5. Assess each surviving finding against the current task context — some may be out of scope.
6. Raise genuine concerns with the user before continuing.
