# Phase 2 plan: `diagnose_data`, a data-readiness check built on the knowledge base

Status: **approved 2026-12-10 (Youssef); built 2026-12-10, not committed.** Results at the end. Every threshold
below, *existing* and *new*, is fixed as of the approval, before any of the
new ones is run on business D or E. See "Decisions at approval" for the
answers to the open questions and the clean panel's parameters, and
"Corrections before building" for three details changed from the draft.

## What it is

An MCP tool, `diagnose_data`, plus a command, `rapid-mmm-diagnose`, that read a
weekly geo panel before any fit and answer one question: is this data ready
for a marketing mix model?

```
diagnose_data(config: str, experiments: str | None = None, strict: bool = False) -> dict
```

- `config`: an hb-style fit config, the format every engine's config already
  shares (`csv_path`, `date_column`, `geo_column`, `outcome_column`,
  `channel_columns`, `control_columns`, `currency`). An optional
  `"diagnosis"` block names the columns' roles, which the checks can't guess:

  ```json
  "diagnosis": {
    "drivers": ["osa", "distribution", "price"],
    "mediators": ["brand_awareness"],
    "monthly": ["brand_awareness", "brand_consideration"]
  }
  ```

  `drivers` are known non-media drivers the anomaly check controls for (by
  default every control column). `mediators` are columns the user declares as
  brand health or organic search. The mediator check also finds undeclared
  ones (check 5). `monthly` are columns allowed to change only once a month.
- `experiments`: a registry folder (default: the config's `experiments/`
  sibling folder, if it exists).

### Output

```json
{
  "verdict": "ready" | "ready with caution" | "not ready",
  "summary": ["four to eight plain sentences a marketer can read"],
  "checks": [
    {"check": "structure.history", "status": "pass" | "warn" | "block" | "not applicable",
     "finding": "156 weeks of history: ideal (3 years or more).",
     "entries": ["knowledge-base entry ids"], "details": {}}
  ]
}
```

- The verdict is "not ready" if any check blocks, "ready with caution" if any
  warns, and "ready" otherwise.
- The summary leads with the verdict, then names each blocking and warning
  finding in one sentence. It names no channel by its raw column name: it
  uses the same relabelling as every other text field.
- `entries` names the knowledge-base entries that explain a finding and its
  fixes. A check that matches no entry lists none.

### Strict mode

- The hb, PyMC-Marketing and Meridian fit commands gain `--strict-data`, or
  `"data_readiness": "strict"` in the config.
- When strict, the fit first runs the diagnosis. If the verdict is "not
  ready", it refuses to fit and writes `diagnosis.json` to the output folder.
- Default off, so no existing config or test changes behaviour.
- Robyn's fit is in R and isn't covered here. The diagnosis can still be run
  on its data by hand.

## The checks

Thresholds marked *existing* are already in the code or the learnings and are
reused unchanged. Thresholds marked *new* are proposals for approval.

### 1. Structure

| Check | Pass | Warn | Block |
|---|---|---|---|
| Cadence | every date 7 days apart; `monthly` columns change at most once per calendar month | a non-`monthly` column constant within months (looks monthly, undeclared) | dates not weekly, or weekdays mixed |
| History tiers (given) | ≥ 104 weeks ("recommended"); ≥ 156 is "ideal" | 52–103 weeks | < 52 weeks |
| Currency | `currency` set in the config | not set | — |
| Gaps | every geo has every week | — | a missing geo-week |
| Duplicate weeks | none | — | a repeated date-geo row |
| Values | no negatives, outcome > 0 | — | a negative spend or outcome ≤ 0 (rows listed) |
| Zero-spend runs (*new*) | — | a channel dark nationally for 26+ weeks in a row, or starting or stopping more than 26 weeks inside the history | a channel with no spend at all |

Dark weeks between flights are normal, so only long runs warn.

### 2. Anomalies

- Reuses `scripts/business_d_anomalies.py`'s rule, unchanged *(existing)*:
  - least squares of log outcome on week effects, geo effects and trends, and the drivers;
  - per-geo robust z;
  - flag |z| > 5, with runs in one geo merged into one event.
- The drivers are the config's `drivers` (default: every control). So a
  stock-out week is explained by OSA before it can be flagged.
