## Fresh Eyes

Run an independent AI peer review of recent changes using a separate model.

Steps:
1. Run `fresh-eyes $ARGUMENTS` in the terminal (so `/fresh-eyes --all` runs `fresh-eyes --all`, plain `/fresh-eyes` runs `fresh-eyes`).
2. If you see "fresh-eyes is not enabled in this repo" — ask the user if they want to
   enable peer review here. If yes, run `fresh-eyes --init` and then re-run `fresh-eyes`.
   If no, skip the rest of these steps.
3. Read the output. Each `## <Model Name>` header introduces one reviewer's raw findings;
   the tool does not synthesize.
4. Synthesize across reviewers (skeptical, not yes-man):
   - If multiple reviewers flagged the same issue: high confidence, always raise it.
   - If only one reviewer flagged an issue: include but note it's a single-reviewer finding.
   - Discard vague or non-specific findings not grounded in the actual diff.
5. Assess each surviving finding against the current task context — some may be out of scope.
6. Raise genuine concerns with the user before continuing.
7. If you see "ERROR: Last reviewed commit ... no longer exists" — stop and ask the
   user to run `fresh-eyes --reset` in a terminal, then retry.
