# Fitting plan: business E (draft for review)

*Drafted 2026-12-09 for v0.9.1, before any fit on business E. Status: **ready
for review**, not applied. Nothing here has been fitted. The reviewer
approves or changes it through REVIEW.md first. Fits come after business
D's (hb, then PyMC-Marketing), on the same code.*

Business E v6 is a synthetic Canadian FMCG brand: 4 regions × 156 weeks, 13
paid channels (TV and online video split by message), 4 CRM mediums, a
brand pathway, 4 geo experiments and 14 planted data-quality issues. It is
not a real advertiser.

**Preconditions for any fit:**

1. The reviewer has checked this plan via REVIEW.md.
2. Business D's plan fits have run and been reported (shared code).
3. The plan's code changes below (marked **C**) exist, each with a test
   that failed once.

## What is in `data/business_e/`

| Path | What | Committed |
|---|---|---|
| `source/` | The v6 zip as it came, byte for byte (`.gitattributes` `-text`; sizes and hashes in `source_manifest.json`) | yes, except the two workbooks |
| `source/data/raw/*.xlsx`, `source/data/clean/*.xlsx` | Raw (11.3 MB) and cleaned (11.8 MB) workbooks | **no** (`.gitignore`); `scripts/business_e_generate.py` rebuilds them |
| `source/generator/` | The original generator (absolute `/home/claude/` paths) | yes, untouched |
| `generator/` | Our copy: paths relative (`BUSINESS_E_BASE`), seed pickles renamed `seed_*.pkl` | yes |
| `weekly.csv` | Region-week model data, 624 rows | yes |
| `media_detail.csv` | Vendor × funnel × region × week side file | yes |
| `geos.csv` | Regions and population | yes |
| `truth.json` | Direct and switch-off ROI by channel, group and the video view; design vs realised | yes |
| `anomaly_check.json` | The anomaly rule on the raw data against the planted issues | yes |
| `checks.json` | Collinearity and spend-variation checks, full split and grouped | yes |
| `configs/` | hb, PyMC-Marketing and Meridian: main, full-split sensitivity, calibrated | yes |

**Reproduction (done 2026-12-09).** `scripts/business_e_generate.py` re-runs
the generator in a scratch folder; `scripts/business_e_compare.py` compares
it with `source/`: the four truth JSONs and two model-ready CSVs match
byte for byte (CRLF normalised), the raw workbook's 3,035,797 cells and the
clean workbook's 3,184,241 cells match exactly. One code fix was needed in
our copy: on Windows (case-insensitive) step 02's `S.pkl` overwrote the
seed's `s.pkl`, so the seed pickles were renamed.

## Findings from the checks (before any fit)

### Truth: realised against design

`truth.json` uses business D's definitions (direct, switch-off, brand in
window; synergy counted in full in each partner's switch-off; groups
switch every member off together, never a sum). Computed from the
generator's own internals at full precision (rebuild error < 1e-15).

The README says realised ROI is 5–10% from the planted design values.
That holds for the always-on channels only (Paid Search −0.5%, Paid Social
+1.3% against the key's implied check). Flighted channels are 6–56% above
it (TV +6%, OLV +19%, CTV +23%, Radio +28%, Print +32%, DOOH +38%,
Programmatic Video +56%), because flights run in high-sales weeks and a
log-scale effect removes more revenue there. Hand-checked on Programmatic
Video (corr(sales, effect) 0.31) and Search (0.02). **Recovery is judged
against the realised figures, never the design values.**

### Anomaly rule on the raw data (rule and threshold fixed)

Business D's rule, unchanged (`scripts/business_d_anomalies.py`, |robust
z| > 5), with business E's controls. Against the 14 planted issue types:

| Issue | In scope | Result |
|---|---|---|
| DQ010 unit-vs-case | yes | **caught**: all 12 rows (product × region units) |
| DQ011 negative adjustment | yes | can't be logged (non-positive), reported as not logged: found, not scored |
| DQ009 sales restatement (+8–15%) | yes | **missed**: z −0.2 to 3.6 against product-level noise of about 13% |
| DQ008 missing OSA | yes | missed: not a sales anomaly (needs a missing-value check) |
| DQ001–DQ007 media issues | no | missed by design (the rule reads sales) |
| DQ012–DQ014 structural | no | not row-level |

