# Rapid MMM

<!-- mcp-name: io.github.dataloton/rapid-mmm -->

[![tests](https://github.com/dataloton/rapid-mmm/actions/workflows/tests.yml/badge.svg)](https://github.com/dataloton/rapid-mmm/actions/workflows/tests.yml)
![Python 3.12 | 3.13 | 3.14 | 3.15](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14%20%7C%203.15-0F5E63)
[![License: MIT](https://img.shields.io/badge/license-MIT-1F2A44)](LICENSE)
![Runs locally](https://img.shields.io/badge/runs-locally-A35F00)

**Rapid MMM is the layer that makes your MMMs accountable: it compares
engines, grades the evidence behind each answer, and closes the loop with
experiments.**

![A 30-second tour of the client report Rapid MMM builds: cover, executive summary, channel returns with evidence grades, engine agreement, diminishing returns, budget scenarios, experiments, regional returns and a channel deep dive, on synthetic sample data (business E)](docs/assets/rapid-mmm-report-tour.gif)

It is a local [MCP](https://modelcontextprotocol.io) server, so Claude
Desktop, Claude Code or any other MCP client can use it.

## Why Rapid MMM

- **It runs on your machine.** No account and no hosted service: your
  data and model files stay where they are.
- **Every engine you fit, one view.** Meridian, PyMC-Marketing, Robyn
  and Rapid MMM's own engine all export to one format, so the same
  questions get the same kind of answer from each, side by side. The
  built-in sample has two of them (PyMC-Marketing and Rapid MMM's own
  engine), ready as soon as Rapid MMM is installed, with no setup.
- **It tells you what to trust.** Every channel gets a grade, and where
  the evidence is weak, it designs the test that would settle it.

**[Live dashboard →](https://dataloton.github.io/rapid-mmm/)** ·
[Quick start](#quick-start) · [Tools](#tools) ·
[Case study](docs/case-study.md)

## Who it's for

- **Analysts and data scientists** who build marketing mix models (MMMs)
  and want to check the data first, compare engines, and see where the
  results are weak.
- **Marketing and finance leads** who set budgets from an MMM's answers
  and want to know which numbers to act on and which to test first.

You don't need to know any engine's code to ask the questions below.

## What you can ask

**Is the data ready?**
- *"Is our data ready for a marketing mix model?"* Checks on structure,
  anomalies, spend variation, channels that move together, confounding
  and past tests, with a verdict: ready, ready with caution, or not
  ready.
- *"What do you need to know that the data can't tell you?"* A short
  questionnaire on the KPI, the decision, brand metrics, known drivers,
  events and past tests, checked against the data.

**Fit your own data with any of four engines:** Google's
[Meridian](https://github.com/google/meridian),
[PyMC-Marketing](https://github.com/pymc-labs/pymc-marketing), Meta's
[Robyn](https://github.com/facebookexperimental/Robyn), or Rapid MMM's
own hierarchical Bayesian engine (hb). The [default install](#quick-start)
brings hb and PyMC-Marketing. The other two need their own setup:
Meridian runs on Python 3.12 or 3.13 with a CPU that has AVX2, in its own
environment, and Robyn needs R.
[Engines](docs/engines.md#all-four-engines-in-one-comparison-step-by-step)
walks through it. Each fit command exports to one shared format, which
the tools then read.

**What does the model say?**
- *"Is TV paying back, and is it saturated?"* ROI and marginal ROI (the
  return on the next dollar) with intervals, and the chance ROI is
  above 1.
- *"How much of our sales came from each channel?"*
- *"Which TV creative works best?"* (hb models)

**What should we do with the budget?**
- *"What if we move \$50k from TV to search?"* The predicted change, its
  interval and the chance it's a gain, flagged when the plan goes
  beyond the spend levels in the data.
- *"What's the best split if no channel moves more than 30%?"* The best
  plan on average, or a cautious one.

**Which results can we trust?**
- *"Can we trust this model?"* A health verdict from convergence and
  holdout fit and, with a benchmark loaded, whether media beat a
  forecast without media.
- *"Do our models agree?"* Engine by engine, channel by channel.
- *"Which channel results can we trust?"* A grade from A to D for every
  channel, and the one action that would raise it.
- *"Does our click data back this up?"* A cross-check against
  multi-touch attribution.

**Which test should we run?**
- *"Which test would settle the most?"* Candidate geo tests ranked by
  how much they'd cut the models' disagreement per unit of cost.
- *"Design a TV go-dark test. How likely is it to give a clear answer?"*
  Geos, weeks, the chance of a clear result and the false positive rate.
- *"Our test has finished. What did it show?"* Two analysis methods; if
  they agree, the result calibrates every engine's next fit.
- *"How have the estimates moved since the last fit?"*

## How it works

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 400}}}%%
flowchart TB
    A["Your weekly data (CSV)"] -->|diagnose_data| B["Data checks and a verdict"]
    A -->|"fit command per engine"| C["Meridian, PyMC-Marketing,<br/>Robyn or hb fit"]
    C -->|export| D["One export format<br/>(curves, draws, diagnostics)"]
    D --> E["Rapid MMM server: 20 tools"]
    E <-->|MCP| F["Claude or another MCP client"]
```

Fitting happens once, wherever the engine runs. The server only reads
the exports, so it starts instantly, and it computes every answer on
each of the model's posterior draws, which is where the intervals come
from. Everything runs on your machine: no account, no hosted service.
More in [Engines](docs/engines.md#how-it-works).

## What you need

- **To read results:** Python 3.12 or later on Windows, macOS or Linux.
- **To fit models: two engines,** so that Rapid MMM can check whether they
  agree. A grade above "Unclear" (C) needs that check, and others.
- **Start with hb and PyMC-Marketing.** They need only Python, and the
  install below brings both.
- **Memory: 8 GB is the minimum, 16 GB is recommended.** With 8 GB, fit one
  engine at a time with other apps closed: PyMC-Marketing's fit of the
  sample business used 3.4 GB at its peak.
- **Add Meridian or Robyn if you want them.** Meridian needs a processor
  with AVX2, or Google Colab. Robyn needs R.

`rapid-mmm doctor` says which engines are ready on your computer and how to
add the others. [Requirements](docs/requirements.md) has the details:
memory, disk, fit times, and what each system supports.

## Quick start

**Requires Python 3.12 or later** (tested on 3.12 to 3.15). The server,
dashboard and report run on all four. Some engine extras need an older
Python: Meridian's installs on 3.12 or 3.13, and PyMC-Marketing's on
3.12 to 3.14. On a newer Python such an extra installs nothing, and its
commands then say which version to use and how.

**With uv (recommended).** uv installs a suitable Python for you, so you
don't need to install Python yourself. Install
[uv](https://docs.astral.sh/uv/getting-started/installation/), then, in
PowerShell or a terminal:

```powershell
uv tool install --python 3.13 "rapid-mmm[standard]"
rapid-mmm doctor
rapid-mmm start
rapid-mmm connect claude-desktop
```

`[standard]` brings hb, PyMC-Marketing, the
[no-media forecast](docs/evidence.md#no-media-benchmark-arima) to compare
them with, the data check, the grades and the client report.

- `doctor` says what is installed and what this computer can't run.
- `start` opens the [setup wizard](docs/commands.md#wizard), a page in your
  browser that only this computer can reach. It has an example dashboard, and
  it takes you from a weekly CSV to the commands that fit your models.
- `connect` adds the server to Claude Desktop after showing you the change.

Python 3.13 is the newest version on which every engine's extra installs.

- **Only reading results?** `"rapid-mmm[diagnose]"` is much smaller, and
  fits no models.
- **Meridian too?** Run `rapid-mmm setup meridian`. It makes a separate
  environment, because Meridian and PyMC-Marketing need different versions
  of the same library.
- **Robyn too?** Install R first, then run `rapid-mmm setup robyn`
  ([steps](docs/requirements.md#robyn)).

**Or with a virtual environment.** The steps below make a 3.12
environment.

On Windows (with the [Python install manager](https://www.python.org/downloads/)
or the `py` launcher, and Python 3.12 installed), in PowerShell:

```powershell
py -3.12 -m venv .venv
& .venv\Scripts\python.exe --version
& .venv\Scripts\python.exe -m pip install "rapid-mmm[standard]"
```

These call the environment's own `python.exe`, so nothing needs
activating. `.venv\Scripts\Activate.ps1` also works if your execution
policy allows scripts; if it says "running scripts is disabled", you can
allow your own with
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (optional).

On macOS or Linux (with `python3.12` on your PATH, for example from
Homebrew, your package manager or pyenv):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python --version
pip install "rapid-mmm[standard]"
```

The version check should print 3.12 before you install.

The server alone needs only `rapid-mmm`, and each part can be added by
name, for example `"rapid-mmm[hb]"`. Never add Meridian or CausalPy to an
environment that has PyMC-Marketing: they need different versions of the
same libraries
([which extras can share one](docs/engines.md#which-extras-can-share-an-environment)).

**Connect it to Claude Code:**

```powershell
claude mcp add rapid-mmm -- C:\path\to\.venv\Scripts\rapid-mmm-server.exe
```

**Or Claude Desktop**, in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "rapid-mmm": {
      "command": "C:\\path\\to\\.venv\\Scripts\\rapid-mmm-server.exe"
    }
  }
}
```

**Or let Rapid MMM do it:** `rapid-mmm connect claude-desktop` (or
`claude-code`, `cursor` or `antigravity`) shows the change, asks, backs
the app's config up and adds the server; `--print-only` changes nothing
([connect](docs/commands.md#connect)).

### Troubleshooting

- **On Windows, `python` opens the Microsoft Store or does nothing.**
  Windows ships shortcuts named `python.exe` and `python3.exe` that point
  at the Store. Turn off the App execution aliases for python.exe and
  python3.exe (Settings → Apps → Advanced app settings → App execution
  aliases). The uv route above doesn't need `python` at all.
- **If an install or upgrade says "Access is denied" or "being used by
  another process",** the AI app that started rapid-mmm-server is holding
  the files. Quit the app and wait 5 seconds. If you installed with
  `uv tool`, run `uv tool upgrade --reinstall rapid-mmm`; without
  `--reinstall`, uv can report success while the install stays broken. If
  you were adding an extra, run that install command again afterwards.
  With pip or pipx, run the same command again.
- `rapid-mmm doctor` names what is missing and what to run next; each
  app's guide below has a section for when it doesn't work.

### Which AI apps work

Rapid MMM is a program on your computer, so it works with apps that can
start a local MCP server. An app that runs only in the cloud can reach a
server at a URL, and Rapid MMM has no hosted version yet.

| App | Works? | How |
| --- | --- | --- |
| Claude Desktop | Yes, on your computer | [guide](docs/guides/claude-desktop.md), or `rapid-mmm connect claude-desktop` |
| Claude Code | Yes, on your computer | [guide](docs/guides/claude-code.md), or `rapid-mmm connect claude-code` |
| ChatGPT desktop app and Codex | Yes, on your computer | [guide](docs/guides/chatgpt.md) |
| Antigravity (Google's Gemini tools) | Yes, on your computer | [guide](docs/guides/gemini.md), or `rapid-mmm connect antigravity` |
| Grok Build (xAI's command-line tool) | Yes, on your computer | [guide](docs/guides/grok.md) |
| Cursor | Yes, on your computer | `rapid-mmm connect cursor` ([connect](docs/commands.md#connect)) |
| DeepSeek | Through an MCP client that runs its models, such as OpenCode or Codex | set the server up in that client; the [ChatGPT and Codex guide](docs/guides/chatgpt.md) covers Codex |
| ChatGPT on the web | Not yet: needs a hosted version | |
| The Gemini app | Not yet: needs a hosted version | |
| Grok in the cloud | Not yet: needs a hosted version | |
| Meta Muse | Not yet: needs a hosted version | |

Each guide follows the app's own documentation and says when it was
last checked. None has yet been tested end to end on a clean machine,
and DeepSeek, Grok Build and Cursor haven't been run here at all.

Step-by-step guides for each app, with what to check when it doesn't
work: [Claude Desktop](docs/guides/claude-desktop.md) ·
[Claude Code](docs/guides/claude-code.md) ·
[ChatGPT desktop and Codex](docs/guides/chatgpt.md) ·
[Gemini tools (Antigravity)](docs/guides/gemini.md) ·
[Grok Build](docs/guides/grok.md). The guides install the smaller
`rapid-mmm[diagnose]`, which is enough to read results: it adds the
evidence grades and the data check to the server's tools. If you already
installed `[standard]`, skip that step.

Building an app, dashboard or script on the server? Every tool's answer
is documented field by field, with a JSON Schema per tool, in
[tool responses](docs/tool_responses.md).

### Where Rapid MMM keeps your files

Rapid MMM never writes inside its own installed package, which an
upgrade would erase. Its own files (the experiment registry when you use
the bundled samples, error logs, and
[the secret for the data fingerprints](docs/engines.md#the-data-profile-and-its-secret))
go in a user folder:

| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\rapid-mmm` |
| macOS | `~/Library/Application Support/rapid-mmm` |
| Linux | `$XDG_DATA_HOME/rapid-mmm`, or `~/.local/share/rapid-mmm` |

Set `RAPID_MMM_HOME` to use another folder. With your own models the
registry sits next to them (`experiments/` beside `models.json`), and
`MMM_EXPERIMENTS` overrides both: when it is set, the registry is there.
Messages always print the folder's full real path.

On Windows, if `.rapid-mmm` exists in your home folder, that is the user
folder instead. `rapid-mmm connect claude-desktop` makes it for Claude
Desktop from the Microsoft Store, whose server can't share a folder under
AppData with a terminal
([why](docs/guides/claude-desktop.md#the-microsoft-store-version-on-windows)).

Python from the Microsoft Store redirects `%LOCALAPPDATA%` into a hidden
private copy (under `%LOCALAPPDATA%\Packages\PythonSoftwareFoundation...\LocalCache\Local`),
so the folder is not where Explorer would look. Use the path the message
prints, or set `RAPID_MMM_HOME` to a folder you choose.

- **Docker:** mount a volume and point `RAPID_MMM_HOME` at it, for example
  `docker run --mount type=volume,src=rapid-mmm-data,dst=/data -e RAPID_MMM_HOME=/data ...`.
- **Colab:** mount Google Drive and point `RAPID_MMM_HOME` at a folder on
  it. Run this before Rapid MMM is first imported or started in the
  notebook; without it, the registry, the logs and the secret for the data
  fingerprints are lost when the Colab session ends. Don't share that
  folder with anyone who gets your exports: it holds the secret. (It
  follows the standard Drive mount; Colab's own page needs a sign-in to
  read.)

  ```python
  from google.colab import drive
  drive.mount('/content/drive')

  import os
  os.environ["RAPID_MMM_HOME"] = "/content/drive/MyDrive/rapid-mmm"
  ```

**To contribute, or to use businesses B to E**, work from a clone
instead; it installs the same commands plus the test suite:

```powershell
git clone https://github.com/dataloton/rapid-mmm.git
cd rapid-mmm
py -3.12 -m venv .venv
& .venv\Scripts\python.exe -m pip install -e ".[dev,report]"
```

(On macOS or Linux: `python3.12 -m venv .venv`, then
`.venv/bin/python -m pip install -e ".[dev,report]"`.)

### Try it first on the sample data

With no setup, the server loads sample business F, which comes with
the package: a made-up Canadian business with 4 channels, 12 regions
and 156 weeks. Its PyMC-Marketing, hb and Meridian models were fitted on
the same weekly data, checked by fingerprint. PyMC-Marketing and hb are
healthy; Meridian is "Usable with caution" (12 of its 4,000 draws
diverged). TV, online video and social are graded B. Search is graded C,
because the models disagree on its return. Every answer says it is about
sample data. Ask:

- *"Do our models agree on search?"* No: Meridian puts its return at
  4.21–6.42, above hb's 3.01–4.05. The next step is a geo test.
- *"What if we move \$50k from TV to search?"* All three models say
  revenue rises, from +22,282 (PyMC-Marketing) to +31,844 (Meridian), and
  every range stays above zero.
- *"Design a 16-week test for search."* It warns before any money is
  spent: 38% assurance, so the test probably wouldn't settle it.
- *"How far can I trust these models?"* (`grade_models`)

Agreement isn't proof. Online video is understated by 11–15% in
PyMC-Marketing and hb, most likely in how each fits the shape of its
response curve, and by 6% in Meridian. The models' agreement can't show
it; only a test could.

Two other samples are packaged. Business C, the messy-data example, has
Meridian, PyMC-Marketing, Robyn and hb models that disagree, each "Usable
with caution". Sample A, the default before 0.12, has three models
generated to illustrate one story, not fitted on data. To load either,
set `MMM_DATA_DIR` to the folder this prints (`BUSINESS_C_DIR` or
`SAMPLE_A_DIR`):
`python -c "from rapid_mmm.models import BUSINESS_C_DIR; print(BUSINESS_C_DIR)"`.

A clone of the repo has synthetic businesses B to E as well, with their
data and fits, so you can try every tool before using your own data:

- *"Is business E's data ready for a marketing mix model?"* (Claude
  calls `diagnose_data` on `data/business_e/diagnosis/config.json`.)
- *"How far can I trust business E's models?"* (`grade_models` on
  `data/business_e`.)

Paths are relative to the repo folder; if your client doesn't start
there, give the full path.

### Then your own data

**With the setup wizard.** `rapid-mmm wizard weekly.csv` opens your file in the
[wizard](docs/commands.md#wizard). You say what each column is. It writes a config
for each of the four engines, checks the data, and gives the fit command for the
engines that are ready. Run it again after a fit: its last screen opens your
dashboard, and has the command that connects an AI app to your models.

**Or by hand:**

1. **Fill in the templates.** [`templates/data/`](templates/data/) has
   one CSV per source (sales, media, controls, brand health,
   experiments) and a `config.json` that maps the columns.
   [Data requirements](docs/data_requirements.md) says what each column
   needs and how to merge the files.
2. **Check it.** Ask *"Is my data ready?"* with the path to your
   `config.json`, then answer the questionnaire. Fix anything marked
   blocking before you fit.
3. **Fit and export.** Run the fit commands for hb and PyMC-Marketing,
   which `[standard]` installed, one at a time;
   [Engines](docs/engines.md) gives the config and command for each
   engine.
4. **Point the server at the exports.** Set `MMM_DATA_DIR` to the
   export folder, for example
   `rapid-mmm connect claude-code --models C:\path\to\results` (or
   `claude mcp add --env MMM_DATA_DIR=C:\path\to\results --transport stdio rapid-mmm -- ...`), or an
   `"env"` entry in the Desktop config.
   [Several models](docs/engines.md#several-models) loads more than one.

## Example conversation

Run against sample A's three generated models (made to illustrate one
story, not fitted on data; the default sample before 0.12). Every number
comes from a tool call. ROI is switch-off ROI throughout: what the channel earns,
synergy included, if it were switched off for the whole period.

> **You:** We have an extra \$50k for next half. Where should it go?
>
> **Assistant:** *calls `run_budget_scenario` once per channel*
>
> Search. Adding the \$50k to each channel in turn gives, on Meridian's
> figures:
>
> | Extra \$50k goes to | Added revenue | Left after the \$50k | 90% credible interval | Chance it pays back |
> | --- | --- | --- | --- | --- |
> | Search | +\$86,900 | +\$36,900 | +\$16,300 to +\$59,000 | 100% of draws |
> | Social | +\$52,700 | +\$2,700 | −\$19,200 to +\$34,400 | 58% |
> | TV | +\$32,500 | −\$17,500 | −\$37,800 to +\$5,600 | 10% |
>
> Revenue rises in every case, but only search clearly earns back the \$50k,
> and all three models say so (+\$28,000 to +\$36,900 left after it). Social is
> about break-even on all three. On TV the models disagree: PyMC says it
> gains \$56,800, Meridian and Robyn say it loses money. None of this takes off
> what the products sold cost you. Search's number includes about \$6,900 of
> extra TV × search synergy, because a bigger search response amplifies the
> halo TV already creates.
>
> **You:** OK, and how should we split the budget we already have? We can't
> move any channel more than 30%.
>
> **Assistant:** *calls `optimize_budget` with `max_change_pct: 0.3`*
>
> Move \$54k out of TV: search to \$130k (+30%), social to \$104k (+30%), TV to
> \$146k (−27%). Same \$380k total, about **+\$39,100** in revenue. The model is
> confident: the gain is positive in 97% of posterior draws, and the 90%
> interval runs from +\$10,300 to +\$72,600. It's wide mostly because TV's own
> response is among the least certain parts of the model. A cautious plan
> (`objective: "p10"`) comes out the same here: the limits already bind.
>
> **You:** Do the other models say the same?
>
> **Assistant:** *calls `compare_models` with `max_change_pct: 0.3`*
>
> On search and social, all three agree: their ROI intervals overlap by 75%
> and 94%. On TV, Meridian and Robyn agree and PyMC is the outlier. Meridian
> puts TV's ROI at 1.35 (0.92 to 1.98), counting the TV × search synergy
> supplied with it, and Robyn at 1.30 (0.76 to 1.91 across its 15 models, a
> range rather than a posterior interval), while PyMC says 2.80 (2.29 to
> 3.47), with no overlap. So the budget advice conflicts:
> Meridian and Robyn would cut TV, PyMC would raise it. Two against one isn't
> proof; before moving TV budget, run a lift test on TV and add it to every
> model's calibration.

[![The Model comparison tab: per-channel verdicts, each model's ROI with its interval, the ranking and budget conflicts for the three sample models](docs/images/dashboard-model-comparison.png)](https://dataloton.github.io/rapid-mmm/#compare)

The [dashboard](docs/dashboard.md) shows the same answers as a static
page, built from the same exports and the same code as the tools.

## The client report

`rapid-mmm-report` turns the same exports into a slide report for the
people who own the budget, as HTML, PDF and PowerPoint. It covers the executive
summary, channel returns with their evidence grades, engine agreement,
diminishing returns, budget scenarios, the tests to run next, and an
appendix with regions, channel deep dives and model health. It needs the
`report` extra.

![Nine slides of one Rapid MMM client report in a grid, from the executive summary to a channel deep dive, on synthetic sample data (business E)](docs/assets/rapid-mmm-report-grid-3x3.png)

In a clone, business E's report is one command:

```bash
rapid-mmm-report --run data/business_e/report.json --out results/report
```

## Tools

20 tools. Details and real outputs are in [docs/tools.md](docs/tools.md)
unless another page is named.

| Group | Tools |
| --- | --- |
| Before fitting | `diagnose_data` ([data requirements](docs/data_requirements.md)), `readiness_questionnaire` |
| How far to trust it | `grade_models`, `get_model_health`, `compare_models`, `get_mta_crosscheck` |
| What the model says | `list_models`, `list_channels`, `get_model_summary`, `get_channel_roi`, `get_channel_contribution`, `get_creative_effectiveness` |
| What to do with the budget | `run_budget_scenario`, `optimize_budget` |
| Tests | `design_experiment`, `recommend_next_measurement` ([experiments](docs/experiments.md)), `list_experiments`, `get_experiment`, `analyze_experiment`, `get_run_history` |

## Built to be checked

Every marketing mix model faces collinear channels, additive assumptions
and weakly identified curves. Rapid MMM tells you where they affect your
results: every [limitation is documented](docs/validation.md#limitations),
and every grade is tested against known answers.

Every engine and every grade is tested on synthetic businesses whose
true answers are known, and the results are published, including where
they fall short. The [case study](docs/case-study.md) shows three
engines confidently over-crediting TV on one of them, and what the
grades did about it; [validation](docs/validation.md) has the rest.

## Limitations

An MMM's answers can be wrong in ways its intervals don't show, and the
grades are new. Read the [limitations table](docs/validation.md#limitations),
which says how Rapid MMM treats each one, before acting on a result.

## Contributing

Contributions are welcome: read [CONTRIBUTING.md](CONTRIBUTING.md) for
setup, tests, the data rules and how to propose a dataset or an engine,
and the [code of conduct](CODE_OF_CONDUCT.md). Report security problems
privately ([SECURITY.md](SECURITY.md)). To cite Rapid MMM, see
[CITATION.cff](CITATION.cff).

`pytest` runs the suite. The slow real fits run only when asked for:
`pytest -m robyn` (needs R), `-m hb` or `-m arima`; `-m meridian` and
`-m pymc` also run in a plain `pytest` where their engine is installed.
Lessons learned, and the rule to check them first, are in
[LEARNINGS.md](docs/LEARNINGS.md). The
[project layout](docs/engines.md#project-layout) says where everything is,
and [RELEASING.md](docs/RELEASING.md) how a release is made.

## License

[MIT](LICENSE).

## Contact

Youssef Hakim, youssef.hakim.ca@gmail.com. For bugs and questions,
please use [issues](https://github.com/dataloton/rapid-mmm/issues) or
[Discussions](https://github.com/dataloton/rapid-mmm/discussions); for
security problems, [SECURITY.md](SECURITY.md).
