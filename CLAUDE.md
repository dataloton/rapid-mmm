# Instructions for Claude

- Never change random seeds, test pass criteria, or synthetic data parameters to make a failing test or result pass without telling me first. When a fix is needed, say whether it's a code fix, a data change or a test change.
- After each step, append a short line to STATUS.md (git-ignored): what you did, results, open questions.
- Before a release, follow [docs/RELEASING.md](docs/RELEASING.md). The user tags the release.
- Before sending commit lines for any change to statistical code (estimators, intervals, nulls, calibration, grades, exporters), run the `code-reviewer` agent ([.claude/agents/code-reviewer.md](.claude/agents/code-reviewer.md)) on the diff, and fix or answer its findings.
- Decisions (what was chosen, why, what was rejected, where it's implemented) are recorded in [docs/DECISIONS.md](docs/DECISIONS.md); check it before reopening a settled choice.
- Before creating a new file under `src/` or `tests/`, run `git ls-files <path>` (and check the path on disk). If the file exists, stop: pick another name or edit the existing file on purpose. Never overwrite it with a new one.
- Edit files through the Edit tool, not scripted text replacement: scripted replacements mangle escapes ([lesson](docs/learnings/tooling.md#edit-code-with-the-edit-tool-not-scripted-replacements)).

## Learnings

The lessons index below is loaded into every session. Details live in
`docs/learnings/<topic>.md`.

- Before debugging an error or making a design decision, check the index
  (and the linked detail page) for an existing answer, and follow it.
- Whenever you find a fix, workaround or root cause, or make a decision,
  add a line to `docs/LEARNINGS.md` (date, version, the rule, a link) and
  any explanation to the matching `docs/learnings/` page, in the same
  commit as the change.
- If an entry turns out wrong, don't delete it: mark it superseded (strike
  it through, add "Superseded YYYY-MM-DD by" and link the replacement).
- Keep the index to one line per lesson so it stays small enough to load
  every session.
- A Stop hook (`.claude/hooks/learnings_check.py`) blocks stopping when
  `src/`, `tests/` or `scripts/` changed but `docs/LEARNINGS.md` didn't.
  Add an entry, or if there is genuinely no new lesson, say "No new
  lesson" in your final message.

@docs/LEARNINGS.md
