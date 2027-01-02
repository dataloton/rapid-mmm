# Engines: fitting and exporting models

How a model gets from weekly data to the files the server reads, for each
of the four engines. Back to the [README](../README.md).

## How it works

- **Fit offline, serve instantly.** Fitting an MMM takes minutes to
  hours and needs TensorFlow, PyMC or R. That happens once, in
  [`meridian_export.py`](../src/rapid_mmm/meridian_export.py),
  [`pymc_export.py`](../src/rapid_mmm/pymc_export.py) or
  [`robyn_export.py`](../src/rapid_mmm/robyn_export.py), wherever the library
  runs (a laptop, a GPU box or Colab). The server only reads the exported
  files, so it starts instantly, needs only the MCP SDK and works with any
  MMM that can produce the same files.
- **Several models, one set of answers.** All three exporters write the same
  files, so the server can load models side by side and `compare_models` can
  show where they agree, and with three, which one is the odd one out. Where
  careful models disagree is exactly where an experiment is worth running.
- **Uncertainty all the way through.** The export keeps a sample of draws as
  one response curve per draw. Every answer (ROI, contribution, a scenario, an
  optimised plan) is computed on each draw, so it comes with an interval and,
  for scenarios, how often the change is positive. For Meridian and
  PyMC-Marketing the draws come from the posterior. Robyn has no posterior:
  its draws are the Pareto-optimal models it kept, so its intervals are the
  range across those models and its probabilities are counts ("12 of 15
  models"), labelled as model-selection spread everywhere they appear. That
  range says how much the answer depends on which good model you pick, not
  how likely each value is, and with few models (the check flags fewer than
  5) it understates uncertainty.
- **Smooth curves.** Between exported points, curves are drawn with monotone
  cubic (PCHIP) interpolation, so returns fall off smoothly instead of in
  straight-line steps, and the optimiser no longer parks spend on curve points.
  See [Smooth response curves](tools.md#smooth-response-curves).
- **Synergies, estimated or supplied.** Meridian, PyMC-Marketing and Robyn
  are additive by design, so they don't estimate how channels interact. If
  you have that evidence from somewhere else (a geo experiment, another
  model), add an `interactions.csv` and every scenario and the optimiser take
  it into account. The hb engine estimates synergy for pairs you declare,
  with its uncertainty carried draw by draw (see
  [the hb engine](#fit-with-rapid-mmms-own-hierarchical-bayesian-engine-hb)).
- **Calibration nudges, it doesn't overrule.** In Meridian a lift test
  shapes a channel's ROI prior; in PyMC-Marketing and hb it is one more
  observation to fit; in Robyn it is one more objective for choosing models.
  Either way the model can still move away from it if the data disagrees,
  so compare the model's ROI with the test's before treating it as
  confirmed.
- **[`results.py`](../src/rapid_mmm/results.py)** holds all the logic and has
  no MCP dependency, so it is tested on its own.
  **[`server.py`](../src/rapid_mmm/server.py)** is a thin layer that registers
  each function as an MCP tool, using the official
  [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).

## Using your own model

The server reads a folder of files. [`data/meridian_sample/`](../data/meridian_sample) has a complete
example of each.

| File | Required | Contents |
| --- | --- | --- |
| `model_info.json` | yes | `model_name`, `outcome`, `currency`, `period`, `total_outcome`, `baseline_outcome`; optional `outcome_column` and `outcome_from` ([below](#the-outcome-money-or-a-count), from 0.12.4), `ci_level`, `interpolation` (`"pchip"`, the default, or `"linear"`), `uncertainty_kind` (`"posterior"`, the default, or `"model_selection"`), `health` (fit diagnostics) and `calibration` (lift tests per channel) |
| `channel_summary.csv` | yes | `channel,spend,incremental_outcome,roi,mroi`, one row per channel |
| `response_curves.csv` | for scenarios | `channel,spend,incremental_outcome`, several spend levels per channel |
| `response_curve_draws.csv` | for intervals | `channel,draw,spend,incremental_outcome`, one curve per posterior draw |
| `interactions.csv` | no | `channel_a,channel_b,lift[,source]`: extra outcome the pair produces together at current spend; `source` is `estimated` (by the model) or `input` (the default) |
| `interaction_draws.csv` | no | `channel_a,channel_b,draw,lift`: the lift on each posterior draw (hb), so its uncertainty enters scenarios, the optimiser and P(gain) |
| `creative_summary.csv`, `creative_attributes_effects.csv` | no | Creative effectiveness and attribute effects (hb) |
| `data_profile.json` | no | Keyed fingerprints of the data per week and channel, and the columns' names ([below](#the-data-profile-and-its-secret)) |

Any CSV may have a `geo` column: rows with an empty geo are national, the
rest load as one sub-model per geo (the tools' `geo` argument).
`model_info.json` may also carry `data_fingerprint` (`{"sha256", "file"}`, a
hash of the input CSV with line endings normalised), which every exporter
and the ARIMA benchmark now write.

**What a fit was (v0.12).** A fit also writes `fit_identity`
(`{"config_sha256", "data_fingerprint"}`: a hash of the fit config as
fitted, and the data's fingerprint) into `model_info.json` and beside the
saved model: `fit_identity.json` inside hb's and Robyn's model folders,
`<model file>.fit_identity.json` beside PyMC-Marketing's and Meridian's.
Re-exporting a saved model writes the data fingerprint from that record,
and keeps the calibration record, fingerprint and spend range of the
export it replaces only when that export came from the same fit (the
same record). Otherwise they aren't carried, and the command says why. A
model saved before v0.12 has no record, so nothing is carried. If the
replaced export was calibrated, the new one records `calibration_unknown`
(the reason, and the old calibration fields as they were): grading treats
the model as calibrated on those tests, and the tools and dashboard say
"calibration unknown". An optional
file (holdout predictions, curve draws, interactions, creative tables)
that an export doesn't write is removed, so none survives from the export
it replaces.

**The currency.** Every fit, the no-media benchmark and every export write the
currency that the fit config names, as `currency` or `diagnosis.currency`
(`rapid-mmm init --currency EUR` puts it in all four configs). `--currency` is
for a config that names none. If both are given and differ, the command stops
before it fits or writes anything. An export command reads the config you give
it with `--config`. Without one, hb reads the config saved with the model, and
any export that replaces one from the same fit keeps its currency.

### The outcome, money or a count

`outcome` is `revenue` for money and `kpi` for a count. Without `--outcome`,
every hb, PyMC-Marketing and Robyn fit and export, and the no-media benchmark,
read it from the name of the outcome column:

| The column's name | The export says |
| --- | --- |
| says a count: `orders`, `sign_ups`, `Commandes` | `kpi` |
| says money: `revenue`, `order_value`, `Chiffre d'affaires` | `revenue` |
| doesn't say: `y`, `sales`, `Ventes`, `order_total` | `revenue`, and a line says so and how to change it |

`--outcome` always wins: give `--outcome revenue` for a column such as
`bookings` that holds money. The label is written at the export, so changing it
takes no new fit, and an export that replaces one from the same fit keeps the
outcome and the model name that someone gave.

Meridian has no such option. It reads `kpi_type` in its config, `"revenue"` or
`"non_revenue"`, and without one it fits the outcome as revenue. Changing that
does take a new fit. When it makes revenue of a column that is plainly a count,
the fit says so before it starts. With `"non_revenue"` and a `revenue_per_kpi`
column, Meridian counts orders and gives its results in revenue, so the export
says `revenue`.

`"revenue"` settles nothing for a name that `init` couldn't read before 0.12.4,
such as `sign_ups`, `Commandes`, `Inscriptions` or `Réservations`. `init` wrote it
in those configs by itself, so it doesn't show that anyone chose it. The model is
taken as one of a count, and gets no client report. If such a column does hold
money, rename it in the data file, then run `rapid-mmm init` and the fit again.
Meridian may read a copy of your file that `init` made, so changing the name in
the file and in the config isn't always enough. `init` needs `--force` to replace
the configs it wrote, and that drops any setting you added to them.

From 0.12.4 an export also records:

- `outcome_column`, the column's name;
- `outcome_from`, what decided: `"option"` (`--outcome`), `"config"` (Meridian's
  `kpi_type`), `"name"` (the column's name) or `"default"` (none of them settles
  it).

`rapid-mmm-export`, Meridian's export command, needs `--config` for both. It
also records `"default"` when `kpi_type` was changed after the fit.

The dashboard shows a count [without a currency](dashboard.md#a-count-such-as-orders),
the budget tools take no spend off it, the [client report](commands.md#report)
stops, and a [scheduled refresh](commands.md#schedule) skips the report. All of
them ask one rule, `outcomes.says_count`: a label of `revenue` that nobody chose
is a count when the outcome's column plainly is one.

An export from before 0.12.4 records neither field. They are looked up in two
files its fit left:

- **Its column** is in `data_profile.json`, for a fit made with 0.12.2 or later.
- **Whether someone chose the label** is in its fit config, the one beside the
  export folder (`configs/<name>.json`, where `rapid-mmm init` puts it). For an
  older fit, so is the column. That config is read as it is today: if it has
  named another outcome since that fit, fit or export the model again.

With no config there, the dashboard and a refresh look in the one that a run file
names. The budget tools don't read run files.

For a Meridian export the column isn't enough. `revenue` is right for orders whose
config says `"non_revenue"` and names a `revenue_per_kpi` column, and only a
Meridian config shows that. Without one, the export keeps its label. When its
config has lost that column since the fit, or the run file names another model's,
it reads as a count. In each case, export it again with `--config`, naming the
config it was fitted with.

`list_models`, `get_model_summary` and `get_channel_contribution` give the label
as it is in the export. To settle such a model:

- **It is a count:** export it again. A Meridian model needs a new fit, with
  `"kpi_type": "non_revenue"`. Fitted as revenue, it gave orders the default
  priors of money. So the dashboard, `compare_models` and the budget tools call
  its outcome "orders fitted as revenue", and say that it can't be compared with
  the other models.
- **It is money:** export it again with `--outcome revenue`, or for Meridian with
  `--config` and `"kpi_type": "revenue"` in that config. When `init` couldn't
  read the name, only a new name does it for Meridian.

### Weeks to leave out of a fit

A one-off week, such as a strike or an error in the data, can make a model credit
media for something else. `exclude_geo_weeks` in the fit config leaves it out, one
region and week at a time:

```json
"exclude_geo_weeks": [["on_toronto", "2025-08-04"], ["on_toronto", "2025-08-11"]]
```

Write the region and the week as the data file has them. `rapid-mmm check` names
the weeks worth looking at.

| Engine | What it does with such a week |
| --- | --- |
| hb | leaves it out of the fit |
| PyMC-Marketing | gives it an indicator of its own, which takes it out of the fit just as well. The data needs a region column |
| Meridian | leaves it out of the fit. It takes this setting or a `holdout`, not both |
| Robyn and the no-media forecast | keep it, and a comparison with a model that left it out says so |

The week stays in the data, so its spend and its outcome still count in every
return and total. On data without regions, the region is `national` for hb and
`national_geo` for Meridian. Robyn's fit stops on either name there, so leave the
setting out of its config.

`event_geo_weeks` takes the same kind of list, for a week that the model should
keep and give an effect of its own, such as a one-off promotion. hb and
PyMC-Marketing read it.

### Hold weeks back to test the models

`rapid-mmm init` writes no holdout, so a new config fits every week. Nothing then
tests how well a model predicts weeks it hasn't seen, and no channel can grade
above Unclear, even when two engines agree.

To hold weeks back, add this block to each engine's config, with your own dates,
and fit again:

```json
"holdout": { "dates": [["2025-09-29", "2025-12-22"]] }
```

- **First date:** the first week to hold back. Thirteen weeks are a full quarter.
  With fewer than 8 the test isn't assessed, and grades stay at Unclear or below.
- **Last date:** the last week in your data. PyMC-Marketing, Robyn and the
  no-media forecast accept no other.
- **The same weeks for every engine,** so that they can be compared.
- **More time:** PyMC-Marketing then fits twice, once without those weeks and once
  with all of them.

### The data profile and its secret

From 0.12.2 every fit writes `data_profile.json` beside its export, so a
later version can say which weeks and channels of the data have changed
since. **Nothing reads the fingerprints yet.** Only the name of the outcome's
column is read, for [an export made before 0.12.4](#the-outcome-money-or-a-count).

- **What it holds:** a fingerprint of each channel's spend per week, of
  the outcome per week (both over every region), and one of all the file's
  other columns together. With them, the names of the weeks, regions,
  channels and columns. No spend, sales or other figure.
- **What the fingerprints ignore:** the order of the rows, line endings,
  and how a number is written (`0.00` is `0`). An empty cell isn't zero.
- **The secret:** a plain fingerprint of one number can be guessed by
  trying likely amounts. So each is made with 32 random bytes kept in
  `fingerprint_secret.txt` in
  [rapid-mmm's user folder](../README.md#where-rapid-mmm-keeps-your-files).
  The first fit makes the file; one secret serves all your datasets. It is
  never written to an export or printed. The profile holds a short label
  that tells whether two profiles used the same secret.
- **A re-export** into the fit's own folder keeps the profile, and only
  when it came from the same fit. Exported into another folder, the model
  has no profile there: copy the file across yourself. Exports from before
  0.12.2 have none, and re-exporting doesn't add one.
- **If the data file changes while the model is being fitted,** the fit
  finishes without a profile and says so: fit again.
- **If the secret can't be read or written,** the fit still finishes. It
  writes no profile and says why. A damaged file is never replaced.

**Using two computers** (or a cloud machine for the fits): each makes its
own secret, and profiles made with different secrets can't be compared
week by week. To share one, copy `fingerprint_secret.txt` by hand into the
other computer's user folder **before its first fit**. If it has made its
own already, replacing it means profiles made with the old one can't be
compared with later data. rapid-mmm has no command for this.

**Send the secret apart from the exports.** Anyone who has both can test
guesses against the fingerprints. On a shared computer, anyone who can
read your user folder can read the secret. Back it up as you would a
password. If it is lost, the next fit makes a new one: only the
week-by-week comparison with older fits is gone.

**models.json writes itself (v0.12).** Every fit and re-export adds its
folder to the `models.json` in the folder above it, creating the file if
needed. It never removes or changes an entry: a folder already listed is
left as it is, and a name already used for another folder isn't taken
(the command says so).

**How synergy scales.** `lift` is the extra outcome at current spend. At other
spend levels it is multiplied by the share of each channel's current response
that is kept:

```
synergy = lift × (f_a(spend_a) / f_a(current_a)) × (f_b(spend_b) / f_b(current_b))
```

So it saturates along with the channels and falls to zero if either channel is
switched off. Make sure `baseline_outcome` excludes the lift, so that baseline,
channels and synergy add up to `total_outcome`.

Keep real results in `data/private/`, which is git-ignored.

### Several models

Put a `models.json` next to the export folders, mapping a name to each folder
(relative to the file). The first model is the default for every tool:

```json
{ "meridian": "meridian_sample", "pymc": "pymc_sample", "robyn": "robyn_sample",
  "arima": "arima_sample", "mta": "mta_sample" }
```

Each folder's `model_info.json` says what it is: an MMM (no `kind`, or
`"kind": "mmm"`), a no-media benchmark (`"kind": "benchmark"`) or MTA
(`"kind": "mta"`). Evidence folders can go anywhere in the list; the first
MMM is still the default.

The server looks for models in this order:

1. `MMM_MODELS`: a path to a `models.json`, or inline name=folder pairs, such
   as `meridian=C:\results\meridian,pymc=C:\results\pymc`.
2. `MMM_DATA_DIR`: one export folder (one model, as before), or a folder with
   a `models.json`.
3. The bundled default sample, business F, in
   [`data/business_f/`](../data/business_f/models.json): PyMC-Marketing,
   hb and Meridian fitted on one data file. Business C
   ([`data/business_c/`](../data/business_c/models.json), the messy-data
   example with Meridian, PyMC-Marketing, Robyn and hb) and sample A's
   generated models ([`data/models.json`](../data/models.json)) load
   through `MMM_DATA_DIR`.

A setup with one model works exactly as before: tools take no `model`
argument and answers have no `"model"` field.

**An engine that isn't fitted yet doesn't stop the others.** `rapid-mmm init`
lists all four in `models.json` before you fit any. An entry counts as not
fitted yet when `configs/`, beside `models.json`, has a config of its name and
its folder has no `model_info.json`. The fitted models load, and
`rapid-mmm health`, `dashboard`, `doctor` and `list_models` name the others,
each with its fit command. With no model fitted, or with anything else missing,
loading stops and says so.

**An export that lists a channel twice stops them all from loading.** Only one
row per channel can be read, so part of its spend and return would be left
out. Robyn wrote such exports up to 0.12.3 when several columns had one
channel name. Fit that model again with a name per column. To load the others
meanwhile, take it out of `models.json`.

**Same data, or no comparison.** When the models record a data fingerprint
and the hashes differ, `compare_models` refuses to compare them, naming each
model's file and hash: models fitted on different data can't agree or
disagree in any meaningful sense. Exports from before v0.8 (such as sample
business A's) have no fingerprint and are compared as before; mixed with
models that have one, they're compared with a warning that the same data
can't be confirmed. The benchmark's "what media adds"
applies the same rule and reports "not comparable" for different data.

### Which extras can share an environment

The server needs no extra: it only reads exports. Fitting needs the
engine's extra, and some engines can't share an environment:

| Extras | Together? | Why |
|---|---|---|
| `pymc` and `meridian` | **No: separate environments** | PyMC-Marketing 1.5 needs ArviZ 1.2 or later; Meridian needs ArviZ below 0.20 |
| `pymc` and `causalpy` | **No: separate environments** | PyMC-Marketing 1.5 needs PyMC 6.4 or later; CausalPy 0.9 needs PyMC below 6 |
| `pymc`, `hb`, `pyfixest`, `diagnose`, `dev` | Yes | |
| `causalpy` with `hb` or `pyfixest` | Yes | hb runs on PyMC 5 or 6 |
| `standard` with `meridian` or `causalpy` | **No: separate environments** | `standard` is `diagnose`, `hb`, `pymc` and `report`, so it has `pymc`'s two conflicts |

**With pip,** naming a conflicting pair in one command fails with
`ResolutionImpossible`. Adding the second one later doesn't: pip changes
the shared libraries and only warns, which breaks the first. Give each its
own environment.

**With uv,** these pairs are declared under `[tool.uv] conflicts` in
`pyproject.toml`:
- `uv sync` and `uv sync --extra pymc` (or `--extra meridian`, or
  `--extra causalpy`) work;
- `uv sync --all-extras`, or a conflicting pair, stops with "Extras ...
  are incompatible with the declared conflicts".

Make one environment per engine, e.g. one for PyMC-Marketing and hb, one
for Meridian, and one for CausalPy. `analyze_experiment` reaches
CausalPy in its own environment through `RAPID_MMM_CAUSALPY_PYTHON`
([tools.md](tools.md#analyze_experiment)).

`rapid-mmm setup <engine>` makes such an environment for one engine and
checks that the engine imports ([commands.md](commands.md#setup)).

Meridian needs a CPU with AVX2, so its environment may be on another
machine.

### All four engines in one comparison, step by step

This is what it takes today to compare Meridian, PyMC-Marketing, Robyn
and hb on your own data: two Python environments plus R, about thirteen
commands, and four config files written by hand. Since v0.12 the
exports add themselves to `models.json` (step 6), and a config generator
(`rapid-mmm init`) removes the hand-written configs.

`rapid-mmm setup meridian`, `setup hb`, `setup robyn` and `setup pymc`
can replace steps 1 and 2: each makes one environment, named after its
engine, and prints the full path of its fit command. The commands in step
5 then start from those paths.

On Windows, in PowerShell (on macOS or Linux use `python3.13 -m venv`
and `.venv-…/bin/` instead of `py -3.13` and `.venv-…\Scripts\`):

1. An environment for Meridian, hb and Robyn's Python side. Meridian
   installs only on Python 3.12 or 3.13, and needs a CPU with AVX2:

   ```powershell
   py -3.13 -m venv .venv-meridian
   .venv-meridian\Scripts\python.exe -m pip install "rapid-mmm[meridian,hb,robyn]"
   ```

2. A second environment for PyMC-Marketing, which can't share one with
   Meridian:

   ```powershell
   py -3.13 -m venv .venv-pymc
   .venv-pymc\Scripts\python.exe -m pip install "rapid-mmm[pymc]"
   ```

3. R 4.x from [r-project.org](https://www.r-project.org/), then Robyn in
   R: `install.packages("Robyn")`.
4. One config per engine, each in its own format, all pointing at the
   same CSV: Meridian's `fit_config.json`, `pymc_config.json`,
   `robyn_config.json` and `hb_config.json` (each is described in its
   section below). Models fitted on different data are refused by
   `compare_models`.
5. Fit and export each engine:

   ```powershell
   .venv-meridian\Scripts\rapid-mmm-fit.exe --config fit_config.json --out results\meridian
   .venv-pymc\Scripts\rapid-mmm-fit-pymc.exe --config pymc_config.json --out results\pymc
   .venv-pymc\Scripts\rapid-mmm-export-pymc.exe --model results\pymc\pymc_model.nc --out results\pymc
   .venv-meridian\Scripts\rapid-mmm-fit-robyn.exe --config robyn_config.json --out results\robyn --python .venv-meridian\Scripts\python.exe
   .venv-meridian\Scripts\rapid-mmm-export-robyn.exe --model results\robyn\robyn_model --out results\robyn
   .venv-meridian\Scripts\rapid-mmm-fit-hb.exe --config hb_config.json --out results\hb
   .venv-meridian\Scripts\rapid-mmm-export-hb.exe --model results\hb\hb_model --out results\hb
   ```

6. `results\models.json` is written by the fits above, each adding its
   folder: `{"meridian": "meridian", "pymc": "pymc", "robyn": "robyn", "hb": "hb"}`
   (in the order they ran; the first is the default, so reorder it by hand
   if you want another).
7. Point the server at it: `MMM_DATA_DIR` set to `results`, in
   `claude mcp add` or the Desktop config.

PyMC-Marketing and hb need no C compiler: PyTensor 3 compiles with Numba,
which pip installs ([requirements](requirements.md)). Without AVX2
(some laptops), run step 1's Meridian fit on Colab or a Linux machine and
copy the export folder back.

### Fit and export with Meridian

The exporter is an optional extra, because Meridian brings TensorFlow with it:

```powershell
pip install -e ".[meridian]"
```

**Fit from a CSV and export in one step.** Describe your data in a JSON config;
[`examples/fit_config.example.json`](../examples/fit_config.example.json) shows
the shape. Column mappings are passed straight to Meridian's
`DataFrameDataLoader` (what its `CsvDataLoader` hands the file to; Rapid MMM
reads the file itself so that a region coded `NA` is kept), `model_spec` to
`ModelSpec` and `sampling` to the prior and posterior samplers. If a fit has
divergences, raise `sampling`'s `target_accept` (Meridian's own default is 0.85; try 0.95) and `n_adapt`
(500; try 1,000). The fit gets slower. `target_accept` is read from 0.12.2;
earlier versions ignored it without saying so. A real business F fit on
Meridian 2.2.2 with 0.95 had no divergences, but its R-hat was 1.013, so it
stayed at REVIEW: the setting helps with divergences and isn't a cure for a
REVIEW fit.

Meridian has no seasonal term of its own: its knots carry the season, and after
the last knot the baseline is flat. `"seasonal_controls": 2` adds 2 yearly sine
and cosine pairs as controls, on every week of the data, held-out weeks included
(0, the default, adds none). `model_spec.knots` must then be below the number of
weeks: Meridian refuses a control that is the same in every region when there is
a knot per week, its default for data with regions. A national promotion or
holiday in your own data needs the same setting. No number is tested well enough
to recommend yet, so check the model's health after the fit.

```powershell
rapid-mmm-fit --config fit_config.json --out results --currency CAD
```

This fits the model, writes the export to `results/` and saves the fitted
model next to it. The export includes the fit diagnostics behind
`get_model_health`. A full fit with the default sampling settings is slow on
a CPU; Colab with a GPU is the easy option.

#### If this computer lacks AVX2

On Intel and AMD processors, Meridian's libraries (JAX and TensorFlow)
are built for CPUs with AVX2, an instruction set most processors since
about 2013–2015 have. Without it they fail as they load, and on some
systems the program is stopped outright. So `rapid-mmm-fit`,
`rapid-mmm-export` and any other step that needs Meridian ask the CPU
first: Windows through the system's processor-feature query, Linux
through `/proc/cpuinfo`, macOS through `sysctl`. If AVX2 is missing they
stop with a message before loading Meridian. Apple Silicon Macs aren't
checked: Meridian's ARM builds don't use AVX2. An older jaxlib needs less
than that, but Rapid MMM doesn't support it yet
([what I tested](requirements.md#processor)).

Without AVX2 you still have two routes:
- use PyMC-Marketing, Robyn or hb on this computer;
- fit Meridian on Colab or a Linux machine with AVX2, then copy the export
  folder back. The server only reads exports, so it works with Meridian
  models on any CPU.

**Hold out weeks** to see how the model predicts data it wasn't fitted on.
Add a `holdout` block with date ranges, or a random share of geo-weeks:

```jsonc
"holdout": { "dates": [["2026-05-04", "2026-06-29"]] }
// or
"holdout": { "random_ratio": 0.1, "seed": 0 }
```

This becomes Meridian's `HoldoutSpec`, and the health block then reports
train and test R², MAPE and wMAPE separately.

**Calibrate with experiments.** If you ran a lift test (a geo experiment or a
conversion lift study), add it to a `calibration` list:

```json
"calibration": [{
  "channel": "search", "roi": 3.3, "standard_error": 0.45,
  "start_date": "2026-03-02", "end_date": "2026-04-12", "total_spend": 40000
}]
```

`roi` is the incremental outcome per unit of spend the test measured, and
`total_spend` what the channel spent during the test. `kpi_type` is `"revenue"`
(the default) or `"non_revenue"`, for a test that measured a count. The tests go
to Meridian's `CalibrationBuilder`, which turns them
into ROI priors for those channels (several tests per channel are combined),
and the fit uses `media_prior_type: "roi"` unless `model_spec` says otherwise.
Meridian takes no test, of either type, for a model of a count that has no
`revenue_per_kpi` column
([issue 170](https://github.com/dataloton/rapid-mmm/issues/170)): fit such a
model without calibration, with `"experiments": false`.
The export records each test, which is how `get_channel_roi` can say a channel
was calibrated with an experiment. Models exported with `rapid-mmm-export`
also record calibration when their ROI priors were built this way.

**With a `revenue_per_kpi` column** (the model counts orders, say, and gives
its ROI in revenue), tests from the experiment registry aren't used yet: fit
without calibration, with `"experiments": false`. In a row you write
yourself, `roi` is in revenue, or in units of the count when the row says
`"kpi_type": "non_revenue"`. Meridian then turns it into revenue with the mean
of that column.

**Export a model you already fitted**, for example in a notebook:

```powershell
rapid-mmm-export --model model.binpb --out results --draws 200
```

`--model` takes a file saved with Meridian's `save_meridian` (`.binpb`,
`.txtpb`) or the older `save_mmm` pickle. Add `--interactions lift.csv` to
include synergy evidence; the exporter subtracts it from baseline so totals
still add up. `--multipliers` sets the spend levels for the curves (default
0.25× to 3× current spend).

The exporter builds response curves the same way Meridian does: it scales
each channel's historical media by a multiplier across all geos and weeks and
reads the incremental outcome for every posterior draw. Its ROI and mROI
match Meridian's own `Analyzer.roi()` and `Analyzer.marginal_roi()` means.
[`tests/test_meridian_fit.py`](../tests/test_meridian_fit.py) checks that, along
with the holdout and calibration path, on a small real fit (Meridian 2.2.2,
about two minutes on a Colab CPU):

| Channel | ROI (export) | ROI (Meridian) | mROI (export) | mROI (Meridian) |
| --- | --- | --- | --- | --- |
| tv | 0.6231 | 0.6231 | 0.2956 | 0.2956 |
| search | 2.3737 | 2.3737 | 1.2253 | 1.2253 |
| social | 1.4422 | 1.4422 | 0.7241 | 0.7241 |

That fit is deliberately tiny (2 chains of 60 draws), and `get_model_health`
says so: verdict "Not reliable", because the chains haven't converged (R-hat
2.84) and the holdout R² is −29.96. Its real health block is kept in
[`tests/fixtures/`](../tests/fixtures/meridian_2_2_2_health.json) so the normal
test suite checks the verdict against Meridian's actual output format. The
test is skipped unless Meridian is installed:

```powershell
pip install -e ".[meridian,dev]"
pytest -m meridian
```

### Fit and export with PyMC-Marketing

The second exporter writes the same files from a
[PyMC-Marketing](https://github.com/pymc-labs/pymc-marketing) MMM (written
against version 1.5):

```powershell
pip install -e ".[pymc]"
rapid-mmm-fit-pymc --config pymc_config.json --out results\pymc --currency CAD
rapid-mmm-export-pymc --model results\pymc\pymc_model.nc --out results\pymc
```

[`examples/pymc_config.example.json`](../examples/pymc_config.example.json) reads
the same CSV as the Meridian example. PyMC-Marketing models spend directly, so
`channel_columns` maps each spend column to a channel name and there's no
impressions mapping. `model_spec` picks the adstock (`geometric`, `delayed`,
`weibull_pdf`, `weibull_cdf`) with its `l_max`, the saturation (`logistic`,
`hill`, `michaelis_menten`, `tanh`), and any other `MMM` argument such as
`yearly_seasonality`. `sampling` goes to `MMM.fit`.

With a `geo_column`, PyMC-Marketing's default fits every channel separately
in every geo. `"geo_pooling": {"sd": 0.2}` in `model_spec` makes it a
standard hierarchical geo model instead: each geo's channel coefficient is
drawn around a shared channel-level effect (non-centred, on the log scale,
with spread `HalfNormal(sd)`), the adstock and saturation shapes are shared
across geos, and spend and outcome are scaled by each geo's own maximum
over the weeks the fit sees (training weeks only with a holdout). Business
C's configs use it ([experiments](experiments.md#pymc-marketing-geo-pooling-config-change)).

`"effect_prior": "roi"` beside it starts each channel at a return of about 1.2 per
1 spent, Meridian's default. The example config has both, and `rapid-mmm init`
writes both for an outcome in money, because PyMC-Marketing's own defaults fail the
[check on starting assumptions](#priors-and-the-prior-check).

On national data, leave `geo_column` out and set `geo_pooling` all the same. The
fit then puts every row in one region, in memory. The file doesn't change, and the
model stays national in its export, on the dashboard and in the report. Before
0.12.4 this stopped with an error.

**Holdout.** Use the same `holdout` block as the Meridian config, so that
`compare_models` can put the two models' holdout fit side by side. A
time-series model can only predict weeks after the ones it learned from, so
for PyMC the holdout has to be one date range running to the end of the data.
The model is then fitted twice: once without the held-out weeks, to score
them, and once on every week, which is the model exported. That way its ROI
covers the same period as the Meridian model.

**Weeks left out.** PyMC-Marketing can't skip a week, so each week in
`exclude_geo_weeks` gets an indicator of its own, which takes it out of the fit.
The export lists them (`notes.plan_options.excluded_geo_weeks`). A model saved
before 0.12.4 can't name them by itself, and the export command says so. Export
it with `--config` and the config it was fitted with.

**Calibrate with lift tests.** PyMC-Marketing fits lift tests as extra
observations of the response curve rather than as an ROI prior, so a test is
described by the spend change it made:

```json
"calibration": [{
  "channel": "search", "geo": "east",
  "x": 4000, "delta_x": 1000, "delta_y": 3300, "sigma": 450,
  "start_date": "2026-03-02", "end_date": "2026-04-12"
}]
```

`x` is the channel's spend per week before the test, `delta_x` the change in
weekly spend the test made, and `delta_y` (with standard deviation `sigma`)
the change in the outcome it caused. `geo` is required when the model has a
geo column. You can give `roi` and `standard_error` instead of `delta_y` and
`sigma`, but `x` and `delta_x` are still required, and you get a warning: on a
saturating curve the lift from adding `delta_x` depends on where `x` sits, so
an ROI measured from zero spend overstates the lift at a high `x`. The
export records the tests, and `get_channel_roi` notes that they were fitted as
observations.

The exporter builds response curves the same way as the Meridian one, with
PyMC-Marketing's own counterfactual tool
(`mmm.incrementality.compute_incremental_contribution`, carryover included).
[`tests/test_pymc_fit.py`](../tests/test_pymc_fit.py) runs a tiny real fit (two
geos, an 8-week holdout and a lift test) and checks the export against
PyMC-Marketing's own `contribution_over_spend` and
`marginal_contribution_over_spend`, weighted by each geo's spend
(PyMC-Marketing 1.5.0, about 100 seconds on a laptop CPU):

| Channel | ROI (export) | ROI (PyMC-Marketing) | mROI (export) | mROI (PyMC-Marketing) |
| --- | --- | --- | --- | --- |
| tv | 6.7227 | 6.7227 | 4.0399 | 4.0399 |
| search | 19.0027 | 19.0027 | 5.1022 | 5.1022 |
| social | 15.1314 | 15.1314 | 12.3070 | 12.3070 |

The ROI values themselves are meaningless (60 draws per chain on toy data);
the point is that the export agrees with the library. That fit's
`get_model_health` verdict was "Usable with caution", because of 6 divergent
transitions in 120 draws. It's skipped unless PyMC-Marketing is installed:

```powershell
pip install -e ".[pymc,dev]"
pytest -m pymc
```

PyMC prints "g++ not available" on a computer without a C compiler. It
changes nothing here: PyTensor 3 compiles with Numba instead. Real fits run
on Windows; [requirements](requirements.md) has their times.

### Fit and export with Robyn

The third exporter runs Meta's [Robyn](https://github.com/facebookexperimental/Robyn)
through R, using the stable CRAN package rather than the beta Python port.
R is an optional dependency: the server never needs it.

1. Install R 4.x, then Robyn in R: `install.packages("Robyn")` (this also
   brings prophet and rstan; on Windows they come as prebuilt binaries).
2. Install nevergrad, which Robyn's optimiser calls through reticulate:
   `pip install -e ".[robyn]"` in the Python you'll pass as `--python`. The
   extra also brings numpy and pandas, which the
   [data check](commands.md#the-check-before-every-fit) needs in the Python
   that runs `rapid-mmm-fit-robyn`.

```powershell
rapid-mmm-fit-robyn --config robyn_config.json --out results\robyn --python .venv-robyn\Scripts\python.exe
rapid-mmm-export-robyn --model results\robyn\robyn_model --out results\robyn
```

`Rscript` is found on PATH, through `RSCRIPT`, `--rscript` or in R's usual
Windows folder; if it, Robyn or nevergrad is missing, you get an error that
says which and how to install it. Before fitting, the R script checks the
installed Robyn's version and that every function it calls has the arguments
it passes, so a changed API fails clearly rather than halfway through.

[`examples/robyn_config.example.json`](../examples/robyn_config.example.json)
reads the same CSV as the other examples. The config has the same shape as the PyMC one (`csv_path`, `date_column`,
`target_column`, `channel_columns`, `control_columns`, `holdout`,
`calibration`). Each spend column needs its own channel name: Robyn models
every column separately, and the results hold one spend and one return per
channel. A column name has to start with a letter and hold only letters
(accents are fine), digits, dots and underscores. Robyn can't use
`Dépenses TV` or `Chiffre d'affaires`, so the fit stops before R starts and
names the column. The region column can have any name, since R never reads
it. Robyn models one national series, so a `geo_column` is summed
by date, with a note in the export. It doesn't use `exclude_geo_weeks`: it
keeps every week, and a comparison with a model that left some out says so.
`model_spec` takes Robyn's options: `adstock` (`geometric`, `weibull_cdf`,
`weibull_pdf`), `hyperparameters`
ranges per spend column (or `"*"` for all; sensible defaults otherwise),
`iterations` (default 2000), `trials` (5), `prophet_vars`, `prophet_country`,
`pareto_fronts`, `cores`, `seed` and `select_model`.

What goes into the export:

- **Response curves** from Robyn's own response function (`robyn_response`)
  for the selected model, at the same spend multipliers as the other
  exporters, spread over the window's weeks like the historical spend.
- **The selected model** is the one named in `select_model`, or the cluster
  representative with the lowest Robyn `error_score`.
- **Draws** are the curves of every Pareto-optimal model in the selected
  model's cluster, labelled model-selection spread, not a posterior (see
  [Tools](tools.md)).
- **Health** from Robyn's diagnostics: whether each Nevergrad objective
  converged, holdout fit, DECOMP.RSSD, how many models the range rests on,
  and how close the model came to each lift test (MAPE.LIFT). Its notes list
  each of the selected model's alpha, gamma, theta, shape or scale values
  within 10% of the range's width from an end of its search range, where the
  range may be setting the value. The two margins cover 20% of each range,
  so about one value in five would be listed by chance alone, and some ends
  are natural limits (a theta of 0 is no carryover). The notes change no
  check and no grade.
- **Holdout** on the same date window as the other engines. Robyn holds out
  the end of the series, so the window has to end on the last date, and
  `train_size` is set so that exactly those weeks are held out. Robyn's
  search minimises its error on the first part of them (validation, about
  half: 5 of 12 weeks on business F), so the export reports only the rest
  (test) as the holdout. Even that is
  not a clean holdout: Robyn fits its Prophet terms and sets its ridge
  penalty range from every week's outcome, and the `error_score` that picks
  the final model uses the error on the test weeks (`nrmse_test`, in Robyn
  3.12.1). The check says so and is never PASS.
- **Lift tests** go into Robyn's `calibration_input`, in the PyMC shape
  (`delta_x`, `delta_y`, `sigma` or `roi`, `standard_error`, dates). Robyn
  compares a test with the channel's whole effect in the window, so the lift
  passed is the test's incremental ROI times the channel's spend there, with
  a warning when the test moved only part of that spend; confidence comes
  from `delta_y / sigma`. Robyn uses calibration as a third objective when
  choosing models, and the export records it that way.

[`tests/test_robyn_fit.py`](../tests/test_robyn_fit.py) runs a tiny real fit
(two geos summed, an 8-week holdout, one lift test, 300 iterations × 2
trials) through `Rscript`; with Robyn 3.12.1 on R 4.6.2 it took 74 seconds
in Robyn and about two minutes in all. The export at today's spend equals
Robyn's own `robyn_response`, and is within a few percent of Robyn's
decomposition, which sums week by week where the response function uses the
window's average spend:

| Channel | Export | `robyn_response` | Robyn decomposition | Gap | ROI | mROI |
| --- | --- | --- | --- | --- | --- | --- |
| tv | 1,518,149 | 1,518,149 | 1,505,348 | +0.9% | 2.00 | 1.23 |
| search | 834,862 | 834,862 | 817,020 | +2.2% | 2.12 | 2.55 |
| social | 440,162 | 440,162 | 433,108 | +1.6% | 1.63 | 2.90 |

The export also records the decomposition, so the gap is visible. Like the
other tiny fits, the model itself is poor, and its health says so: Robyn
reports that none of its objectives converged in 300 iterations (REVIEW),
holdout R² is −0.23 (FAIL), and the selected cluster holds only 2 models
(REVIEW). Search and social have mROI above ROI because the fitted Hill
curves are S-shaped at today's spend, and `curve_shape` flags them. The lift
test was matched within 3%. Run it with:

```powershell
pip install -e ".[robyn,dev]"
pytest -m robyn
```

It's skipped when R, Robyn or nevergrad can't be found; set `ROBYN_PYTHON` to
the Python with nevergrad. Without R, `tests/test_robyn_export.py` checks the
config parsing and builds an export from that run's saved output.

### Fit with rapid-mmm's own hierarchical Bayesian engine (hb)

The fourth engine is a model written directly in PyMC
([`hb_export.py`](../src/rapid_mmm/hb_export.py)), for what the other three
leave out: geo-level curves, synergies estimated from the data, and creative
effectiveness.

```powershell
pip install -e ".[hb]"
rapid-mmm-fit-hb --config data\hb\hb_config.json --out results\hb --currency USD
rapid-mmm-export-hb --model results\hb\hb_model --out results\hb --draws 200
```

**The model.** Per geo and week, with the outcome scaled by each geo's mean
and spend by each geo-channel's mean:

```
y[g,t] = intercept[g] + trend[g]·t + seasonality(t) + controls[g,t]·c
         + Σ_c beta[g,c] · s_c(adstock(effective spend))
         + Σ declared pairs gamma[a,b] · s_a · s_b  +  noise[g]
```

- **Geo effects pooled.** `beta[g,c] = beta_c · exp(geo_sd_c · z[g,c])`:
  each geo's effect is partially pooled around the channel's national effect,
  so a small geo borrows strength from the others. Intercepts and trends are
  per geo, the noise level too.
- **Adstock then saturation.** Normalised geometric adstock over `l_max`
  weeks, then logistic (or Hill) saturation, per channel. Since v0.9 the
  logistic curve is parameterised by its **half-saturation spend** `x_half`
  and the **effect at a reference spend** `x_ref`, the channel's median
  on-air week over its geo's mean. The prior,
  `x_half ~ LogNormal(log x_ref, 0.7)`, is centred from **spend alone**
  (training weeks, no outcome data); `effect_at_ref ~ HalfNormal(0.25)`.
  That separates what the data see (the return at current spend) from the
  curve's shape away from it, which hb reports as identified or not per
  channel ([validation](validation.md#curve-shape)).
  `"saturation_prior": "lam"` in `model_spec` keeps v0.8's `lam ~ Gamma(3, 3)`.
- **Regional differences.** The geo spread `geo_sd_c ~ HalfNormal(0.2)`
  (`geo_pooling_sd`); hb reads its interval as no meaningful regional
  differences, differences that can't be distinguished, or regions that
  differ ([validation](validation.md#regional-differences)).
- **Creatives nested in channels.** With spend per creative, a channel's
  effective spend is `Σ_k w_k · spend_k`, with
  `w_k = exp(δ_k)` normalised so the channel's spend-weighted average is 1,
  and `δ_k = attributes_k · θ + residual_k`. So a creative's effect is its
  channel's effect times `w_k`, and `θ` gives each attribute's effect
  (15s vs 30s, promo vs brand), learnt within channels. Creatives with less
  than 2% of their channel's spend, fewer than 8 active weeks, or spend that
  moves with a sibling's (correlation above 0.95) are flagged: they get no
  residual, so their effect is what their attributes predict.
- **Synergy only where declared.** `gamma · s_a · s_b` for the pairs in
  `interactions`, with a Normal(0, 0.1) prior centred on zero, so the data
  has to pull it away from zero. Never searched for.
- **Holdout and lift tests.** Held-out weeks stay in the series (so carryover
  is right) but out of the likelihood. The export's totals, ROI and curves
  cover the whole analysis period like every engine's, so its held-out weeks
  are out-of-sample for hb (2026-12-19). Lift tests (the PyMC-Marketing format,
  with `geo`) add a likelihood term on the model's lift.

**The config** has the same shape as the other engines' (`csv_path`,
`date_column`, `target_column`, `channel_columns`, `control_columns`,
`holdout`, `calibration`, `sampling`, `analysis_period`), plus:

```json
"geo_column": "region",
"creatives": {
  "spend_columns": { "tv_brand_30s_spend": ["tv", "tv_brand_30s"], "...": "..." },
  "attributes_csv": "creatives.csv"
},
"interactions": [["tv", "search"]],
"model_spec": { "l_max": 4, "saturation": "logistic", "yearly_seasonality": 2, "effect_prior": "roi" }
```

`creatives.csv` has a `creative` column and one column per attribute. Paths
are relative to the config file. See
[`data/hb/hb_config.json`](../data/hb/hb_config.json).

#### Priors and the prior check

These settings choose hb's priors. Everything except `prior_gate` sits
inside `model_spec`:

| Setting | Values | Default |
|---|---|---|
| `model_spec.saturation` | `"logistic"` or `"hill"` | `"logistic"` |
| `model_spec.saturation_prior` | `"half_saturation"` (logistic only) or `"lam"` | `"half_saturation"` for logistic, `"lam"` for Hill |
| `model_spec.effect_prior` | `"default"` (`effect_at_ref ~ HalfNormal(0.25)`) or `"roi"` (each channel's effect scaled so its ROI prior is LogNormal(0.2, 0.9), Meridian's default); `"roi"` needs the half-saturation logistic model | `"default"`. `rapid-mmm init` writes `"roi"` for an outcome in money |
| `prior_gate` (top level, not in `model_spec`) | `true` or `false` | `false` |

With `"prior_gate": true`, the fit first draws from the priors. It stops
if media's share of revenue under them has a 90% interval outside 1% to
30%; that limit was fixed before any fit and isn't adjusted. The check
covers the half-saturation logistic model only. For spend split by creative
it draws each creative's weight as well, so all of a channel's spend counts.
When the gate fails, change the priors (for an outcome in money, for example
`"model_spec": {"effect_prior": "roi"}`) and read `prior_check.json` for each
channel's implied ROI. For example:

```json
"model_spec": { "saturation": "logistic", "saturation_prior": "half_saturation", "effect_prior": "roi" },
"prior_gate": true
```

From 0.12.1 hb and PyMC-Marketing exports write `prior_check.json` beside
`model_info.json`, gate or not, with no posterior and no refit. Grading
reads it to run the `priors-imply-absurd-media-share` check, which caps
every channel at D when it fires. Media's share is worked out in one of two
ways:

- **From the config,** its data and priors, for hb's half-saturation logistic
  model and for PyMC-Marketing models with `geo_pooling`, on national data too,
  and geometric adstock and logistic saturation. This is the gate's own
  calculation. From 0.12.4 a saved model exported again is checked on the data
  it was fitted on, which PyMC-Marketing keeps with it, and only when the config
  still gives the model's own outcome, region column, channels, curves and
  priors. A config changed since the fit describes another model, so the file
  that the fit wrote is kept, or else the second way is used. The command says
  that the config isn't the model's.
- **From the prior draws in the export** (`prior_roi` in `model_info.json`),
  for any other PyMC-Marketing model, such as one without `geo_pooling`. Draw by
  draw, each channel's return times its spend is added up and divided by the
  total outcome, over the whole period the model was fitted on. The file says
  so under `method`. This is new in 0.12.4: export a saved model again to add
  the check.

Some exports still write no file: hb's other models, a pooled
geometric/logistic model from `rapid-mmm-fit-pymc` exported without `--config`,
and any other PyMC-Marketing model with no usable prior draws or with a log
link (its channels' returns don't add up to what media brings). The command says
why, and grading lists the check as not assessed. From 0.12.2 an export removes
an older file it doesn't replace, except that a PyMC-Marketing re-export without
`--config` keeps the one its own fit wrote. From 0.12.4 so does one with a config
that isn't the model's, and a file written by an export with `--config` is kept in
the same way. A file without a number for media's share isn't kept, and grading
lists the check as not assessed: a fit before 0.12.4 on data with an empty cell or
a missing row could write one.
Meridian's exporter writes none: its prior draws need a Meridian run, which
needs AVX2 (off this laptop).

PyMC-Marketing's default priors usually fail the check, on national data and
by region: on business F's national totals they put media at 145% to 690% of
revenue. To start from each channel's return instead, use
`"model_spec": {"geo_pooling": {"sd": 0.2}, "effect_prior": "roi"}`, by region and
on national data. `rapid-mmm init` writes it for an outcome in money. The media
budget decides too: on those totals, both engines pass when media is about 2% to
7.5% of revenue with four channels, and about 3% to 6.5% with two. With one
channel, hardly any budget passes with both. On business E's totals, with ten
channels, it's about 1.5% to 9%.

From 0.12.4, the file of a model that fails the check also holds
`with_effect_prior_roi`: what the same check gives with the settings that `init`
writes, on the same data. The model keeps its own `adstock_prior` there. Widths that
its config sets for the other starting assumptions, such as hb's `geo_pooling_sd`,
go back to their defaults. The block says whether the settings pass, whether the
model already has them (`in_use`), and whether it sets widths that the settings
leave alone (`own_spreads`). It's there for the models those settings are made for:
hb's half-saturation logistic one, and PyMC-Marketing's with geometric adstock and
logistic saturation. For a model of money that failed without the settings, the
grade's next step then names them. When they don't pass either, or when the model
explains a count, no step raises the grade yet, and the next step says "None yet."
and why. With `own_spreads`, these settings alone don't show what would pass, so the
next step asks for a review of the setup. It does the same when that second
calculation couldn't finish, and `passed` is then `null`. An export from before
0.12.4 doesn't hold this block, nor does a PyMC-Marketing one made without
`--config`. Export the saved model again to add it, for PyMC-Marketing with
`--config`.

Use `"effect_prior": "roi"` only for an outcome in money. It starts every
channel at a return of about 1.2 per 1 spent, and 1.2 orders per \$1 is far too
many: on business F's revenue turned into one order per \$60, it puts media at
273% to 1,537% of the orders. The defaults fail for a count as they do for
money, so there is no setting to recommend yet for a model of orders.

From 0.12.2 the same file also holds `prior_predictive_trial`, a check I'm
still working on: 1,000 sales histories simulated from the priors, against
the observed one. No tool, grade, page or fit reads it, and its result
isn't one to act on: it fails on normal configs, and the reasons are being
diagnosed ([DECISIONS](DECISIONS.md#can-the-priors-produce-sales-like-yours-the-rule-fixed-before-any-result-2026-12-23)).

**The export** has the usual national files (so an hb model joins
`compare_models` and the benchmark like any other), plus a `geo` column on
the summary, curves, draws and interactions; `interactions.csv` with
`source: estimated` and `interaction_draws.csv`; `creative_summary.csv` and
`creative_attributes_effects.csv`; `data_fingerprint`; and health with
R-hat, divergences and minimum bulk ESS (judged by the shared convergence
standard in [validation](validation.md#convergence-one-standard-for-every-engine)),
curve-shape and regional-difference readings, holdout fit and holdout
predictions. The export checks the
server's synergy scaling (the formula above) against the model's own
synergy term at other spend levels and records the worst gap in the notes
(1.1% on the sample).

**What it keeps simple.** Each channel has one adstock and saturation shape
nationally (only the effect size varies by geo). Creative mix is held at its
historical shares when curves are drawn, creative effects are estimated
nationally, and there are no time-varying effects. Geo curves are each
geo's own, but `compare_models` and the benchmark stay national. Two
channels' joint effect is weakly identified from observational data: on the
sample, the synergy's interval spans zero.

## Holdout predictions

All three exporters now also write `holdout_predictions.csv` (`date,
actual, predicted`, national, the held-out weeks only) when the model was
fitted with a date holdout. For PyMC-Marketing and Robyn, its R², MAPE and
wMAPE are exactly the holdout `test` metrics in `model_info.json` (a test
recomputes them from every such file in `data/` and from a real Robyn run).
The no-media benchmark and the dashboard's evidence chart use it.

Robyn's search uses the first half of the held-out weeks (its validation
split), so a Robyn export reports only the second half (its
test split) as the holdout: `holdout_window` is those weeks and
`configured_holdout` the full window. Against the benchmark, the benchmark
is rescored on the same weeks. Robyn's and Meridian's holdouts are also
labelled not clean (`holdout_leak`); see [Holdout leakage](validation.md#holdout-leakage).
A Meridian fit with train-only KPI scaling, whose record (`train_only_scaling.json`,
beside the export) passed its checks and matches the model, says so
(`kpi_scaling_train_only`). It is still labelled not clean, because Meridian's
total-KPI prior inputs use every week.

All three are verified against real fits: `pytest -m pymc`, `pytest -m robyn`
and `pytest -m meridian` (Meridian 2.2.2 and 2.3.0) check each exporter's file. The
Meridian version comes from `Analyzer.expected_vs_actual_data` (the `Test`
set); its holdout error is within 10% of the figure Meridian's
`predictive_accuracy` reports, which it computes separately.

## Project layout

```
data/
  models.json                 sample A: three generated models (not fitted on data) and the evidence
  meridian_sample/            synthetic Meridian-format export
  pymc_sample/                synthetic PyMC-Marketing-format export
  robyn_sample/               synthetic Robyn-format export (15 models, not a posterior)
  arima_sample/               synthetic no-media benchmark (ARIMAX and ARIMA forecasts)
  mta_sample/                 MTA imported from the synthetic paths below
  mta_paths_sample.csv        synthetic journeys (with mta_spend_sample.csv, mta_mapping_sample.json)
  hb/                         sample business B: simulated geo x week x creative data (weekly.csv,
                              creatives.csv, truth.json, hb_config.json), its hb fit (hb_sample/),
                              ARIMA benchmark (arima_hb/) and models.json. hb_sample/ is the v0.9
                              export, kept as published: its totals, ROI and contributions cover
                              every week of its period (2026-01-05 to 2026-06-29), holdout
                              (2026-05-11 to 2026-06-29) included. From v0.10.0 hb exports cover
                              training weeks only; it has no saved model to re-export.
docs/images/                 dashboard screenshots
examples/
  fit_config.example.json     Meridian fit config
  pymc_config.example.json    PyMC-Marketing fit config
  robyn_config.example.json   Robyn fit config
  hb_recovery.ipynb           hb coverage study over 50 simulated datasets (Colab or local)
scripts/
  generate_synthetic_data.py  sample business A
  generate_hb_data.py         sample business B and the recovery datasets (seeds fixed)
  hb_coverage.py              the coverage study the notebook runs
src/rapid_mmm/
  results.py                  loading, intervals, scenarios, optimiser, health
  models.py                   finding and loading one or several models
  compare.py                  compare_models
  evidence.py                 benchmark and MTA evidence: what media adds, MTA cross-check
  dashboard.py                rapid-mmm-dashboard: static dashboard builder
  dashboard_assets/           page template, CSS, app and scenario maths (mmm.js)
  server.py                   MCP tool definitions
  export_common.py            config parsing and file writer shared by exporters
  data_changes.py             keyed fingerprints of a fit's data (data_profile.json) and their secret
  meridian_export.py          fit Meridian and export (optional extra)
  pymc_export.py              fit PyMC-Marketing and export (optional extra)
  robyn_export.py             fit Robyn via Rscript and export (needs R)
  robyn/rapid_mmm_robyn.R     the R side: fit, select, response curves, diagnostics
  hb_export.py                rapid-mmm-fit-hb / -export-hb: hierarchical Bayesian engine in PyMC
  arima_benchmark.py          rapid-mmm-benchmark-arima: no-media (S)ARIMA(X) benchmark
  mta.py                      rapid-mmm-import-mta: last-click, linear, Markov, Shapley
tests/
  test_results.py             logic, intervals, synergy, optimiser, tools
  test_curves_and_objectives.py  PCHIP, curve-shape flags, optimiser objectives
  test_health.py              health verdicts, calibration notes, import hygiene
  test_models.py              loading several models, backward compatibility
  test_compare.py             agreement rules, ranking, directions, warnings
  test_dashboard.py           dashboard build, same numbers as the tools, no requests
  test_dashboard_parity.py    mmm.js vs results.py under Node
  js/run_scenarios.js         Node runner for the parity test
  test_export.py              Meridian exporter round trip and config parsing
  test_pymc_export.py         PyMC-Marketing config parsing and calibration notes
  test_meridian_fit.py        tiny real Meridian fit (pytest -m meridian)
  test_pymc_fit.py            tiny real PyMC-Marketing fit (pytest -m pymc)
  test_robyn_export.py        Robyn config parsing and export from a saved run
  test_robyn_fit.py           tiny real Robyn fit through Rscript (pytest -m robyn)
  test_hb.py                  hb config, creative flags, geo / creative / synergy loading,
                              data-fingerprint guard (no PyMC needed)
  test_hb_fit.py              hb parameter recovery on simulated data (pytest -m hb)
  test_evidence.py            attribution by hand, mapping, benchmark export, what media
                              adds, evidence kept out of verdicts, holdout metrics vs files
                              (and a real ARIMA fit: pytest -m arima)
  fit_data.py                 synthetic weekly data shared by the real-fit tests
  fixtures/                   output of real Meridian 2.2.2 and Robyn 3.12.1 fits
```
