# Releasing

The checklist for a release, in order. I work through it with Claude
Code, which reports each step's result; **I tag and publish the release
myself**. Claude Code never tags, merges to `main` or publishes.

Back to the [README](../README.md) or the [CHANGELOG](../CHANGELOG.md).

## 1. Tests

- [ ] The full default suite passes:

  ```powershell
  .venv-pymc\Scripts\python.exe -m pytest tests -q
  ```

  Record the totals (passed, skipped, xfailed). A strict xfail that starts
  passing fails the run: read its reason before touching it.
- [ ] **The same suite in a clean clone**, before every set of commits:
  a working folder can pass on files git doesn't have. Clone the repo
  into a scratch folder outside it, check out the commit the change
  goes on, copy the changed files in, and run the suite there with that
  clone's code:

  ```powershell
  git clone <repo folder> <scratch>\clone; cd <scratch>\clone
  git checkout <base commit>
  # copy the changed files in, then:
  git add -N <each new file>
  $env:PYTHONPATH = "src"
  ..\path\to\.venv-pymc\Scripts\python.exe -c "import rapid_mmm; print(rapid_mmm.__file__)"
  ..\path\to\.venv-pymc\Scripts\python.exe -m pytest tests -q
  ```

  The import line must print the clone's `src`, not the working folder's
  (the venv imports the checkout it was installed from). `git add -N`
  makes new files visible to the scans that read `git ls-files`
  (LEARNINGS: tooling).
- [ ] The opt-in marker suites, each in the environment that has its
  engine ([docs/engines.md](engines.md) gives the setup):
  - [ ] `pytest -m hb` (real hb fits; slow)
  - [ ] `pytest -m robyn` (R with Robyn 3.12.1 and nevergrad)
  - [ ] `pytest -m meridian` (Meridian 2.2.2 needs AVX2, so this runs off
    this laptop, on Linux or Colab, and I run it there)
  - [ ] `pytest -m pymc`, `-m arima`, `-m pyfixest` and `-m causalpy`
    where installed

  Note which strict xfails each run shows. The CHANGELOG's known issues
  say what each one is waiting for.
- [ ] Nothing changed seeds, pass criteria or synthetic data to make a test
  pass without saying so (CLAUDE.md).
- [ ] **Any change to statistical code** (estimators, intervals, nulls,
  calibration, grades, exporters) has been reviewed by the
  `code-reviewer` agent (`.claude/agents/code-reviewer.md`) before its
  commit lines are sent. Its findings are fixed or answered.

## 2. CHANGELOG and version

- [ ] The release's CHANGELOG section is complete: Added, Changed,
  Fixed, Known issues, and what moved to a later version. Its date
  replaces "Unreleased".
- [ ] **Bump the version** in one commit, with the Edit tool: `version`
  in `pyproject.toml`, `__version__` in `src/rapid_mmm/__init__.py`,
  `version` and `date-released` in `CITATION.cff`, both versions in
  `server.json` (`version` and `packages[0].version`, the MCP Registry
  entry), the issue templates' version placeholders, and the CHANGELOG
  heading, from `## [X.Y.Z] - Unreleased` to `## [X.Y.Z] - YYYY-MM-DD`
  (the day I tag), with a new empty `## [Unreleased]` above it. A post
  release is `X.Y.Z.postN`. They must match; `tests/test_version.py`
  fails when the latest dated CHANGELOG heading and the three version
  fields differ (v0.11.0 was tagged at 0.10.1), and when `server.json`
  names another version.
  In the same commit, set the tag in every link in
  `docs/pypi_description.md` (the PyPI page, not the README, since
  0.12.1.post1) to `v` + the new version: the PyPI page's links point at
  the release's tag, and `tests/test_packaging.py` fails when a link names
  another tag. Update its "New in" list for the release too. The tag
  exists before PyPI shows the page, because `publish.yml` builds only
  once the GitHub release is published. Before tagging, those URLs don't
  resolve; that is expected:

  ```powershell
  Select-String -Path pyproject.toml, src\rapid_mmm\__init__.py, CITATION.cff -Pattern '^(version|__version__)( =|:)'
  Select-String -Path server.json -Pattern '"version":'
  Select-String -Path docs\pypi_description.md -Pattern 'rapid-mmm/(blob|tree)/[^/]+'
  Select-String -Path CHANGELOG.md -Pattern '^## \[' | Select-Object -First 2
  ```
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
- [ ] **The guard hooks pass, and nobody loosened them.** On this
  machine, git runs local guards on every commit and merge:
  - `pre-commit` and `pre-merge-commit` scan the staged content of each
    file for absolute local paths, client names and files over 50 MB;
  - `commit-msg` rejects attribution lines.

  A PreToolUse guard also stops Claude Code writing tracked files with
  shell redirection or scripted replacements. The guards live outside
  the repo and repeat the scans above automatically; they are not a
  reason to skip them. If one blocks, fix the cause. Never commit
  with `--no-verify`, and never edit a guard or its allowlist to get a
  release through. The Stop hook (`.claude/hooks/learnings_check.py`)
  wants `docs/LEARNINGS.md` changed whenever `src/`, `tests/` or
  `scripts/` did.

