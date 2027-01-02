# The `rapid-mmm` command

One command, with a subcommand for each thing to do. Back to the
[README](../README.md).

```
rapid-mmm                 the list of subcommands ("New here? Run: rapid-mmm start"); the first time, the setup wizard
rapid-mmm start           a first look: this computer, the sample models, what to do next; the first time, the setup wizard
rapid-mmm doctor          what's installed, what works here, and what to fix
rapid-mmm setup           one engine in its own environment: installed, then checked that it imports
rapid-mmm sample          the sample's models compared and graded, with no fitting
rapid-mmm wizard          the setup wizard, a page in your browser, on this computer only
rapid-mmm init            from one CSV and its column roles, the four engine configs and models.json
rapid-mmm connect         register the server in Claude Desktop, Claude Code, Cursor or Antigravity
rapid-mmm check           check a fit config's data before modelling
rapid-mmm health          how far to trust each loaded model
rapid-mmm report          the client report (HTML, PDF, PowerPoint) from a run file
rapid-mmm dashboard       a static dashboard, one page, from model exports
rapid-mmm schedule        refit on new data and rebuild the report and dashboard, on a schedule
rapid-mmm server          the server an AI app starts
rapid-mmm --version
```

Every subcommand:

- answers `--help` with the extra it needs, an example and a link to its
  section here;
- reports a failure as what happened, why and what to do, never a
  traceback (`--debug` shows it);
