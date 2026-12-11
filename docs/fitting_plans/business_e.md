# Fitting plan: business E (draft for review)

*Drafted 2026-12-09 for v0.10, before any fit on business E. Status: **ready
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
6. **Validate experiment readouts before calibration** (added 2026-12-09,
   Youssef). Check that the record's measured weeks are the readout's;
   that the test region's gap to the controls didn't move before the test;
   and that no driver the test didn't change (brand health, app adoption,
   other media) moved in the test region during it
   (`scripts/business_e_readout_checks.py`; the knowledge-base entry
   `experiment-readout-confounded`). On simulated data, also check the
   readout against the generator's true lift for the exact test
   (`scripts/business_e_test_truth.py`). Business E's social and search
   readouts failed this (point 6).
7. **Grade a flagged readout with a placebo-in-time check** (added
   2026-12-09, Youssef; not built). Run the readout's own method on the
   same region and the same window length at untested times, and compare
   the readout with the spread of those placebo effects. Readout QA then
   gives a verdict without the truth. The data-only screen in 6 can't do
   that: it fires on business E's TV readout too, which matches the truth.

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
  *Decided 2026-12-09 (Youssef): never a plain ROI prior; Meridian's
  converted prior per R13, designed below and reported before it is
  built.*

**Meridian's converted prior (designed 2026-12-09; built 2026-12-09 for
TV only, after Youssef's decisions; the calibrated fit runs off this
laptop).** It follows R13 (a labelled sensitivity, never the main route),
R16 item 2 and flag C (draw by draw, with the test's uncertainty).

1. **Prediction, from the uncalibrated fit's export alone** (no saved
   model needed, so it runs here): for each record, the design code
   (`design.channel_change` with `design.carryover_levels`) predicts the
   lift for that experiment.
   - Region: the record's treated region; its response is the curve
     scaled by the region's share, as designs do now.
   - Weeks: the record's `weeks` at the test's spend, then the readout's
     2 extra weeks back at x (`measured_weeks` 10 for TV: the readout's
     post-period is the test plus 2 weeks). The steady level before the
     test is assumed reached.
   - Spend: the record's `x` and `delta_x` (from the campaigns, not the
     national buy).
   - Draws: curve draw d paired with adstock draw d, both of the export's
     200 draws.
2. **Adjustment, per draw:** ratio_d = measured_d ÷ predicted_d, where
   measured_d ~ Normal(lift, se) is drawn independently of the model. The
   test's uncertainty and the model's spread both enter.
3. **Prior:** the channel's ROI draw times ratio_d, with the switch-off ROI
   draws from the same export. A LogNormal is fitted to the product by its
   log mean and sd; Meridian's ROI prior is LogNormal. One record per
   channel on business E; with several, the ratios' log means would be
   combined by inverse variance (not needed now).
4. **Fit:** `configs/meridian_calibrated.json` gains
   `calibration_method: "experiment_prediction"` and names the export it
   predicts from (`meridian_fit`). It runs off this laptop and is
   labelled "sensitivity: converted with the uncalibrated fit's own
   prediction (R13)".
   - `model_info.calibration` records, per experiment: measured,
     predicted (mean and 90%), the ratio (90%), and the prior.
   - `calibration_experiments.target` is stamped
     `"experiment_prediction"`, which `calibration_targets_switch_off`
     already treats as safe.
   - `registry.meridian_test` (lift ÷ spend change as ROI) refuses go-dark
     records unless its plain route is asked for by name.
5. **Tests, each made to fail once:**
   - a planted export whose prediction equals the measured lift gives a
     prior equal to its own ROI draws (ratio 1);
   - measured at twice the prediction doubles the prior's median;
   - a wider se widens the prior;
   - a go-dark's negative lift over a negative prediction gives a positive
     ratio;
   - a record whose ratio isn't positive on most draws is refused with
     the reason;
   - the prediction for business E's TV go-dark matches a hand
     calculation from the export.

**As built (2026-12-09):**

- `rapid_mmm.converted_prior` does steps 1–3. The registry pull does it
  when the config says `calibration_method: "experiment_prediction"`
  (with `meridian_fit` and `calibration_seed`). The config gets
  `roi_priors`, which `meridian_export.build_model` turns into Meridian's
  `roi_m` LogNormal at each converted channel's position. Every other
  channel keeps Meridian's own default, read at run time.