- Status:
  - each event warns, with its weeks and size, and the option to mask it
    (`exclude_geo_weeks`);
  - an event in a week where a declared driver sits at its own extreme (lowest
    5% of its values) is reported as "explained by <driver>", not flagged.
- Entry: `low-osa-weeks-flagged-as-anomalies`.

### 3. Identifiability, per channel

From `data_checks.checks` *(existing)*:

| Check | Warn when |
|---|---|
| Spend levels | `judge_shape` says "not identifiable": fewer than 4 levels spanning 2× *(existing rule)* |
| Weeks on air | on air in fewer than 10% of weeks nationally *(new)* |
| Within-region variation | median within-geo coefficient of variation on air < 0.10 *(new)* |

Entry: `flighted-channels-run-in-high-weeks` when a flighted channel's
on-air weeks have higher sales than its off-air weeks (`flight_timing`,
existing thresholds).

### 4. Collinearity, in plain words

- VIF within geo, with the controls: warns above 10 *(existing)*.
- Pairwise correlation: warns at within-geo |r| ≥ 0.5 or national
  |r| ≥ 0.6 *(existing)*.
- **New**, after carryover: the same correlation on geometric-adstocked
  spend at decay 0.5 *(new: one decay for every channel, stated as a
  sensitivity, not an estimate)*. Two channels flighted a week apart look
  uncorrelated raw but not after carryover.
- **New**, shared variation across regions: the share of a channel's
  geo-week variance that the national week means explain. If it is ≥ 0.9
  *(new)* for both channels in a pair, the regions add nothing to separate
  them.
- **New**, condition number of the standardised within-geo media matrix:
  warns above 30 *(new; the usual rule of thumb)*.
- The finding names each pair that can't be separated and gives the three
  options:
  - group them into one channel;
  - set priors on their ratio;
  - test one of them.
- Entries: `vif-passes-but-pairs-are-inseparable`,
  `collinear-channels-swap-a-brand-effect`.

### 5. Confounding risks

**Demand-following:**
- Warns when the seasonal share is ≥ 0.85 *(existing `demand_following`)*.
  The seasonal share is how much of a channel's national spend a 2-mode
  yearly Fourier basis, holiday, temperature and trend explain.
- Also warns, as *new*, when the within-geo correlation with temperature
  reaches |r| ≥ 0.5.
- Entry: `demand-following-channel-over-credited`.

**Mediators:**
- For each control, the within-geo R² of the control on the channels'
  adstocked spend (decay 0.5), lagged 0–4 weeks.
- It warns when a control is declared a mediator, or when its R² is
  ≥ 0.3 *(new)*.
- The finding explains the trade-off. With the control in, media's effect
  through it (brand building) is credited to the control, and the channel
  is under-credited. Left out, its other causes (word of mouth, PR) can
  bias media up.
- The options: leave it out and report total effects; keep it and report
  only the direct effect; or model the pathway.
- New knowledge-base entry: `control-is-a-mediator`, with business D's
  awareness as evidence.

### 6. Experiments (if registered)

Reuses `scripts/business_e_readout_checks.py`, moved into the package. The
pre-period is that script's own rule, from data only: the last 8 weeks in
the 40 before the test, outside holiday weeks and other tests' windows.

| Check | Warn when |
|---|---|
| Window match | the record's measured weeks differ from its stated weeks, or from the data's dates |
| Pre-period trend | the test region's gap to the controls drifted by ≥ half the lift before the test began *(existing `readout_confounded`, `max_drift_share` 0.5)* |
| Other drivers | another channel's spend, a control or a mediator moved in the test region with \|z\| ≥ 1.5 *(existing `readout_confounded`)* |

Entry: `experiment-readout-confounded`.

## Reuse, not rewrite

- New package `rapid_mmm/diagnose/`:
  - `structure.py`, `anomalies.py`, `identify.py`, `collinearity.py`,
    `confounding.py`, `experiments.py`, `verdict.py`.
  - The bodies of `data_checks.checks`, `business_d_anomalies.detect` and the
    readout checks move here.
  - The three scripts become thin wrappers. A test checks that each still
    writes its committed JSON (`data/business_d/anomaly_check.json`,
    `data/business_e/checks.json`, `readout_checks.json`) unchanged, so the
    move can't change a number.