- Region level: 0 flags (max |z| 3.66): the planted rows are product-level
  and wash out when summed.
- **Finding: false flags at low OSA.** 4 of the 5 unplanted product-level
  flags are weeks with OSA 0.55–0.59. The rule has no OSA control, so a
  real stock-out reads as an anomaly. The rule and its threshold stay as
  they are for this plan (the user's decision, 2026-12-09).

### Requirements for Phase 2 (data diagnosis)

Recorded from these results, for the Phase 2 data-diagnosis work:

1. **Control for known drivers like OSA, distribution and price before
   flagging.** (The low-OSA false flags above.)
2. Check at the grain the issues are planted at (product × region), not
   only the modelled grain: region sums hide them.
3. Missing values and non-positive rows are their own checks, reported
   with counts (DQ008, DQ011).
4. A restatement of 8–15% is below what a |z| > 5 rule can see at 13%
   noise; it needs a source comparison (gross against net), not a residual
   rule.
5. Media tables need their own checks (duplicates, currency, zero
   impressions with spend, outliers): DQ001–DQ007.

### Collinearity and spend variation, full split (21 inputs)

`scripts/data_checks.py`, results in `checks.json` (`full_split`).

- No VIF over 10 (highest: CTV 9.1, Programmatic Video 6.6).
- Within-region correlation ≥ 0.7: CTV–Programmatic Video 0.88, TV
  upper-funnel–OLV upper-funnel 0.76, TV upper–Programmatic Video 0.75, TV
  upper–CTV 0.74, CTV–Programmatic 0.73, Display–DOOH 0.71, Programmatic
  Video–Programmatic 0.71.
- TV upper-funnel spend is **not identifiable** (within-region CV 0.16, 4
  spend levels spanning 1.6×). Print is on air 4 weeks.
- 78–100% of every channel's within-region variation is common to all
  four regions (CRM email 34%, SMS 57% are the exceptions): regions add
  little independent variation.

### Search, audio and what they move with

- **Paid search** co-moves within region with Social 0.69, Programmatic
  0.51, TV brand story 0.40. Seasonal share 0.28. Organic search clicks:
  0.27 with paid search, 0.03 with revenue.
- **Radio** co-moves with Display 0.57, Social 0.40, Print 0.38, revenue
  0.38. Seasonal share 0.19.

## The plan

**C** marks a code change (its own test that fails once, before the fit).
**K** marks a config-only change. Each plan change says which problem it
is meant to fix, so the fits show which fixes worked.

### 1. Inputs: a grouping rule written before any fit (K)

*Written 2026-12-09, after the full-split checks above and before any fit.
The rule was proposed by Claude; the thresholds were set after seeing the
full-split numbers, which the reviewer should weigh.*

**Rule.** One model input per channel as the business buys it, with these
combinations:

1. A channel's message or funnel splits are one input (TV, OLV): the
   splits share a buy and TV upper-funnel can't be identified alone.
2. Formats bought the same way and correlated ≥ 0.7 within region are one
   input: CTV + Programmatic Video (0.88) → `streaming_video`.
3. Display + Programmatic (same programmatic display buy) →
   `display_programmatic`; OOH + DOOH → `ooh_dooh`.
4. Channels too sparse to estimate alone join their nearest format: Print
   (4 weeks) + Radio → `radio_print`.
5. CRM mediums (owned, cost not media spend) → `crm`.

**Check on the grouped inputs** (`checks.json` `main`): 10 inputs, VIF
1.2–4.9, every input "identified". The highest within-region pairs are TV–
streaming video 0.81, TV–OLV 0.81, OLV–streaming video 0.80: video
channels are bought together, which is why the video view (point 3) is
reported. Display–DOOH (0.71) sits across two groups.

**Main model inputs:** `tv`, `olv`, `streaming_video`, `social`, `search`,
`pmax`, `display_programmatic`, `radio_print`, `ooh_dooh`, `crm`.

**Full split: a later, labelled sensitivity.** The 21 inputs
(`configs/*_full_split.json`) run only after the main fits, labelled
"full split, sensitivity" wherever shown. Expectation, not criterion: TV
upper-funnel and Print come back prior-driven.

### 2. Controls (K)

price, discount, feature share, display share, OSA, distribution,
competitor spend, competitor promo, temperature, holiday, app penetration,
organic search clicks.

- **Organic search clicks: the demand control for search** (plan change
  2). *Meant to fix:* paid search taking credit for demand it follows.
  *Caveat:* organic clicks include branded clicks, which follow
  consideration, which upper-funnel media drive; as a control it can take
  part of the brand pathway away from TV and video. Reported: the search
  and video ROIs with and without it, if the reviewer wants that
  sensitivity (open question 2).
- **Radio** (audio, plan change 2): what it co-moves with is media
  (Display, Social) and season, not a missing driver. The fix is keeping
  those channels in the model and the smooth baseline (point 5); no extra
  control. Check after fit: radio's residual correlation with season.
- Out: promo share (a sum of feature and display share), inflation and
  unemployment (national and slow: the baseline takes them), brand health
  (a mediator, as in business D).

### 3. Video view: TV + OLV reported alongside the split (C)

*Meant to fix:* TV and OLV trading credit (Meridian on business D).
Reported next to the separate TV and OLV figures, never instead of them.

- **Direct:** per draw, the sum of TV's and OLV's own contributions over
  their combined spend (each engine's contributions add up). Truth:
  `truth.json` `roi_split.video_view` (direct 1.38): both own terms
  removed together. Business E's effects multiply (log units), so that is
  0.9% less revenue than TV's and OLV's direct figures summed.
- **Switch-off:** both off together, from each engine's own model (never
  the sum of the two switch-offs; truth 3.47). Needs exporter code (C).
- A view, not an input: the models keep TV and OLV separate.

### 4. Carryover priors by channel type (C)

*Meant to fix:* carryover going to the wrong video channel (Meridian on
business D, hb's TV/OLV swap) and implausibly long carryover on short-
lived channels.

**Source.** Robyn's reference manual (3.12) gives theta ranges by media
type: TV 0.3–0.8, OOH / print / radio 0.1–0.4, digital 0–0.3. These are
**its documented hyperparameter search bounds, a rule of thumb for where
the optimiser looks, not empirical estimates.** No study of carryover by
channel was used. They are set here before any fit and never from
`truth.json`.

*Disclosure:* while building `truth.json` and reading the answer key,
Claude saw the planted decays (for example CTV 0.5, OOH 0.6, Paid Search
0.1). The priors follow the Robyn rule regardless; where a planted value
falls outside its bounds (CTV 0.5 and OOH 0.6 are above them) the prior
is left as the rule gives it.

**Prior.** A Beta with 5th and 95th percentiles at Robyn's bounds
(Claude's choice of shape):

| Type | Robyn bounds | Prior | Median | Inputs (business E) | Business D |
|---|---|---|---|---|---|
| TV | 0.3–0.8 | Beta(5.42, 4.31) | 0.56 | tv | tv |
| OOH / print / radio | 0.1–0.4 | Beta(4.78, 15.56) | 0.23 | radio_print, ooh_dooh | audio |
| Digital | 0–0.3 | Beta(1, 8.40) (95% at 0.3) | 0.08 | olv, streaming_video, social, search, pmax, display_programmatic, crm | olv, search, social, display, influencer |

CTV in `streaming_video` is classed digital (bought programmatically);
open question 3.

**Mapping theta to each engine** (`rapid_mmm.carryover.from_robyn_theta`,
tested in `tests/test_carryover.py`). Robyn's geometric theta is the weekly
decay theta^l at every lag, unnormalised. Every engine here decays
geometrically, so the prior on theta is the prior on:

- Meridian's `alpha_m`: weights alpha^l for l = 0..max_lag (max_lag + 1 =
  13 weights at max_lag 12), normalised.
- PyMC-Marketing's `alpha`: alpha^l for l = 0..l_max−1 (13 at l_max 13),
  normalised (`normalize=True`, checked on a unit impulse).
- hb's `alpha`: alpha^l for l = 0..l_max−1, normalised.

The test checks each engine's weights equal Robyn's first 13 weights over
their sum (and hb's and PyMC-Marketing's own adstock functions), and
failed once with Meridian's count set to max_lag. Truncation drops theta^13
of Robyn's carryover: 5.5% at TV's upper bound 0.8, under 0.01% at 0.4.

**Code (C):** each engine takes a per-channel adstock prior from the
config (`model_spec.adstock_prior: {"tv": [5.42, 4.31], ...}`). hb today
has Beta(2, 2) for all, PyMC-Marketing Beta(1, 3), Meridian its default.

**Expected consequence, written before any fit (R25, as business D).** The
rule puts online video (`olv`) and `streaming_video` under "digital", 95%
below 0.3. If their true carryover is longer, it will come out too short:
their effect is forced into the spend weeks, and any long-lag part goes to
TV, the baseline or nowhere. Their ROI and TV's may move for that reason.
Expectation, not criterion: "online video carryover prior-bound short;
`olv` and `streaming_video` direct ROI may miss coverage for that reason."

**Checks that can fail (R25), not "TV's carryover is longer"** (that is
met by construction with medians 0.56 and 0.08):

1. **The prior pins video:** `olv`'s and `streaming_video`'s posterior
   alpha 95th percentile within 0.05 of the prior's (0.30), or a small
   prior-to-posterior shift on TV's and online video's alpha. If so,
   their carryover is reported as "prior-decided".
2. **Likelihood:** business E has no earlier fit, so each engine's per-chain
   log-likelihood is compared with a fit on the engine's default adstock
   prior **only if the reviewer asks for that extra fit**; otherwise this
   check is reported as not available.
3. **The video view (C):** TV + OLV combined direct ROI against its truth
   (`roi_split.video_view`): if the split moves but the combined figure
   stays close, the prior changed the split, not the answer.

### 5. Baseline, pooling, priors and tuning: as business D's plan

The same code changes as business D (points 1, 3, 4, 5 of its plan), with
business E's length:

- **Smooth baseline:** 13 knots counting both end weeks, 12.9 weeks apart
  over weeks 0–155 (Meridian `knots: 13`; hb's spline on the same
  positions; PyMC-Marketing's time-varying intercept).
- **Adstock window:** 13 weeks (hb and PyMC-Marketing `l_max` 13,
  Meridian `max_lag` 12).
- **Media effect prior:** the ROI-scaled prior (business D plan point 3).
- **PyMC-Marketing control scaling** and **geo pooling**, as business D.
- **Prior predictive gate** before sampling, as business D.
- **Anomaly masking:** the rule finds no region-level anomaly in the
  cleaned data, so nothing is masked; the step runs and records that.
- Sampling: hb 4 × 500, 1,000 tune, 0.95; PyMC-Marketing 4 × 500, 1,000
  tune, 0.95; Meridian 4 chains as business D; seed 1 everywhere.

**Code and configs (2026-12-09, no fit).** The code is business D's (its
plan point 10 lists it, with the tests). Every config in `configs/`
carries the options: hb `effect_prior: "roi"`, the 13-knot spline
baseline and `prior_gate`; PyMC-Marketing `geo_pooling`,
`effect_prior: "roi"`, `control_scaling` and `prior_gate`; all three engines
`adstock_prior` by channel type (point 4; full-split CTV is digital, open
question 3). No anomaly lists: the rule flagged nothing at region level.
PyMC-Marketing also has `time_varying_intercept` with business D's
lengthscale prior (5% at 12.9 weeks, 95% at 52; business D plan point
10). Business E has 156 weeks too, so the same knot spacing applies.

### 6. Calibration on the geo experiments: a separate, labelled fit (K + data)

*Meant to fix:* the observational fit can't separate TV from the other
video channels or search from demand; the experiments measure them
directly. Run as a **separate fit labelled "calibrated (geo
experiments)"** (`configs/*_calibrated.json`, `experiments: "auto"`),
never replacing the uncalibrated one.

| Test | Region | Weeks | Readout (90%) | Notes |
|---|---|---|---|---|
| TV switched off | Atlantic | 8 (2026-07-20 to 09-07) | −4.1% (−7.9, −0.3) | go-dark: in-window only, carryover continues after |
| Paid social doubled | Quebec | 7 | +4.4% (+1.3, +7.4) | |
| Paid search paused | West | 8 | −4.7% (−6.9, −2.8) | product and regional search only; national brand search kept running |
| Brand OLV heavy-up | Ontario | 8 | −2.9% (−5.6, +0.9) | point is negative for added spend; interval covers zero |

- Each test becomes a registry record (one JSON file per record) from
  `source/truth/experiment_results.json`, before the calibrated fit.
- Each model is calibrated against **its own prediction of the same
  experiment** (the tested region, weeks and spend change), not against
  switch-off ROI (LEARNINGS, experiments).
- Search: only the paused part's spend is the treatment.
- OLV: used as measured; a negative readout for a heavy-up is reported,
  not dropped.
- Recovery of the calibrated fit is reported beside the uncalibrated one,
  against the same truth.

**The records (written 2026-12-09, before the calibrated fit).**
`data/business_e/experiments/` holds one registry record per test, which
the `*_calibrated.json` configs pull (`experiments: "auto"`). They are
written by `scripts/business_e_experiments.py` from
`experiment_results.json` and the rebuilt clean media table.

- **Lift:** the readout's incremental sales over the tested region and
  weeks. The 90% interval is converted with the same sales per percentage
  point, and the se comes from its width.
- **Spend change (weekly, regional buys only):** estimated from the
  campaigns, because the national buys allocated to a region kept running.
  - TV (Atlantic): only the regional buy stopped. The removed spend is
    Atlantic's regional TV as a ratio of the other regions' over the 26
    weeks before (0.0596) times their regional TV in each test week:
    −6,832 a week.
  - Search (West): only product and regional search paused, estimated the
    same way (ratio 0.4739): −20,188 a week.
  - Social (Quebec): doubled, so the added spend is half the doubled
    regional spend: +3,497 a week.
  - OLV (Ontario): the booked test campaign: +19,326 a week.
- **What the readouts imply per dollar of spend change:** TV 3.2, search
  5.8, social 19.1, OLV −4.7.
  - *Observation (not a change):* social's 19.1 (90%: 5.6–32) is far above
    every model's social ROI. The readout is used as measured, as point 6
    says. Its spend change was checked: Quebec's regional social goes from
    about 3.5k to 6–9k a week.
- **Not built: calibrating against each model's prediction of the
  experiment.** `registry.meridian_test` turns each record into an ROI
  prior (lift ÷ spend change). For the TV go-dark that targets switch-off
  ROI with an in-window measurement, which the knowledge base flags
  (`calibration-must-target-the-experiment`) and this point rules out. So
  the calibrated Meridian fit should wait for that code, or run labelled
  "calibrated against an in-window readout as ROI", the reviewer's call.

### 7. Criteria, fixed before any fit (proposal for the reviewer)

Health first, on the repo's convergence standard; a failing fit's
recovery is reported and labelled, not judged. Then, against each main
input's **direct** ROI (`truth.json` `roi_split.main_model_inputs`), with
switch-off as the upper reference:

- **M1:** the 90% intervals for `search` and `social` (always on, highest
  variation) cover direct ROI.
- **M2:** at least 7 of the 10 inputs' 90% intervals cover it.
- Expectations, not criteria: `crm` is cost-based and its ROI scale (24×)
  far from media; `radio_print` and `ooh_dooh` intervals wide; online video
  carryover prior-bound short (point 4); brand channels (`tv`, `olv`,
  `streaming_video`, `ooh_dooh`) may sit **above** direct ROI, because a
  13-week adstock and a quarter-knot baseline can leave the part of the
  brand effect that arrives within about 13 weeks with media (R23 c5).

**Reporting, as business D (R23 conditions, R26):**

- **c1:** `l_max` 13 is the one-quarter rule; on business E it was not taken
  from the truth (the answer key's decays were seen later, point 4).
- **c3:** the prior predictive gate reports each input's implied ROI prior
  after hb's and PyMC-Marketing's conversion, against LogNormal(0.2, 0.9).
- **c4:** prior vs posterior per input (ROI and adstock alpha) in every
  results table, with prior-driven inputs labelled.

### 8. Proposed after the Meridian fit (2026-12-09, before any refit; not built)

*A proposal for the reviewer, written after seeing the Meridian fit
(Results below). It is the same as business D's plan point 11A.*

**Yearly Fourier terms (K = 2, every engine) with a 4-knot baseline.**

- *Meant to fix:* TV (8.12 against true direct 1.36) and radio/print
  (3.52 against 1.16) taking seasonal demand.
- *Shows it worked if:* TV's and radio/print's spend correlate less with
  the residuals than in this fit, and R-hat on the baseline and seasonal
  terms stays 1.05 or below.
- **Terms:** sine and cosine of 2πk·(day of year / 365.25), k = 1, 2, as
  hb builds them. hb and PyMC-Marketing already have
  `yearly_seasonality: 2`; Meridian gets the four columns as national
  controls.
- **Baseline:** 13 knots (12.9 weeks apart) reproduce the yearly cycle on
  business E's 156 weeks (R² 0.99, 0.99, 0.16, 0.97 on sin1, cos1, sin2,
  cos2), so the year would go to two near-collinear terms. 4 knots (51.7
  weeks apart) leave it to the Fourier terms (R² at most 0.12). This
  reverses point 5's 12.9-week spacing: the reviewer's call.
- *Expectation, not a criterion:* TV's and radio/print's ROI fall. TV's
  interval sits above its true switch-off ROI (3.34) too, so seasonality
  may be only part of it. The calibrated fit's TV go-dark (the readout
  implies 3.2 per dollar in window) is the other check.