- `calibration_experiments` records the target (`experiment_prediction`),
  the label, the export it predicted from, and per experiment the
  measured lift, the prediction, the ratio, the ROI before and the prior.
- `registry.meridian_test` refuses a go-dark unless
  `calibration_method: "lift_over_spend"` is named.
- **Only TV is used.** OLV's readout is negative for added spend: no
  evidence of a positive effect, left out with the reason. Social's and
  search's readouts don't match their tests' true lift (9× and 2×), so
  they are left out until the reviewer decides how to re-read them. TV's
  readout matches its truth (−177,364 against −176,028).
- **Business E, TV (from the uncalibrated export, seed 0):**

  | | 5% | median | 95% |
  |---|---|---|---|
  | Predicted lift, 10 weeks | −335,897 | −297,276 | −247,534 |
  | Ratio, measured ÷ predicted (97.5% of draws positive) | 0.13 | 0.58 | 1.22 |
  | TV ROI before | 6.93 | 8.26 | 9.56 |
  | Product draws (ROI × ratio) | 0.98 | 4.79 | 9.21 |
  | Converted prior Meridian receives, LogNormal(1.409, 0.774) | 1.15 | 4.09 | 14.61 |

  - The prior's median moves towards the true switch-off ROI (3.34). Its
    width comes mostly from the readout's standard error (100,597 on
    177,364).
  - *Corrected 2026-12-10:* the prior's median was first given as 4.79,
    the product draws' median. The LogNormal fitted by log mean and sd
    has median exp(1.409) = 4.09 and a wider upper tail: the draws are
    skewed on the log scale. The code now reports both, under their own
    names.
  - *v0.11 (Youssef, 2026-12-10):* fit the LogNormal by matching the
    draws' 5th, 50th and 95th percentiles, not their moments, and test
    that the prior Meridian receives reproduces the draws' quantiles
    within a tolerance. Not built in v0.10.
  - The model over-predicts this test by about 1.7×, close to TV's
    excess over the truth (8.12 against 3.34, plan point 9).
- **Tests** (`tests/test_converted_prior.py`, each made to fail once):
  - the design's six;
  - the plain-route refusal;
  - E's config pull;
  - the default prior for the other channels.
  
  Plus a Meridian-only test that the prior reaches TV's place in `roi_m`
  (`tests/test_meridian_plan.py`, skipped here).
- **The calibrated fit (cloud round, 2026-12-10): TV didn't move.**
  - The converted prior reached `roi_m` as LogNormal(1.409, 0.774).
  - TV's ROI went from 8.12 to 8.24, against a true switch-off of 3.34.
  - R16 item 4's acceptance is not met. The naive route wasn't run, since
    it isn't needed to read this.
  - TV, OLV and streaming video are collinear, so the data give the video
    group's effect firmly to TV (point 9). That strong but confounded
    evidence outweighs a prior this wide.
  - Knowledge-base entry: `prior-cant-override-confounded-evidence`. The
    fit supports R13's in-model likelihood (the experiment as a likelihood
    on the model's prediction of the test) for v0.11.
- **Registry path:** the export first recorded the registry by its
  absolute local path (corrected by hand). Exports now record it relative
  to the repository (`calibrate.portable_path`).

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

*Not adopted 2026-12-09 (Youssef): the knots stay at 13, and what TV
absorbs is diagnosed first, without refitting (point 9). The proposal
stays below as written.*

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

### 9. What TV absorbs (2026-12-09, diagnosed without refitting)

*Asked for by Youssef instead of point 8. Computed by
`scripts/business_e_tv_diagnosis.py` into `data/business_e/tv_diagnosis.json`
(a test reruns it). No fix is proposed yet.*

**Method.** TV is adstocked as the fit estimated it (geometric, 0.76, 12
lags). Every series is residualised on what Meridian's baseline can take:
the 4 regions' intercepts and a national 13-knot piecewise-linear basis.
What is left of TV (55% of its adstock's variance) is what identifies its
effect. Each series is correlated with that residual, and TV's slope on
residual log revenue is compared with and without each group held beside
it. This is a linear check on the data, not the model.

**TV moves with the video channels, not with promotion.**

| Series (residualised) | Correlation with TV's adstock | TV's slope with it held (÷ alone) |
|---|---|---|
| Feature, display, discount, holiday | 0.06, 0.07, 0.05, −0.01 | 0.97 (together) |
| Organic search clicks | 0.08 | |
| Price | −0.35 | 0.80 |
| OLV, streaming video (adstocked) | 0.85, 0.86 | 0.73 (all other media) |
| Display + programmatic, OOH + DOOH, social | 0.75, 0.70, 0.63 | |
| Radio + print, CRM | 0.20, 0.10 | |
| Meridian's 12 controls and the other media | | 0.53 |
| Brand awareness, consideration, branded search (not in the model) | 0.72, 0.54, 0.48 | 0.49 |

- **Promotion and organic search aren't it.** Feature, display, discount,
  holidays and organic search barely move with TV's residual (|r| ≤
  0.08), and holding them changes TV's slope by 3%.