- The knowledge-base signals (`demand_following`, `vif_misses_pairs`,
  `flight_timing`, `anomalies_at_low_driver`, `readout_confounded`) are
  called as they are. The diagnosis attaches each signal's entry id when it
  fires.
- The server stays light: `diagnose_data` imports the package inside the
  function.
  - The package needs numpy and pandas, so they go in a new
    `diagnose` extra.
  - `dev` gains pandas, since CI installs only `.[dev]`.
  - Without them, the tool returns a clear message rather than failing to
    load.

## Tests

| Test | Data | Expects |
|---|---|---|
| Clean case | see the open question below | verdict "ready", no warnings |
| D outage and spike | business D | two anomaly events: Southwest Ontario, three weeks low; Calgary, one week high |
| D TV/OLV | business D | the pair named, with the three options |
| D search follows season | business D | demand-following warning on search |
| D awareness as a mediator | business D, awareness added as a control | mediator warning on awareness, found by the R² rule (undeclared) |
| E social and search readouts | business E's registry | both flagged as confounded (pre-period drift) |
| E stock-outs not flagged | business E, OSA as a driver | no event in the planted low-OSA weeks; with OSA left out of the drivers, they are flagged |
| Structure, each row | small synthetic panels in the test | each block and warn fires |
| Verdict and strict mode | small synthetic panels | blocked data → "not ready"; the hb fit command refuses it with `--strict-data`, without sampling |
| Scripts unchanged | the three committed JSONs | byte-identical rewrites |
| Fail once | every check | each test fails once with its check broken (threshold or branch disabled), then passes |

No client names or local paths are allowed in output or committed files:
- the diagnosis writes paths relative to the repository (`portable_path`);
- the release scan covers the new files.

## Open questions for you

1. **The clean case.** Sample A has no weekly data: it is three model exports
   (the learning from 2026-12-08). The options:
   - **(a)**, *recommended*: a small clean panel generated inside the test,
     with a fixed seed. It would have 156 weeks, 4 geos, 4 channels flighted
     independently at several levels, and controls unrelated to media. That
     is new synthetic data, so its parameters would be fixed in this plan
     before the first run.
   - **(b)** the hb sample's `data/hb/weekly.csv`: 832 rows, with
     `price_index` as the only control. I haven't run anything on it. If it
     warns, I would report that and not change it to make it pass.
2. **Mediator threshold.** Is R² ≥ 0.3 on adstocked, lagged media right? Or
   should only declared mediators warn? The automatic rule is what catches
   an undeclared brand-health column.
3. **Dependencies.** Is a `diagnose` extra with numpy and pandas acceptable?
   The alternative is numpy only, which would rewrite the pandas code in
   `data_checks.py` rather than reuse it.

## What has been seen

Before writing this plan I ran the existing rules, with their existing
thresholds, on business D's data, and read business E's committed check
outputs. These results are not new evidence; the tests will rerun them.

- D: TV/OLV within-geo r 0.57; search seasonal share 0.93. The anomaly rule
  finds the outage and the spike.
- E: TV, OLV and streaming video pairwise r ≈ 0.8; search pre-period drift
  −2.37 against a lift of −4.73; social −2.20 against +4.43.

I chose the *new* thresholds knowing these values. None of them decides
whether a planted issue in D or E is caught: each issue above is caught by an
*existing* threshold. The exception is awareness as a mediator, whose R²
I haven't computed.

## Decisions at approval (2026-12-10, Youssef)

1. **Clean case.** A panel generated inside the test, with the seed and
   parameters below, fixed here before its first run. `diagnose_data` is
   also run on the hb sample's `data/hb/weekly.csv`, and its result is
   reported, not used as a pass/fail baseline.
2. **Mediators.** A declared mediator is always explained. An undeclared
   control that media explain with R² ≥ 0.3 gets a warn, never a block,
   worded: "may sit between media and sales, or may be planned alongside
   media; declare it to silence this". The 0.3 was fixed before computing it
   on business D's awareness.
3. **Dependencies.** A `diagnose` extra (numpy, pandas), and pandas added to
   `dev`.
4. **Thresholds.** The proposed *new* thresholds are approved and fixed.

