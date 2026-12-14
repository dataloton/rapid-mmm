# Readiness gap register (v0.12 audit, 2026-12-13)

What stands between a new user and a first report and dashboard, found
before v0.12 starts. The same audit runs again when v0.12 is finished, and
the [launch gate](../fitting_plans/v0.12_plan.md#launch-gate) reads this
register.

## How the gaps were found

- **My clean Linux install** of 0.11.2 with uv: the confirmed blockers I
  listed before the audit (G03, G06–G10 below).
- **A persona audit**: a separate run that used only public material (the
  PyPI page, the GitHub README and docs) from an empty folder on Windows 10,
  playing four people:
  - **P1** a marketer with no Python;
  - **P2** an analyst with Excel and a little Python;
  - **P3** a data scientist in notebooks;
  - **P4** an engineer deploying for a team.

  Tasks: install, first run on the samples, connect an AI app, own data,
  model health, report, dashboard, recover from a mistake. It tested 0.11.2,
  the only version on PyPI that day.
- **An error inventory**: every `raise`, `sys.exit`, `warnings.warn`,
  `parser.error` and print to stderr in `src/rapid_mmm` (430 sites, found
  with an AST scan, now `scripts/error_inventory.py`), plus
  errors observed from argparse, the MCP SDK and missing extras. Each is
  rated on whether it says what happened, why, and what to do next.
  Behaviour was checked in a fresh Python 3.12 venv with the 0.11.3 wheel and
  no extras, then with `[report]`. Summary [below](#error-message-inventory).
- **Environment runs** on this Windows laptop: pip and uv on Python 3.12,
  3.14 and 3.15; Anaconda; Jupyter through nbclient; Docker from PyPI. The
  results are in [environments.md](environments.md).

Severity:
- **blocks**: the person can't go on without outside help;
- **slows**: they can go on, but lose time or have to guess, or get a wrong
  answer without being told;
- **cosmetic**.

Every gap in the top 15 was reproduced on this machine as well as reported.
Where a reproduction differed from the persona audit, the row says so.

## Top 15 blocking gaps

### G01. Tool errors never reach the assistant (blocker #1)

- **Personas:** all; P1 most, who only ever sees the assistant.
- **Severity:** blocks.
- **What happens:** MCP SDK 2.3 (`MCPServer`) treats any exception other than
  its own `ToolError` as a crash. The client gets `is_error=True` and the text
  `Error executing tool <name>`, nothing else. The real message goes to the
  server's stderr log, which Claude Desktop users never open.
  - Inventory: 163 raise sites inside tool paths.
  - Probe: 21 of 29 deliberately bad calls returned only the bare text.
  - Hidden messages include good ones:
    - `results.py:577`, "Unknown channel 'nope'. Known channels: search,
      social, tv";
    - `server.py:252`, how to import MTA evidence;
    - `geo_data.py:141`, how to write `workspace.json`;
    - `models.py:98`, why a model folder can't be read.
- **Reproduced:** with mcp 2.3.0 and a three-tool server, the client saw:

  | the tool | `is_error` | text the client saw |
  |---|---|---|
  | raises `ToolError(msg)` | true | `Error executing tool raise_toolerror: <msg>` |
  | raises `KeyError(msg)` | true | `Error executing tool raise_keyerror` |
  | returns `{"error": {...}}` | **false** | the JSON |

  The SDK's own docstring says it: `UnexpectedToolError`'s message "is only
  `Error executing tool <name>` … so nothing from the original reaches the
  client".
- **Fix (proposed):**
  - Raise, don't return. Every tool body runs inside one wrapper that turns
    an expected failure into a `ToolError` whose text has three labelled
    parts:

    ```
    What happened: Unknown channel 'TV'.
    Why: this model has the channels search, social, tv (names are matched exactly).
    What to do: ask again with one of those names.
    ```

  - The wrapper keeps `is_error=True`, so a client that shows failures
    differently still does.
  - A returned `{"error": …}` is rejected: it reads as a success
    (`is_error=false`), and an assistant can quote the numbers beside it. The
    six tools that return error dicts today move to the wrapper.
  - Expected failures are a small exception family (`UserFacingError` with
    `what`, `why`, `next`). The `DataNotReady`, `ScenarioConfigError`,
    `RobynNotAvailable`, … classes and the plain `ValueError`/`KeyError`/
    `FileNotFoundError` raised in tool paths join it, or are caught and
    re-raised as it.
  - Anything else is a bug. The wrapper still raises a `ToolError`:
    - what: "rapid-mmm hit an internal error in <tool>";
    - why: the exception's type and message;
    - next: "this is a bug: run `rapid-mmm doctor --report` and send the
      file it writes".

    The traceback stays in the server log.
- **Test:** `tests/test_mcp_errors_reach_client.py` (name checked free with
  `git ls-files` before it is written).
  - It starts the real server over stdio with the MCP client and makes one
    bad call per tool: unknown channel, unknown model, missing workspace,
    bad `MMM_DATA_DIR`, missing extra.
  - It asserts `is_error` and that the text contains the server-side
    message, "What happened", "Why" and "What to do".
  - A second test fails if any tool can still produce the bare
    `Error executing tool <name>`. This is checked by raising a plain
    `KeyError` through the wrapper.
  - It must fail once against today's server before it is trusted.

### G02. Python 3.14 and 3.15 are refused, and they are what people have

- **Personas:** all.
- **Severity:** blocks.
- **What happens:** `requires-python = ">=3.12,<3.14"`. pip on the Python
  most people have gets `ERROR: Could not find a version that satisfies the
  requirement rapid-mmm (from versions: none)`, which reads as "the package
  doesn't exist". Where that Python comes from:
  - Anaconda base (3.14.6, tried);
  - the Windows Python install manager (3.15, the `py` default here);
  - Homebrew `python` (3.15.3);
  - Docker `python:latest` (3.15.3).

  Colab's 2026.10 runtime (3.13.18) and Databricks 18 LTS (3.12.3) still
  pass.
- **Measured:** the core works on both. With the 0.11.3 wheel plus
  `[report,diagnose]` on Python 3.14.6 (Anaconda) and 3.15.2, the import,
  all 16 commands, the server, the dashboard, the HTML and PDF report, and
  the read-only samples check all passed. The full test suite on both
  versions is in [environments.md](environments.md#python-314-and-315). So
  the upper bound blocks users for no functional reason in the core.
- **Fix:** v0.12 plan item 2. Widen the core to `>=3.12`, give each engine
  extra its own Python markers, and print a clear message when an engine
  can't install on the running Python.

### G03. A missing extra crashes with `ModuleNotFoundError` instead of naming the extra

- **Personas:** all.
- **Severity:** blocks.
- **What happens:**
  - `rapid-mmm-report` on a base install: `No module named 'scipy'`
    (`report/scenarios.py:545`).
  - `rapid-mmm-diagnose`: `numpy` (`diagnose/checks.py:14`).
  - `rapid-mmm-fit-hb`: `numpy` (`hb_export.py:1013`), then `pytensor`
    (`:764`). Its own message at `:747` ("needs PyMC: pip install
    "rapid-mmm[hb]"") is never reached.
  - The same holds for `rapid-mmm-export`, `-fit-pymc`, `-export-pymc` and
    `-export-hb`.
  - No `--help` names the extra a command needs.
- **Fix:**
  - One `require_extra("report")` helper. It is called at the top of every
    command and tool that needs an extra, before any import. It reads the
    extra's packages from the installed metadata and stops with:
    - what: "rapid-mmm report needs the report extra";
    - why: which package is missing;
    - next: the exact command for how it was installed, from `doctor`'s
      install detection (`uv tool install --reinstall "rapid-mmm[report]"`,
      `pip install "rapid-mmm[report]"`, or `uv add`).
  - Every `--help` names its extra.

### G04. `diagnose_data`, the first own-data step, fails on the documented install

- **Personas:** P1, P2.
- **Severity:** blocks.
- **What happens:** the README says the server "needs nothing more" than
  `pip install rapid-mmm`, then asks "Is my data ready?". `diagnose_data`
  answers `Error executing tool diagnose_data`, and the client never sees
  `No module named 'numpy'`. Its `except ImportError` at `server.py:506`
  surrounds an import that succeeds; numpy is imported later.
  `readiness_questionnaire` gets this right ("needs numpy and pandas: pip
  install 'rapid-mmm[diagnose]'").
- **Fix:**
  - G01 plus G03 cover the mechanism.
  - Separately: the own-data path installs `[diagnose]` from the start (the
    install guide's second line, and the extension and plugin bundle it).
    pandas and numpy are small next to what people install for MMM.

### G05. A wrong `MMM_DATA_DIR` makes every tool fail, `list_models` included

- **Personas:** P4; P1 and P2 at the own-models step.
- **Severity:** blocks.
- **What happens:**
  - A missing folder: every tool answers `Error executing tool list_models`.
  - A folder of data CSVs instead of exports: no answer.
  - The good message (`models.py:98`, "has neither model_info.json … nor
    models.json") stays in stderr.
  - `rapid-mmm-dashboard --models <bad>` blames `MMM_MODELS`, a variable the
    user never set (`models.py:78`).
- **Fix:**
  - Check the model source when the server starts. Log one plain line to
    stderr.
  - Keep serving: every tool answers with the reason and the fix (G01). One
    tool, `get_started`, reports it first (plan item 4).
  - Messages name the setting the user actually used (flag or variable).

### G06. There is no `rapid-mmm` command, and 16 others with no starting point

- **Personas:** all.
- **Severity:** blocks.
- **What happens:**
  - An install adds `rapid-mmm-server`, `meridian-mcp` (an undocumented old
    alias), eight fit/export commands, `-benchmark-arima`, `-import-mta`,
    `-dashboard`, `-analyze-experiment`, `-diagnose` and `-report`.
  - Typing `rapid-mmm` gives "command not found".
  - No help says where to begin.
- **Fix:**
  - One `rapid-mmm` command with subcommands: `start`, `doctor`, `sample`,
    `check`, `fit`, `health`, `report`, `dashboard`, `server`, `connect`.
  - `rapid-mmm --help` opens with "New here? Run `rapid-mmm start`".
  - The old commands stay as aliases for one release, each printing its
    replacement once (plan item 1).

### G07. `rapid-mmm-server` is silent in a terminal and ignores `--help`

- **Personas:** P1, P2, P4.
- **Severity:** blocks; P1 decides the install is broken.
- **What happens:** run by hand, it prints nothing and waits on stdin.
  `--help` starts the server. With stdin closed (in Docker too) it exits 0
  silently.
- **Fix:**
  - `--help` and `--version` are handled before the server starts.
  - When stdin is a terminal, it prints to stderr and keeps waiting, so a
    client that runs it in a terminal still works:

    ```
    This is the rapid-mmm server. An AI app starts it for you; you don't run
    it yourself. To connect one: rapid-mmm connect claude-desktop (or
    claude-code, codex, gemini, cursor, vscode). Ctrl+C to quit.
    ```

### G08. No easy sample report, and the run file is undocumented

- **Personas:** all.
- **Severity:** blocks for own data; slows on the samples.
- **What happens:**
  - `rapid-mmm-report` needs a run file (`report.json`). The bundled sample
    run file sits inside site-packages, and nothing points to it.
  - The only description of the format is in `docs/design/report_plan.md`.
    That page also shows a `--run` flag the command rejects (the dashboard
    does take `--run`).
- **Fix:**
  - `rapid-mmm sample` writes the sample models and run file into a folder
    the user can see.
  - `rapid-mmm report --sample` builds the sample report.
  - `docs/report.md` gives a minimal run file, a field table and what each
    missing input leaves out.
  - Both commands accept the run file the same way.

### G09. Outputs end without the full path, and without a next step

- **Personas:** all; P1 most.
- **Severity:** blocks for P1, who can't find the file.
- **What happens:**
  - The dashboard prints `Wrote site\index.html`, a relative path, and
    doesn't say it used the samples.
  - The report:
    - writes into a `results/report` folder the user didn't name;
    - prints relative paths, then 16 lines like `note: regions_compared: left
      out (its input isn't in the run file).` that bury the three file lines;
    - never says to open `report.html`.
  - `--formats docx` writes only JSON and exits 0.
  - Fit commands end at "Wrote rapid-mmm export to <out>", with no health
    verdict and no next step.
- **Fix:** every command ends with the same three-part block:
  - what was made, with full paths;
  - anything left out, in plain words and counted ("3 of 19 slides were
    left out because the run file has no regional data: see docs/report.md");
  - the next step ("Open it: <full path to report.html>").

  An unknown format is an error. The section ids go behind `--verbose`.

### G10. Installed commands aren't on PATH, and the fix is a technical warning

- **Personas:** P1, P2.
- **Severity:** blocks.
- **What happens:**
  - uv: "`…\.local\bin` is not on your PATH. To use installed tools, run
    `$env:PATH = …` or `uv tool update-shell`". The command then isn't found
    until a new terminal is opened after `uv tool update-shell`.
  - pip (Windows and conda): "WARNING: The scripts meridian-mcp.exe, … are
    installed in '…\Scripts' which is not on PATH" (seen in the conda run).
  - Activate.ps1 is often blocked by the execution policy.
  - GUI AI apps don't read shell PATH changes at all.
- **Fix:**
  - The install guide is uv-first, with `uv tool update-shell`, "open a new
    terminal", and a check step (`rapid-mmm doctor`).
  - No guide step depends on activating a venv.
  - Every AI-app config that `rapid-mmm connect` writes uses the absolute
    path of the installed command, so PATH never matters there.

### G11. Own data: the templates aren't installed, the merge needs Python, and a missing CSV is a traceback

- **Personas:** P1 blocks; P2 slows.
- **Severity:** blocks.
- **What happens:**
  - `templates/data/` (eight files) isn't in the wheel.
  - The template config points at a merged `weekly.csv` that the templates
    don't include; making it needs the pandas snippet in
    `data_requirements.md`.
  - `rapid-mmm-diagnose config.json` then crashes inside pandas:
    `FileNotFoundError: … 'weekly.csv'`.
  - The templates are six weeks long, so they can never pass. A user never
    sees what "ready" looks like.
- **Fix:**
  - `rapid-mmm start` (and the `get_started` tool) asks for a spreadsheet:
    one xlsx or a folder of CSVs. It reads the sheets itself, so there is no
    merge step and no pandas snippet.
  - Templates ship in the package, and `rapid-mmm sample --templates`
    copies them.
  - A 104-week template example passes the check.
  - A missing file names the full path that was tried, and the folder paths
    are resolved against.

### G12. Connecting an AI app: no real path, no config location, no restart, no check

- **Persona:** P1.
- **Severity:** blocks.
- **What happens:**
  - The README's command uses the placeholder
    `C:\path\to\.venv\Scripts\rapid-mmm-server.exe`.
  - It doesn't say:
    - where `claude_desktop_config.json` lives;
    - that backslashes double in JSON;
    - that Claude Desktop needs a full restart;
    - what success looks like;
    - where the logs are.
  - Codex's default `startup_timeout_sec` is 10 s and `tool_timeout_sec` is
    60 s. A cold server start on Windows took 3–7 s, which is close to the
    first.
- **Fix:**
  - `rapid-mmm connect <app>` writes (or prints, with `--print`) the entry
    for that app with the absolute command path, and raises Codex's
    timeouts. It backs up the existing file first and never overwrites
    another server's entry.
  - Each app's guide ends with the first prompt to try and what the answer
    looks like.

### G13. No command catches anything: 365 error sites end in a traceback (377 with library errors)

- **Personas:** P1, P2.
- **Severity:** blocks; P1 reads a 15–40 line traceback as "broken".
- **What happens:** none of the 15 `main` functions wraps its work, so every
  `raise` reachable from a command prints a full traceback, with the real
  message on its last line. Examples:
  - `rapid-mmm-fit --config nope.json` prints `FileNotFoundError` with a
    traceback.
  - A relative `csv_path` blames "registry tests" the user never asked for
    (`calibrate.py:312`).
  - `rapid-mmm-fit-robyn` without nevergrad glues two hints into one garbled
    sentence (`robyn_export.py:374` and `:390`).
- **Fix:**
  - The CLI counterpart of G01: one entry wrapper prints the three-part
    message and exits 1.
  - An unexpected exception prints "this is a bug" plus a path to a file
    with the traceback. `--debug` shows it inline.

### G14. The README's test-design questions fail on the samples

- **Personas:** P1, P2, P4.
- **Severity:** blocks.
- **What happens:**
  - "Design a TV go-dark test" (`design_experiment`) and "Which test would
    settle the most?" (`recommend_next_measurement`) need weekly geo data
    (`workspace.json`), which the packaged sample doesn't have.
  - On 0.11.3 both fail at once with the bare `Error executing tool …`. The
    hidden message is good ("experiment design needs weekly geo-level
    history: add a workspace.json next to models.json …").
  - The persona audit saw both time out at 110 s on 0.11.2 with no message
    at all. I didn't reproduce the timeout on 0.11.3.
- **Fix:**
  - Ship weekly geo data with the sample, so the README's questions work
    after a pip install.
  - G01 carries the message.
  - The README marks which questions need your own geo data.

### G15. A spreadsheet attached in chat doesn't reach the tools

- **Personas:** P1, P2.
- **Severity:** blocks, because it is how P1 expects to start.
- **What happens:**
  - In Claude Desktop, file transfer to a connector is a beta that works
    only for remote connectors listed in the directory: "Custom connectors
    and MCP servers you add yourself don't work with file transfers".
  - An attached spreadsheet reaches the model as text, not as a file the
    local server can open. The model may try to paste rows into a tool call,
    or answer from the text without running a check.
  - Codex, Gemini CLI, Claude Code and Cursor run where the files are, so a
    path works there.
  - See [environments.md](environments.md#how-a-spreadsheet-reaches-the-tools).
- **Fix (plan item 5):**
  - Tools take a path.
  - `get_started` tells the assistant to ask for the file's location, or to
    ask the user to drop it into the folder `rapid-mmm start` created and
    printed (the inbox).
  - For small sheets, a tool accepts the rows inline (CSV text, capped at a
    size the client can carry) and saves them to the inbox, saying it did.

## Other gaps

| id | gap | personas | severity | proposed fix |
|---|---|---|---|---|
| G16 | `optimize_budget {"max_change_pct": 30}` is read as ±3000% and returns an unconstrained plan (total change 45,001 against 39,114 at 0.3), with no warning. Reproduced on 0.11.3. The same applies to `compare_models`. | all | slows (silent wrong answer) | Reject values over 1: "max_change_pct is a share: 0.3 means 30%. Did you mean 0.3?". Making this an error is a code change, not a rule change. |
| G17 | The PyPI page still shows 0.11.2's README: clone, `Activate.ps1`, `pip install -e ".[dev]"`, business E prompts that only work in a clone. The 0.11.3 publish run (49144202432) is waiting for approval in the `pypi` environment. | P1, P2 | slows | Approve the 0.11.3 publish. The release checklist checks the PyPI version against the GitHub release before any announcement. |
| G18 | uv installs on 3.15 although `Requires-Python` says `<3.14`. uv ignores upper bounds ([docs](https://docs.astral.sh/uv/concepts/resolution/)), so the bound stops only pip. | P3, P4 | slows | Moot once G02's fix lands. Until then the guide passes `--python 3.12`. |
| G19 | Unknown or mis-cased channel names ("TV", "television") fail. The README and dashboard write "TV". | all | slows | Match case-insensitively and by label. An unknown name lists the valid ones (G01). |
| G20 | The registry and run history default to inside site-packages (`…/rapid_mmm/sample_data/experiments`). A registered test would write into the installed package. `MMM_EXPERIMENTS` and `MMM_RUNS` are documented only in tools.md. | P4 | slows | Default to the user's rapid-mmm folder (`platformdirs`-style, created by `start`). One table lists every environment variable. |
| G21 | `grade_models {"dataset": "data/business_e"}` on a pip install says "has no grading.json" for a folder that doesn't exist. It resolves relative paths against the server's working folder. | P1, P2 | slows | Check that the folder exists, print the absolute path tried, and say B–E are in a clone only. |
| G22 | No documented Python API. `dir(rapid_mmm)` is empty, although the tools are plain functions (`rapid_mmm.server.get_model_health()`), and `report.build_report`/`render` and `dashboard.build` work in a notebook. | P3 | slows | A small public API (plan item 6). |
| G23 | In a notebook, `report.render` floods the cell with hundreds of fontTools subsetting INFO lines. `render` and `dashboard.build` return relative paths. | P3 | slows | Quiet fontTools' logger inside render. Return absolute `Path`s. |
| G24 | Fit docs and every fit `--help` assume a clone (`pip install -e ".[hb]"`, `data\hb\hb_config.json`, "see docs/engines.md" without a URL). No example config ships in the wheel. | P2, P3 | slows | Pip-form commands. `rapid-mmm fit --example hb` writes an example config. Full docs URLs in every help. |
| G25 | Clone-only examples aren't marked (dashboard `--dataset data/hb/models.json`, `--run data/business_e/report.json`). | all | slows | Mark "(clone only)" and give the pip-install equivalent. |
| G26 | Thin `--help`: `rapid-mmm-diagnose`'s `config`, `--experiments`, `--currency`, `--out`; `-analyze-experiment`'s `--start`, `--end`, `--methods`, `--seed`; `-benchmark-arima`'s `--model-name`, `--outcome`. No command has `--version` or an example. | P2, P4 | slows | Help text for every option, plus an "Example:" epilog with the docs URL. The test in plan item 3 checks for both. |
| G27 | `rapid-mmm-diagnose` uses dataset jargon in findings meant for a user ("business D's awareness", "exclude_geo_weeks", "mediator"). | P1, P2 | slows | Plain words in the finding. The engine setting goes on a second line for the assistant. |
| G28 | `--out` on diagnose and analyze-experiment writes JSON silently. | P2 | cosmetic | Print the full path (G09's block). |
| G29 | `meridian-mcp` is installed and documented nowhere. | P1, P4 | cosmetic | Drop it in v0.12, after one release of printing a deprecation line. |
| G30 | Pydantic validation errors are readable but carry a `https://errors.pydantic.dev/…` link and type codes. | P1, P2 | cosmetic | The wrapper rewrites them as "run_budget_scenario: budget.tv should be a number, got '50k'". |
| G31 | Codex's defaults (10 s startup, 60 s per tool) are short for fits and for designs over every placebo window. | P4 | slows | `rapid-mmm connect codex` sets both. Long tools send MCP progress notifications. |
| G32 | rapid-mmm isn't on conda-forge (`conda search -c conda-forge rapid-mmm` finds nothing), and Meridian isn't either. | P2, P3 | slows | No conda package in v0.12. The conda guide uses `pip` inside a 3.12 env (tier 2). |

## Error-message inventory

The full table is [error_inventory.csv](error_inventory.csv): one row per
site, with the file and line, function, surface, message and ratings.
[`scripts/error_inventory.py`](../../scripts/error_inventory.py) writes it
from the source with an AST scan, so rerun the script rather than editing
the CSV. Each message is rated on three questions: does it say what
happened, why, and what to do next? The ratings come from keyword rules, so
they are a first pass, not a judgement per message.

| count (source sites, from the script) | what |
|---|---|
| 430 | error sites in `src/rapid_mmm` (`raise`, `sys.exit`, `warnings.warn`, `parser.error`, prints to stderr); 30 are developer invariants |
| 400 | say what happened |
| 271 | say why |
| 125 | say what to do next |
| **90 (21%)** | **meet all three** |
| 365 | can end in a raw traceback on the command line |
| 163 | are raised on MCP tool paths, so the assistant sees only `Error executing tool <name>` |

The audit also observed 24 errors that come from outside our source, so the
script can't list them:
- argparse's usage errors;
- the MCP SDK's validation and `Error executing tool` texts;
- `ModuleNotFoundError` for each missing extra (G03);
- file-not-found and JSON errors from the standard library;
- the six error dicts that tools return (`server.py:308`, `:506`, `:536`,
  `:539`, `:568`, `:573`), which reach the assistant at `is_error=false`.

With them, the audit's total was 454 entries, 93 (20%) meeting all three.
In v0.12 those paths go through the same wrapper (G01, G03, G13), so the
script's table covers every message a user can see.

**Where they cluster:**
- **Tool paths:**
  - `results.py`, `server.py`, `geo_data.py`, `models.py`;
  - design: `experiments/`;
  - calibration: `calibrate.py`.
- **Fit and export commands:** the four engine exporters.
- **Report:** `report/data.py` and `report/scenarios.py`. The scenario
  messages are mostly good: they name the key, the valid values and the
  run-file field.

The best messages are the report's scenario errors. For example, "vendor_minimums: unknown media
column 'x'. Columns: …", where the user's own config is checked against
their own data. The worst are developer invariants that a user can still
reach, such as the bare `infeasible` from the budget allocator
(`report/scenarios.py:595`), and bare library errors from missing extras.

In v0.12 the same script backs the test in plan item 3:
- every site it finds must be a structured user-facing error with
  what / why / next, or be marked as a developer invariant;
- a test checks that the committed CSV equals a fresh run, so the table
  can't drift from the code.

## Status at v0.12 checkpoint 1 (2026-12-13)

The audit above is kept as written. Where things stand in the v0.12
worktree (not released):

- **Error inventory:** 456 sites. 422 structured (what, why, next step),
  32 internal (developer invariants), 2 re-raises, 0 plain.
- **G02:** Python 3.12 to 3.15 are supported. Engine extras carry their
  own Python markers (Meridian below 3.14, PyMC-Marketing and CausalPy
  below 3.15). An extra that can't install names the Python versions that
  work and gives the exact commands. CI tests 3.12 to 3.15, and the core
  tests may not skip there.
- **G03:** a missing extra names itself. Meridian checks the CPU for AVX2
  before its import.
- **G14:** the default sample is business C, whose geo data matches its
  models, so test designs on it are real designs. Sample A's design note
  stays for sample A.
- **Launch gate 10 (no silent wrong answers):** same data is confirmed by
  fingerprint, or through a recorded derivation that is rebuilt and
  checked. A preprocessed input is named and left out. Sample A says its
  models are generated.
- **Launch gate 11 (nothing written inside the package):** every packaged
  sample keeps its registry in the user folder, and grading with no
  arguments writes there.

## What worked

- `py -3.12 -m venv .venv` then `& .venv\Scripts\python.exe -m pip install
  rapid-mmm` worked first time, with no activation. The base install is
  light (the MCP SDK only).
- The server starts in 3–7 s on the bundled sample, with no setup.
  `list_models`, `compare_models`, `run_budget_scenario`, `get_model_health`,
  `get_channel_roi`, `optimize_budget`, `get_mta_crosscheck` and
  `get_creative_effectiveness` give well-labelled answers with plain-English
  health warnings and holdout caveats.
- `rapid-mmm-dashboard` with no arguments built a page from the samples in
  4 s.
- Once the data were merged, `rapid-mmm-diagnose` gave a plain verdict with
  an action per finding.
- `data_requirements.md` is thorough.
- From PyPI, in Docker (`python:3.12-slim-bookworm`), the report (HTML, PDF)
  and dashboard wrote to a bind mount with no changes.
