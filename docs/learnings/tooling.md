# Tooling and environment

Back to the [index](../LEARNINGS.md).

## MCP SDK 2.x

*2026-12-05, v0.1.* MCP Python SDK 2.x renamed `FastMCP` to `MCPServer`
(`mcp.server.mcpserver`), so the dependency is pinned to `mcp>=2.3,<3`.
A registered tool's schema is `tool.input_schema`, not `inputSchema`.

*2026-12-11, v0.10.1.* `MCPServer(name)` is what a client sees in the
handshake's `serverInfo`, and its `version` defaults to "". The server
kept its first name, "meridian-mmm", through the rename, with no
version, and Glama showed it. It is now
`MCPServer("rapid-mmm", version=__version__)`.
`tests/test_server_handshake.py` checks the real handshake over stdio,
the way a directory sees it, not the object's attributes.

## Git identity and attribution

*2026-12-05, v0.1–v0.2.* GitHub rejects a push whose commits expose a
private email (GH007), and commits made with a non-GitHub email (such as
`noreply@example.com`) don't count on the contribution graph: commits use
the account's noreply address
`365360299+dataloton@users.noreply.github.com`. Claude appeared in
GitHub's Contributors through `Co-Authored-By` trailers; commits no longer
carry those or any other attribution lines. After rewriting history, GitHub's contributor list is
cached and can take hours to update; a new push usually triggers the
recount.

## Committed CSVs use `\n`

*2026-12-05, v0.2.* Python's `csv.writer` writes `\r\n` by default.
Committed CSVs are written with `lineterminator="\n"`, or every
regeneration shows as a full-file diff.

## `.gitattributes` forces LF

*2026-12-08, v0.9.* This extends the CSV lesson above. With
`core.autocrlf=true`, Windows checkouts got CRLF while generators write LF,
so rerunning `generate_hb_data.py` showed sample B's four files as modified
with no content change. `.gitattributes` now sets `eol=lf` for `*.csv`,
`*.json`, `*.md`, `*.py` and `*.txt` (and `text=auto eol=lf` otherwise), so
checkouts are LF too. After adding it, files with no local edits were
deleted and checked out again to turn them LF. Don't run `git checkout` on
files with uncommitted edits to do this. Before the change, `git diff`
showed nothing for those files while `git status` still said modified.

## Patches from a shallow clone

*2026-12-05, v0.2.* `git format-patch` from a shallow clone applies
cleanly with `git am` on the full repo.

## CI actions on Node 24

*2026-12-06, v0.3.* The workflows moved to `actions/checkout@v7` and
`actions/setup-python@v7`, which run on Node 24. Probably because GitHub
is deprecating the Node 20 runtime for actions; the reason is not
confirmed.

## Verify GitHub state from git, not web pages

*2026-12-06, v0.2–v0.5.* GitHub pages fetched through caches can be hours
stale (the Actions page showed only run #1 long after later runs). Check
repo state with `git ls-remote` or a fresh `git clone`, and runs with the
API or `gh`. The dashboard renders client-side, so a simple page fetcher
sees an empty page: verify a Pages deploy in a real browser, or by the
workflow's result and the site's HTTP status. Pages itself needed only
Source set to GitHub Actions.

## GitHub CLI isn't on PATH

*2026-12-06, v0.8.* `gh` is installed and signed in, at
`C:\Program Files\GitHub CLI\gh.exe`, but neither Git Bash nor
PowerShell finds it by name. Call it by full path.

## Meridian runs off this laptop

*2026-12-06, v0.3–v0.8.* TensorFlow and JAX need AVX2, which this
laptop's FX-9590 lacks, so real Meridian fits run elsewhere. The v0.3
check of exported ROI against Meridian's `Analyzer` ran on Colab; in a
Colab notebook the kernel didn't see the editable install, so write the
script with `%%writefile` and run it with `!python`. The `pytest -m
meridian` runs for v0.7 and v0.8 were in a Linux test environment
(Meridian 2.2.2, TensorFlow 2.21, Python 3.12), not Colab.

## PyMC without a C compiler

*2026-12-06, v0.8.* There is no g++ here, so pytensor runs the model in
pure Python (about 0.2 ms per gradient step on the hb model, after
vectorising the shared maths). It works, slowly.

*Superseded 2026-12-23, v0.12.2.* That held for PyTensor 2. From 3.0
(2026-05-04) the default linker, `auto`, is Numba, which compiles the model
itself and comes with pip. The message "g++ not available" is still
printed, and is only a message. I didn't time a fit with a compiler: there
is none here, and the default wouldn't use it.

## Windows

*2026-12-06, v0.8.*

- Scripts that sample with several cores need an
  `if __name__ == "__main__":` guard: Windows starts worker processes by
  re-importing the script.
- Shell heredocs can mangle `\n` inside Python string literals; write
  such code with a file editor, or build the character with `chr(10)`
  (CRLF: `bytes((13, 10))`).
- The working tree is CRLF, blobs are LF. When building patches or
  blobs from Python, use binary I/O and normalise `\r\n` to `\n`;
  text mode adds carriage returns.
- Rewriting a JSON config with `json.dumps` reformats the whole file;
  edit it as text to keep a reviewable diff.

## Memory: at most two fits at once

*2026-12-06, v0.8.* On this 8 GB laptop, two coverage shards (2 × 4
chain processes) is the maximum. A third concurrent fit caused "LLVM
ERROR: out of memory" and killed the study. A shard process also grows
with every fit (555 MB after about 17 fits, 891 MB after 25), and with
two shards running that ended in a `MemoryError` at the 17th fit of one
shard. Starting a fresh process per dataset (the script resumes from its
JSON-lines file) avoids it.

## Environment of the final coverage run

*2026-12-06, v0.8.* `scratch/coverage_local/final/`: Windows 10, Python
3.12.10, 8 logical CPUs, 8 GB RAM; PyMC 6.4.0, pytensor 3.3.8, arviz
1.3.0, numpy 2.5.5, scipy 1.18.1. pytensor has no C compiler (`cxx`
empty), so the model runs in pure Python; OpenMP off. Two OpenBLAS builds
are loaded, numpy's 0.3.34 and scipy's 0.3.31.dev, each defaulting to 8
threads; `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`,
`NUMBA_NUM_THREADS` and `PYTENSOR_FLAGS` were all unset. Two fits ran in
parallel (2 shards x 4 chain processes = 8 processes, each able to start
2 x 8 BLAS threads, on 8 cores), until one shard ran out of memory; its
last 9 datasets then ran alone.

## Speed: local beats Colab's free CPU

*2026-12-06, v0.8.* About 4 minutes per dataset here (median 220 s with
two fits side by side, 219 s alone, so running two at once roughly
halved the wall time at no cost per fit). Colab's free CPU runtime took
about 22 minutes per dataset (2 cores for 4 chains), so 50 datasets
would have taken about 20 hours there.

## History of the coverage study

*2026-12-06, v0.8.* The first 8 datasets ran with the leaky
scaling and were set aside. The rerun on the fixed code reached 26 of 50
and was **moved to Colab for run time, before any coverage figure had
been computed** (no interval had been compared with the truth); my
progress report then said 4 of 50, which was a stale count. Colab
turned out about 6 times slower, so the study came back to this
laptop. Seeds rerun here no longer matched those 26 (see
[reproducibility.md](reproducibility.md#pymc-hb)), and with no
explanation in the code all 50 were rerun from scratch. Colab ran 6
seeds as a cross-environment check.

## Mermaid diagrams on GitHub: top to bottom, wider wrapping

*2026-12-07, v0.8.* GitHub scales a Mermaid diagram down to the column
width (839 px at a 1400 px window), and it wraps box text at 200 px, more
tightly than a stock Mermaid build. Measured in GitHub's own renderer
(Mermaid 12.3.0, run locally, see below):

| Architecture diagram | Size | Shown at |
| --- | --- | --- |
| Left to right (before v0.8 docs) | 1,855 × 576 | 45%: labels hard to read |
| Top to bottom | 836 × 1,320 | 100%, but the lower boxes wrap almost a word per line |
| Top to bottom, `wrappingWidth` 400 | 906 × 1,008 | 92%, each box keeps its written lines |

So: use `flowchart TB` for anything with more than three or four steps
in a row, start the diagram with
`%%{init: {"flowchart": {"wrappingWidth": 400}}}%%`, and break long
labels with `<br/>`.

A stock Mermaid preview is not enough: Mermaid 11 locally gave
different sizes from GitHub's (901 × 950 for the same top-to-bottom
diagram). To preview exactly, serve a copy of GitHub's viewer page
(`viewscreen.githubusercontent.com/markdown/mermaid`, its
`mermaidMarkdown-*.js` and the lazy-loaded `<id>-*.js` chunks) from
127.0.0.1 with `data-github-hostname="github.localhost"`, embed it in a
local page, and post it `{"type": "render:cmd", "identity": <hash>,
"body": {"cmd": "code_rendering_service:data:ready",
"code_rendering_service:data:ready": {"data": <diagram text>,
"width": 839}}}`. It renders once per load, so reload it for each
diagram.

## CausalPy needs its own environment

*2026-12-08, v0.9.* CausalPy 0.9.0, the latest, requires `pymc<6`,
`pytensor<3` and `arviz<1.0`. PyMC-Marketing 1.5.0 runs on PyMC 6.4,
PyTensor 3.3 and ArviZ 1.3 (`.venv-pymc`), so the two can't share an
environment. CausalPy lives in `.venv-causalpy`, and the server runs it
in a separate process (`RAPID_MMM_CAUSALPY_PYTHON`). PyFixest 0.70.1
has no PyMC dependency and installs into `.venv-pymc`.

## No JAX here, so no NumPyro

*2026-12-08, v0.9.* NumPyro needs JAX, and JAX, like TensorFlow, needs
AVX2, which the FX-9590 lacks (`IsProcessorFeaturePresent(40)` is 0; AVX
is present). The NumPyro sampler option is built and its fallback tested
here; its timings come from a Linux environment
(`scripts/numpyro_timing.py`).

## Renaming a package without breaking old imports

*2026-12-08, v0.9.* `meridian_mcp` became `rapid_mmm`. A one-file shim
package keeps `meridian_mcp` importable: its `__init__` warns
(`DeprecationWarning`) and adds a meta-path finder that maps
`meridian_mcp.<x>` onto the already-importable `rapid_mmm.<x>`, so both
names give the same module objects (class identity holds). A plain
`from rapid_mmm import *` would have missed `import meridian_mcp.results`.
The editable install has to be reinstalled under the new distribution
name (`pip uninstall meridian-mcp`, then `pip install -e .`) in every
environment that had it.

## Warm up before timing a fit

*2026-12-08, v0.9.* The same tiny PyMC-Marketing fit (business C, 20 + 20
draws, 2 chains) took 90 s the first time in a fresh environment and 25 s
the next, with the same seed and data: the first fit pays one-off costs
(imports, PyTensor compilation and caching). `scripts/numpyro_timing.py`
runs an untimed warm-up fit per engine before the timed ones, times only
the sampling call, and repeats each configuration (3 times by default,
same seed and data) to report the median and min-max with the machine's
CPU, cores, RAM and library versions. With pinned threads the repeats
gave identical draws and times within 0.1 s here.

## NumPyro is optional and falls back

*2026-12-08, v0.9.* `"nuts_sampler": "numpyro"` in a fit config asks PyMC
to sample with NumPyro. Whether it can run is checked in a child process
(`speed.sampler_available`), because JAX built for AVX2 can't be imported
on this laptop, and importing it in the fit's own process isn't safe. If
it can't run, the fit uses PyMC's own sampler and the export's notes say
so: a fallback is never reported as a NumPyro timing. The PyMC-based fit
commands also pin BLAS/OpenMP to one thread before numpy loads
(`RAPID_MMM_THREADS=auto` leaves the defaults).


## NumPyro needs one host device per chain

*2026-12-08, v0.9.* JAX sees one CPU device by default, so NumPyro ran four
chains one after another: on a 2-core Linux box hb took 150 s with NumPyro
against 44 s with PyMC, and PyMC-Marketing didn't finish one run in 15
minutes. `numpyro.set_host_device_count(chains)` (or
`XLA_FLAGS=--xla_force_host_platform_device_count=N`) must run before JAX
loads; the timing script's child sets it first, and `resolve_nuts_sampler`
sets the flag, or notes that JAX was already loaded.

*2026-12-10, v0.10.0.* The full run on a GitHub runner
(`data/business_c/numpyro_timing_gha.json`, run 48647847791; 4 vCPU on
2 cores) measured hb at 54.0 s with PyMC and 39.8 s with NumPyro, and
PyMC-Marketing at 124.0 s and 225.3 s (medians). These are measurements,
not a speed comparison: NumPyro's chains may have run sequentially.

- Both NumPyro rows carry the "JAX was already loaded" note. It fires
  whenever `jax` is imported, even when the timing child has already
  set the device count with `numpyro.set_host_device_count`. So the note
  doesn't show sequential chains.
- The job log doesn't show parallel ones either. It has no chain_method
  line, and no NumPyro warning about running chains sequentially; the
  absence of a warning isn't proof.
- PyMC ran 2 chains at a time on the runner's 2 physical cores: its log
  says "4 chains in 2 jobs".
- **The rule:** don't state that either backend is faster until the
  chain mode is recorded. Recording `jax.local_device_count()` and the
  chain method in a NumPyro fit's diagnostics is proposed for v0.11.


## Edit code with the Edit tool, not scripted replacements

*2026-12-08, v0.9.* I made code edits with a Python script (through Bash)
that replaced strings in source files. An escape in the
replacement text, such as `\\n` meant to arrive as the two characters `\n`,
reached the file as a real newline, leaving an unterminated string literal.
It happened three times in one session: in `export_common.py` twice and in
`tests/test_health.py`. The same thing makes the script's search text miss,
because `\n` in the file no longer matches what the script searches for.

Rule: make code edits with the Edit tool (or write the whole file with
Write), never with scripted `str.replace` through a shell. When a scripted
edit is unavoidable (bulk prose in docs), keep backslashes out of it, and
run `python -m py_compile` on any edited `.py` file before running tests.

**A replace-all can join lines too** (2026-12-11, v0.11). In the voice
rewrite, one replace-all with the Edit tool, removing " (Youssef)" across
`docs/DECISIONS.md`, joined nine "Date" lines with the "Decision" line
after them. The diff's line count showed it. After any replace-all,
compare the file's line count with the original's, and grep for the
joined pattern; prefer one edit per occurrence for line-final text.

## The release checklist lives in docs/RELEASING.md

*2026-12-09, v0.9.* There was no release checklist anywhere (README,
CHANGELOG, docs, .github), so release steps were reconstructed each time.
`docs/RELEASING.md` lists them:
- the full suite, plus the opt-in marker suites in their own environments
  (Meridian off this laptop);
- the CHANGELOG, and the version in both `pyproject.toml` and
  `__init__.py`;
- a scan for client data and for files over 50 MB, run after staging,
  because `git ls-files` doesn't see untracked files;
- docs figures checked against regenerated outputs.

I tag the release myself.

## Client names live only in a git-ignored file

*2026-12-09, v0.9.* The first draft of the release checklist named a
client's audit folder as an example of what to keep out of the repo, so
the checklist itself leaked the name (review R19). Committed files never
name a client, not even as an example: examples are generic (`*-audit*`).
The names the scan looks for are in `.client-names.txt` at the repo root,
one per line, git-ignored. The scan reads that file and checks staged and
tracked paths (`Select-String -SimpleMatch`) and contents
(`git grep --cached -i -F`). Both checks were shown to catch the old line
before use. A search of every commit, file path, commit message and ref
found no other client name in history.

## CI runs elsewhere, with only .[dev] installed

*2026-12-09, v0.9.1.* CI failed on `main` after the v0.9.0 merge for two
reasons a local run couldn't show. Every local environment had numpy, but
`.[dev]` didn't list it, so collecting `test_shape_identification`
aborted the run. And saved models held this laptop's absolute paths: hb's
`meta.json` stored `base_dir` as `C:\Users\...`, so `load_saved` failed
anywhere else; Robyn's `job.json` (`python`) and `RobynModel-*.json`
(`plot_folder`) held them too, unused but leaking the folder layout.

- **Code fix:** hb saves `base_dir` relative to the model folder and
  resolves it on load. An older save whose absolute path doesn't exist
  falls back to the longest tail of that path found under the model
  folder's parents. The Robyn fit blanks `python` and keeps only
  `plot_folder`'s last folder name after R finishes.
- **Metadata change:** business C's three files were rewritten the same
  way, with no refit.
- **Test change:** `tests/test_portable_paths.py` loads a saved hb model
  copied to a temp folder, and scans committed data for `C:\Users`,
  `/Users/` and `/home/`. All five tests failed on the old code and data.
- **Check:** verify in a fresh venv with only `pip install -e ".[dev]"`,
  run from a copy of the repo in another folder.
- `docs/RELEASING.md` now has the same scan, and requires CI to be green
  on a pull request before merging.

## A case-insensitive file system breaks generators that rely on case

*2026-12-09, v0.10.* Business E's generator writes `m.pkl` / `s.pkl` (the
seed) and later `M.pkl` / `S.pkl` (the panel) in one folder. On Windows
the second overwrote the first and step 03 failed with
`int() argument ... 'Series'`. `fsutil setCaseSensitiveInfo` isn't
supported here. Fix in our copy only: rename the seed pickles `seed_*.pkl`.
Then it reproduced v6 exactly (`scripts/business_e_compare.py`: JSON and CSV
byte for byte, both workbooks cell for cell). Reproduce before using a
third-party generator's output, and keep the originals untouched with a
hash manifest (`data/business_e/source_manifest.json`).

## A fit must run this checkout's code

*2026-12-09, v0.10.* The venvs have rapid-mmm installed editable from the
datalton checkout, so a fit started in a worktree without
`PYTHONPATH=src` imports datalton's package; two runs did on 2026-12-09.
Every `main_fit` (hb, PyMC-Marketing, Meridian, Robyn) now calls
`rapid_mmm.checkout.require_checkout(config)`, which stops when the config
sits in a rapid-mmm checkout that the imported package isn't in (a config
outside any checkout isn't checked). The fit scripts (business C and D
Meridian, hb coverage, NumPyro timing) call the standalone
`scripts/checkout_guard.py` at start-up, which works even against another
checkout's older code. Limit: the commands' check lives in the package, so
it protects only once the imported checkout has it (after merging and
reinstalling); until then, run fits with `PYTHONPATH=src` or through the
scripts.