### The clean panel (fixed before its first run)

- Seed 20261210, `numpy.random.default_rng`.
- 156 Mondays from 2023-01-02. Four geos (north, south, east, west), with
  sizes 1.0, 0.8, 0.6, 0.4.
- **Channels**: tv, search, social and display, at base weekly spends of
  20,000, 8,000, 6,000 and 4,000.
  - Each channel has its own national flighting in 4-week blocks, each block
    on with probability 0.7, independently of the other channels.
  - An on-air geo-week spends base × size × L × exp(N(0, 0.25)). L is drawn
    per geo-week from {0.5, 0.75, 1, 1.25, 1.5, 2}.
- **Controls**:
  - price, 1 + N(0, 0.02), independent per geo-week;
  - temperature, 12 + 10 sin(2πt/52) + N(0, 1.5) per geo-week;
  - holiday, 1 in weeks with t mod 52 in {46, 50, 51}.
- **Revenue**: size × 1,000,000 × (1 + 0.08 sin(2πt/52)) × price^−1.5 ×
  (1 + 0.05 holiday) × exp(media) × exp(N(0, 0.03)).
  - media = Σ 0.03 × (1 − exp(−a / (base × size))).
  - a is geometric adstock at decay 0.3.
- Currency USD. No experiments.

Expected: "ready" (the experiments check is not applicable). If a check
warns, that is reported as a finding and the parameters stay unchanged.

## Corrections before building (found reading the code, not from results)

- **Driver threshold.** The readout check's driver threshold is
  `readout_confounded`'s existing 1.5, not the draft's 2.
- **Window check.** Without the dataset's own readout file, the tool's
  window check compares a record's measured weeks across its revisions, and
  against the data's dates.
- **Shared variation.** It is judged only for pairs the correlation rules
  already flag. Two national channels that don't move together don't need
  regions to separate them.
- **Stock-outs.** The E stock-out test is dropped. Business E's planted
  low-OSA rows are product-level rows in the raw workbook. At the region
  level the tool reads (`weekly.csv`), the anomaly rule flags nothing, with
  or without OSA (the knowledge-base entry's own evidence). That entry stays
  tested by `test_knowledge.py`.

## Results (2026-12-10)

Built as planned: `rapid_mmm.diagnose`, the `diagnose_data` tool,
`rapid-mmm-diagnose`, and `--strict-data` (or `"data_readiness": "strict"`)
on the hb, PyMC-Marketing and Meridian fit commands. Tests are in
`tests/test_diagnose.py`. Each check's test failed once with the check
broken.

| Data | Verdict | What it finds |
|---|---|---|
| Clean panel (above) | ready | Nothing, on its first run |
| Business D (`data/business_d/diagnosis/config.json`, awareness as a control) | ready with caution | See the list below |
| Business E (`data/business_e/diagnosis/config.json`) | ready with caution | See the list below |
| hb sample (`data/hb/hb_config.json`, reported only) | ready with caution | No currency in the config. Two low weeks (central 2025-12-08, −73%; south 2025-04-07, −72%) |

**Business D:**
- the outage (Southwest Ontario, three weeks) and the spike (Calgary);
- TV and OLV, with the options;
- search following the season (93%);
- TV's flights in high-sales weeks;
- long dark runs on audio and influencer;
- no currency;
- promo ACV and temperature as possible mediators.

**Business E:**
- the video channels' pairs;
- the social and search readouts (and the OLV and TV readouts: every
  record's window was revised);
- organic search clicks and app penetration as possible mediators, and
  price and distribution, planned alongside media.

**The hb sample's two low weeks** aren't planted. The sample's generator
adds its noise (sd 0.25) to the level, not the log, so a 3-sd low week is a
large drop in log terms. Expect about one in 832 rows.

The diagnosis configs live in `data/business_<x>/diagnosis/`, not
`configs/`. D's adds awareness as a control to test the mediator check, and
`test_business_d.py` holds every fit config in `configs/` to keeping
awareness out.

### Misses, reported rather than tuned

- **Business D's awareness, undeclared (R² 0.13 < 0.3).** The automatic
  mediator rule misses the planted brand pathway: its 0.5 adstock and 0–4
  week lags are too short for a slow brand stock. Declared, awareness is
  explained. A strict xfail records the miss. Whether to lengthen the
  rule's memory is open (Youssef).
- **Business E's search readout: no pre-trend flag.** The generic
  pre-period skips the holiday-control weeks, not E's own year-end rule.
  Search's pre-period drift is −0.01% (−2.37% on E's own rule). The readout
  is still flagged, for its revised window and for organic search clicks
  moving (z 3.48). That move may be the test's own effect.
- **Stock-outs** are untestable on region-level data (see the corrections
  above).

## Changes after the first results (2026-12-10, Youssef)

Each change below was decided **after seeing the results above**, and is
recorded here before its first run.

### (a) The mediator check also tries long carryovers

- **Why:** the change is a response to business D's miss (awareness R² 0.13
  at decay 0.5, lags 0–4).
