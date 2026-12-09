# Releasing

The checklist for a release, in order. Claude works through it and reports
each step's result; **the user tags and publishes the release**. Claude
never tags, merges to `main` or publishes.

Back to the [README](../README.md) or the [CHANGELOG](../CHANGELOG.md).

## 1. Tests

- [ ] The full default suite passes:

  ```powershell
  .venv-pymc\Scripts\python.exe -m pytest tests -q
  ```

  Record the totals (passed, skipped, xfailed). A strict xfail that starts
  passing fails the run: read its reason before touching it.
- [ ] The opt-in marker suites, each in the environment that has its
  engine ([docs/engines.md](engines.md) gives the setup):
  - [ ] `pytest -m hb` (real hb fits; slow)
  - [ ] `pytest -m robyn` (R with Robyn 3.12.1 and nevergrad)
  - [ ] `pytest -m meridian` (Meridian 2.2.2 needs AVX2, so this runs off
    this laptop, on Linux or Colab; the user runs it and reports back)
  - [ ] `pytest -m pymc`, `-m arima`, `-m pyfixest` and `-m causalpy`
    where installed

  Note which strict xfails each run shows. The CHANGELOG's known issues
  say what each one is waiting for.
- [ ] Nothing changed seeds, pass criteria or synthetic data to make a test
  pass without saying so (CLAUDE.md).

## 2. CHANGELOG and version

- [ ] The release's CHANGELOG section is complete: Added, Changed,
  Fixed, Known issues, and what moved to a later version. Its date
  replaces "Unreleased".
- [ ] The version is the same in `pyproject.toml` (`version`) and
  `src/rapid_mmm/__init__.py` (`__version__`), and matches the
  CHANGELOG heading.
- [ ] `docs/LEARNINGS.md` has a line for every fix, root cause and
  decision in the release (the Stop hook checks only that it changed).
- [ ] Move decisions from REVIEW.md into `docs/DECISIONS.md`: one entry
  per decision (date, decision, reason, alternatives rejected, where it's
  implemented), with no client names or local paths. REVIEW.md stays
  git-ignored.

## 3. No client data, no large files

- [ ] No client work is staged or tracked. All data in the repo is
  synthetic. Look for anything that isn't: client names, client folders,
  audits or exports (e.g. `*-audit*`), and exports of real results
  (`results/` and `data/private/` are git-ignored).

  ```powershell
  git status --short --untracked-files=all
  git ls-files | Select-String -Pattern "audit|client|private|\.xlsx$|\.pdf$"
  ```

- [ ] No client name appears in a staged or tracked file's path or
  contents. Client names are never written in the repo: they live in
  `.client-names.txt` at the repo root, one per line (`#` starts a
  comment), which is git-ignored and stays on this machine. Create it
  if it's missing. Run this after staging; both commands should print
  nothing:

  ```powershell
  $names = Get-Content .client-names.txt | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith("#") }
  git ls-files | Select-String -SimpleMatch -Pattern $names
  $names | ForEach-Object { git grep --cached -n -i -I -F -e $_ }
  ```

  The first command checks file names, the second the staged and
  committed contents. To check history too, replace `--cached` with
  `$(git rev-list --all)`.

- [ ] No file over 50 MB is tracked or staged (GitHub rejects over 100
  MB, and a large blob stays in history once committed). Run this after
  staging: `git ls-files` lists committed and staged files, not untracked
  ones.

  ```powershell
  git ls-files -z | ForEach-Object { $_ -split "`0" } | Where-Object { $_ -and (Test-Path $_) -and ((Get-Item $_).Length -gt 50MB) }
  ```

  Saved fits (`*.nc`, `*.binpb`, `*.pkl`, zips under `data/business_c/`)
  are ignored; the exports beside them are what get committed.
- [ ] No absolute local path in committed data. Saved models must load
  in any folder on any machine (CI runs elsewhere), so they store paths
  relative to the model folder. `tests/test_portable_paths.py` checks
  this in the default suite. Run this after staging; it should print
  nothing:

  ```powershell
  git grep --cached -n -I -i -E "[a-z]:(\\\\\\\\|\\\\|/)users(\\\\\\\\|\\\\|/)|/Users/|/home/" -- data
  ```

- [ ] Stage explicit paths only, never `git add -A` or `git add .`.

## 4. Docs figures match the generated outputs

- [ ] Every figure in the docs comes from a committed output or tool
  output, never derived by hand (LEARNINGS: testing).
- [ ] Regenerate the outputs the docs quote and check the docs against
  them:
  - `scripts/business_c_tv_grid.py` writes
    `data/business_c/tv_carryover_grid.json`. Its `inputs_sha256` must
    match the current code and exports. The table in
    [experiments.md](experiments.md) is generated from that JSON.
  - Re-exported fits: diff against the committed export before replacing
    it (ROI, intervals, switch-off ROI, convergence). Explain anything
    besides the new fields.
  - The dashboard (`site/`) is rebuilt by CI from the committed exports.
    Check it in a real browser with a fresh query (`?v=2`).
- [ ] Screenshots that show figures are retaken if those figures changed.

## 5. Hand over

- [ ] Commit with the user's identity (noreply email, no Claude
  attribution lines) and push the release branch when the user asks.
- [ ] Report to the user: test totals per suite, the CHANGELOG section,
  the scans' results and the regenerated outputs.
- [ ] **CI is green on a pull request before merging.** The release goes
  into `main` through a pull request, and CI's runs on it pass. CI
  installs only `.[dev]` in a clean environment, so it catches what a
  local run misses (a missing dev dependency, an absolute path in a
  saved model). v0.9.0 merged with CI red for both reasons.
- [ ] **The user tags the release** (`git tag vX.Y.Z`) and merges it.
