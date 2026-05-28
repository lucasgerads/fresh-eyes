## Fresh Eyes

Run an independent AI peer review of recent changes using a separate model.

Steps:
1. Run `fresh-eyes` in the terminal with the right flags for the situation. The CLI takes flags only — never pass free-form prose as a CLI argument.

   How to pick the flags:
   - If `$ARGUMENTS` contains explicit flags (e.g. `/fe --all`, `/fe --since HEAD~3 --diff-only`), forward those flags verbatim.
   - If `$ARGUMENTS` is empty or contains only prose (e.g. `/fe review my last three commits`), choose flags based on the conversation and the user's request. Treat any prose as context for *your* synthesis in step 4, not as a CLI argument.

   **Scope flags** (pick one based on what the user is asking to review):
   - Default (no flag) → `HEAD~1..HEAD`, the last commit only.
   - `--since <commit>` → from any ref to HEAD. Accepts SHA, branch name, tag, `HEAD~N`. When the user says something like "review my last three commits" or "review what I did since starting this feature", check `git log --oneline` and pick the right baseline.
   - `--full` → entire branch vs the default branch.
   - `--all` → entire codebase; one-time baseline.
   - `--staged` → staged changes (pre-commit review).

   **Context flags:**
   - `--context "..."` → tell the reviewer what the change is supposed to do. Use when you know the author's stated goal. The reviewer will grade "does the diff actually accomplish this?" while still surfacing unrelated issues.
   - `--context-file PATH` → same as `--context` but read from a file. Useful for longer specs.
   - `--diff-only` → send only the diff hunks (no full file content). By default the post-change content of every changed file is attached so reviewers can see callers, types, and surrounding code. Use `--diff-only` to trim tokens when you know the diff is self-contained or the changed files are very large.

   **Reviewer flag:**
   - `--only <gemini|mistral|deepseek>` → run a single reviewer instead of every one whose API key is set. Use for quick checks or when one provider is down.

2. If you see "fresh-eyes is not enabled in this repo" — ask the user if they want to enable peer review here. If yes, run `fresh-eyes --init` and re-run. If no, skip the rest.
3. Read the output. Each `## <Model Name>` section is one reviewer's raw findings. The tool does not synthesize.
4. Synthesize across the findings using your judgment about the current task and the user's intent. The tool does not prescribe a weighting scheme — decide for yourself what is signal, what is noise, and what is out of scope here.
5. Raise genuine concerns with the user before continuing.