## Results

Recorded as they come in; the plan above is unchanged by them.

### Meridian fit (main inputs, uncalibrated; fitted off this laptop)

Config `configs/meridian.json`: the grouped inputs (point 1), controls
(point 2), carryover priors by channel type (point 4), 13 knots, the ROI
prior. 4 chains × 1,000 kept draws, seed 1, with the float64
carryover-prior fix. Exports are in `data/business_e/meridian_fit/`, with
the run record in `runs/`. The record's config hash matches the committed
config, and its data fingerprint matches `weekly.csv`.

- **Health: REVIEW on the repo's standard ("usable with caution"),
  judged.** R-hat 1.038 on `xi_c` (between 1.01 and 1.05); 10 of 4,000
  transitions divergent (0.25%, review band). Meridian's own checks all
  pass.
- **Criteria (point 7) against direct ROI:**
  - M1 (search and social covered): met.
  - M2 (at least 7 of 10 covered): met, 8 of 10.

  | Input | ROI (90%) | True direct | True switch-off | Covers direct |
  |---|---|---|---|---|
  | TV | 8.12 (6.93–9.56) | 1.36 | 3.34 | **no** |
  | OLV | 1.93 (0.39–3.76) | 1.46 | 3.73 | yes |
  | Streaming video | 0.86 (0.25–1.55) | 1.17 | 1.79 | yes |
  | Social | 2.38 (0.33–5.49) | 1.66 | 2.92 | yes |
  | Search | 2.74 (0.39–6.50) | 2.39 | 5.22 | yes |
  | PMax | 2.43 (0.45–7.61) | 2.10 | 2.21 | yes |
  | Display + programmatic | 0.73 (0.21–1.55) | 0.70 | 0.80 | yes |
  | Radio + print | 3.52 (2.31–4.65) | 1.16 | 1.16 | **no** |
  | OOH + DOOH | 0.49 (0.16–1.08) | 0.76 | 1.85 | yes |
  | CRM | 8.33 (0.45–31.55) | 24.28 | 24.28 | yes |

