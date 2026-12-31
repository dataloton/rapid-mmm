# Modelling knowledge base

`src/rapid_mmm/knowledge/` holds one structured entry per modelling
finding, packaged with the library so the MCP server can use it on real
runs. It is separate from [LEARNINGS.md](LEARNINGS.md), which stays for
developer lessons, and from [DECISIONS.md](DECISIONS.md), which records
decisions. An entry links to the decision that made its rule, where one
did.

**Built in v0.10 (not committed yet):** the entries, the signals, the
loader and their tests. **Not built:** the MCP side (see
[Phase 2](#phase-2-the-mcp-side-planned-not-built)). No tool reads the
knowledge base yet.

## An entry

One JSON file per entry, `entries/<id>.json`, checked by
`rapid_mmm.knowledge.validate` on load:

| Field | What it holds |
|---|---|
| `id`, `title` | Kebab-case id (the file name) and a one-line title |
| `status` | `validated`: a fix was shown to improve recovery against a known truth. `observed`: seen in a run or a dataset, no fix shown to work yet. `hypothesis`: expected from how the models work, not yet seen. `validated` is allowed exactly when a fix has `shown_to_work: true`. |
| `status_note` | Why the status is what it is, and what would change it |
| `engines` | `any`, or the engines it applies to |
| `symptom` | `signal` (a function in `rapid_mmm.knowledge.signals`), `reads` (the tool outputs it reads), `fires_when`, `thresholds`, and `thresholds_chosen` (who chose them, when, and what had been seen) |
| `diagnosis` | What the symptom means, in plain language, with the numbers that showed it |
| `fixes` | Ranked: `action`, `kind` (config, code, data, design, model, reporting, sampler), `built`, `shown_to_work`, and `where` when built |
| `evidence` | `dataset`, `run` (a committed output), `shows`, and the `test` that checks the signal on it |
| `decisions`, `learnings` | Links into [DECISIONS.md](DECISIONS.md) and [learnings/](learnings/) |
| `added` | The date |

A signal is pure Python, so the server stays light. It returns `fired`,
`applicable`, `kind`, `values` and `detail`. When an output doesn't carry
what the signal reads, the result is "not applicable", which never fires.
Anything that needs draws or a data table is summarised by the caller
first: `signals.chain_summary`, `signals.flighting_stats` and
`signals.baseline_timescale`.

The two chain symptoms read an export directly. From v0.10 every Bayesian
exporter (hb, PyMC-Marketing, Meridian) writes a small `chains` block into
`model_info.json`. It holds numbers per chain and no draws:

- carryover means by channel;
- switch-off ROI by channel;
- log-density mean and sd: PyMC-Marketing's `lp`, Meridian's
  `target_log_prob`, and for hb the outcome's log-likelihood at the
  exported draws, since hb saves no log-probability;
- divergences. hb fits from before v0.10 didn't record them per chain.

`split_chains` and `carryover_swap` take the whole `model_info`
(`signals.chains_from_model_info`). The block has no lag-1
autocorrelation, so a carryover split with no stuck chain is read as
competing modes, and the result says mixing was assumed.

```python
from rapid_mmm import knowledge
knowledge.check("placebo-draw-dependent", design)   # design_experiment's output
```

## The entries

No entry is `validated`. A fix counts as shown to work only when business
D's and business E's plan fits show it, and none has run yet.

| Entry | Finding | Status | Signal | Engines |
|---|---|---|---|---|
| `baseline-level-tradeoff` | High R-hat on the baseline: the national level and the regions trade a constant | observed | `level_tradeoff` | Meridian, hb, PyMC-Marketing |
| `baseline-speed-differs-across-engines` | Engines' baselines move at different speeds | hypothesis | `baseline_speed` | any |
| `benchmark-prior-pins-carryover` | A benchmark carryover prior that is wrong for the brand pins the posterior at its edge | hypothesis | `prior_edge` | hb, PyMC-Marketing, Meridian |
| `calibration-must-target-the-experiment` | Calibrating against switch-off ROI with a go-dark test | observed | `calibration_targets_switch_off` | any |
| `collinear-channels-swap-a-brand-effect` | Channels bought together trade a slow brand effect between chains | observed | `carryover_swap` | hb, PyMC-Marketing, Meridian |
| `converged-but-wrong` | A model passes health and is still wrong | observed | `converged_but_wrong` | any |
| `demand-following-channel-over-credited` | A channel whose spend follows demand is over-credited | observed | `demand_following` | any |
| `control-is-a-mediator` | A control may sit between media and sales | hypothesis | `mediator_controls` | any |
| `experiment-readout-confounded` | An experiment readout measures more than the test | observed | `readout_confounded` | any |
| `flighted-channels-run-in-high-weeks` | Flighted channels run in high-sales weeks | observed | `flight_timing` | any |
| `go-dark-partial-capture` | A short go-dark test captures only part of a carryover channel's effect | observed | `design_partial_capture` | any |
| `prior-cant-override-confounded-evidence` | A prior can't override strong confounded evidence; add the experiment as a likelihood | observed | `prior_overridden` | Meridian, PyMC-Marketing, hb |
| `indicator-controls-become-region-intercepts` | Indicator controls become per-region intercepts after scaling | observed | `indicator_controls` | Meridian |
| `low-osa-weeks-flagged-as-anomalies` | An anomaly rule flags stock-out weeks | observed | `anomalies_at_low_driver` | any |
| `placebo-draw-dependent` | Placebo error that depends on which windows were drawn | observed | `placebo_draw_dependent` | any |
| `posterior-wider-than-prior` | A posterior wider than its prior | observed | `wider_than_prior` | any |
| `priors-imply-absurd-media-share` | Effect priors that allow media an implausible share of the outcome | observed | `prior_gate` | hb, PyMC-Marketing |
| `raw-controls-act-as-a-second-intercept` | Controls in raw units act as a second intercept | observed | `raw_controls` | PyMC-Marketing |
| `stuck-chain-or-competing-modes` | High R-hat: a stuck chain or competing modes | observed | `split_chains` | hb, PyMC-Marketing, Meridian |
| `vif-passes-but-pairs-are-inseparable` | VIF passes while a pair of channels can't be separated | observed | `vif_misses_pairs` | any |

### Tests

`tests/test_knowledge.py`:

- **Schema.** Every entry validates, links and evidence paths resolve, and
  no entry names a client or a local path. Eight broken entries are
  rejected.
- **Each signal.** It fires on the data or run that showed it and stays
  silent on a clean case. Each signal was broken once to check its test
  fails.
- **Sample A.** It has no weekly data, posterior or configs, so most
  signals are not applicable there. A test checks that no entry fires on
  it, and that the two it can feed (health, and ROI against its lift test)
  are applicable.

Where the run that showed a finding isn't committed, the test says so:

- No fit has been calibrated with a go-dark test (R17), so that signal is
  tested on a record in `calibrate.pull`'s shape.
- The benchmark-prior entry is a hypothesis, tested on constructed draws.

### Thresholds chosen after seeing the data

I set eight entries' thresholds after seeing the data that shows the
finding. Each entry's `thresholds_chosen` records this, and they
await the reviewer's check:

- carryover swap
- demand-following
- raw controls
- flight timing
- low-OSA flags
- split chains (in part: 1.05 is the convergence standard)
- go-dark capture (in part: 0.9 is the design's own cool-down target)
- VIF pairs (0.7, set when business E's grouping rule was written)

Two known gaps:

- **The demand-following signal misses business C's search** (seasonal
  share 0.45), which is over-credited through each geo's own season.
- **The baseline-speed rule was replaced before use.** Its first version
  let PyMC-Marketing's default lengthscale prior through.

## Adding an entry

1. Write `entries/<id>.json` and, if needed, a signal in `signals.py`
   that reads an output the tools already produce.
2. Add a test that the signal fires on the data or run that showed it and
   stays silent on a clean case, and add the entry to the sample A test.
   Break the signal once and check that the test fails.
3. Mark the status honestly: `validated` only when a fix improved recovery
   against a known truth.
4. Link the decision that made the rule (DECISIONS.md) and the lesson
   (learnings/).

## Phase 2: the MCP side (planned, not built)

Part of the v0.10 plan ([CHANGELOG](../CHANGELOG.md)). Nothing below
exists yet.

### 1. Outputs attach matching entry ids

Health and data-diagnosis outputs gain a `knowledge` list. Each item is
`{id, kind, detail, status}` for an entry whose signal fired on that
output, plus `not_applicable: [{id, reason}]` so silence isn't read as a
clean bill.

| Output | Entries it checks | Needs first |
|---|---|---|
| `get_model_health` | `stuck-chain-or-competing-modes`, `converged-but-wrong` (against the registry's lift tests for the model's channels), `calibration-must-target-the-experiment`, `priors-imply-absurd-media-share`, `benchmark-prior-pins-carryover` | Built: exporters write `model_info.chains` (see above). Still needed: keep `prior_check.json` beside the export, and write the prior-versus-posterior table (R23 c4) into `model_info.json` |
| `compare_models` | `baseline-speed-differs-across-engines`, `converged-but-wrong` across models | Exporters write `notes.baseline_timescale_weeks` from the fit config |
| `design_experiment` | `go-dark-partial-capture`, `placebo-draw-dependent` | Nothing: both read today's output |
| `diagnose_data` (built 2026-12-10, Phase 2) | `demand-following-channel-over-credited`, `vif-passes-but-pairs-are-inseparable`, `collinear-channels-swap-a-brand-effect`, `flighted-channels-run-in-high-weeks`, `low-osa-weeks-flagged-as-anomalies`, `control-is-a-mediator`, `experiment-readout-confounded` | Still to build: `raw-controls-act-as-a-second-intercept` (needs the fit engine's config), and a placebo-in-time grade of a flagged readout (same region and window length at untested times), so the readout check gives a verdict without the truth |

### 2. An `advise` tool

`advise(model=None)` collects the loaded model's outputs (health,
comparison, the last design, data diagnosis where configured). It runs
every entry's signal on them and returns:

- the entries that fired, each with its diagnosis, ranked fixes (marking
  which are built and which are shown to work), evidence and decision
  links. They are ordered by status (validated, then observed, then
  hypothesis), then by the fix's rank;
- the entries that were not applicable, with the reason (the output that
  would be needed);
- a line saying that a fired entry is a lead to check, not a verdict, and
  that a fix not `shown_to_work` hasn't been shown to work.

It changes nothing, and it never presents a hypothesis as a finding.

### 3. Rules for the build

- The server stays light. Signals stay pure Python, and anything that
  needs numpy is summarised at export time.
- Each attached id is tested on the run that showed it (business C, D and
  E fixtures) and stays silent on sample A.
- An entry's status changes only with evidence: `validated` needs a plan
  fit that shows the fix improving recovery. The CHANGELOG lists each
  change.

### Open questions for the reviewer

- **Severity ranking** between fired entries beyond status.
- **Lift tests in `converged-but-wrong`.** Should the health output read
  the registry's lift tests automatically, or only when asked?
- **Thresholds chosen after seeing the data.** Confirm or replace them
  (see the list above).