- **What:** the check now fits three memories and takes the best R²:
  - decay 0.5 with lags 0–4 (as before);
  - decay 0.8 with lags 0–13;
  - decay 0.95 with lags 0–13.
- **Threshold:** stays at 0.3.
- **Guard:** the clean panel must stay silent on every check. The strict
  xfail `test_business_d_awareness_is_found_undeclared` flips to a normal
  test only if both hold: the clean panel stays silent, and D's undeclared
  awareness reaches R² ≥ 0.3.
- **Risk, stated beforehand:** 14 lags of up to 10 channels is up to 140
  regressors. On business E's 624 geo-weeks, chance alone can lift R²
  towards 0.2, so more controls may be flagged there. That is a reported
  result, not a reason to change the threshold afterwards.
- **Result (2026-12-10): both guard conditions fail, so the long memories
  are not used.**
  - With them, the clean panel warns: its temperature reaches R² 0.34 at
    decay 0.8, lags 0–13. It is seasonal, and slow sums of media fit it by
    chance.
  - Business D's undeclared awareness reaches only 0.17 (decay 0.95).
  - Other controls are flagged too: D's price, promo ACV and distribution
    (0.40–0.56), and nine of E's twelve.
  - The check keeps the short memory (`MEDIATOR_MEMORIES`). The long ones
    stay recorded in `LONG_MEMORIES_REJECTED`.
  - `test_long_mediator_memories_fail_their_guard` pins this evidence. The
    strict xfail stays.
  - Declaring a brand-health column remains the way to handle it.

### (b) Readout pre-period from the record

- **The field:** a registry record can carry
  `pre_period: {start_date, end_date}`, the weeks its readout compared
  against.
- **The check:** the readout check uses that pre-period when present, and
  the generic rule (holiday-control weeks skipped) only when it isn't,
  saying which it used.
- **Business E:** its four records get the pre-periods their readouts used,
  from the dataset's own readout rule (`data/business_e/readout_checks.json`
  `readout_weeks.pre`), as a new revision of each record.

- **Result (2026-12-10):** E's four records are now at revision 3 with
  their pre-periods.
  - Search's drift is −2.37% (pre-trend flagged), and TV go-dark's is +3.11%
    (flagged).
  - OLV's is −0.49% and social's −2.20%, against lifts of −2.91% and
    +4.43%: not flagged.
  - Without the field, the check falls back to the generic rule and says so.

### (c) design_experiment warns about anomaly weeks

- **The input:** given anomaly events (from `diagnose_data`, or the tool's
  new `diagnosis_config`), `design_experiment` warns when one falls in what
  the design leans on:
  - the matching pre-period, in a test geo;
  - a placebo-in-time window, in any geo of the test.
- **The test:** business D's outage.
- **Result (2026-12-10):** a proposed test's own weeks lie after the data,
  so the check covers only the weeks the design is built from.
  - With a 70-week pre-period, D's Southwest Ontario outage is named in the
    matching pre-period.
  - With the default 26 weeks, only the Calgary spike is.

### (d) Data requirements

- `docs/data_requirements.md` and CSV templates for weekly media, sales,
  controls, brand health and experiments.
- They are consistent with what `diagnose_data` checks: a test reads each
  template through the diagnosis.
- **Result (2026-12-10):** built as described, with
  `registry.records_from_csv` for the experiments CSV.

### (e) Readiness questionnaire

**Decided 2026-12-10 (Youssef).**