- **The two misses:**
  - **TV** is above its true switch-off ROI as well as its direct ROI,
    beyond point 7's expectation that brand channels may sit above
    direct. Its carryover is 0.76 (0.71–0.81), above the prior's mean of
    0.56 and at its 95th percentile (0.80).
  - **Radio/print** has no brand pathway (switch-off equals direct), so
    its 3.52 isn't brand effect.

  Both are flighted with the season; point 8 proposes the fix.
- Most intervals are wide: CRM's runs 0.45–31.5 and PMax's 0.45–7.6. Six
  of 10 also cover switch-off ROI.
- The checks after fit in points 2 and 3 (radio's residual correlation
  with season, the video view) aren't computed yet.

## Open questions for the reviewer

1. Are the grouping rule and its thresholds acceptable, given they were
   written after the full-split checks?
2. Organic search as a control: fit a sensitivity without it, since it
   partly mediates brand effects?
3. CTV: digital (programmatic buy) or TV (content) for its carryover
   prior?
4. Are M1 and M2 the right criteria?
5. Point 8: yearly Fourier terms with a 4-knot baseline (as business D's
   point 11A)?
6. Point 6: run the calibrated Meridian fit with the TV go-dark as an ROI
   prior (labelled), or wait for calibration against each model's
   prediction of the experiment?
