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

## 5. The NumPyro timing (when the release reruns it)

NumPyro needs JAX, and JAX needs AVX2, which this laptop lacks, so the
timing runs on a GitHub runner: `.github/workflows/timing.yml`. It is
started by hand only (`workflow_dispatch`); it never runs on push or on
a pull request (`tests/test_timing_workflow.py` checks). It installs the
library versions of the committed timing, runs
`scripts/numpyro_timing.py` (warm-up, 3 repeats per configuration, hb
and PyMC-Marketing, each with PyMC and NumPyro), and uploads the folder
`timing/` as the artifact `numpyro-timing`: `numpyro_timing_gha.json`
and the runner's `lscpu.txt`.

Committed timings are historical records, never overwritten.
`data/business_c/numpyro_timing.json` is the partial v0.9 run (a 2-core
Linux machine: hb on PyMC and NumPyro, PyMC-Marketing on PyMC only, and
NumPyro's chains ran one after another). The GitHub run is committed
beside it as `data/business_c/numpyro_timing_gha.json`. A later rerun
gets a new name too (for example `numpyro_timing_gha_<version>.json`).

`gh` isn't on PATH here, so set it once per shell:

```powershell
$gh = "C:\Program Files\GitHub CLI\gh.exe"
```

In order:

1. [ ] **The first time only: the workflow on `main`.** GitHub can start
   a `workflow_dispatch` workflow only once its file is on the default
   branch. Open a pull request into `main` holding only
   `.github/workflows/timing.yml`, byte-identical to the release
   branch's copy (same blob), with no CHANGELOG or doc change. The
   release PR brings the same file, so it merges cleanly.
2. [ ] **Wait for CI on that pull request, then merge it.** Nothing
   else depends on it until it is merged. `tests.yml` runs on it;
   `timing.yml` doesn't. Don't start the timing until the merge is on
   `main`: before that, `gh workflow run` can't find the workflow.
3. [ ] **Start it on the release branch**, so it times the release's
   code (the run uses that branch's copy of the script and the
   workflow):

   ```powershell
   & $gh workflow run timing.yml --ref flagship-data -f engine=all -f repeats=3
   ```

   Or in the browser: Actions → numpyro-timing → Run workflow, then
   pick `flagship-data`.
4. [ ] **List the run and wait for it** (the timeout is 4 hours). Check
   that the run's branch is `flagship-data` and its commit is the
   branch's head:

   ```powershell
   & $gh run list --workflow timing.yml --branch flagship-data --limit 3
   & $gh run watch <run id>
   ```

5. [ ] **Download the artifact** into a git-ignored folder, outside
   `data/`:

   ```powershell
   & $gh run download <run id> -n numpyro-timing -D results/timing-<run id>
   ```

6. [ ] **Check it** before it replaces the committed file:
   - `machine.github_actions.run` is this run, `ref` is `flagship-data`
     and `commit` the branch's head; `machine.cpu`, `avx2`, cores and
     RAM are the runner's (`lscpu.txt` has the full CPU details);
   - every configuration has `sampler_used` equal to
     `sampler_requested` (a NumPyro fallback is never a NumPyro
     timing), no `failed_runs`, and `same_draws_every_run` true;
   - `machine.versions` equals the workflow's pins
     (`tests/test_timing_workflow.py` fails otherwise).
7. [ ] **Commit the result** on the release branch as a new file: copy
   `results/timing-<run id>/numpyro_timing_gha.json` to
   `data/business_c/numpyro_timing_gha.json`. Leave
   `data/business_c/numpyro_timing.json` as it is. Point the docs that
   quote a timing (the CHANGELOG, `docs/experiments.md`,
   `docs/learnings/tooling.md`) at the new file, and say there what the
   old one is. `tests/test_timing_workflow.py` skips its check of the
   GitHub run while the file is absent; in this commit, make that check
   require the file. Run the clean-clone suite, commit and push. CI on
   the release PR must be green again before it merges. `lscpu.txt`
   stays out of the repo; its CPU model and flags are in the JSON.

## 6. Hand over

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