- [ ] **Community files present** and current: `CONTRIBUTING.md`,
  `CODE_OF_CONDUCT.md`, `SECURITY.md`, `CITATION.cff` (its `version` and
  `date-released` set to this release's), `.github/pull_request_template.md`
  and `.github/ISSUE_TEMPLATE/` (the three forms and `config.yml`). The
  README's Contributing section links them.

  ```powershell
  "CONTRIBUTING.md","CODE_OF_CONDUCT.md","SECURITY.md","CITATION.cff",".github/pull_request_template.md",".github/ISSUE_TEMPLATE/config.yml" | Where-Object { -not (git ls-files $_) }
  Select-String -Path CITATION.cff -Pattern '^(version|date-released):'
  ```

  The first command should print nothing.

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

## 6. A Meridian fit (`meridian.yml`)

Meridian needs AVX2 too, so its fits and its `-m meridian` checks run on
a GitHub runner: `.github/workflows/meridian.yml`, started by hand only
(`tests/test_meridian_workflow.py` checks that, its read-only token,
the Meridian pin and that inputs reach the shell through `env`). It
installs `google-meridian[schema]==2.2.2`, the committed fits' version,
and records every other version (`versions.txt`); stops without AVX2;
runs `pytest -m meridian tests/test_meridian_plan.py`; fits the
committed config with `rapid-mmm-fit`, with `MMM_EXPERIMENTS` set to the
config's business folder's `experiments/` (the export goes to `out/`, so
the registry can't be found beside it); and uploads `out/` as the
artifact `meridian-<name>` even when a step fails: the export and saved
model, `lscpu.txt`, `versions.txt`, `meridian_checks.txt`,
`fit_log.txt` and `fit_seconds.txt`. The seed is the config's
`sampling.seed`.

1. [ ] **The first time only: the workflow on `main`**, as for the
   timing: a pull request into `main` holding only
   `.github/workflows/meridian.yml`, byte-identical to the branch's copy.
   Wait for CI, then merge it.
2. [ ] **Start it on the branch whose code it should run:**

   ```powershell
   & $gh workflow run meridian.yml --ref v0.11 -f config=data/business_e/configs/meridian_calibrated.json -f name=meridian_calibrated_tn
   ```

3. [ ] **Wait for it and download the artifact** into the git-ignored
   `results/`:

   ```powershell
   & $gh run list --workflow meridian.yml --branch v0.11 --limit 3
   & $gh run watch <run id>
   & $gh run download <run id> -n meridian-<name> -D results/meridian-<run id>
   ```

4. [ ] **Judge it on the shared convergence standard** (R-hat, ESS and
   divergences from `sampler_checks`, never the export's own label) and
   check `meridian_checks.txt` passed and `versions.txt` has Meridian
   2.2.2.
5. [ ] **Commit the export under a new folder name** (the `name` input),
   never over a committed export. The saved model stays out of git.

## 7. Hand over, merge, tag and publish

Claude Code gives the commands; I run every one that commits,
pushes, merges, tags or publishes. `$gh` is set as in section 5, and
`<n>` is the release pull request's number.

1. [ ] **Commit and push.** Commit with my identity (noreply
   email, no attribution lines) and push the release branch.
2. [ ] **Report** before the merge: test totals per suite (clean clone
   included), the CHANGELOG section, the scans' results and the
   regenerated outputs.
3. [ ] **Mark the pull request ready** if it is still a draft, and
   check it targets `main`:

   ```powershell
   & $gh pr view <n> --json isDraft,baseRefName,mergeable
   & $gh pr ready <n>
   ```

4. [ ] **CI is green on the pull request before merging.** CI installs
   only `.[dev]` in a clean environment, so it catches what a local run
   misses (a missing dev dependency, an absolute path in a saved
   model). v0.9.0 merged with CI red for both reasons.

   ```powershell
   & $gh pr checks <n> --watch
   ```

5. [ ] **Merge** with a merge commit, as earlier releases were, then
   fetch it and note the merge commit:

   ```powershell
   & $gh pr merge <n> --merge
   git fetch origin
   git log origin/main --oneline -1
   ```

6. [ ] **Tag the merge commit** with an annotated tag (every tag so far
   is annotated) and push it. Check it reached GitHub from git, not a
   web page:

   ```powershell
   git tag -a vX.Y.Z <merge commit> -m "vX.Y.Z: <title>"
   git push origin vX.Y.Z
   git ls-remote --tags origin vX.Y.Z
   ```

7. [ ] **Publish the GitHub release** with the CHANGELOG section as its
   notes. The section's links are relative to the repo, which a release
   page doesn't resolve, so they are pointed at the tagged files. The
   notes go to a git-ignored folder:

   ```powershell
   $v = "X.Y.Z"
   $raw = [IO.File]::ReadAllText((Resolve-Path CHANGELOG.md), [Text.Encoding]::UTF8)
   $m = [regex]::Match($raw, "(?ms)^## \[$([regex]::Escape($v))\][^\n]*\n(.*?)(?=^## \[)")
   $base = "https://github.com/dataloton/rapid-mmm/blob/v$v/"
   $notes = [regex]::Replace($m.Groups[1].Value.Trim(), '\]\((?!https?://|#|mailto:)', "]($base")
   New-Item -ItemType Directory -Force results | Out-Null
   [IO.File]::WriteAllText("$PWD\results\release-notes-v$v.md", $notes + "`n", (New-Object Text.UTF8Encoding($false)))
   & $gh release create "v$v" --verify-tag --title "Rapid MMM v$v" --notes-file "results\release-notes-v$v.md"
   ```

   `$m.Success` must be true; read the notes file before publishing. A
   release body is limited to 125,000 characters.

   Publishing the release starts `publish.yml`: it fails at once if the
   tag isn't `v` + the built version, then smoke-tests the wheel,
   publishes to TestPyPI and checks the install from there. The PyPI
   step waits for my approval in the `pypi` environment; approve it only
   once every earlier job is green. The workflow must be in the tagged
   commit, or that release doesn't publish.
8. [ ] **Publish to the official MCP Registry** once the version is on
   PyPI: the registry checks the PyPI package, whose description must
   carry the `mcp-name` line at the end of `docs/pypi_description.md`.
   Install `mcp-publisher` once
   ([adoption checklist](design/adoption_checklist.md#3-official-mcp-registry),
   step 1), then from the repository root at the tag:

   ```powershell
   $v = "X.Y.Z"
   (Invoke-RestMethod "https://pypi.org/pypi/rapid-mmm/$v/json").info.description -split "`n" | Select-String -SimpleMatch "mcp-name: io.github.dataloton/rapid-mmm" | Measure-Object | Select-Object -ExpandProperty Count
   ```

   It must print 1. Then:

   ```powershell
   mcp-publisher validate
   ```

   ```powershell
   mcp-publisher login github
   ```

   ```powershell
   mcp-publisher publish
   ```

   ```powershell
   curl.exe "https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.dataloton/rapid-mmm"
   ```

   The lookup must list version X.Y.Z. "Registry validation failed for
   package" means PyPI's description lacks the `mcp-name` line; "You do not
   have permission" means the name doesn't start with the logged-in
   account's namespace.
9. [ ] **After the release:** update anything outside the repo that
   names the version or the project (directory listings), and note it
   in STATUS.md.