- ends by saying what it made, with full paths, and the next step
  (`server` alone prints nothing there: see [server](#server)).

The older commands (`rapid-mmm-diagnose`, `rapid-mmm-report`,
`rapid-mmm-dashboard`, `rapid-mmm-server` and the rest) still work, and
[check](#check), [report](#report), [dashboard](#dashboard) and
[server](#server) run the same code as they do. The fit and export
commands have no subcommand yet.

## start

```powershell
rapid-mmm start
```

[The first time](#the-first-time), it opens the setup wizard. After that it is a
first look, in two steps and under a minute, with nothing fitted:

1. **This computer:** `doctor` in a few lines, and anything to fix with
   its command.
2. **The sample models:** what `rapid-mmm sample` shows.

It ends with the two ways on: connect an AI app
(`rapid-mmm connect claude-desktop`, `claude-code`, `cursor` or
`antigravity`) and ask it about the models, or set up your own data (`rapid-mmm init`). A
doctor finding doesn't stop it; the exit status is doctor's.

## sample

```powershell
rapid-mmm sample
```

The bundled sample is business F, a made-up Canadian business (4
channels, 12 regions, 156 weeks) with PyMC-Marketing, hb and Meridian
fitted on the same weekly data. The command shows:

- each model's engine and health verdict;
- for each channel, every model's ROI with its interval, whether the
  models agree, and why;
- the comparison's summary in plain words;
- the evidence grades (A to D) per channel, with what would raise each.

Nothing is fitted and no engine is loaded: the figures are the saved
results, through the same functions as the `compare_models` and
`grade_models` tools. It always shows the sample, whatever `MMM_DATA_DIR`
or `MMM_MODELS` point at.

The grades need numpy and pandas (the `diagnose` extra) and take under a
minute (17 to 19 seconds on my laptop). Without the extra, `sample` and `start` still show the
comparison, then say in the usual three parts (what happened, why, what
to do) that the grades need the `diagnose` extra, with the install
command for the way rapid-mmm was installed here; the exit status is
unchanged. The grade files
(`grades.json`, `grades_summary.md`) go to rapid-mmm's user folder, never
beside the sample.

## doctor

```powershell
rapid-mmm doctor
```

Read-only. It reports, each with the exact command for any gap:

- the version, the Python it runs on, and how it was installed (uv tool,
  pipx, uv pip or pip), since the install command differs for each;
- the computer's memory and the free space on the current folder's disk,
  against [what fitting needs](requirements.md#memory). Too little is a
  note, not a fault: reading results needs less;
- where the `rapid-mmm` command is, and whether typing `rapid-mmm` finds
  it (PATH);
- each engine and extra as **ready**, **not installed** (with the install
  command for this installation) or **can't run here**, with the reason
  and the way round it: an engine whose packages don't install on this
  Python, or Meridian on a CPU without AVX2;
- R for Robyn: where `Rscript` is and Robyn's version, or what to install;
- where the models come from (`MMM_MODELS`, `MMM_DATA_DIR` or the bundled
  sample) and whether they load;
- which AI apps (Claude Desktop, Claude Code, Cursor, Antigravity) have
  the server registered for you and under what name, and the `connect` command for
  each that doesn't;
- each fit config beside your models (`configs/*.json`, as `init` writes
  them) whose data file is no longer at the path the config names;
- rapid-mmm's user folder, its error logs and the experiment registry,
  and whether each can be written to.

It ends with the engines in short. On a Windows laptop without AVX2,
with hb installed beside rapid-mmm and nothing else, that reads:

```text
Engines, in short
  Ready: hb
  Not installed: PyMC-Marketing, Google Meridian, Robyn
    PyMC-Marketing: not installed. Fix: rapid-mmm setup pymc
    Google Meridian: needs AVX2, or use the Colab notebook. How: https://github.com/dataloton/rapid-mmm/blob/main/docs/engines.md#if-this-computer-lacks-avx2
    Robyn: its Python package isn't installed; R not found. Fix: rapid-mmm setup robyn; install R
  Warning: 1 engine is ready. With fewer than two, agreement can't be checked. A grade above Unclear needs that check, and others. Add PyMC-Marketing: rapid-mmm setup pymc
```

An engine that `rapid-mmm setup` put in its own environment in the
current folder counts as ready, with that environment's name beside it.
One that is installed but doesn't import is listed under "Installed, not
ready".
[Requirements](requirements.md) has what each engine needs.

A gap never stops it. The exit status is 1 only when the core can't
work: an unsupported Python, models that don't load, or a user folder
that can't be written to.

`rapid-mmm doctor --report` also writes the findings and the last error
log to one file in the user folder, to attach to an
[issue](https://github.com/dataloton/rapid-mmm/issues). The file holds
folder paths from your computer, so read it before sending it.

When rapid-mmm runs from a source checkout that isn't installed in the
Python running it, there is no installed metadata to read. doctor says so
and looks for each extra's packages instead.

## setup

```powershell
rapid-mmm setup pymc
```

Installs one engine (`meridian`, `pymc`, `robyn` or `hb`) in its own
environment, `.venv-<engine>` in the current folder, and checks that it
imports there. The rapid-mmm you run it from isn't changed.

| Flag | What it does |
| --- | --- |
| `--env PATH` | make the environment in another folder |
| `--print-only` | show the commands and change nothing |
| `--yes` | run them without asking |

It shows the folder, the Python version and the exact commands, and asks
before it changes anything. An install by uv (`uv tool` or `uv pip`) uses
`uv venv` and `uv pip install`; one by pip or pipx uses `python -m venv`
and that environment's pip. Both install the version of rapid-mmm you run
it from.

- **Python:** the one rapid-mmm runs on if the engine supports it, else
  the newest the engine supports. uv downloads it if it isn't there; with
  pip, setup looks for it and gives the steps if it isn't found.
- **The check** is `doctor`'s own, run by the new environment's Python,
  and waits up to 300 seconds, since a first import is slow. An engine
  that doesn't import, or that couldn't be checked in time, is never
  called ready.
- **An environment that is already there:** if the engine works in it,
  setup says so and changes nothing. If it doesn't, setup reinstalls
  only in an environment it made itself (it leaves
  `rapid-mmm-setup.json` in each) and refuses any other folder. It never
  deletes an environment and never stops another program.
- **Meridian** on a CPU without AVX2 stops before anything is made, with
  the ways round it.
- **Robyn** also needs R and its Robyn package. setup checks for them and
  says what to install in R, but doesn't install them.
- **From a source checkout** it stops and gives the commands that install
  that checkout, because that version may not be on PyPI.

It ends with the full path of the engine's fit command, so there is no
environment to activate. The exit status is 0 when the engine is ready,
with `--print-only`, or when you answer no, and 1 otherwise.

## wizard

```powershell
rapid-mmm wizard
rapid-mmm wizard weekly.csv
```

Opens the setup wizard, a page in your browser that your own computer
serves, in English or French. It installs nothing and fits nothing. It has
five screens:

1. **About you:** your name, your email and the AI apps you use, all
   optional. They stay on this computer, and "Delete my details" removes
   them.
2. **System check:** what [doctor](#doctor) finds, with the command that
   adds each engine you don't have.
3. **Your data:** choose a weekly CSV and say what each column is. Saving
   writes what [init](#init) writes.
4. **Data check:** what [check](#check) finds, and what to correct.
5. **Dashboard:** an example dashboard, the fit command for each engine
   that is ready, and the command that connects your AI apps. Once a model
   is fitted, your own dashboard comes first.

| Flag | What it does |
| --- | --- |
| `--out FOLDER` | your models folder (default: `rapid-mmm-models` in this folder) |
| `--lang` | the page's language: `en` or `fr` (default: the one your models folder names, else your browser's). The page has a menu for it too |
| `--no-open` | print the address and open no browser |

- **Only this computer can reach it.** It listens on `127.0.0.1`, on a free
  port.
- **The address works once.** Reloading the page still works. A second tab,
  or anyone else with the same address, is refused: run the command again
  for a new one.
- **It stops** with Finish in the page, with Ctrl+C in the terminal, or
  after two hours without use.
- **Your file never changes.** One you choose in the page is copied to
  `uploads/` in your models folder, because a browser doesn't say where a
  file is. One named in the command is read where it is.
- **It reads a CSV as a spreadsheet saves it:** with semicolons or tabs
  between the columns, commas in the numbers (it asks what they mean) or
  text that isn't UTF-8. The engines then read a plain copy. Dates have to
  be written as `2023-01-02`.
- **After a fit, run it again.** It opens on its last screen, with your
  dashboard.

### The first time

`rapid-mmm` on its own and `rapid-mmm start` open the wizard by themselves
when nothing is set up yet, which means all four of these:

- you are at a terminal. A script or a scheduled task never opens it;
- a browser window can open. A Linux server without a display has none;
- `rapid-mmm-models` in this folder has no `models.json` and no
  `workspace.json`;
- neither `MMM_MODELS` nor `MMM_DATA_DIR` is set.

`rapid-mmm --help` prints the list of commands at any time, and
`rapid-mmm sample` shows the sample models.

The rules behind it are in the
[design note](design/setup_wizard.md#only-this-computer).

## init

```powershell
rapid-mmm init weekly.csv --date date --outcome revenue --geo geo --channels tv_spend search_spend social_spend --controls promo
```

From one CSV and its column roles, `init` writes a fit config for each of
the four engines and a `models.json`, all reading the same data. It is a
generator only: it fits nothing, and nothing is translated at fit time. The
[setup wizard](#wizard) does the same on a page.

| Flag | What it names |
| --- | --- |
| `--date` | the column with each week's date |
| `--outcome` | the column to explain (revenue, sales, conversions) |
| `--channels` | the media spend columns. `tv_spend` becomes channel `tv`; `search_spend=paid_search` names it yourself |
| `--geo` | the region column, for data by region (leave out for national data) |
| `--controls` | control columns (promotions, price, holidays) |
| `--population` | each region's population, for Meridian |
| `--kpi-type` | whether the outcome is money (`revenue`) or a count such as orders (`non-revenue`). Without it, `init` reads it from the column's name and says how; a name that doesn't tell (`sales`) is read as money. Meridian's config gets the answer as its `kpi_type`. The other engines [read the name](engines.md#the-outcome-money-or-a-count) at each fit, so the printed commands add `--outcome` only when your answer isn't what the name says. For a few names, such as `sign_ups`, `revenue` isn't enough for Meridian, and `init` says to rename the column |
| `--currency` | the currency of the amounts, by its three-letter code: `EUR`. It goes in all four configs, so every fit, export and report uses it. Without it, [a report shows amounts without a symbol](#report) |
| `--out` | the folder to write to (default: `rapid-mmm-models` in this folder) |
| `--force` | replace or remove every file an earlier `init` wrote there |
| `--lang` | the language of the reports and dashboards built from here: `en` or `fr`. It goes in `workspace.json`, which keeps whatever else it holds |

Without `--date`, `--outcome` and `--channels`, in a terminal, it lists
the file's columns and asks for each role, offering its guess (Enter
takes it), then for the language (Enter for English). Started by another
program, it says which flags to give.

It guesses from common names in English and in French, with or without accents
and capitals: `Semaine`, `Région`, `Chiffre d'affaires`, `Commandes`,
`Dépenses TV` (channel `TV`). `Dépenses concurrents` is offered as a control. A
name it doesn't know gets no guess.

A column whose name says it is a competitor's (`competitor_a_spend`,
`comp_tv_spend`, `rival_spend`) is offered as a control, never as your own
media. If one is set as media anyway, `init` and the data check both warn.
`comp_sales` and `comp_store_growth` are read as comparable sales, not a
competitor's.

`init` names every column it leaves out of the model, with a hint read from
its name (`price_a: looks like a price, usually a control`). To use one,
run `init` again with it in `--controls` or `--channels`, and `--force`.

What it writes:

```
rapid-mmm-models/
  configs/meridian.json  pymc.json  robyn.json  hb.json
  models.json
  meridian/meridian_weekly.csv            only when Meridian needs it (below)
  meridian/data_derivation_<date>.json
  data/weekly.csv                         only for a CSV with a byte-order mark
  data/data_derivation_<date>.json
```

- **The data check runs at the end.** After writing, `init` runs the data
  check (the same one as `rapid-mmm check`) on the config it wrote and
  prints the verdict. For a file that isn't ready (repeated rows, missing
  weeks, a history that is too short) it lists each blocking finding,
  says no model should be fitted on the file yet, and exits with status
  1, as `check` does, so a script stops there. The configs are still
  written: they hold the column roles, which stay right, so fix the data
  file and run `rapid-mmm check` again. Without the `diagnose` extra the
  check isn't run; `init` says so and prints the command that adds it.
  National data (no `--geo`) is checked too. With no regions to compare, each
  week of the outcome is compared with the weeks around it.
  Revenue, spend or a control written as text (`"1,234.50"`, `"yes"`) is
  refused before anything is written.
- **The data's full path.** Every config names the CSV by its full path,
  because the engines read a relative path differently (hb from the
  config's folder, the others from the folder the command runs in). If
  the file moves, `rapid-mmm doctor` says each config's data file is no
  longer there; run `init` again with the new path and `--force`.
- **Each engine's own defaults, but for the starting assumptions.** hb's and
  PyMC-Marketing's defaults fail the
  [check on starting assumptions](engines.md#priors-and-the-prior-check). For an
  outcome in money, hb's config therefore says `"effect_prior": "roi"`, and
  PyMC-Marketing's also `"geo_pooling": {"sd": 0.2}`, which the first one needs.
  The configs carry no other model or sampler settings. Add them by hand
  ([engines.md](engines.md) lists them); `init` won't replace a config
  without `--force`.
- **A CSV saved as Excel's "CSV UTF-8"** starts with a byte-order mark:
  three hidden bytes that Robyn's reader would take as part of the first
  column's name. `init` accepts the file, writes a copy without the mark
  (`data/<your file>`, every value the same), points all four configs at
  the copy and says so. Your file is not changed. The note beside the
  copy records the step, and rapid-mmm can rebuild the copy from your
  file to check it. If your file changes, run `init` again with `--force`.
- **`--force`** replaces or removes every file an earlier `init` wrote in
  the folder: the configs, and each derived data file with its note. So
  going from regional to national data leaves no Meridian copy behind.
  A config from before 0.12.4 has no starting assumptions for hb and
  PyMC-Marketing. The one that replaces it does, so the next fit is
  another model and its returns will differ. `init` says so when it
  replaces one.
  It leaves alone what `init` didn't write: a fit's export, other
  configs, other notes, and the entries already in `models.json`.
- **Meridian's population.** Meridian needs a population per region. Name
  the column with `--population` and Meridian reads the same CSV as the
  others. Without one, on regional data, `init` sets population to 1 for
  every region in a copy of the data that only Meridian reads, and writes
  a note beside it recording the step. When the models are compared,
  rapid-mmm rebuilds that copy from your CSV and checks both
  fingerprints, so the four fits are shown to have read the same data,
  not assumed to. Change the CSV after a fit and the check fails, as it
  should.
- **models.json** lists the four export folders (`meridian`, `pymc`,
  `robyn`, `hb`) and keeps every entry it already has. Set
  `MMM_DATA_DIR` to the folder once a first fit is exported there. The
  engines you haven't fitted yet are named, each with its fit command, and
  don't stop the others.

It refuses, writing nothing: a column that isn't in the file, one column
in two roles, two channels with one name, a channel with a control's name,
a file with no rows, and files from an earlier run when `--force` isn't
given.

It ends with the fit command for each engine (marking any this computer
can't run) and the data check to run first.

## connect

```powershell
rapid-mmm connect claude-desktop
```

Registers the rapid-mmm server in an AI app, so the app can start it and
use its tools. The app is `claude-desktop`, `claude-code`, `cursor` or
`antigravity`.

| Flag | What it does |
| --- | --- |
| `--print-only` | show what would change, and the entry to add by hand; change nothing |
| `--yes` | make the change without asking |
| `--models PATH` | point the server at your models: the folder of exports (`MMM_DATA_DIR`) or a `models.json` (`MMM_MODELS`). Without it a new entry loads the bundled sample, and an entry being updated keeps the models it has |
| `--name NAME` | the server's name in the app. Default: `rapid-mmm`, or the name of an entry that already runs the server |
| `--project` | for `claude-code`, `cursor` and `antigravity`: this folder's config (`.mcp.json`, `.cursor/mcp.json`, `.agents/mcp_config.json`) instead of yours |
| `--config PATH` | the app's config file, when it isn't in the documented place |

What it does, in order:

1. Finds the full path of `rapid-mmm-server` (an app started from the
   desktop doesn't share the terminal's PATH).
2. Reads the app's config. A file it can't read is refused and left
   alone, never rewritten on a guess.
3. Shows the config's path, the server's entry now and after, and the
   other servers, which it keeps as they are.
4. Asks. With nobody to ask (started by another program) it changes
   nothing and says to add `--yes` or `--print-only`.
5. Copies the config to a dated backup beside it
   (`<file>.backup-2026-12-14`, then `-2`, `-3`: never over an earlier
   backup), checks the copy, and only then writes the file with its one
   entry changed.

**It never adds a duplicate.** If an entry under any name already runs
`rapid-mmm-server` (or `meridian-mcp`, the command's old name), connect
updates that entry and keeps its name, because two entries show the app
every tool twice. To add a separate one on purpose, name it with
`--name`. If two such entries are already there, it changes nothing and
asks which to update.

**Updating keeps the entry's settings.** Only how the server is started
(its command and arguments) is replaced. The models it was pointed at and
any other setting stay, and connect names what it kept. `--models`
replaces the models, however they were named before; check
`MMM_EXPERIMENTS` and `MMM_GEO_DATA` then, since they stay and were set for
the old models. An entry of that name that runs another program, or is
reached by address, is replaced whole. To go back to the
bundled sample, remove `MMM_DATA_DIR` or `MMM_MODELS` from the entry.

**It never removes or changes another server,** or any other key in the
file.

Where each app keeps its servers, as its own documentation gave it when
last read on 2026-12-14 (Antigravity: 2026-12-24):

| App | Config | Source |
| --- | --- | --- |
| Claude Desktop | `claude_desktop_config.json` in `~/Library/Application Support/Claude` (macOS), `%APPDATA%\Claude` (Windows), `~/.config/Claude` (Linux) | [Connect to local MCP servers](https://modelcontextprotocol.io/docs/develop/connect-local-servers) |
| Claude Code | its own command, `claude mcp add --scope user`, which stores the server in `~/.claude.json`; `.mcp.json` in a project | [Claude Code: MCP](https://code.claude.com/docs/en/mcp) |
| Cursor | `~/.cursor/mcp.json`; `.cursor/mcp.json` in a project; a local server has `"type": "stdio"` | [Cursor: MCP](https://cursor.com/docs/context/mcp) |
| Antigravity | `~/.gemini/config/mcp_config.json`, shared by its app, IDE and `agy` command; `.agents/mcp_config.json` in a project | [Antigravity: MCP](https://antigravity.google/docs/mcp) |

- **Claude Desktop from the Microsoft Store** keeps its config in
  `%LOCALAPPDATA%\Claude-Data\claude_<id>\claude_desktop_config.json` and
  its logs in
  `%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Local\Claude\logs`.
  Its documentation doesn't give these; I read them from a real install
  on Windows 10 on 2026-12-14. `connect` and `doctor` find it without
  being told. A `%APPDATA%\Claude` folder that holds only the Store
  version's `.user-data-left.<id>` marker isn't counted as the regular
  app.
- **The Store version and the user folder.** Windows gives a Store app,
  and the server it starts, a private copy of AppData for new files, so
  the server's records (the sample's experiment registry, error logs)
  would sit where no terminal looks. For a Store install `connect` adds
  `RAPID_MMM_HOME` to the entry, pointing at `.rapid-mmm` in the home
  folder, makes that folder and copies the terminal's records into it
  (each copy checked, originals left). Once the folder exists, rapid-mmm
  on Windows uses it as the user folder when `RAPID_MMM_HOME` isn't set.
  A folder the entry already names outside AppData is kept, and so is the
  terminal's own `RAPID_MMM_HOME` when it is outside AppData; where the
  two would still differ, connect says so. It never merges: records the
  app's server already wrote to its private copy are named and left.
- **More than one Claude Desktop** (the regular installer and the Store
  version, or two Store installs): `connect` lists each with its config
  and asks which to connect. With nobody to ask it changes nothing and
  prints the `--config` to use for each. `doctor` shows a line for each.
- **Claude Code:** `~/.claude.json` also holds the app's own state, so
  connect doesn't edit it. It shows and runs `claude mcp add` (after a
  backup of the file), and to update an existing entry runs
  `claude mcp remove` for that one name first. It needs the `claude`
  command on PATH; `--print-only` gives the command to run yourself.
- **Cursor:** on 2026-12-14 the link above redirected to
  `docs.grok.com/build/agents-window/mcp`, a page titled for "Grok
  Build" that still gives the `~/.cursor/mcp.json` paths; connect uses
  those. Check that page again if Cursor stops seeing the server.
- **Antigravity:** an entry it has switched off (`"disabled": true`)
  stays off when it is updated, and connect says so. Antigravity reads a
  project's config only once you trust the folder.

Afterwards, quit the app completely and start it again, then ask it to
compare the models. `rapid-mmm doctor` lists which apps are connected.

connect has been tested against config files, not against the four apps
themselves, and the `claude` command was never run by the tests.

Step-by-step guides, with what to check when it doesn't work:
[Claude Desktop](guides/claude-desktop.md) ·
[Claude Code](guides/claude-code.md) ·
[ChatGPT desktop and Codex](guides/chatgpt.md) ·
[Gemini tools (Antigravity)](guides/gemini.md) ·
[Grok Build](guides/grok.md). connect doesn't set up ChatGPT, Codex or
Grok Build; their guides give the steps.

## check

```powershell
rapid-mmm check rapid-mmm-models/configs/hb.json
```

The data check, before any fit: structure, figures that look wrong,
anomalies, what the data can and can't tell apart, confounding, experiments
and the readiness questionnaire ([what it looks for](data_requirements.md)).
It is `rapid-mmm-diagnose` under the one name, takes any engine's fit config,
and needs the `diagnose` extra.

| Flag | What it does |
| --- | --- |
| `--out FILE` | keep every check's detail in a JSON file (without it, nothing is written) |
| `--experiments FOLDER` | the experiment registry to read |
| `--currency CODE` | the currency, when the config doesn't set one |
| `--readiness FILE` | the readiness questionnaire (default: `readiness.json` next to the config) |

It prints the verdict and the findings to weigh, and its exit status is 1
when the verdict is "not ready" and 0 otherwise, so a script can stop
before a fit. That differs from `rapid-mmm-diagnose`, which exits 0 on
every verdict.

A problem with the file's weeks or cells is described as a fit would: the
region and the weeks missing from it, or the row and column of a bad value. A
region that the config names and the file doesn't have is "not ready" too,
since every fit refuses it ([which settings are
read](data_requirements.md#shape-one-row-per-geo-per-week)).

If the config's data file is no longer where the config says (`init`
writes the CSV's full path, and files move), check says so, with the
path, before it reads anything.

### What the check can miss

- **Two gaps of similar length in one channel's spend.** A gap is named only
  when it is over twice as long as the channel's longest other pause. If two
  stretches of weeks are missing and neither is over twice the other, each
  looks like one of the channel's usual pauses, and nothing is said.
- **A typing mistake in one region, once the regions are added up.** In a file
  by region, a week typed 1,000 times too high usually stops the fit. In a
  national file the other regions' spend hides part of it, so it usually gets a
  warning and the fit goes on. If you have the figures by region, check that
  file.

### The check before every fit

Every fit command, and the no-media benchmark, runs this check first. If it
says "not ready", the fit doesn't start and you get the findings. On
business F (12 regions, 156 weeks) it added about 1.4 seconds.

One warning is repeated here, because it may be a typing mistake: a week of
spend far above its own history. The fit prints it and goes on. A
[scheduled refresh](#schedule) also writes it to its `summary.txt`, with
anything a `--skip-check` reason in the schedule let the fit past. For the
other warnings, run `rapid-mmm check`.

Four problems can be skipped, because a model can still be fitted on such
data, with less certainty:

- under 52 weeks of history;
- a channel with no spend in any week, with PyMC-Marketing only (hb and Robyn
  can't fit one, and it hasn't been tried with Meridian);
- weeks with an outcome of zero;
- one week of a channel's spend larger than all its other weeks put together.
  That is usually a typing mistake, and sometimes a real burst.

```powershell
rapid-mmm-fit-hb --config hb.json --out results/hb --skip-check "new brand, only 40 weeks of sales"
```

The reason (1 to 200 characters) is saved with the model. The report's model
health slide and the dashboard show it as you typed it, and the model is at
best "Usable with caution". Whoever reads the report reads your reason.

Anything else stops the fit whatever you give, since an engine would read
wrong figures or none: a cell that isn't a plain number, a negative spend or
outcome, a missing, repeated or misdated week, a date that isn't
YYYY-MM-DD, or a column the config names and the file lacks. The message
says which row, and what to write instead.

One week of the outcome larger than all the others put together stops it too.
A model could be fitted on it, but would mostly describe that week. If the
figure is real, start the data after that week, or end it before.

`rapid-mmm report` checks its weekly data the same way. It builds past one of
the four when every model in the run was fitted past it, in the same channels
and regions, and shows the reason on the model health slide.

`--strict-data` also writes every check's detail to `diagnosis.json` in the
output folder. That file has the spend or outcome of the weeks it names, so
look at it before you share the folder.

## health

```powershell
rapid-mmm health
rapid-mmm health hb
```

How far to trust each loaded model: the verdict ("Healthy", "Usable with
caution", "Not reliable" or "Unknown") and warnings that the
`get_model_health` tool gives an AI app. With a model's name it shows
every check behind the verdict with its status, each channel's warnings,
and the comparison with the no-media forecast when the model doesn't beat
it. It reads the exports; nothing is fitted or written, and the exit status
is 0 whatever the verdict.

`--models` takes what the dashboard's does: an export folder, a folder
with `models.json`, a `models.json` file, or `name=folder` pairs. Without
it: `MMM_MODELS`, then `MMM_DATA_DIR`, then the bundled sample.

An engine that `init` set up and you haven't fitted yet doesn't stop the
others: health ends with its name and its fit command. With none fitted, it
stops and gives a command to start with.

## report

```powershell
rapid-mmm report report.json --out results/report
```

The client report from a run file: `rapid-mmm-report` under the one
name, with the same arguments (`--out`, default `results/report`;
`--formats html,pdf,pptx`, any of the three; `--stem report`; the run
file first or as `--run`). It needs the `report` extra. The PowerPoint
names the Inter fonts without embedding them: install the fonts in the
package's `report/fonts` folder (Inter, SIL Open Font Licence) on the
computer that opens the deck, or PowerPoint draws it in another font.
It lists each file it wrote with its full path, prints the report's
notes, and refuses a run file that isn't there
or a format it doesn't write before anything is built. `--stem` is a
plain file name: the folder goes in `--out`, and a stem with a folder in
it is refused.

`--lang fr` writes the report in French. Without it, the language is the
run file's `"language"`, then the one in the `workspace.json` beside the
run file, then English. Names stay as the run file writes them, except
common channels ("Paid search"), which have a built-in translation. The run
file can give its own under `"translations"`, by language, then by the text
it replaces:

```json
"language": "fr",
"translations": {"fr": {"Atlantic": "Atlantique"}}
```

`"benchmark"` names the folder that `rapid-mmm-benchmark-arima` wrote, as a
path from the run file. `[standard]` includes what that command needs:

```json
"benchmark": "arima"
```

The report then says whether each model predicts the held-out weeks better
than a forecast with no media, and a model that doesn't is at best "Usable
with caution". Without the key, the report reads the forecast listed in the
`models.json` beside the run file, if there is one. With neither, the model
health slide says the comparison wasn't made, and the steps to make it are
printed in the terminal. The models
need a [`holdout`](evidence.md#no-media-benchmark-arima) at the end of the
data: one fitted on every week has nothing to compare.

The report's notes list the names shown as written. A translation no native
speaker has reviewed says so in every slide's footer.

The cover can say who prepared the report, under the client's name. Save your
name as `profile.json` in Rapid MMM's user folder, which `rapid-mmm doctor`
prints:

```json
{"name": "Jane Smith", "email": "jane.smith@example.com"}
```

The email is optional. Without a name there is no such line, and to drop it
again you delete the file. Nothing else in the file reaches a report. The
file is read each time a report is built, and a file that can't be read leaves
the line out with a note in the terminal.

The report is written for money. When a model's outcome is
[a count](engines.md#the-outcome-money-or-a-count), such as orders, it stops
before anything is written and says to build the dashboard instead.

The report's amounts are in the currency that its models name, or in the run
file's `"currency"` when none of them names one. Models in two different
currencies stop the report, since it adds up and compares their amounts and
doesn't convert them. A run file that names another currency than its models
stops it too, because it would only change the symbol. So does "\$" beside a
code such as `CAD`, because "\$" can be several currencies. A model left out for
its health stops nothing, since none of its amounts is shown.

To correct a model's currency, change `"currency"` in its fit config and export
the model again with `--config`. It needs no new fit. When nothing names a
currency, amounts have no symbol, and the executive summary says why.

The context slide draws the weekly data's columns the run file names under
`"context_columns"`: `price`, `availability`, `distribution`, `awareness`
and `competitor_spend`. For `availability` and `distribution`, say whether
the column holds a share (0.78) or a percent (78):

```json
"context_columns": {
  "price": "price",
  "distribution": {"column": "distribution_acv", "unit": "percent"}
}
```

A plain column name is read as a share. A share above 1 stops the report,
and so does a percent whose values are all 1 or less, with what to write
instead.

## dashboard

```powershell
rapid-mmm dashboard --models rapid-mmm-models --out site
```

The static dashboard, one page that opens from disk with no server:
`rapid-mmm-dashboard` under the one name, with the same arguments
(`--models`, `--run` or `--dataset ID LABEL MODELS`, one of the three;
`--out`, default `site`; `--title`; `--link TEXT HREF`; `--lang`, the
language the page opens in; `--langs`, the ones its menu offers, default
all). Without a source
it builds the bundled sample's page (about half a minute). It shows the
models fitted so far, and ends with the name and the fit command of each one
that isn't fitted yet. When it shows a count where an export says revenue, it
also prints [how to settle that](engines.md#the-outcome-money-or-a-count).
[dashboard.md](dashboard.md) describes the page.

## schedule

```powershell
rapid-mmm schedule add --run report.json
```

Sets up a recurring refresh of a project whose models you have fitted
once. Run it from the project's folder. Each refresh fits the models again
if the data file has changed, then rebuilds the client report and the
dashboard. Windows Task Scheduler starts it on Windows, cron on macOS and
Linux.

```
rapid-mmm schedule add            set one up, or change it
rapid-mmm schedule list           each one, when it runs and how the last run ended
rapid-mmm schedule remove NAME    stop one; your models, report, dashboard and logs are kept
rapid-mmm schedule run NAME       one refresh now (--force fits even if the data hasn't changed)
```

`add` and `remove` first show the task or the crontab lines as they are
now and as they would be, with the command that changes them, and ask.
`--print-only` stops after showing; `--yes` doesn't ask.

| `add` takes | |
|---|---|
| `--every` | `monthly` (the default, on day 1), `weekly` (Mondays) or `quarterly` (day 1 of January, April, July and October) |
| `--at HH:MM` | the time, by the computer's clock (default 06:00) |
| `--cron EXPR` | instead of those two, a five-field cron expression, on Windows too: `"0 6 * * 1-5"` |
| `--run FILE` | the report's run file, as [report](#report) takes it; without one, only the dashboard is rebuilt |
| `--models FOLDER` | the folder `rapid-mmm init` made (default `rapid-mmm-models`); every engine fitted in it is refreshed |
| `--fit ENGINE CONFIG OUT` | a fit to repeat, for exports laid out another way; once for each |
| `--fit-args "ENGINE=ARGS"` | flags you gave the fit command: `"hb=--draws 1000"` |
| `--env ENGINE=FOLDER` | an engine's environment, if it isn't `.venv-<engine>` in this folder or beside the models folder |
| `--out FOLDER` | where `report/` and `dashboard/` go (default `results`) |
| `--name` | the schedule's name (default: the folder's name) |
| `--skip-check "REASON"` | fit even though the [data check](#check) found [a problem that can be skipped](#the-check-before-every-fit); the reason is shown in the report and dashboard |

What one refresh does:

- **Compares the data** with the last refresh that worked, by the file's
  fingerprint (line endings don't count as a change). The first refresh
  has nothing to compare with, so it fits every model. A changed config
  alone doesn't refit; the summary says so, and `run NAME --force` does it.
- **Rebuilds the copies `init` made** from your data (Meridian's
  population column, a file without its byte-order mark), then runs the
  data check. Data that isn't ready stops the refresh before any fit.
- **Fits in a work folder**, with the currency and model name of the last
  export, and its outcome if you gave it with `--outcome`. Your models are
  replaced only when every fit has worked. If the run file has `grades`, the
  new models are graded again from the `grading.json` beside the grades.
- **Builds the report and dashboard** apart, then puts them in place. The
  client report is written for money, so when the outcome is
  [a count](engines.md#the-outcome-money-or-a-count), such as orders, the
  refresh skips it, builds the dashboard and says so in the summary. `add` says
  it too.
- **Doesn't make the [no-media forecast](evidence.md) again.** After the data
  changes, no model can be compared with the forecast you made before, and the
  health verdicts leave it out. The summary says so and gives the command that
  makes it again. When the held-out weeks have to move first, it says that too.

If anything fails, the models, grades, report and dashboard stay as they
were, or are put back. A refresh cut off by a shutdown is put back at the
start of the next one. Fits that finished are kept, so running it again on
the same data continues from there.

Each run has its own folder, `schedules/<name>/runs/<time>/` in the
[user folder](#doctor), with `summary.txt` (what refreshed, each model's
health, any week of spend far above the rest, what a `--skip-check` reason
let a fit past, why there is no client report, a no-media forecast that is
out of date, or what stopped it) and `log.txt` (everything the commands printed). Nothing sends you a message
when a refresh fails: `rapid-mmm schedule list` shows how the last one
ended, and says if one was cut off and is waiting to be put back.

Good to know:

- **Windows** runs it while you are logged on, and makes up a start missed
  because the computer was off. **cron** doesn't make up missed starts. On
  macOS, cron may need Full Disk Access (System Settings, Privacy &
  Security) to read a project in Documents, Desktop or Downloads.
- **Dates in your files don't move.** A holdout or analysis period given
  as dates in a fit config, and text you typed into the run file (a period
  label, notes), stay as they are. Update them when the data grows.
- **Flags aren't all recorded in an export.** Give any others you used,
  such as `--draws` or `--interactions`, with `--fit-args`.
- **The settings are kept when you run `add`**: the paths of the programs,
  the fits and their flags, and rapid-mmm's own environment variables
  (such as `MMM_EXPERIMENTS`; on macOS and Linux also `PATH`). Run `add`
  again after moving the project or an environment.

## server

```powershell
rapid-mmm server
```

Starts the server an AI app talks to: `rapid-mmm-server` under the one
name. An app starts it itself once it is registered
([connect](#connect)); run it by hand only to see that it starts. It
takes no arguments: the models come from `MMM_MODELS` or `MMM_DATA_DIR`,
or the bundled sample.

The server speaks to the app over standard output, so this is the one
subcommand that prints nothing there, not even an end block. Its one
message (that it has started and is waiting for an app, how to stop it
and how to register it) goes to standard error. `connect` still registers
the full path of `rapid-mmm-server`, which starts without that message.