- **Order of work.** First a file next to the config, which is the source
  of truth, then an MCP tool that asks the questions and writes that file.
  This round builds the file format and its wiring into `diagnose_data`.
  The tool comes after.
- **The route for brand health.** This is the route for the
  undeclared-mediator miss. The strict xfail stays, since the automatic
  rule still misses it, and its reason points here.

**The file.** `readiness.json` sits in the config's folder, or is passed
with `readiness=PATH` (`--readiness` on the command line). It looks like
`{"schema_version": 1, "answers": {question id: answer}}`.

- A missing or `null` answer is unanswered.
- `"none"` is an answer, for list questions.
- `rapid_mmm.diagnose.questionnaire.QUESTIONS` holds each question's id,
  its wording and what it feeds, so the future tool asks the same questions
  the file stores.

**The questions, and what each answer feeds:**

| id | Question | Feeds |
|---|---|---|
| `kpi` | The KPI column and its currency | Checked against the config's target; the currency fills a config without one, and a mismatch warns |
| `decision` | The decision the model supports | Recorded in the diagnosis |
| `brand_metrics` | Brand-health, awareness, consideration or other metrics the marketing aims to move (columns) | Declared mediators (merged with `diagnosis.mediators`) |
| `known_drivers` | Known non-media drivers (columns) | Declared drivers (merged with `diagnosis.drivers`): the ones that can explain a low anomaly |
| `business_events` | Business events with dates (and geos) | Expected anomalies: a flagged event that overlaps one is marked expected, with what it was |
| `media_buying` | How media is bought, and whether flights align with promotions or seasons | A `confounding.declared_alignment` warning per aligned channel, with the measured within-geo correlation where a column is named |
| `experiments` | Experiments already run (an `experiments.csv`, read by `registry.records_from_csv`) | Registry records for the experiments' readout check |
| `seasonality` | Known seasonality (text, optional columns) | Recorded; named columns must exist, and a warning if they aren't controls |
| `competitor_data` | Competitor data (columns) | Named columns must exist, and a warning if they aren't controls |
| `data_quirks` | Definition changes, tracking breaks, missing periods (dates, geos, columns) | Dated quirks join the expected anomalies; all are listed in the finding |

**The check.** `readiness.questionnaire` reports the file, the
unanswered questions and any problems: a column not in the data, a
malformed answer, an unreadable experiments file.

- Its status is pass or warn, never block.
- With no file, it warns that the metrics the marketing aims to move
  aren't declared, and that the automatic mediator rule misses slow brand
  stocks (business D's awareness).

**Tests** (`tests/test_questionnaire.py`), each made to fail once:

- business D:
  - awareness named as a brand metric becomes a declared mediator;
  - the outage named as a business event is marked expected;
  - a known driver is declared;
  - the questionnaire's currency fills the config's gap;
  - a KPI mismatch warns;
- a column not in the data warns;
- with no file, the check warns;
- the experiments CSV feeds the readout check;
- a declared alignment warns;
- competitor columns that aren't controls warn;
- dated data quirks become expected anomalies;
- the template's questions match `QUESTIONS` and the docs.

**Result (2026-12-10): the file format and its wiring are built; the MCP
tool is not.**

- The pieces:
  - `rapid_mmm.diagnose.questionnaire`;
  - `templates/data/readiness_blank.json` and the answered
    `templates/data/readiness.json`;
  - `--readiness` and `diagnose_data(readiness=...)`.
- Business D with awareness named as a brand metric:
  - awareness is declared;
  - the outage is marked expected (the Calgary spike is not);
  - the currency is filled from the questionnaire;
  - both declared alignments warn.
- Each of 14 breaks failed a test.
- **Not foreseen in the plan:** without a file, a dataset can't be "ready".
  The clean-panel test now writes an answered file, a test change. A new
  test shows that, without one, only the readiness check warns.

**The MCP tool (2026-12-10): built.**

- `readiness_questionnaire(config, answers?, group?)` asks the four groups
  in order, or a named one. Given answers, it checks them, writes
  `readiness.json` next to the config, and returns the rerun diagnosis.
- Tests: `tests/test_questionnaire_tool.py`. Each of 10 breaks fails a
  test; two failed only after their tests were added.