## The release scan reads tracked files only; scan untracked ones before staging

*2026-12-09, v0.10.* `git grep --cached` sees staged and committed files,
so a name in a new, untracked dataset passes it. Before staging, run the
same scan with `git grep --untracked`, and check it can fire (a planted
file was caught). A dataset's supplier name goes in `.client-names.txt`
(business E's former name was added). A received original changed in
place keeps its received hash beside the new one in the manifest
(`sha256_received`), and the test allows exactly those files to differ.

## Meridian-only code needs a cloud check before a fit is planned on it

*2026-12-09, v0.10.* The per-channel carryover prior for Meridian was
written and reviewed here, where Meridian can't import (no AVX2), so only
its channel ordering was tested. The cloud run then failed at
`PriorDistribution`: a TF Beta built from Python float lists is float32,
and Meridian 2.2.2 expects float64. `build_model` now builds it with
Meridian's own backend (`backend.tfd.Beta`) and float type
(`backend.np_float_dtype`), and `tests/test_meridian_plan.py` (`-m
meridian`) builds business D's plan config and checks alpha_m's dtype and
per-channel prior means. Before planning a fit on a Meridian-only code
path, run its `-m meridian` test in the cloud environment first.

The test itself then failed there: under Meridian 2.2.2's JAX backend a
distribution's `dtype` is a NumPy type, which has no `as_numpy_dtype`
(TensorFlow's `DType` has). The check now reads
`np.dtype(getattr(dist.dtype, "as_numpy_dtype", dist.dtype))`, which
accepts either and still rejects float32. This was a test fix (the test
was wrong, not loosened), and it passes in the cloud (`-m meridian`: 1
passed). Don't assume TensorFlow types in code meant for any Meridian
backend.

## Scans of committed files don't see new data until it's committed

*2026-12-09, v0.10.* `tests/test_portable_paths.py` scans `git ls-files
data`, so business E's new files passed every run before they were
committed, including the per-commit dry runs (which stopped before the
dataset's commit). Once committed, the scan found the original authoring
workspace's absolute paths in the generator copies' annotations and in the
verbatim source files. Before committing new data, run the suite in a
dry-run clone after the last commit (or with the files added as
intent-to-add, `git add -N`), so every scan of tracked files sees them.

Fixed the same day (my decision, in
[DECISIONS.md](../DECISIONS.md#business-es-absolute-paths-become-relative-like-the-rename)):
the copies' comments no longer name the workspace, and the received
originals' paths became relative (`../` and the folder: each script runs
one level below the workspace root). Each changed original keeps its
received hash (`sha256_received`), so the test allows exactly those files
to differ from the zip, as for the rename. The scan wasn't narrowed. The
reproduction check (generate, then compare) still passes, since it runs
the copies and compares outputs, not scripts.

## Check a new module's name is free before writing it

*2026-12-10, v0.10*

The Phase 3 grader was first written as `src/rapid_mmm/evidence.py`, with
tests in `tests/test_evidence.py`. Both names already existed: the
benchmark/MTA module and its tests. The write tool replaced them without
complaint, because both had been read earlier in the session. The new
tests passed, and the full suite caught it at collection: 7 modules failed
to import `Benchmark` and `_fp`.

- **The fix:** both files were restored from HEAD (identical blobs, checked
  against every clean clone in the scratchpad), and the grader moved to
  `rapid_mmm/grades.py` with `tests/test_grades.py`.
- **The rule:** before creating a file, list the target path (`git
  ls-files <path>`, or `ls`). Run the full suite, not only the new tests,
  before reporting a new module done.

## A hand-started workflow must be on the default branch first

*2026-12-10, v0.10.0.* The NumPyro timing moved to a GitHub runner
(`.github/workflows/timing.yml`), because this laptop has no AVX2 for
JAX. GitHub's manual-run page says "your workflow must be in the default
branch" for a `workflow_dispatch` workflow. Once it is there, `gh
workflow run <file> --ref <branch>` runs it on another branch.

- **The rule:** a new hand-started workflow reaches `main` alone, through
  a small pull request, before its first run. Never add a push or
  pull_request trigger just to register it. `tests/test_timing_workflow.py`
  fails on any trigger other than `workflow_dispatch`.
- Dispatch inputs reach the shell through `env`, never as `${{ inputs.x }}`
  inside a `run` line: a free-text input would be pasted into the command.
- The workflow pins the library versions recorded in the partial v0.9
  timing (the test checks the pins against its `machine.versions`). Two
  timings then differ only in the machine.
- Committed timings are historical records: the GitHub run is written as
  `numpyro_timing_gha.json` (the artifact already has that name) beside
  the v0.9 `numpyro_timing.json`, which is never overwritten (my
  decision). The script's default output was that committed file; it is
  now the git-ignored `results/numpyro_timing.json`, and
  `test_the_default_output_is_git_ignored_and_outside_data` fails if the
  default points under `data/`, at a tracked file or at a path git
  doesn't ignore. The script records AVX2 and the runner
  (image, run link, commit), so a NumPyro fallback or the wrong commit
  shows in the file.

## uv resolves every extra together: declare the ones that conflict

*2026-12-11, v0.10.1.* Glama's build ran `uv sync` and failed: uv
resolves one lockfile for every extra, on every Python version the
project allows. The engine extras can't all live together:
- pymc (PyMC-Marketing 1.5, PyMC ≥ 6.4) and causalpy (CausalPy 0.9,
  PyMC < 6);
- pymc and meridian (ArviZ ≥ 1.2 against < 0.20).

pip never saw this, because nobody installs every extra at once; each
engine runs in its own environment.

- **The rule:** declare incompatible extras under `[tool.uv] conflicts`.
  Check with `uv lock` in a fresh clone, then `uv sync` and
  `uv run rapid-mmm-server`.
- **Bounding `requires-python` doesn't fix it.** uv's message named the
  3.14 split, but `>=3.12,<3.14` failed the same way on 3.12. With the
  conflicts declared, the lock resolves with or without the bound. The
  bound stays because it states the versions CI tests.
- uv isn't installed here: install it into a scratch venv
  (`py -3.12 -m venv`, then `pip install uv`), with `UV_CACHE_DIR` in the
  scratchpad.

## Search wrapped prose across line breaks

*2026-12-11, v0.10.1.* A search for "19 entries" missed the CHANGELOG's
count: the phrase was wrapped, with "It holds 19" at a line end and
"entries" on the next line. The same section said "(20 entries)"
elsewhere, so the two numbers disagreed unseen.

- **The rule:** before saying a phrase isn't in hard-wrapped Markdown,
  search with newlines allowed between the words. Use the Grep tool's
  `multiline` with `19\s+entries`, or search for the number alone with
  its context.
- A count that appears in several places can disagree; check every place
  that states it, against the source (here, the entry files on disk).

## A test holds the version to the CHANGELOG

*2026-12-13, v0.11.0.* v0.11.0 was tagged with `pyproject.toml`,
`__version__` and `CITATION.cff` still at 0.10.1, and the CHANGELOG's
section still "Unreleased". Both live dashboard pages read the installed
package's version, so they said "Built with rapid-mmm 0.10.1". The
checklist in `docs/RELEASING.md` listed the bump, but nothing checked it.

- **The rule:** `tests/test_version.py` fails when the latest dated
  `## [X.Y.Z] - YYYY-MM-DD` heading and the three version fields differ.
  It fails once the CHANGELOG is dated and a field is forgotten; it
  can't catch a release whose CHANGELOG is left "Unreleased" too, so
  the checklist still dates it.
- The fix came after the tag, so the v0.11.0 tag and its source archives
  still say 0.10.1. Nothing is published to PyPI; the pages rebuild from
  `main`.

## Test the installed wheel, not the checkout

*2026-12-13, v0.11.2.* Every test runs from a checkout, where
`models.DEFAULT_DATA_DIR` (`parents[2] / "data"`) is the repository's
`data/`. In a wheel installed into a fresh environment it is
`site-packages/../data`, which doesn't exist, so `list_models` and a
dashboard with no options stopped. `twine check` passed, every command's
`--help` worked, and the report, `dashboard --run` and the diagnosis all
ran, because they read files the user passes in.

- **The fix (code):** the wheel ships `data/models.json`, its five
  sample folders and sample A's `report.json` as `rapid_mmm/sample_data`
  (hatch `force-include`); `default_data_dir` prefers it when present, so
  a checkout is unchanged. Nothing may write there: `registry.register`
  refuses with what to set instead.
- **The check:** `scripts/smoke_wheel.py`, run with a fresh
  environment's Python from an empty folder. Against a wheel built from
  the old code it fails four checks (server, dashboard, report,
  read-only). `tests/test_packaging.py` keeps the build configuration in
  step with `data/models.json` without building.
- **The sdist** carried everything tracked: `.claude/`, `.github/` and
  80 MB of synthetic businesses (33 MB compressed). It now holds the
  source, the samples and the notices (1.7 MB), and the wheel is built
  from it, which checks it has what the build needs.

## twine check can pass a README it didn't render

*2026-12-13, v0.11.2.* `twine check --strict` printed PASSED for the
README while `readme_renderer[md]` was missing: it only warns that the
Markdown renderer isn't available. The current extra builds `comrak`
from Rust, which failed here (no Windows wheel for Python 3.12 and no
working linker). `readme_renderer` 43 with `cmarkgfm` installs from
wheels and renders as PyPI did. Rendered that way, the PyPI page had 28
relative links and one image that PyPI can't resolve, `#anchor` links
(PyPI adds no heading ids) and a Mermaid block shown as code.
`hatch-fancy-pypi-readme` rewrites them at build time;
`tests/test_packaging.py` applies the same substitutions to README.md
and fails on any relative link or Mermaid block left.

## PyPI renders dollars as maths

*2026-12-13, v0.11.3.* On the published 0.11.2 page, "\$66,300 to
\$109,000" showed as maths. PyPI's HTML was correct; the page loads
MathJax 3.2.2 with `inlineMath` set to `$…$` and `\(…\)`, which pairs any
two dollars in one paragraph, across lines too. My rendering check read
the HTML only, so it missed it.

GitHub treats `\$` as a plain dollar. On PyPI it isn't enough: Markdown
turns `\$` into a bare `$`, which MathJax still pairs. `\\$` gives `\$`
in the HTML, and MathJax (escapes on by default) shows it as a dollar.
So the README writes `\$`, and a hatch-fancy-pypi-readme substitution
turns every `\$` into `\\$` for PyPI only. `tests/test_packaging.py`
fails on any unescaped dollar in the README's prose or in the docs it
links to, and on any dollar on the PyPI text that isn't `\\$`.

## MCP tool errors reach the client only as ToolError

*2026-12-13, v0.11.3.* In the v0.12 readiness audit, 21 of 29 bad tool
calls came back to the client as `Error executing tool <name>` and
nothing else. That included calls whose messages were carefully written,
such as "Unknown channel 'nope'. Known channels: search, social, tv".

I checked it with a three-tool server on mcp 2.3.0:

| the tool | `is_error` | text the client saw |
|---|---|---|
| raises `ToolError(msg)` | true | `Error executing tool …: <msg>` |
| raises any other exception | true | `Error executing tool …` |
| returns `{"error": …}` | false | the JSON |

The SDK says so in `UnexpectedToolError`'s docstring: nothing from the
original exception reaches the client. The real message goes to the
server's stderr, which a Claude Desktop user never sees.

The rule:
- a tool's expected failures must be raised as `ToolError` (v0.12: one
  wrapper turns our `UserFacingError` into it);
- never return an error dict, which reads as a success.

`scripts/error_inventory.py` lists every error site with an AST scan and
writes `docs/design/error_inventory.csv`, so the table is regenerated by
running it rather than pasted. In v0.12 the same scan backs the test that
every user-facing error says what happened, why and what to do next.

## uv ignores Requires-Python's upper bound

*2026-12-13, v0.11.3.* On this laptop `uv tool install "rapid-mmm[report]"`,
with no `--python`, used Python 3.15.2 ("first executable in the search
path"). It selected `rapid-mmm==0.11.2 [compatible]` from
`https://pypi.org/simple/`, although its metadata says
`Requires-Python <3.14,>=3.12`. The installed files match the PyPI wheel's
RECORD, so this was the genuine package. `uv pip install` behaved the same
way, while `py -3.15 -m pip install` refused.

uv's resolution docs say it "only considers lower bounds and ignores upper
bounds entirely" ([resolution](https://docs.astral.sh/uv/concepts/resolution/)).
It does this for the package being installed too, not only for
dependencies.

So an upper bound stops pip users and nobody else. The core ran on 3.14
and 3.15 anyway, so v0.12 drops the bound and gives each engine extra its
own Python markers instead.

## Notices go out through the error boundary

*2026-12-13, v0.12.* The one-time registry move needs to tell the user
something that isn't an error. A `warnings.warn` would reach the server's
stderr, which a Claude Desktop user never sees, and the CLI would print
it in Python's warning format.

So the move queues a `Notice` (the same three parts as an error), and the
two boundaries deliver it:
- the CLI prints it once, after the command;
- the MCP wrapper adds it to the result of the call that caused it: a
  `notices` list in a dict result, extra text content otherwise, or
  appended to the error text when the call fails.

In a long-running server a queued notice could otherwise ride on the next,
unrelated call. The wrapper takes the queue in a single `finally` around
the tool call, so every path empties it: success, a `ToolError`, a
`UserFacingError` and an internal bug. Five tests run each path through
a real client and then a normal call that must not carry the notice. With
the `finally` taking nothing, seven tests failed.

## Move user records only when every hash matches

*2026-12-13, v0.12.* The bundled samples used to keep their experiment
registry inside the installed package, which an upgrade replaces. v0.12
keeps it in the user folder and moves an old one out once:
- every file is hashed before and after the copy, and any mismatch leaves
  the original where it was;
- an existing registry in the user folder is never overwritten or merged:
  the package's copy goes beside it under a dated name, and the message
  names both folders;
- a failure part-way (a locked file on Windows) puts the original back,
  says where the records are, and the next run tries again.

The copy goes to a hidden staging folder first, then two renames swap it
in, so no state leaves half the files in each place. A test for each
guarantee failed with its protection removed.

## Microsoft Store Python redirects AppData

*2026-12-13, v0.12.* Python from the Microsoft Store writes
`%LOCALAPPDATA%` files into its own package folder
(`…\Packages\PythonSoftwareFoundation…\LocalCache\…`). A message naming
`%LOCALAPPDATA%\rapid-mmm` would send the user to an empty folder. The
Python 3.12 docs (section 4.2.1.1) say `os.path.realpath()` finds the
real path of an existing file. So `real_path` creates the folder first
and then resolves it, and every message names that resolved path.

## Engine extras carry Python markers

*2026-12-13, v0.12.* Each engine supports its own range of Pythons, and
pip resolves an extra as a whole: one package that can't install fails
the entire install. So each extra's requirements carry markers:
- Meridian: `python_version < '3.14'` (its README: Python 3.11–3.13);
- PyMC-Marketing: `< '3.15'`;
- CausalPy: `< '3.15'`. It pulls numba through pytensor, and numba
  refused to build on 3.15.2 ("only versions >=3.10,<3.15 are supported").

On a Python outside the range the extra installs nothing, and the first
command that needs it says which versions it runs on and gives the exact
commands for the user's install route:
- uv tool: `uv tool install --python 3.13` with the extras it already has;
- uv: `uv venv` plus `uv pip install --python`;
- pip: `py -3.13 -m venv` or `python3.13 -m venv`, then the new
  environment's own Python with `-m pip install`, so PowerShell's
  execution policy never meets `Activate.ps1`.

The new environment is named after the extra (`.venv-meridian`), so an
existing `.venv` is never reused.

*Superseded 2026-12-24 by*
[A default install that clashes with another extra](#a-default-install-that-clashes-with-another-extra):
`[standard]` installed the engines that can share one environment. It
installed cleanly on 3.12, 3.13, 3.14 and 3.15 (uv, from the built
wheel), with Meridian only on 3.12 and 3.13. There is no `[all]`:
PyMC-Marketing and CausalPy each need their own environment, so a name
that promises every engine couldn't deliver it.

## Check an extra where its packages are needed, not before the gates

*2026-12-13, v0.12.* I put `require_extra("hb")` first in
`rapid-mmm-fit-hb`, before the checkout guard and the data-readiness
gate. Neither needs hb. So the tests for the guard and the gate failed
wherever hb isn't installed, which includes CI (`.[dev,report]`). On the
3.15 suite they looked like "hb can't install on 3.15". It can: PyMC
6.5.0 with numba 0.68.1 installs and samples there. A skip would have
hidden a real regression. The check now runs at the start of `fit()`,
before the config is parsed or PyMC loads, and the tests are as on main.
Rule: before skipping a test on a Python version, install the dependency
there and see if it really fails.

## One registry per packaged sample

*2026-12-13, v0.12.* With two packaged samples, one `experiments/`
folder in the user folder would mix their records. Sample A keeps
0.11's `experiments/`, and business C gets `business_c/experiments/`
beside it.

## Every text write goes through one helper

*2026-12-13, v0.12.* The two tuned hb JSON files (`model_info.json`,
`hb_model/meta.json`) were CRLF in my working copy. Git would have stored
them as LF, so the bytes in the repository differed from the bytes on my
disk. The cause was in the package: on Windows, `Path.write_text` and
`open(..., "w")` turn every `\n` into CRLF unless they're given
`newline="\n"`. 23 writers didn't pass it.

- Every text write now goes through `rapid_mmm.textfiles`:
  `write_text(path, text)` and `open_text(path)` write UTF-8 with LF.
  `tests/test_text_writes.py` parses the package and fails on any
  `.write_text()`, text-mode `open(..., "w"/"a"/"x"/"+")`, csv writer or
  `to_csv` that doesn't go through them or set `lineterminator="\n"`.
  Before the change, the scan listed 39 sites.
- Only new writes change. Existing registry records and exports are never
  rewritten to convert them. The two hb files were rewritten as LF before
  their first commit, so the committed bytes are the ones on disk.
- Old CRLF files still verify:
  - `export_common.data_fingerprint` and `derived_data.sha256` normalise
    CRLF to LF;
  - a run record's 8-character name is hashed once, from the text it was
    written with, and nothing hashes the file again;
  - the registry's move out of the package compares each copy with its
    own original, byte for byte.

  Tests load a CRLF copy of a committed registry record and of a run
  record, check that each reads the same as the LF copy, and check that
  the registry record moves unchanged. A planted move that rewrote line
  endings was caught by the move's own checksum.
- `.gitattributes` already fixed `eol=lf` for csv, json, md, py and txt,
  which overrides `core.autocrlf`. A checkout with autocrlf=true and one
  with autocrlf=false gave the same bytes for all 612 files. A wheel built
  from the Windows checkout ships the same bytes as both checkouts for
  all 51 packaged sample files. npz, ttf, xlsx, gif, pdf and pkl are now
  marked `binary` by name rather than left to git's guess, and
  `tests/test_line_endings.py` checks the attributes and that no tracked
  or staged data CSV or JSON (`git ls-files`, what a commit would hold)
  has CRLF on disk. Untracked files are out of scope until added. The originals under
  `data/business_e/source/` keep their received bytes (`-text`).

## Pin the PyPI page's images and links to the release tag

*2026-12-14, v0.12.* hatch-fancy-pypi-readme rewrote the README's
relative images and links to `main`, so a release's PyPI page would show
whatever `main` held later, and an image renamed or removed after the
release would break it. Every substitution now names the tag `v` + the
version (raw.githubusercontent.com for images, `blob/<tag>/` for links,
`blob/<tag>/README.md#…` for anchors and the Mermaid stand-in).
`tests/test_packaging.py` checks two things: the tag in each
substitution equals the package version, and every link to a file in the
repository in the rewritten README names that tag. Links to GitHub's own
pages (CI badge, issues, Discussions, the clone URL) have no ref and are
skipped.

The tag is bumped with the version (RELEASING.md, step 2). It exists
before PyPI shows the page, because `publish.yml` builds only once the
GitHub release is published. Before tagging, the URLs don't resolve, so a
local preview shows broken images.

## A sample's report run is a dated file it points to

*2026-12-14, v0.12.* Business C's `report.json` listed the v0.8
`hb_before`, which fails health. The report then left hb out and had no
regional model. I didn't rewrite it. `report_2026-12-13.json` holds the
four models the sample loads and grades (hb as the tuned refit), and
`workspace.json`'s `report_run` points to it. Both files ship with the
sample.

`tests/test_default_sample.py` checks that the report run, `grading.json`
and `models.json` name the same (engine, export) pairs, and that the old
run is kept. With the pointer on the old run, the test fails on
`hb_before`. The new run's report has 45 slides against 29, because hb
brings the regional slides. Its snapshot isn't recorded yet, so the
report tests still build business C from `report.json`.

## The rapid-mmm command: subcommands return their exit status

*2026-12-14, v0.12.* `rapid-mmm` (`rapid_mmm.cli`) picks the subcommand by
hand instead of argparse subparsers, so an unknown name gets a three-part
message with the nearest name, and each subcommand's module loads only
when it runs.

- **Exit status.** `scripts/error_inventory.py` reads
  `raise SystemExit(code)` as an error site with no message (only a
  literal number is skipped), so the test that allows no plain sites
  fails. A subcommand returns its status; `cli.main` returns it; the
  installed command passes it to `sys.exit`.
- **Output.** A `print(..., file=...)` is also an error site. Subcommands
  print their findings to stdout; only the boundary writes to stderr.
- **Usage errors.** argparse's own are a usage line and exit status 2.
  `cli.common.Parser.error` raises a `UserValueError` instead, so a
  misspelt flag gets what happened, why and `--help`.
- **Help.** `cli.common.parser` builds each subcommand's parser, so
  every `--help` names the extra, an example and the docs link; one
  parametrised test covers every name in `cli.SUBCOMMANDS`.

## doctor without installed metadata

*2026-12-14, v0.12.* In my development environment rapid-mmm is installed
from another checkout and this one is on `PYTHONPATH`, and the first
`doctor` listed extras from whatever that installation's metadata said.
Where there is no metadata at all (`errors._extra_requirements` returns
nothing) `installed_extras()` is empty, which would read as "nothing is
installed". `doctor` then looks for the extra's packages
(`errors.MODULE_EXTRAS`) with `importlib.util.find_spec`, which imports
nothing, and says it is running from source.

Asking R for Robyn's version starts `Rscript` and takes seconds, so it is
one function (`doctor._r_for_robyn`) that the tests replace; with it, 15
tests took 17 s.

doctor never imports an engine: AVX2 and Python limits come from
`errors.engines_this_python_cant_run`, which asks the system.

## doctor: uv's copy of the command is this install

*2026-12-14, v0.12.* My first real run of `doctor` from a `uv tool`
install warned that "typing rapid-mmm runs another copy first", naming
the file in `.local\bin`. It isn't another copy. uv's docs say ("Tool
executables", read 2026-12-14): "Tool executables are symlinked into the
executable directory on Unix and copied on Windows." The check compared
the two paths with `os.path.samefile`, which is true for a link and false
for a copy, so every `uv tool` install on Windows got the warning.

The rule now: the command PATH finds first is this install's when it is
the same file or has the same bytes. A command starts the Python it was
written for, so a copy with the same bytes starts this install, and
another install's command differs. On this laptop uv's copy and the
tool's own `Scripts\rapid-mmm.exe` are byte for byte the same, and a
scratch environment's `rapid-mmm.exe` differs from both. I didn't use
uv's bin folder as the test (`UV_TOOL_BIN_DIR`, `XDG_BIN_HOME`,
`XDG_DATA_HOME/../bin`, `~/.local/bin`): a different install can sit in
that folder too.

Two tests, one per case; the different-install one uses two files of the
same size, so only the bytes tell them apart.

**The R path.** The Windows lookup for Rscript globs
`C:/Program Files/R/R-*/bin/Rscript.exe` and returns the path with both
separators. doctor prints it through `os.path.normpath`; R is still
started by the path as found.

**A test must call the real function.** My first version of the R-path
test called `doctor._r_for_robyn()`, which the test file's autouse
fixture replaces, so it failed before the fix for the wrong reason (the
stand-in returns no path). It now calls the function saved before the
fixture runs (`REAL_R_CHECK`), and fails without the fix on the path
itself.

## A "nothing was written" test compares before and after

*2026-12-14, v0.12.* `rapid-mmm sample` writes its grade files to the
user folder. The first test asserted that
`data/business_c/grades_output` didn't exist. It failed, but because I
had earlier called the `grade_models` tool from this checkout, which
writes there by design (the folder is git-ignored). The test now lists
every file of the sample with its modification time before and after the
command and compares the two. With the command's output folder pointed
back at the sample, it fails.

The same command prints text the tools wrote, which holds characters a
Windows code page lacks (the comparison's summary has an en dash; other
text has U+2212 and R²). When output is piped, Python encodes with the
code page and stops with UnicodeEncodeError. `cli.main` sets
`errors="replace"` on stdout and stderr, so such a character prints as
"?" there, and prints as itself in a terminal.

`sample` and `start` take their figures from `compare.compare_models`
and `grading.grade_models`, and the test compares each printed ROI with
the comparison function's own output, so the command can't show a number
the tools wouldn't.

## init writes the data's full path into every config

`rapid-mmm init` writes four configs for one CSV. The engines don't read
a relative `csv_path` the same way:

- hb reads it from the config's folder;
- PyMC-Marketing, Meridian and Robyn read it from the folder the command
  runs in.

So no relative path means the same file to all four, and init writes the
full path. A full path breaks when the file moves, so `rapid-mmm doctor`
lists each config beside the models whose data file is no longer there
(`cli.common.missing_csv`, written for `check` to use too). Reading a
relative path one way in every engine is for v0.12.1: it changes the
exporters, which the command phase doesn't touch.

Two more things init settles before it writes anything:

- **Population for Meridian.** Without a population column, Meridian's
  file is the CSV plus population = 1, built by
  `derived_data.rebuild`, with the derivation note in the folder the
  Meridian export goes to. A test runs `derived_data.check` on the result
  and then changes the source, to see the check fail.
- **A byte-order mark.** Excel's "CSV UTF-8" starts the file with three
  hidden bytes. pandas (PyMC-Marketing, Meridian) and hb (`utf-8-sig`)
  drop them; Robyn's reader (`utf-8`) keeps them in the first column's
  name and then reports no `date` column. I first had init refuse the
  file, but Excel's "CSV UTF-8" is common, so init now writes a copy
  without the mark as a recorded derivation (`remove_byte_order_mark` in
  `derived_data.STEPS`, note beside the copy) and points all four configs
  at it. With no population column, Meridian's file is then derived from
  the copy, so its fit counts as fitted on the file the other three name.
  I also first wrote that hb broke too; reading its `open` call showed it
  doesn't, and the test now shows Robyn's failure itself.
- **Files from an earlier run.** `--force` first replaced only the files
  the new run writes, so a regional run's Meridian copy and note survived
  a national re-run. init now finds its own files (the four configs, and
  every derivation note whose `script` says init wrote it, with the file
  the note names) and removes them before writing. A note that doesn't
  say so, and a fit's export in the same folder, are never touched; the
  test plants both.

## A screen names only subcommands that exist

`rapid-mmm start` ended with "rapid-mmm connect …" and "rapid-mmm init …"
before either was built: the screen was written from the plan, not from
the dispatcher. Each next step now carries two texts, keyed by the
subcommand it names: the command once it is in `cli.SUBCOMMANDS`, and a
docs link until then. Tests collect every `rapid-mmm <name>` a screen
prints (start's and init's closing lines) and fail on a name the
dispatcher doesn't have. init's closing line does the same for `check`:
it says `rapid-mmm-diagnose` until `rapid-mmm check` exists.

## An invisible character in source

`derived_data.BYTE_ORDER_MARK` was meant to be the escape for U+FEFF. The
edit that wrote it put the character itself between the quotes: three
bytes in the file, nothing on screen. It worked, and every test passed.
The hazard is the next edit: an editor or formatter that drops the
character leaves an empty string, `text.startswith("")` is always true,
and the step then strips the first character of any file. It is now
`chr(0xFEFF)`. After writing any escape for a character that doesn't
print, search the file for its bytes.

The review also showed what the first tests couldn't catch, since their
one fixture had one mark: a step that stripped every mark, and a step
with no guard. The tests now carry a second mark inside a field, two
marks at the start, CRLF, a lone CR, no final newline and non-ASCII text,
and the refusal of a file with no mark. Changing the step to strip every
mark fails two of them.

## connect: one entry, found by what it runs

- **By command, not name.** The README called the server `mmm`; the
  guides and connect call it `rapid-mmm`. connect looks for an entry
  whose command or arguments run `rapid-mmm-server` or `meridian-mcp`
  and updates it under its own name, so nobody ends up with two entries
  and every tool twice. A test holds that a command that only looks
  similar (`not-rapid-mmm-server`) isn't taken for it.
- **The date beside the location.** Each app's config path comes from
  its own docs, read on the date in `connect.CHECKED`. Cursor's docs URL
  redirected that day to another host under another product name and
  still gave `~/.cursor/mcp.json`. A path copied from memory would have
  hidden that.
- **Claude Code.** Its user-scope servers are in `~/.claude.json` with
  the app's other state. connect runs the documented `claude mcp add`
  (an option between `--env` and the name, or the name is read as one
  more variable) and never edits the file. The tests replace the
  command, so the real one has not been run.
- **The guides' install line.** They installed the base package and
  then promised a comparison "and grades". `grade_models` needs the
  `diagnose` extra. The guides now install `rapid-mmm[diagnose]`, and
  `start` and `sample` explain the missing extra in three parts instead
  of a one-line "left out".
- **An update keeps the entry's settings** (2026-12-15). connect wrote
  its entry whole, so running it again after an upgrade, without
  `--models`, dropped `MMM_DATA_DIR` and every other variable, and the
  app answered from the sample. A test had recorded that as the expected
  result. `connect.keep_settings` now replaces only the command and
  arguments. New models replace the old ones under either name, because
  the server reads `MMM_MODELS` before `MMM_DATA_DIR`.
- **What an update mustn't keep** (2026-12-24, v0.12.2). `keep_settings`
  drops the keys that say how a server is reached. Adding Antigravity
  brought a new one, `serverUrl`, where the other apps use `url`. Its docs
  allow one transport per entry, so a kept address beside our `command`
  would be invalid. A kept `"disabled": true` is a valid setting, but the
  app then never starts the server, so connect says so.

## Printed commands are run in the real shell

*2026-12-15, v0.12.* Two kinds of printed command failed when pasted:

- `"C:\...\python.exe" -m pip install ...` is a string to PowerShell,
  which stops at `-m` ("Unexpected token"). It needs the call operator:
  `& "C:\...\python.exe" -m pip ...`. `errors.program` writes it on
  Windows. `cmd.exe` doesn't take the `&`; every guide here uses
  PowerShell.
- The `claude mcp add` line was joined with spaces and no quotes, so a
  home folder with a space in its name split the paths.
  `connect.shell_word` quotes a word when the shell needs it, with
  single quotes when it holds `$` or a backtick, which PowerShell reads
  inside double quotes.

Comparing strings wouldn't have caught either, so the tests hand the
printed line to PowerShell and check what the program receives.

## Claude Desktop from the Microsoft Store

On Windows the Store version of Claude Desktop doesn't use
`%APPDATA%\Claude`. On the laptop I read it from (Windows 10, package
`Claude_<id>`, 2026-12-14):

- config: `%LOCALAPPDATA%\Claude-Data\claude_<id>\claude_desktop_config.json`
- logs: `%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Local\Claude\logs`
- `%APPDATA%\Claude` was still there, holding one file,
  `.user-data-left.claude_<id>`, which the Store version leaves when it
  takes the data over.

`connect` and `doctor` looked only in `%APPDATA%\Claude`, so `connect`
wrote a config no app read. `connect.desktop_configs` now lists every
install: the regular one when its folder holds more than that marker,
and each `Claude-Data\claude_*` folder. One install is used without
asking; with several, `connect` lists them and asks, and with nobody to
ask it prints the `--config` for each and changes nothing.

Two things from the tests. The marker rule came from running the first
version on the real laptop: it asked "which of two?" where there is one
app. And an older doctor test began to find this laptop's own Store
install, because it set `APPDATA` but not `LOCALAPPDATA`: a test of a
function that reads a new environment variable must set it. The tests
replace `connect.this_platform` rather than `sys.platform`, so they run
the Windows layout on any system.

The layout isn't in the app's documentation, so it can change without
notice: `--config PATH` still names the file directly.

## A Store app's server can't share a folder under AppData

The server started by the Store version of Claude Desktop wrote its logs
to `%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Local\rapid-mmm`, not
`%LOCALAPPDATA%\rapid-mmm`: two user folders, so an experiment registered
in a chat on the sample was invisible to the terminal.

What Microsoft's MSIX documentation says ("Understanding how packaged
desktop apps run on Windows" and "Flexible virtualization", read
2026-12-14):

- On Windows 10 1903 and later, new files and folders a packaged app
  creates under the user's AppData go to a private per-user, per-app
  location, merged at run time so the app sees them in AppData.
- Changing a file that already exists under AppData happens in place, and
  reads try the private location first, then the real one. (1809 and
  earlier: copy on write.)
- Apart from AppData, the app can write anywhere the user can, including
  other parts of the user's profile.
- The opt-outs are in the app's own manifest, so they are its publisher's
  choice, not mine. The private files are removed on uninstall.

The pages don't give the `Packages\<name>\LocalCache\Local` path, and
don't say a program the app starts is redirected too. Both are what I
saw on the laptop.

So a folder under AppData can't be shared, whatever its name, and a
folder elsewhere in the profile can. `connect` points the Store app's
entry at `.rapid-mmm` in the home folder (`RAPID_MMM_HOME` in its `env`)
and makes the folder; `errors.user_data_dir` on Windows uses that folder
once it exists, so the terminal needs no setting. The terminal's records
are copied in through a `.partial` folder, each copy compared with its
original, before the app's config is touched; originals stay. Nothing is
merged: a shared folder that already holds files gets no copy, and what
the app's server wrote to its private copy is named and left.

Two things the tests found:

- "Once the folder exists, everyone uses it" makes creating the folder
  the switch, so only `connect` may create it. `doctor` created it while
  working out what to call the user folder (`real_path` makes the folder
  it resolves), and a test run left an empty `.rapid-mmm` in my real home
  folder. `doctor` now compares paths without making anything, a test
  holds it, and `conftest.py` points `errors.shared_home` into pytest's
  temporary folder for every test.
- Records are copied only into a folder the terminal will read from then
  on. Where the entry already names its own folder, or the terminal's
  `RAPID_MMM_HOME` is under AppData, connect copies nothing and says the
  two still differ, with the setting that would join them.

## Wrap a command by calling its function, not its main

`check`, `report`, `dashboard` and `server` put four old commands behind
`rapid-mmm`. The short way is to hand the arguments to the old `main`. It
gives the wrong edges: argparse prints a usage line and exits with status
2 instead of the three parts, `--help` has no example or docs link, and
the last line is the old command's ("Wrote …"), not what was made and the
next step. So each subcommand has its own parser, with the old command's
argument names and defaults, and calls the function the old `main` calls.

Each of those calls goes through one small function in `cli/wrappers.py`
(`_diagnose`, `_models`, `_report`, `_dashboard`, `_serve`). A test
replaces it to check the subcommand alone: the arguments it passes, the
refusals, the end block. The real data check, health and dashboard also
run once each in the tests; the report's two functions are always
replaced there, since the report has its own tests and needs its extra.

**The server is the exception to the end block.** An AI app reads the
server's standard output as the protocol. A friendly line there, or
"Made: nothing", would be read as a malformed message. `rapid-mmm server`
writes its one message to standard error and nothing else, and a test
holds standard output empty. I first wrote that message as a bare line;
the error inventory counts anything printed to standard error as an
error and found it had no "why" or "what to do". It is now a `Notice`,
in the same three parts as everything else a user is told.

**`check` gates, the old command doesn't.** `rapid-mmm check` exits 1 on
"not ready". `rapid-mmm-diagnose` exits 0 on every verdict, and I left it
so: a script may already read its output and expect it to finish.

## Awkward files: what the commands and tools now refuse

*2026-12-14, v0.12.* I ran every path that reads data on six awkward
files ([datasets.md](datasets.md#awkward-files-one-problem-each-from-a-generator))
and probed each path for reading or writing outside the folder it was
given. What changed because of it:

**A stem is a plain file name.** `rapid-mmm report --stem ../../x` ended
in "rapid-mmm couldn't find …x.json". The report was writing that file,
not looking for it: the folder didn't exist, and the generic missing-file
message was wrong for a write. With the folder there, it would have
written outside `--out`. The command now refuses an empty stem, `.`, `..`
and any stem holding `/`, `\` or `:` before anything is built, and says
the folder goes in `--out`.

**Numbers as text are refused where the file is read, with one message.**
Revenue and spend written as `"1,234.50"` ended in "Something went wrong
inside Rapid MMM" on six paths, through three readers: pandas in the data
check (`TypeError: Cannot interpret '<StringDtype…>'`, which also stopped
`grade_models`), `float()` in the geo panel (its "isn't a finite number"
refusal sat after the `float()` that raised) and pandas in the report.
`init` wrote four configs for the file and named `check` as the next
step. One module, `rapid_mmm.number_columns` (standard library, so the
server stays light), now makes the refusal: the file, the column, the
first bad value, its row, and how to save the file. It is called by the
data check's loader, the geo panel, `init` (before anything is written)
and `rapid-mmm report` (before anything is built; the report package
belongs to another branch, so the command checks the columns its run
file's config names). Nothing is converted: a guess about what a comma
means that is wrong changes every number without a sign that it did. I
fixed the readers, not the command wrappers, so a tool call and a script
get the same message. The tests take each reader's refusal from the
generated awkward file, and with the number check switched off each one
fails with the error the run found.

**The geo panel is weekly, or it is refused.** `GeoPanel.load` checked
that every geo has every date in the file. That is "balanced", not
"weekly": with four weeks removed for every geo it loaded 100 rows per
geo, and the design tools, which count weeks by position, read them as
100 consecutive weeks. The TV go-dark on business C then showed 95%
assurance where the full history gives 80%, and the search scale-up 0.28
where it gives 0.40, with no warning. The data check blocked the same
file. The loader now parses each date as YYYY-MM-DD (it sorts them as
text, which is date order only in that form) and refuses dates that
aren't 7 days apart, naming the first gap and how many there are. I
chose refusal over a warning: a number in the answer is read, a warning
beside it often isn't, and the data check already calls this blocking. A
missing week is never filled in, since its spend and sales aren't known.
Business C's and D's committed panels load as before.

**`init` runs the data check on what it wrote.** It wrote four configs
for a file with repeated rows, missing weeks or 12 weeks of history, and
its last line named `rapid-mmm check` as the next step: the file was
accepted unless the user ran a second command. It now runs the check
itself (through `init._data_check`, one function a test can replace) and
prints the verdict; for a blocked file it lists each blocking finding and
exits 1, the status `check` gives the same file. I kept the configs
written in that case: they hold the column roles, which a blocked file
doesn't make wrong, so the fix is to the data file and the next step is
`check`, not `init --force`. Without numpy and pandas the check can't
run, and `init` says that and gives the install command, never "passed".
The init tests that are about the files get a canned passing answer from
an autouse fixture; the tests of the check ask for the real function,
saved at import (the lesson from the doctor tests). I showed they can
fail twice: against `init` as it was, and with the blocking branch
switched off.

**A tool writes only inside the models folder or the user folder.**
`grade_models` wrote `grades.json` into any `out_dir`, and
`readiness_questionnaire` wrote `readiness.json` next to any `config`:
the path probes put files two folders above the scratch workspace. The
arguments of a tool call are chosen by the AI app, so the server now
resolves the place first (`..` and links are judged by where they lead)
and refuses one outside both folders, before grading or the questionnaire
runs (`server._refuse_write_outside`). Three things the tests pinned
down: a sibling folder whose name starts with the models folder's name
is outside (compare path parts, not string prefixes); the default output
folder is checked too, since it sits beside whatever dataset was named;
and `answers={}` still writes the file, so only a call with no answers
is free of the rule. With the packaged sample loaded the models folder
is inside the installed package, so only the user folder is left. The
rule lives in the server: `grading.grade_models` and the questionnaire's
`session` are also called by scripts and commands, where the person
typing names the folder. Sixteen existing tests failed on it, all
because they handed the tools a temporary folder outside both places; I
changed their setup (the temporary folder becomes the user folder or the
models folder) and no assertion.

**What the review of these five fixes found.** I had the diff reviewed
before committing. Its findings, each now with a test:

- An assert that couldn't fail: `"4 " in message` was meant to check the
  number of gaps, but "14 days" two words earlier already holds "4 ". It
  now computes the count from the file.
- `init`'s check caught every `ImportError` as "the extra isn't
  installed", so a broken import inside rapid-mmm would have read as a
  missing package. It now gives that answer only for the extra itself or
  a missing numpy or pandas.
- The test it suggested for national data found a bug older than this
  branch: the data check needs a region column, and a config without one
  (what `init` writes for national data) stopped `rapid-mmm check` with
  `KeyError: 'geo_column'`. The check now refuses such a config in three
  parts, and `init` says the check wasn't run on national data and why.
- A header written with a space after each comma made the text-number
  check match no column and pass. It now matches header cells as `init`
  reads them.
- Python's `float()` reads digits of other scripts as numbers and pandas
  doesn't, so the check now wants ASCII.
- `2024-W01-1` is ten characters and a valid ISO date to Python 3.11, so
  the date test is now a pattern, not a length.
- An output folder inside the experiment registry or the run history was
  allowed, and every `.json` there is read as a record: both are refused.
- A bug in the data check after `init` had written its files lost the
  list of what was made; `init` now prints it before the error is
  reported.

"The models folder" in the write rule is the folder of the `models.json`
in use; for a single export folder, or models given as `name=folder`
pairs, it is the first export's parent, which can be a wide folder.

## Document tool answers from real calls

An app prototype built on the server guessed five field names wrong, and
its charts drew 0 when a field was missing. The tools' answers are plain
dicts built across many functions, so their format can't be read from
type hints or parsed from the source the way `error_inventory.py` reads
error sites.

`scripts/tool_responses.py` calls every tool through `mcp.call_tool`, so
each answer is the JSON a client receives (a list arrives as one text item
per element and as `structuredContent.result`), on business F with the
registry, grades and user folder in a temporary folder. From the answers
it infers each field's type and whether it was present every time its
parent was; `scripts/tool_response_fields.py` gives each field's meaning.
The script stops on a field with no meaning, on a field only ever seen as
null with no declared type, and on a meaning that matches no field, so
the notes can't fall behind the code in either direction.
`tests/test_tool_responses.py` validates every answer against its
committed schema, strictly (an undocumented field fails), and fails when
the generated files differ from the committed ones. Two tests drop or add
one field in a real answer to show the check can fail.

What I learned writing it:

- Copy an enumerated value from the code, never from memory: five of my
  first meanings listed values the code never returns ("split",
  "warning", "problems"), and the code's lists were longer.
- "Always present" from a sample overclaims in two known ways:
  `sample_note` is on every sample answer and never on a user's own
  models, and some blocks (geo fit, holdout) exist only for some models.
  Both are declared optional.
- Objects keyed by names (channels, models, geos) are maps, not records;
  the script recognises the loaded models' names, and a few others are
  declared (`get_run_history` keys runs by the export's `model_name`).
  Engine notes and each diagnosis check's details are documented as open
  objects, since their fields vary by engine and by check.
- The page must not depend on which extras are installed:
  `analyze_experiment` needs pyfixest, so where it is missing the script
  keeps the committed schema, and the page says so in a fixed sentence.
  The two environments' output is compared before committing.
- Calling every tool on one sample found a bug: `grade_models` raises
  `KeyError: 'lift'` once the registry holds a planned test with no lift
  yet (`grading.experiment_component`). The script grades before
  registering a test, and the fix is left to the work on grading.

*Added 2026-12-22, v0.12.2,* from rewriting four tools' descriptions:

- **A list answer's output schema says only "Result".** The SDK wraps a
  list as `{"result": [...]}`. Annotating the return type
  (`server.ChannelNames`) gives the list and its items a description, and
  the answer stays the same.
- **A meaning shared by field name can be wrong in one tool.**
  `incremental_outcome` is what switching a channel off would lose in
  `get_channel_roi`, and the channel's own effect without synergy in
  `get_channel_contribution`; the page gave both the first meaning. The
  script checks that a field has a meaning, not that the meaning is right,
  so read the code for each tool that returns the name.
- **One sample's "always present" hid a test's result.** `get_experiment`
  was documented only on a planned test, so `lift` and `history` weren't on
  the page and `design` was "always present". It is now also called on
  business E's registry.

*Added 2026-12-30, v0.12.4:*

- **No sample explains a count,** so the schemas required fields that a model of
  orders doesn't have: `net_change` in the budget tools, `cost.net` in
  `design_experiment`, a number for `rank`. The script now also calls these tools
  on business F's exports with their outcome named orders. The figures aren't
  orders, but only names and types are read.

## An installed package can still fail to import

ArviZ 1.4 (released 2026-12-21) moved `compute_ecdf` out of
`arviz_stats.ecdf_utils`, and PyMC-Marketing 1.6 imports it from there.
An install that picked up ArviZ 1.4 had every package's metadata in
place, so `doctor` called the `pymc` extra "ready" while
`import pymc_marketing` raised `ImportError: cannot import name
'compute_ecdf'`. Metadata says what is installed, not that it imports.

- `doctor` now imports each installed engine listed in `doctor.IMPORTS`
  (only PyMC-Marketing so far) in a child process. A child process keeps a
  broken or slow import out of doctor's own process. On this laptop the
  import took 12 s, so doctor prints "Checking PyMC-Marketing…" first.
- The error's last line decides the message. "cannot import name
  'compute_ecdf'" is put down to ArviZ 1.4, with the installed ArviZ
  version and the reinstall that brings `arviz<1.4` (the `pymc` extra pins
  it). Any other failure shows its last line and a plain reinstall. Both
  are numbered fixes.
- The import stops after 120 seconds (`doctor.IMPORT_TIMEOUT`; 60 until
  2026-12-22, when a first import in a new environment took 47 s on this
  laptop). A timeout is "installed, but couldn't check that it imports", with the import
  command to run by hand. It is never "ready" and never a fix, since
  nothing is known to be wrong.
- The test suite replaces the import with one that succeeds (an autouse
  fixture), as it does for R. The tests for the ArviZ message and the
  timeout each failed before the change.

Upgrades on Windows fail differently. While an AI app is open, its
rapid-mmm server runs from the same install, and Windows won't replace a
program file that another process has open, so the install stops with
"Access is denied" (os error 5) or "being used by another process" (os
error 32).

*2026-12-22, v0.12.1.* I measured what uv leaves behind, in throwaway
uv tool installs (uv 0.13.15, offline, files copied into place) with
`rapid-mmm-server.exe` running. Its copy in uv's bin folder
(`.local\bin`) and the one in the tool's own `Scripts` folder behave
differently:

| server started from | command | what's left | plain retry, server stopped |
|---|---|---|---|
| `.local\bin` | `uv tool install` with a new extra | os error 5; packages deleted, server doesn't import | exits 0, server still doesn't import |
| `.local\bin` | `uv tool upgrade` | os error 32; new version imports, not every command replaced | "Nothing to upgrade" |
| `Scripts` | `uv tool install` with a new extra | works | not needed |
| `Scripts` | `uv tool upgrade` | os error 32; old version still works | not measured |

- `uv tool upgrade --reinstall rapid-mmm` repaired the half-deleted
  install and finished the blocked upgrades. It keeps the extras in uv's
  receipt, so an extra that was being added has to be asked for again.
- uv's exit status says nothing about the install after a failure: check
  that the server imports.
- `rapid-mmm.exe` itself runs from `.local\bin`, so a `rapid-mmm`
  subcommand must never run `uv tool install` on its own environment.
- pip and pipx weren't measured, so their advice stays "run it again".

Doctor can't see an upgrade's output, so on Windows it prints this advice
beside the upgrade command.

## Setup installs each engine in its own environment

*2026-12-22, v0.12.2.* `rapid-mmm setup <engine>` never installs into the
environment it runs from, for the reason measured in the section above.
What I found running it for real (Windows 10, Python 3.13, a folder with
a space in its name, a wheel built from the branch):

- PyMC-Marketing and Robyn's Python side through uv, and hb through pip,
  each installed and passed the check. Meridian stopped before anything
  was made, since this laptop's CPU lacks AVX2. macOS and Linux weren't
  run.
- With a Python from the environment holding numpy's DLL, the reinstall
  stopped with "os error 5", half-way through deleting packages. setup
  gave the held-files message, and rapid-mmm's own install still worked.
- Held files are found by number ("os error 5", "WinError 32"), only on
  Windows: the words are in Windows' own language, and error 5 on Linux is
  a disk error.
- `sys.stdin.isatty()` is true for Windows' null device, so a script
  reached the question and `input()` raised `EOFError`, which was reported
  as a bug. setup now treats the end of input as nobody to ask.
- uv's environments have no pip, so the marker file records which
  installer made the environment, and a repeat run uses the same one.
- The check runs without `PYTHONPATH`, or it would import the rapid-mmm
  that started it instead of the new one.
- PyMC-Marketing 1.6.1 imports beside ArviZ 1.4.0; 1.6.0 doesn't. The
  pins stay: `pymc` allows 1.5 and later.

## An upstream release breaks a released extra

ArviZ 1.4.0 came out on 2026-12-21. A fresh install of the released
0.12.0 with `[diagnose,pymc]` from PyPI then resolved ArviZ 1.4.0, and
`import pymc_marketing` (1.6.0) failed with `ImportError: cannot import
name 'compute_ecdf' from 'arviz_stats.ecdf_utils'`. 0.12.0.post1 is cut
from the `v0.12.0` tag with the pins and nothing else, so users get the fix
without the unreleased 0.12.1 work. Main carries the same pins.

- The pins go in every extra that pulls in the stack: `pymc` (through
  PyMC-Marketing) and `hb` (PyMC and ArviZ), so `standard` too, through
  `hb`. `arviz-stats` is pinned as well as `arviz`: the break is in
  `arviz_stats`. `causalpy` (PyMC < 6, so ArviZ 0.x) and `meridian`
  (ArviZ < 0.20) don't reach 1.4. ~~Meridian is also capped below 2.3: the
  exporter is tested on 2.2.2, and 2.3.0 changes the model review results
  `meridian_export.py` reads.~~ *Superseded 2026-12-24 by*
  [Meridian 2.3](#meridian-23-one-saved-fit-exported-by-both-versions):
  the cap is now below 2.4.
- I checked in fresh Python 3.13 uv environments built from the wheel.
  `[diagnose,pymc]` resolved arviz 1.3.0 and arviz-stats 1.3.3, and a
  small PyMC-Marketing fit and export ran. `[diagnose,hb]` resolved the
  same versions, and a small hb fit and export ran. hb on ArviZ 1.4.0
  (released 0.12.0 from PyPI) imports, fits and exports; its channel
  summary matched the pinned export's byte for byte (same seed, one
  core), and its minimum bulk ESS differed only in the 15th digit. hb's own
  code calls only `az.rhat` and `az.ess`.
- The first ArviZ 1.4 check failed on `import arviz` (`cannot import
  name 'ecdf' from 'arviz_stats'`). That came from my check, not ArviZ:
  `uv pip install --override` with `arviz-stats>=1.4` replaced arviz's
  `arviz_stats[xarray]` requirement, so `xarray-einstats` wasn't
  installed and `arviz_stats` silently skipped its imports. Test what a
  user gets (the released package from PyPI), not an override.
- `tests/test_version.py` read only X.Y.Z headings, so a `.postN` release
  would have failed it. On the hotfix branch it now accepts `.postN`, with
  a test, and main does too from 0.12.1, whose CHANGELOG carries the
  0.12.0.post1 section.

## Meridian 2.3: one saved fit, exported by both versions

*2026-12-24, v0.12.2.* The cap below 2.3 was a precaution: 2.3.0 rewrote
parts of the model review that `meridian_export.py` reads. I checked it on
Linux with Python 3.13:

- `pytest -m meridian` passes on 2.2.2 and on 2.3.0 with the same result
  (12 passed, and the strict xfail for the holdout leak still fails as
  expected, so 2.3.0 still leaks).
- One business F fit made with 2.2.2 (4 chains, 400 adaptation, 250
  burn-in, 250 kept: a check, not a fit to use) was saved and exported by
  each version. Every CSV is identical, and `model_info.json` differs only
  in the version's name. Meridian's own eight review checks ran and agree.
- The first try used the test suite's tiny data. Its R-hat was 10, and
  Meridian's review stops after a failed convergence check, so the match
  covered none of the checks 2.3.0 changed. Compare on a fit whose review
  runs to the end.

**What changed in 2.3.0 that we don't reach:** channels with changepoints,
and a new "not assessed" convergence result for a fit of one chain. The
exporter's config sets neither changepoints nor reads that case by name.
Not compared: a review with a lift-test-calibrated channel on a converged
fit.

## TestPyPI's firewall scores the whole description

The 0.12.1 wheel was refused by TestPyPI with a bare `406 Not Acceptable`
and no message, while 0.12.0.post1, whose README differs in about 110
lines, had uploaded the day before. I found the cause by uploading dev
builds of 0.12.1 that differed only in the description, each checked
against the released wheel's metadata (same headers, same files):

- Removing the `mcp-name` comment, or writing it as plain text: refused.
  So the MCP Registry line wasn't the cause.
- A one-line description: accepted. So it was the description, not the
  token, twine, the files or the other metadata.
- Halving the README: the first half (lines 1–252) was accepted and the
  second half (253–505) refused, and still refused without its code
  blocks. Within it, lines 379–505 were accepted and lines 253–378
  refused. But both halves of those lines' prose (253–313 and 314–378),
  and both halves of the first of them (253–279 and 280–313), were
  accepted.

Every part passed alone, so the firewall scores the description as a
whole. Length alone isn't the score: lines 379–505 (7,300 characters)
were accepted and lines 253–378 (6,000) refused. No single line triggers
it, and bisection stops working once the parts are under the score.
Removing lines until it passes would be guessing, and the next README
edit could tip it again. So the package has its own short description,
`docs/pypi_description.md` (about 2,600 characters against the README's
25,500), which uploaded on the first try.

- The fragment in `pyproject.toml` names that file, and the sdist must
  include it: `publish.yml` runs `python -m build`, which builds the wheel
  from the sdist, and the sdist lists no other file from `docs/`.
  `uv build --wheel` builds from the checkout, so it wouldn't have shown
  the missing file.
- Its links are absolute and name the release tag, because PyPI resolves
  no relative link. A relative link written from `docs/` would also land
  on the wrong path after a substitution that pins links to the
  repository root. `tests/test_packaging.py` checks that every link names
  `v` + the version, and RELEASING.md's bump step lists the file.
- It keeps the plain `mcp-name: io.github.dataloton/rapid-mmm` line, which
  the MCP Registry looks for in the PyPI description. The registry's check
  (`mcpname.go` on its main branch) is a substring match with a boundary
  after the name, so a line of its own, followed by a line break, matches.
- A 406 with no message gives nothing to read: change one thing per
  upload, on a dev version (`X.Y.Z.devN`, which TestPyPI accepts once per
  version), and keep each build's folder.

## A notebook's environment reaches the fits it starts

The business F Meridian notebook's Colab run of 2026-12-22 failed in two
places that no local test covered.

- **`nvidia-smi` isn't there at all on a CPU runtime.** The GPU check read
  its exit code, but `subprocess.run` raises `FileNotFoundError` for a
  missing program. It is caught, and the cell prints "No GPU".
- **Colab sets `MPLBACKEND` to its inline backend.** Each fit runs in its
  own environment, made with uv, and inherited the variable from
  `os.environ`. The backend's package isn't installed there, so
  matplotlib refused to start. The notebook now passes `MPLBACKEND=Agg`.

`tests/test_meridian_notebook.py` runs the notebook's own cells with
stand-ins for the machine and the fits, so both cases are covered without
Colab.

The 2.2 fit had 26 divergences. `sample_posterior` in Meridian 2.2.2 and
2.3.0 has no argument for the target acceptance rate: it goes in
`dual_averaging_kwargs` as `target_accept_prob` (0.85 when it isn't
given), which I read in their source. A fit config's
`sampling.target_accept` now does that; without it the call is exactly
what it was. I haven't run a fit with a raised value yet.

## A bundled config names its data from its own folder

*2026-12-23 · v0.12.2.* Business C's `pymc_before.json`, `robyn_before.json`
and `meridian_before.json` said `"csv_path": "data/business_c/weekly.csv"`,
a path from the checkout's root. The wheel ships them under
`rapid_mmm/sample_data/business_c/`, where `rapid-mmm check` said the data
file was gone. They now say `../weekly.csv`, as `diagnosis/config.json`
did; `check` and `doctor` look in the config's folder first. The engine
readers are unchanged: PyMC-Marketing, Meridian and Robyn still read a
relative path from the working folder, so `scripts/numpyro_timing.py`
resolves it first. One reading for all four engines waits for the
re-export PR (DECISIONS.md). `meridian_weekly.csv` is rebuilt, not
shipped, so `check` on Meridian's config names the folder it belongs in.
A test copies the configs into a folder laid out as the wheel's and runs
`check` from another working folder.

Two more lines that were true only somewhere: `rapid-mmm sample`'s help
said "the sample's four engines" (it has two models), and its progress
line said grading takes "about 15 seconds" (17 to 19 s here). The help no
longer counts, and a test fails on any count that isn't the sample's
models.json. The progress line promises only "under a minute", and a
test fails on any figure in seconds or "about" in it. The suite doesn't
time the run: a wall-clock bound fails on a slow runner for reasons that
aren't the code's. The timed check is opt-in, `pytest -m timing`, like
the real fits.

## An export's .before copies never ship

*2026-12-23 · v0.12.2.* A re-export that can't replace a file (open in
Excel, say) keeps the old one beside it as `<name>.before` until the next
export puts it back (pull request #67). In a sample folder such a
copy would have shipped: the wheel's `force-include` listed five sample
folders whole, and hatchling 1.33 copies a listed folder with everything
in it, `.before` and git-ignored files included; the target's `exclude`
doesn't reach `force-include`. I checked this on a scratch project with a
planted copy, then on main's pyproject. `*.before` is now git-ignored and
excluded from both targets, and every sample is named file by file. One
test holds every `force-include` entry to a file. Another plants
`.before` copies in sample folders of a copied project and asks hatchling
which files the wheel and the sdist would hold (no archive is built). On
main's pyproject it lists `pymc_sample/model_info.json.before`. hatchling
is now in the `dev` extra, so CI runs the test.

## A scheduled program starts with nothing from the terminal

*2026-12-23 · v0.12.2.* Task Scheduler and cron start a program without
the variables a terminal has, and cron gives it a short `PATH`. So
`rapid-mmm schedule add` starts the Python it is about to schedule once,
without `PYTHONPATH`, and refuses if that Python can't find this version
of rapid-mmm. It also keeps the few variables rapid-mmm reads, by name,
so nothing else from the terminal is written to disk.

On Windows the task runs `pythonw.exe`, which has no window and whose
`sys.stdout` is None. One real run under it showed what the tests, which
always have an output, couldn't: that the log is written there too. The
same run had a fit program that didn't exist, which came out as "this is a
bug" until it had its own message.

`schtasks` has no dry run, but the COM interface does:
`Schedule.Service`'s `RegisterTask` with flag 1 (`TASK_VALIDATE_ONLY`)
checks the XML and registers nothing. It accepted ten generated schedules
and refused one with a made-up month.

A refresh fits in a work folder, so a failure can't touch the live export.
The registry (`"experiments": "auto"`) and the run history are looked for
beside the output folder, which is then the wrong one: `MMM_EXPERIMENTS`
and `MMM_RUNS` are set for each fit, and a test holds the registry to the
live one. The work folder is a level down (`refresh-work/fits/<name>`):
right beside the export, the fit would add it to the user's own
`models.json`, and the run history would name it. hb's saved model names
its config's folder relative to its own, so that one path is rewritten.

Of the tests written before the code, 20 passed on an empty module: they
asked only for a message with three parts, and "rapid-mmm has no command
called 'schedule'" is one.

## All or nothing is tested by stopping at every step

*2026-12-23 · v0.12.2.* A refresh replaces models, grades, a report and a
dashboard, and must leave all of them old or all of them new. My first
version noted each change before making it, and its test stopped one
refresh, between the swap and the report. That passed. A review then
stopped it during the clean-up, after the note was deleted and before the
old models' backups were: the next refresh took the leftover backup for
its own, and every later one failed. Ctrl+C at the same place put a
half-deleted backup over a good model.

Now one file, `undo.json`, says either "put these back" or "these stand",
and is only ever replaced whole. The refresh's own record of what it
fitted is one of the changes it covers. Each backup gets a folder no
earlier one used. The test makes every write, rename and folder removal in
turn the last thing that happens, before it and after it, with removals
left half done. It then asks for one whole version and two working
refreshes.

## A default install that clashes with another extra

*2026-12-24 · v0.12.2.* `[standard]` became hb, PyMC-Marketing and the
report. `errors.install_command` adds the extra asked for to those a uv
tool or pipx app already has, so everyone on the new default who asked for
Meridian would have been told to install `rapid-mmm[meridian,standard]`,
which can't resolve. The same fault was there for `[pymc]`, and nobody had
met it, because `[pymc]` wasn't the default.

`errors.CLASHES` lists the pairs, a test holds it equal to `[tool.uv]
conflicts`, and the message for a clashing extra gives a separate
environment: `rapid-mmm setup meridian`, or the commands for CausalPy,
which setup doesn't make. When a default changes, run every message that
builds an install command from it.

## An install that names one extra drops the others

*2026-12-28 · v0.12.4.* The steps `rapid-mmm report` prints for the no-media
comparison began with "install rapid-mmm[arima]". A uv tool keeps only the
extras its latest install names, so someone on `[standard]` who ran
`uv tool install "rapid-mmm[arima]"` would have lost hb and PyMC-Marketing.
`errors.install_command` already handles this, by adding the extra to those
the install has, but the step was written by hand.

A text that can't call `errors.install_command` (the report's notes are saved
with its data, and must read the same on every computer) names the extra and
sends the reader to `rapid-mmm doctor`, which prints the right command.

## Untracking a file deletes it in every other checkout

*2026-12-25 · v0.12.2.* `git rm --cached` takes a file out of the index
and leaves it on disk, but only in the checkout where it runs. The commit
records a deletion, so a checkout that still tracks the file removes its
copy when it merges, pulls or switches to that commit. An entry in
`.gitignore` or `.git/info/exclude` doesn't stop that: both apply only to
files git doesn't track. Copy the files somewhere first, or get them back
afterwards with `git show <commit before>:<path>`. A new worktree doesn't
get them at all.

## Read the published code before saying what it did

*2026-12-25 · v0.12.2.* `docs/engines.md` and the business F notebook's
README said `target_accept` stopped a Meridian fit "up to 0.12.1.post1".
`git show v0.12.1.post1:src/rapid_mmm/meridian_export.py` shows that
version never read the setting, so a config that had it was fitted at
Meridian's default with no message. The error came in, and was fixed,
between two releases. The two regressions fixed last (issues 94 and 95)
are the same kind: they belong in the notes as faults of this release's
own work, not as faults of a published version.

## A command split for a second caller

*2026-12-24 · v0.12.3.* The setup wizard ([design](../design/setup_wizard.md))
needs what `init`, `check` and `doctor` do, without their printing. So
`init.create`, `init.suggest_roles`, `wrappers.run_check` and
`doctor.gather(say=…)` return or report it, and each command prints that.

- `init.main` never reached the writing without a date and an outcome: it
  asks, or refuses. `check_roles` relied on that, so a second caller could
  have written configs whose date is `null`. `create` refuses it.
- The data check runs after the configs are written and can stop with an
  error. `init` then still lists what it made. Inside `create`, the error
  would have lost that list, so the check stays a call of its own.

To see that a command didn't change, run old and new code on the same
inputs, refusals included, and compare the output and every file written.

## A setting nobody read

*2026-12-29 · v0.12.4.* From 0.10.0 the data check asked for `currency` in
the fit config, and said "Money is in EUR." once it was there. No fit read
it. All four wrote only `--currency` into the export, and the commands
`init` prints leave that option out. So the export named no currency, and
client reports from 0.11.0 to 0.12.3 showed dollars. Up to 0.12.1 their text
said "$1" whatever the currency.

The check, the fits and the report each had tests, and all of them passed.
None followed one config in euros from the fit to its export.
`tests/test_currencies.py` now does, for every engine.

Every fit and export gets its currency from `currencies.for_command`. When
`--currency` and the config differ, it stops: picking one would leave the
other wrong, with nothing said.

My first advice for an older report was "export it again with `--config`", and I
had tried it only on models of revenue. An export's `--outcome` was `revenue`
unless you gave another, so a model of orders came back as one of money. Try a
repair on a fit that used every option before you tell anyone to make it.

I made the same mistake the same day, with "rename the column in the data file
and in the config, then fit again". That works on national data. By region,
Meridian reads a copy of the file that `init` made, and the fit stops on a column
the copy doesn't have. Try a repair on both kinds of data too.

## A label that nobody had chosen

*2026-12-29 · v0.12.4.* hb, PyMC-Marketing, Robyn and the no-media benchmark
wrote `"outcome": "revenue"` into every export unless `--outcome` said
otherwise. `init` knew that `orders` is a count, and so did the rule that
matches a test with a model. The exports never asked.

They do now (`outcomes.record`). But the old label had been copied by then:
`rapid-mmm schedule add` took it from the last export and put
`--outcome revenue` in its fit commands. An option wins over the column's name,
so every refresh would have gone back to revenue, as if someone had chosen it.

An export therefore says where its label came from (`outcome_from`), and only
a person's choice is repeated. Three places could have recorded one that nobody
made, or lost one:

- **The schedule's copy.** A schedule made before 0.12.4 loses it when it runs.
  My first fix dropped too much: someone who then exported again with
  `--outcome revenue` had that choice dropped at the next refresh. The refresh
  now takes it from the export in place.
- **The commands `init` prints.** Told that `bookings` is money, it printed no
  `--outcome`, since revenue was the default. The fit would now read the name
  and say `kpi`, so the command carries the answer.
- **A Meridian config.** I took every `kpi_type` for a choice, and two aren't.
  `init` couldn't read `sign_ups` or `Commandes` before 0.12.4 and wrote
  `"revenue"` by itself. And one changed after the fit says what the next fit
  will be, not what this one was. My first rule doubted `init`'s own line only
  in an export from before 0.12.4, so a refresh that fitted the model again
  would have recorded it as somebody's choice.

When a default starts to depend on the data, find every place that stored the
old one.

The rule that reads such an export first lived in the dashboard. The same file
was then a count on the page and money in the budget tools, which took the spend
off it. A rule about what a file means belongs where the file is loaded:
`MMMResults.load` now finds the column, and `money_outcome` asks the rule.

It found the column in the config beside the export, which is today's config.
After `init` had run again in that folder for orders, an old export of revenue
read as a count. `data_profile.json` holds the column the fit used, so that comes
first now, and a config that names another column is ignored
(`outcomes.recorded`). What a fit wrote about itself stays true. A file beside it
can have moved on.

For Meridian the column wasn't enough either. With `"non_revenue"` and a
`revenue_per_kpi` column in its config, the results of a model of orders are in
revenue, and the profile still says `orders`. My fix would have shown $780k of
revenue as 780k orders. A Meridian export now keeps its label until its own config
is found.

`every_model` writes one answer for models that share a label. A Meridian model of
orders fitted as revenue shared one with a model of revenue. The answer then went
by whichever came first, or stopped on a figure the other didn't have. That model
is now compared as "orders fitted as revenue" (`outcomes.label_of`). A label that
things are compared by has to say everything they are compared on.

## Pip help can wrap between words

With a long Python path, pip can wrap its usage line between `pip` and
`install` ([#97](https://github.com/dataloton/rapid-mmm/issues/97)).
Keep the PowerShell exit-code check and compare the words in stdout
after joining whitespace. This still rejects help for `pip uninstall`.

## A default I chose that init never got

*2026-12-30 · v0.12.4.* On 9 December I chose a return of about 1.2 per 1 spent as
the starting assumption for every engine. The configs of business D's plan, E and F
have it. `rapid-mmm init` came five days later, with the rule that its configs carry
no model settings, so every new user's fits started from the engines' own defaults,
which don't look at spend. From 0.12.1 the check on starting assumptions
gave hb's models D on every channel
([issue 175](https://github.com/dataloton/rapid-mmm/issues/175)). PyMC-Marketing's
would have followed in 0.12.4, once the check could read them.

Every test of the check used the samples' configs, and every test of `init` read
its configs without judging them. `test_inits_configs_pass_the_check_on_starting_assumptions`
now runs the one on the other. When a decision says "every engine", look at what
`init` writes as well as at the samples.

## Follow a next step to its end

*2026-12-30 · v0.12.4.* After a D for its starting assumptions, a channel's next
step was "Review the model's setup and refit it." Business C's models fail that
check with the recommended settings too, and so does every model of orders, so
whoever followed the step came back to the same D
([issue 175](https://github.com/dataloton/rapid-mmm/issues/175)). The tests read the
sentence, and none asked what the grade was after following it.

Before a next step goes in, follow it on a sample. If the grade stays where it is,
say that no step raises it yet, and why.

"They don't pass this check either" says what the check would give, so the check has
to say it. My first version worked it out from an export's totals. That came within a
few points on every sample, but a model with four weeks of heavy spend in thirteen
passes where the estimate said it fails. The exporter has the data, so it now runs the
check itself and records the result.

Follow a step that names settings too, word for word, and on a model with a setting of
its own. PyMC-Marketing's step left out how far the regions pool, so a model that pools
less kept its D. `test_a_named_step_is_enough_to_pass_the_check` does what each step
says and runs the check again.

## A verdict can rise because a check went missing

*2026-12-30 · v0.12.4.* `rapid-mmm schedule` fits the models again when the data
changes, but not the no-media forecast that they are compared with. The two then
stand on different data, so the comparison is refused, which is right. But a model
that doesn't beat the forecast is "Usable with caution", and with no comparison it
read "Healthy". Nothing about the model was better
([issue 177](https://github.com/dataloton/rapid-mmm/issues/177)).

A check that lowers a verdict has three answers: passed, failed, and not made. The
third has to be said where the verdict is read, not only where the check lives: here
in the refresh's summary and on the Model health tab. The Other evidence tab had said
it all along, to nobody who read only the verdict.

## On Windows another program can take a server's port

*2026-12-29 · v0.12.4.* Python's `http.server` sets `allow_reuse_address`,
so that a server can start again on a port it has just left. On Windows the
same option lets another program bind the port of a server that is still
running, if it asks for reuse too. On Windows 10 a second socket took a
standard server's port, and was refused once the option was off.

The setup wizard's page sends a data file to its port. So `wizard.door.Server`
turns the option off and asks for exclusive use, and
`test_no_other_program_can_take_its_port` tries to take it.

## A server's waiting queue has no limit to count to in Python 3.15

*2027-01-01 · v0.12.4.* `socketserver.TCPServer.request_queue_size` was 5 up to
Python 3.14. In 3.15 it is `socket.SOMAXCONN`, which is 2,147,483,647 on Windows.
A test of the setup wizard's key started one thread for each place in that queue,
so on Windows with Python 3.15 it ran for six hours, until GitHub stopped it. The
wizard itself was never affected. The test now uses five threads on every Python.

The number of passed tests in the log named the test, because pytest runs them in
a fixed order.

## An average needs one unit

*2026-12-30 · v0.12.4.* `design_experiment` and `recommend_next_measurement` average
what each model expects a test to change. Nothing looked at what the models count,
so a model of revenue and one of orders gave an average of dollars and orders, and
a chance of a clear answer worked out from it
([issue 185](https://github.com/dataloton/rapid-mmm/issues/185)). The budget tools
keep such models apart and `compare_models` warns about them, each with a check of
its own.

I found it by giving the planner one model of each. When a rule enters one tool,
look for every other place that adds up, averages or ranks the same models, and
try it there on a mix.

Revenue has a second unit, its currency. My first check looked at the outcome only, so
a model in dollars and one in euros passed it, and the average was in neither
([issue 186](https://github.com/dataloton/rapid-mmm/issues/186)). The report and the
dashboard already had a rule for that. The planner now asks the same one, and only
brings its own words.

The data beside a model has a unit too. With regional data in orders and models of
revenue, the planner gave the three tests I tried 100% assurance and no false
positives: the smallest effect that matters came from the models, in money, and the
noise from the data, in orders. When a result looks that good, look at the units first.
That data can name its own currency as well, which was only read to save a planned test
([issue 196](https://github.com/dataloton/rapid-mmm/issues/196)).

My first warning about a doubt said "export them again with the same --outcome". With
`kpi` for both it came straight back, and a Meridian export has no such option. A test
now does what the warning says and looks whether it goes away. Do that for every
message that tells people how to fix something.

## A page that runs from what it would replace

*2026-12-31 · v0.12.4.* The setup wizard shows the command that adds an engine. For
one that doesn't load, `doctor` gives the command that installs Rapid MMM again. Run
beside an open wizard, it would replace the program the wizard is running from, and
Windows refuses that halfway. So the page gives `rapid-mmm setup ENGINE`, which makes
an environment of its own. Where there is no such command, it says to stop the wizard
first.

A page has to get three more things right that a command doesn't:

- **A tab opens with the click or not at all.** A browser blocks a tab that a script
  opens 20 seconds after the click. A link opens it at once, and the tab waits for
  the page to be built. Then `location.replace(location.href)` shows it.
  `location.reload()` keeps the reader's place, and the dashboard opened 124 px down.
- **Being at a terminal doesn't mean that somebody reads it.** Windows' null device
  counts as a terminal, but it has no size: `os.get_terminal_size` fails on it, as it
  does on a pipe (`cli.common.at_terminal`).
- **A name from a file can be any word.** Looked up in a plain JavaScript object,
  `constructor` is there without anyone having put it in, so a channel of that name
  would have counted as taken. A `Map` holds only what was put in.

## Compare the built texts with the approved ones

*2026-12-31 · v0.12.4.* The wizard's sentences were approved in a table, in English
and French, and went into the two catalogues screen by screen. One French sentence in
the catalogue was an older draft. It was good French, so nobody reading the page
would have noticed. A script that fills in each sentence's examples and looks it up
among the built ones found it.

When a text is approved in one place and shown from another, compare the two by
script and in both directions: what was approved and isn't built, and what is built
and was never approved.