- **Price is in the model** and moves against TV (−0.35: TV runs in
  lower-price weeks), so the model can hold it. It is worth checking that
  price's coefficient is plausible.
- **The video channels are TV's twins.** TV's adstocked residual
  correlates 0.85 with OLV and 0.86 with streaming video. The fit's split
  of that group:

  | Video group (CAD millions) | TV | OLV | Streaming video | Total | TV's share |
  |---|---|---|---|---|---|
  | Meridian's incremental outcome | 87.4 | 11.4 | 12.9 | 111.8 | 78% |
  | True switch-off (synergy in each partner) | 35.9 | 22.2 | 26.9 | 85.1 | 42% |
  | True direct + brand in window | 24.5 | 13.5 | 26.9 | 65.0 | 38% |

  TV takes the group's whole true switch-off on its own (87.4 against
  85.1), while OLV and streaming sit low but within their wide intervals.
  So most of TV's 8.12 looks like a split error inside a collinear group
  (and the group as a whole is about 1.3× its switch-off), not seasonal
  demand.
- **The brand series move with TV** (0.72 with awareness). They are TV's
  pathway in the generator (brand in window 0.92 per dollar), so they
  aren't controls to add.
- **Radio/print moves little with TV** (0.20). Its miss (3.52 against
  1.16) is separate and isn't explained here.

**Per-chain values: not in this export.** The fit was exported before
per-chain summaries; its draws are relabelled 0–199, so they can't be
split by chain here. What's needed, from the saved model (off this
laptop), per chain: TV's, OLV's and streaming video's ROI and carryover.
If chains trade the video group between them, that is a mode (the
`collinear-channels-swap-a-brand-effect` entry); if all chains give TV
about 78%, the split is the posterior's, set by priors and TV's larger
spend. A re-export with the per-chain block gives exactly these.

**What it points to (for the reviewer; nothing built):**

- The video view (point 3: TV + OLV) and a full video view (TV + OLV +
  streaming video) report the group, which the data can identify better
  than its parts.
- E's calibrated fit carries a TV go-dark (Atlantic) and an OLV heavy-up
  (Ontario). Together they bear on the split directly.

## Results

Recorded as they come in; the plan above is unchanged by them.

**Read first (R29): M1 and M2 are met, but every engine over-credits TV.**
- M1 and M2 are met by hb, PyMC-Marketing and Meridian.
- Every engine puts the video group's effect on TV:

  | Engine | TV ROI (90%) |
  |---|---|
  | hb_fit | 6.16 (5.08–7.40) |
  | pymc_fit | 6.14 (3.74–8.34) |
  | meridian_fit | 8.12 (6.93–9.56) |

  - The true direct ROI is 1.36, so the engines are 4.5–6 times it.
  - They are also above the true switch-off ROI, 3.34.
- Any summary gives this beside the pass.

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

  Both are flighted with the season; point 8 proposed a fix, which
  wasn't adopted. Point 9 finds TV's excess mostly in its split with
  the video channels.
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
5. ~~Point 8: yearly Fourier terms with a 4-knot baseline (as business D's
   point 11A)?~~ Decided 2026-12-09 (Youssef): no; diagnose first (point 9).
6. ~~Point 6: run the calibrated Meridian fit with the TV go-dark as an ROI
   prior (labelled), or wait for calibration against each model's
   prediction of the experiment?~~ Decided 2026-12-09 (Youssef): never a
   plain ROI prior; Meridian's converted prior per R13 (point 6), designed
   and reported before it is built. Built for TV only (point 6, as built).
7. Point 9: per-chain ROI and carryover for TV, OLV and streaming video
   from the saved model (a re-export with the per-chain block), to tell a
   mode from the posterior's own split?
8. Social and search readouts: re-read them (for example over windows that
   match their tests, or graded by the placebo-in-time check, Phase 2
   requirement 7), or leave them out of calibration?
