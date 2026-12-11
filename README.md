# Rapid MMM

[![tests](https://github.com/dataloton/rapid-mmm/actions/workflows/tests.yml/badge.svg)](https://github.com/dataloton/rapid-mmm/actions/workflows/tests.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-0F5E63)
[![License: MIT](https://img.shields.io/badge/license-MIT-1F2A44)](LICENSE)
![Runs locally](https://img.shields.io/badge/runs-locally-A35F00)

**Ask your marketing mix model anything, and know when not to trust the answer.**

Rapid MMM connects AI assistants such as Claude to your marketing mix
model (MMM). It checks your data before a model is fitted, compares up to
four modelling engines, and grades how far each channel's numbers can be
trusted. It is an [MCP](https://modelcontextprotocol.io) server, so any
MCP client (Claude Desktop, Claude Code and others) can use it.

**[Live dashboard →](https://dataloton.github.io/rapid-mmm/)** ·
[Quick start](#quick-start) · [Tools](#tools) ·
[How it's validated](docs/validation.md)

## Usable with caution, and still wrong

Business E is a synthetic consumer-goods brand where we know the true
answer: 156 weeks, 4 regions, 13 paid media channels, fitted as 10
grouped inputs. Three engines fitted it. On the repo's convergence
standard all three are "usable with caution". All three pass the checks
written before the fits: their 90% intervals contain the true direct
return for search and social, and for at least 7 of the 10 inputs.
Every one says TV returns six to eight dollars per dollar spent,
counting everything TV's spend brings in (its switch-off return):

| Engine | TV's switch-off return per dollar (90% interval) |
| --- | --- |
| Rapid MMM's own engine (hb) | 6.16 (5.08–7.40) |
| PyMC-Marketing | 6.14 (3.74–8.34) |
| Meridian | 8.12 (6.93–9.56) |

**The grades flag it.** Without reading the answer key, `grade_models`
gives TV a **D**: the engines don't agree on how much TV returns. The
action it gives is "run a test".

**The known answer shows why.** Even on the generous test, against
TV's full switch-off return of 3.34 per dollar, every engine's interval
sits above the truth: they give TV 1.8 to 2.4 times too much. Against
TV's direct effect on sales (1.36), which smooth-baseline models mostly
measure, they're 4.5 to 6 times too high. TV, online video and streaming video are bought in the same
weeks: once carryover and the seasonal baseline are taken out, TV's
spend moves with theirs at r 0.85 and 0.86. So the data can't tell the
three apart. In Meridian's fit, TV takes CAD 87.4 million, about the
whole video group's true switch-off effect (85.1 million).

Sources: the fits and criteria in
[business E's Results](docs/fitting_plans/business_e.md#results), the
grades in [`data/business_e/grades.json`](data/business_e/grades.json),
the true values in [`data/business_e/truth.json`](data/business_e/truth.json),
and the video group in
[`data/business_e/tv_diagnosis.json`](data/business_e/tv_diagnosis.json).

> **All data in this repo is synthetic.** Businesses A to E are made-up
> or simulated, with the true answers kept beside them where they exist.
> None comes from a real model or a real business.

## What's different

- **Four engines check each other.** Google's
  [Meridian](https://github.com/google/meridian),
  [PyMC-Marketing](https://github.com/pymc-labs/pymc-marketing), Meta's
  [Robyn](https://github.com/facebookexperimental/Robyn), and Rapid MMM's
  own hierarchical Bayesian engine all export to one format.
  `compare_models` shows where they agree and where they don't, and a
  disagreement is where a test helps most.
- **We test the grades against known answers and publish the result.**
  Every channel gets a grade from A to D. On businesses D and E, where
  the truth is known, no channel earned an A or a B. The C and D
  channels' 90% intervals covered the true direct return 36 times out
  of 51 (71%) and the true switch-off return 23 times out of 51 (45%),
  against a nominal 90%. The models' smooth baselines absorb part of
  the slow brand effect, so they mostly measure the short-term part,
  close to the direct return; either way the intervals run narrow,
  which is what a low grade warns about. Whether A and B intervals
  cover the truth as they should isn't judged yet, because there are
  no A or B results. Details:
  [validation](docs/validation.md#evidence-grades-cd-intervals-cover-the-truth-71-of-the-time).
- **It runs on your machine.** Rapid MMM is a local server with no
  account or hosted service: your data and model files stay where they
  are. Your AI client sees the answers the tools return, as with any
  MCP server.

## Quick start

Requires Python 3.12+.

```powershell
git clone https://github.com/dataloton/rapid-mmm.git
cd rapid-mmm
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

On macOS or Linux, use `python3.12 -m venv .venv` and
`source .venv/bin/activate` instead.

The install adds a `rapid-mmm-server` command that runs the server over
stdio (the pre-v0.9 name, `meridian-mcp`, still works). You normally
don't run it yourself; your MCP client starts it.

**Connect it to Claude Code:**

```powershell
claude mcp add mmm -- C:\path\to\rapid-mmm\.venv\Scripts\rapid-mmm-server.exe
```

**Or Claude Desktop**, in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "mmm": {
      "command": "C:\\path\\to\\rapid-mmm\\.venv\\Scripts\\rapid-mmm-server.exe"
    }
  }
}
```

The paths below are relative to the repo folder. If your client doesn't
start there, give the full path.

**1. Check the data before fitting.** Ask *"Is business E's data ready
for a marketing mix model?"* The assistant calls
`diagnose_data(config="data/business_e/diagnosis/config.json")`. The
verdict is *ready with caution*, with 9 findings and none blocking. One
of them is the TV story above, found before any fit:

> Pairs the data may not separate: TV and Streaming video move together
> (r 0.81 within regions, 0.84 nationally); TV and OLV move together
> (r 0.81 within regions, 0.85 nationally); …

**2. Tell it what the data can't say.** `readiness_questionnaire` asks
what only the business knows (the KPI, the decision, brand metrics,
known drivers, events, tests), one group at a time. Answering the first
group:

```json
{"answers": {"kpi": {"column": "revenue", "currency": "CAD"},
             "decision": "next year's budget split"}}
```

It checks the answers against the data, saves them in `readiness.json`
next to the config, reruns the diagnosis (still *ready with caution*)
and asks the next group, *what moves sales*. In this repo that file is
new and untracked; delete it to start over.

**3. Grade the models.** Ask *"How far can I trust business E's
models?"* The assistant calls `grade_models(dataset="data/business_e")`.
It grades the three healthy fits, writes `grades.json` and
`grades_summary.md` into a git-ignored `grades_output/` folder, and
lists where to start, by share of spend:

```
1. **streaming_video** (20% of spend, grade C): run a test; not mapped: identifiability's data part
2. **tv** (14% of spend, grade D): run a test
3. **pmax** (13% of spend, grade D): more spend variation, or run a test
```

("Not mapped" names a reason for the grade that no single action fixes.)

**To use your own model,** set `MMM_DATA_DIR` to its exported files,
for example `claude mcp add mmm -e MMM_DATA_DIR=C:\path\to\results -- ...`
or an `"env"` entry in the Desktop config. Without it, the server loads
the three sample models of business A (`data/models.json`). See
[Several models](docs/engines.md#several-models) to load more than one,
[Engines](docs/engines.md) to fit and export a model, and
[data requirements](docs/data_requirements.md) for what a dataset needs.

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

## Other MMM tools for Claude

As of December 2026, from each tool's own public pages. Each one works
differently; this is a summary, not a ranking.

| Tool | What it is |
| --- | --- |
| [MMM Labs](https://mmmlabs.ai/) (ScanmarQED) | A Claude connector to the MMM Labs platform, which runs six engines (including Robyn, PyMC-Marketing and Meridian), checks data readiness and offers consultant support. Requires an MMM Labs account. |
| [BlueAlpha MMM plugin](https://bluealpha.ai/mcp/mmm-plugin) | Ten skills over BlueAlpha's remote server, working with a Meridian model: a health check with an A/B/C/F grade, a trust router per channel and a quarterly test roadmap. |
| [BlueAlpha MMM Builder](https://pypi.org/project/bluealpha-mmm-builder-mcp/) | A local MCP server (MIT licence) that scores data readiness and configures a Meridian model, and fits it where Meridian is installed. |
| [Lifesight](https://claude.com/marketplace/connectors/lifesight) | A Claude connector to Lifesight's measurement platform, which combines MMM and causal attribution. Requires a Lifesight account. |
| [MixLift](https://mixlift.io) | An MCP server built on PyMC-Marketing (MIT licence), with a free plan and a Growth plan at $299 a month. |
| [Simba](https://github.com/1749-io/simba-mcp) | An open-source MCP server (MIT licence) for the Simba platform, which is built on PyMC and PyMC-Marketing. |
| [Eulerian](https://claude.com/marketplace/connectors/eulerian-marketing-platform) | A Claude connector to Eulerian's marketing suite; MMM, based on Robyn, is one part of it. |

Rapid MMM is a local MCP server (MIT licence) that reads models from four
engines, checks data before fitting and grades the results.

## How it works

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 400}}}%%
flowchart TB
    F["Weekly data (CSV)"]
    F -->|rapid-mmm-fit| M["Meridian fit"]
    F -->|rapid-mmm-fit-pymc| P["PyMC-Marketing fit"]
    F -->|"rapid-mmm-fit-robyn<br/>(Rscript)"| R["Robyn fit (R)"]
    F -->|rapid-mmm-fit-hb| H["hb fit in PyMC<br/>(geos, creatives, synergy)"]
    M -->|rapid-mmm-export| B
    P -->|rapid-mmm-export-pymc| B
    R -->|rapid-mmm-export-robyn| B
    H -->|rapid-mmm-export-hb| B
    B["Export folder per model<br/>model_info.json, channel_summary.csv,<br/>response_curves.csv, response_curve_draws.csv,<br/>interactions.csv (optional)"]
    B --> C["results.py, compare.py<br/>ROI, contribution, scenarios, intervals,<br/>optimiser, comparison"]
    C --> D["server.py: MCP tools"]
    D <-->|stdio| E["MCP client<br/>(Claude Desktop, Claude Code)"]
```

Fitting happens once, offline, wherever the modelling library runs; the
server only reads the exported files, so it starts instantly and needs
only the MCP SDK. The data checks and grades load numpy and pandas when
they're called. Every answer is computed on each of the model's draws,
which is where the intervals come from. More in
[Engines: how it works](docs/engines.md#how-it-works).

## Example conversation

Run against business A's three sample models. Every number comes from a
tool call. ROI is switch-off ROI throughout: what the channel earns,
synergy included, if it were switched off for the whole period.

> **You:** We have an extra $50k for next half. Where should it go?
>
> **Assistant:** *calls `run_budget_scenario` once per channel*
>
> Search. Adding the $50k to each channel in turn gives:
>
> | Extra $50k goes to | Added revenue | 90% credible interval |
> | --- | --- | --- |
> | Search | +$86,900 | $66,300 to $109,000 |
> | Social | +$52,700 | $30,800 to $84,400 |
> | TV | +$32,500 | $12,200 to $55,600 |
>
> Search's number includes about $6,900 of extra TV × search synergy, because
> a bigger search response amplifies the halo TV already creates. All three
> options are positive in every posterior draw, but search is the clear winner.
>
> **You:** OK, and how should we split the budget we already have? We can't
> move any channel more than 30%.
>
> **Assistant:** *calls `optimize_budget` with `max_change_pct: 0.3`*
>
> Move $54k out of TV: search to $130k (+30%), social to $104k (+30%), TV to
> $146k (−27%). Same $380k total, about **+$39,100** in revenue. The model is
> confident: the gain is positive in 97% of posterior draws, and the 90%
> interval runs from +$10,300 to +$72,600. It's wide mostly because TV's own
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

## More

- [Engines](docs/engines.md): fit and export with Meridian,
  PyMC-Marketing, Robyn or the hb engine (geo-level curves, synergies,
  creatives), or bring your own model's files.
- [Evidence grades](docs/tools.md#grade_models): what they measure; the
  rules are in [phase3_evidence.md](docs/fitting_plans/phase3_evidence.md).
- [Evidence](docs/evidence.md): the no-media benchmark and the
  multi-touch attribution cross-check.
- [Dashboard](docs/dashboard.md): a static page built from the same
  exports and the same code as the tools.
- [Validation](docs/validation.md): recovery against known truth, the
  coverage study and the holdout leakage audit.
- [LEARNINGS.md](docs/LEARNINGS.md): what building and checking it
  taught us.

## Limitations

The main ones; the full list is in
[validation.md](docs/validation.md#limitations).

- **Agreement isn't truth.** Models fitted to the same data can share a
  blind spot, as business E's TV shows. A grade and a disagreement point
  to where a test is needed; they don't replace it.
- **The grades are new.** They have been checked on two synthetic
  businesses, and no channel there earned an A or a B, so the top grades
  are untested.
- **Holdouts aren't all clean.** Robyn and Meridian use held-out weeks'
  outcomes inside their own fitting, so their holdout fit is somewhat
  optimistic and labelled so.
- **The coverage study is a best case.** It simulates with about 2% weekly
  noise per geo, far less than real data; at sample B's 19% the intervals
  are much wider.
- **Robyn's range isn't a posterior.** It says how much the answer depends
  on which good model you pick, not how likely each value is.
- **The health verdict is a screen, not a sign-off.** A model that passes
  can still be wrong if, say, an important driver is missing from the
  data.

[Full list of limitations](docs/validation.md#limitations)

## Contributing

`pytest` runs the suite. The slow real fits run only when asked for:
`pytest -m robyn` (needs R), `-m hb` or `-m arima`; `-m meridian` and
`-m pymc` also run in a plain `pytest` where their engine is installed.
Lessons learned, and the rule to check them first, are in
[LEARNINGS.md](docs/LEARNINGS.md). The
[project layout](docs/engines.md#project-layout) says where everything is,
and [RELEASING.md](docs/RELEASING.md) how a release is made.

## License

[MIT](LICENSE). Badges use Rapid MMM's own colours: teal `#0F5E63`, ink
`#1F2A44` and amber `#A35F00`.
