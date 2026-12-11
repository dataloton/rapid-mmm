# Fitting plan: business D (draft for review)

*Drafted 2026-12-09 for v0.10, revised the same day with the user's
decisions, before any refit. Status: **ready for review**, not applied.
Nothing here has been fitted. The reviewer approves or changes it through
REVIEW.md first.*

This plan replaces the configs written before the first fits
(`data/business_d/configs/`, `fit_plan.json`). Every change is a **config
change made after seeing results**, which the repo's rules require us to
say. P1 and P2 keep their thresholds, but their **primary target changed
from switch-off ROI to direct ROI**. This is a criteria-target change,
decided by the user on 2026-12-09 before any business D refit (see
"Criteria-target change" below).

**Preconditions for any refit:**

1. The reviewer has checked this plan via REVIEW.md.
2. ~~The fix-ci changes are merged into `main` and brought into this
   worktree.~~ Done 2026-12-09: `main` at 559ca7f is in the worktree, so
   new saves store `base_dir` relative to the model folder.

## Ground rules

1. **No prior uses a number from `truth.json`.** The data card states the
   true adstock, saturation and ROI of every channel. A real analyst
   wouldn't know them, so no prior is centred on them, and no choice is
   made channel by channel to move a channel towards its truth. Where a
   prior differs by channel type, the reason is the channel's type or
   observable spend pattern, never its true value. The reviewer should
   check each prior below against this rule; I have read the truth, so I
   can't rule out that it shaped a choice without my noticing.
2. **No choice is justified by recovery.** The justifications come from the
   data card's observable facts (calendars, spend patterns, controls, the
   awareness tracker), from rules applied to the data and from how the chains behaved. They
   don't come from how close the first fits' ROIs were to the truth.
3. **Each fit runs once:** the "before" record, then the plan refit (see
   "Refit order"). One fit at a time, threads pinned. Report recovery and
   the planned-window lifts, whatever the result.
4. **If a plan refit still fails** the convergence standard, don't tune it
   again. Propose a simpler design for approval
   (`MORNING_REPORT.md`, next steps 4).
5. **Anomalies come from a stated rule applied to the data**, not from the
   data card (point 1 of the plan).

## What the diagnosis found

Both saved fits were read without sampling, using the code each was fitted
with (0813e3a). The scripts and full output are in the session scratchpad
(`diag_hb_d.py`, `diag_pymc_d.py`, `corr_d.py` and their `.json`). Their
figures are summarised in `STATUS.md`.

### hb: a TV/OLV swap through carryover (a two-mode posterior)

| | Chain 0 | Chains 1-3 |
|---|---|---|
| TV adstock alpha | 0.97 | 0.22 |
| OLV adstock alpha | 0.42 | 0.91 |
| TV ROI (as fitted) | 2.13 | 0.43-0.44 |
| OLV ROI (as fitted) | 0.73 | 4.03-4.09 |
| TV + OLV incremental revenue | 23.5 M | 21.4 M |
| Log-likelihood (mean, sd ~8) | 3,842.6 | 3,832.1-3,832.9 |

- **It's a swap, not a ridge or a stuck chain.** Each mode mixes well
  within its chain: lag-1 autocorrelation of alpha is 0.43 or less, and
  there are no divergences. One of TV and OLV takes a near-flat 13-week
  carryover (alpha 0.91-0.97 normalised over 13 weights, so spend in any
  of the last 13 weeks counts almost equally) and most of the pair's
  effect. The pair's total barely moves.
- **The flat-carryover channel stands in for a slow baseline.** Season mode
  1 (-0.071 against -0.103) and temperature (0.070 against 0.057) shift
  with the mode. National awareness correlates 0.71 with OLV adstocked at
  0.91 and 0.36 with TV at 0.97. The data card's brand pathway (a 19.5-week
  half-life with a 4-week lag, driven by TV and OLV together) is a slow
  stock that neither a 13-week adstock nor the linear trend can carry. The
  model lends it to whichever video channel a chain finds first.
- **It isn't carryover against trend.** The trend is the same in every
  chain (0.134-0.140), and its correlation with alpha within a chain is
  about 0.
- **There's also a ridge along each curve, within chains.** Log lam
  against log beta correlates -0.88 to -0.94 for TV, OLV and search: the
  data fix the effect at the spend seen, not the curve's two parameters
  separately. This slows mixing but doesn't split chains.
- **The modes aren't equal.** The TV mode fits better by about 10
  log-likelihood units yet holds 1 chain of 4, so chain counts say
  nothing about the modes' weights. hb doesn't save log-probability, so
  the prior's share of the difference isn't known.

### PyMC-Marketing: nothing mixed, and media trade against the baseline

- **Every parameter group is unmixed.** R-hat is above 1.05 in nearly every
  geo cell of alpha, lam, beta, controls, Fourier, intercept and sigma. All
  4 chains hit the maximum tree depth on 100% of draws. Step sizes are
  4e-4 to 1e-3 and differ 2.5x between chains: adaptation never settled,
  and each chain stayed near where it started.
- **The dominant direction is media against the baseline.** Per chain:

  | Chain | Media | Intercept | Controls | Log-likelihood |
  |---|---:|---:|---:|---:|
  | 0 | 420 M | -646 M | +739 M | 8,285 |
  | 1 | 466 M | -606 M | +653 M | 8,606 |
  | 2 | 241 M | -524 M | +797 M | 8,564 |
  | 3 | 206 M | -498 M | +806 M | 8,614 |

  In every chain the three parts add to the 514 M of revenue, and media
  are 40-90% of it, against a media budget of 5.3% of revenue.
- **Unscaled controls make a second intercept.** PyMC-Marketing gets the
  controls raw: distribution ACV is 72-94 with a within-geo sd of 1.75, and
  price is 2.45-3.54. Each has a per-geo Normal(0, 2) coefficient, so
  `gamma × distribution_acv` is almost a constant per geo and trades with
  the intercept. The intercept goes negative in every chain. Price's
  coefficient changes sign between chains (+0.039, -0.028).
- **The priors allow absurd effects.** The target is scaled by one national
  maximum, so a geo-week averages 0.21 and small geos about 0.03. Then
  `saturation_beta ~ HalfNormal(2)` lets one channel exceed a geo's whole
  revenue many times over. With 7 × 18 = 126 separate (unpooled) cells
  each for alpha, lam and beta, 378 media parameters are free.
- **Chain 0 is stuck, not a mode.** Its log-likelihood is 280-330 below the
  others and its residual sd is 9.6% against 6.2-6.4%. A mode that far
  down would carry no posterior weight.
- There is no TV/OLV swap here: the Beta(1, 3) alpha prior (mean 0.25)
  holds every chain at a TV alpha of 0.25-0.36.

### Spend correlations (weekly.csv only)

- **TV and OLV:** 0.58 national weekly, 0.66 geo-week and 0.57 within geo.
  OLV is on in all 64 TV weeks plus 40 solo weeks; TV is never on without
  OLV. Adstocked at the two hb modes' alphas, TV(0.97) and OLV(0.91)
  correlate 0.77, so the two long-carryover series are close substitutes.
- **TV and audio:** 0.30 national, 0.39 geo-week.
- **Search and the season:** the 2-mode Fourier basis both engines use
  explains 89% of national search spend. Search correlates 0.94 with
  temperature and 0.96 with revenue (0.89 within geo). Season, temperature,
  promotion, holiday and a trend together explain 96% of it. So search's
  coefficient rests on about 4% of its variation, although it varies 23%
  week to week within a geo.
- For comparison, the 2-mode Fourier basis explains: TV 31%, OLV 33%, audio
  37%, social 7%, display 2%, influencer 4%.

### Brand health

Awareness entered **neither** model as a control. hb used price, promo_acv,
distribution_acv, holiday and temperature, and so did PyMC-Marketing
(`constant_data/control`). Awareness is in PyMC-Marketing's stored
`fit_data` only because the whole CSV is stored there; the model never
used it.

### Outage and spike

The residuals are the same in every chain of both engines, so the
anomalies don't cause the chains to disagree. They do bias the fit, so
they are handled below.

| Week | hb residual (% of fitted) | PyMC-Marketing residual | Geo's residual sd |
|---|---|---|---|
| Outage 2024-09-02 | -43% | -40 to -41% | 7.7-8.1% |
| Outage 2024-09-09 | -42% | -37 to -39% | |
| Outage 2024-09-16 | -38% | -33 to -36% | |
| Spike 2025-07-07 (Calgary) | +45% | +40 to +42% | 6.3-6.7% |

Each sits 5 to 7 residual sds out under a Normal likelihood. It pulls that
geo's sigma up and leans on whatever else moves that week.

## The plan

The plan's points below are each tied to a finding above or to a generic
rule. **C** marks a code change, which needs its own test that fails once
before the fit. **K** marks a config-only change.

### What the models measure, and which part of the truth recovery is judged against

- **The models measure media's short-term effect.** Under the smooth
  baseline (point 4), slow movements in sales go to the baseline. The
  brand pathway (awareness built by media, reaching sales months later)
  is one of those, so each channel's ROI estimates its **direct** part.
  Brand attribution to media is v0.11.
- **The split is in the truth.** `truth.json` now has `roi_split`, written
  by the generator from figures already there. It is documentation:
  `weekly.csv` and every other file are byte-identical. Per channel it
  gives direct, brand within the 156 weeks, switch-off (their sum), brand
  after the window and long-term. The brand share of switch-off ROI is:

  | Channel | Brand share |
  |---|---:|
  | TV | 0.49 |
  | Audio | 0.48 |
  | OLV | 0.47 |
  | Influencer | 0.34 |
  | Social | 0.23 |
  | Search | 0 |
  | Display | 0 |

- **Recovery is judged against `roi_direct`.**

#### Criteria-target change (decided 2026-12-09, before any business D refit)

*A criteria-target change, decided by the user.* The first draft raised a
QUESTION: P1 and P2 named the switch-off ROI, but a model with a smooth
baseline measures the short-term effect. The decision:

- **P1 and P2 keep their thresholds.** P1: the 90% intervals for TV and
  social cover the target. P2: at least 5 of the 7 channels' 90% intervals
  cover it.
- **Their primary target becomes each channel's direct ROI**
  (`truth.json` `roi_split.<channel>.direct`). With a smooth baseline the
  models measure media's short-term effect, so the direct part is what
  they can recover.
- **Switch-off ROI is reported alongside as the upper reference.** The
  same coverage checks against `roi_switch_off` are shown, labelled as the
  reference and not as pass or fail.
- **When:** decided after the first (unconverged, unjudged) fits had been
  seen, and before any business D refit. No refit had been judged under
  either target.
- **Recorded in** `fit_plan.json` (`criteria_revisions`, the original
  wording kept), the CHANGELOG (v0.10) and this plan.

This also applies to the "before" record: it is judged against direct,
with switch-off alongside.

### 1. Anomalies: found by a stated rule (C, every engine)

**Rule**, written before its first run, in `scripts/business_d_anomalies.py`:

1. Fit log revenue by least squares on:
   - week fixed effects (anything every region shares that week:
     national media, season, national shocks);
   - a fixed effect and a linear trend per geo;
   - the five controls.

   No media enter it, so regional flights stay in the residual and can't
   hide an anomaly.
2. Scale each geo's residuals by its robust sd (1.4826 × MAD).
3. Flag |z| > 5. Consecutive same-sign weeks in a geo are one event.

The threshold was fixed before the run: a normal residual exceeds it
anywhere in 2,808 geo-weeks with probability about 0.002. The rule was
written knowing the data card describes two anomalies, so its output
lists everything it flags.

**What it finds** (`data/business_d/anomaly_check.json`): 4 geo-weeks in 2
events, and nothing else above |z| 4. The next largest |z| is 3.53.

| Geo | Weeks | z | Residual |
|---|---|---|---|
| Southwestern Ontario | 2024-09-02, -09, -16 | -15.4, -14.4, -14.2 | -42%, -40%, -40% |
| Calgary | 2025-07-07 | +8.05 | +44% |

**Handling:**

- **The low event:** leave those geo-weeks out of the likelihood. They
  stay in the data and in the ROI sums.
  - hb: a geo-week mask on its likelihood (it masks whole weeks today).
  - PyMC-Marketing and Meridian can't mask, so each excluded geo-week gets
    an indicator control, built in memory.
- **The high event:** one indicator control for the geo-week.
- **Where the weeks come from:** each engine reads
  `exclude_geo_weeks` / `event_geo_weeks` in the fit config, filled from
  the rule's output and not from the data card. `weekly.csv` doesn't
  change.
- **Why:** these weeks sit 5-7 residual sds out in every chain of both
  first fits, and a Normal likelihood lets them pull that geo's sigma and
  anything else that moved that week.
- **Effect on the truth comparison:** the truth uses revenue as reported.
  Leaving out 3 of 2,808 geo-weeks changes what the fit learns from, not
  what its ROI sums cover. I expect a negligible effect and will report
  its size.

### 2. One adstock length for every channel (K: keep 13)

- **Rule:** one `l_max` for every channel and every engine: **13 weeks,
  one quarter**, the longest carryover we allow any weekly channel.
  Meridian's `max_lag` is 12, which gives 13 weights.
- **Note:** 13 also equals TV's true number of adstock weights in
  `truth.json`. That is how the first configs chose it. The plan keeps the
  value for the generic reason above and records that it coincides with
  the truth.
- The same quarter sets the smooth baseline's knot spacing (point 4). The
  baseline then moves slower than any carryover the model allows, and the
  two can't stand in for each other.

### 3. Priors

**Media effect size, every engine (C for hb and PyMC-Marketing; Meridian's
default).** Put a prior on each channel's return at reference spend:
Meridian's published default ROI prior, LogNormal(0.2, 0.9) (median 1.2,
90% about 0.3 to 5.3). hb and PyMC-Marketing get it turned into their
effect parameter at the channel's median on-air spend. Meridian uses it
as is.

- **Why:** the data card says media are 5.3% of revenue, and a channel
  returning 10x or more is outside what any analyst would expect.
  PyMC-Marketing's current prior lets one channel exceed a geo's revenue,
  and it produced the media-against-baseline direction above. hb's
  `effect_at_ref ~ HalfNormal(0.25)` ignores each channel's spend share.
- **The same prior for all seven channels**, not search-specific. It
  pulls any very large estimate towards the ROI range, search included.
  Open question 1 asks whether that is acceptable for a channel designed
  to be confounded.

~~**Adstock (K: each engine's default, one prior for every channel).** hb
keeps Beta(2, 2), PyMC-Marketing keeps Beta(1, 3), and Meridian uses its
default.~~ *Superseded 2026-12-09 by point 8A (carryover priors by channel
type), after the Meridian plan fit.*

- The first draft proposed Beta(2, 3) in hb against the TV/OLV swap. With
  Option B the smooth baseline gives the slow component a home, so the
  swap's cause is addressed directly and the adstock prior stays as it
  is. One change, not two.

**Saturation.**

- hb (K): the v0.9 model. The half-saturation `x_half ~ LogNormal(log
  x_ref, 0.7)` at the median on-air spend is the approved v0.9 change. It
  targets the lam-beta ridge (correlation -0.88 to -0.94) by giving the
  data the parameter they fix.
- PyMC-Marketing (C): keeps its logistic lam prior, shared per channel
  (point 5), with the ROI-scaled effect prior in place of `mu ~
  Normal(0, 1)` on log beta.
- Meridian (K): its default Hill curve.

**Display and influencer:** the same priors, no special treatment. The data
card says display's curve is one point (p90/p10 1.08), so its shape and
mROI will be prior-driven. Report them as such.

**Controls, PyMC-Marketing (C).** Standardise the controls (pooled mean
and sd, as hb does) and give each one national coefficient, Normal(0,
0.2) on the standardised scale.

- **Why:** raw distribution ACV (72-94) made a second intercept.
- **National coefficients:** the data card's controls are national
  mechanisms.
- If PyMC-Marketing accepts `gamma_control` with dims `("control",)`
  through `model_spec.model_config` (K), no code change is needed for the
  coefficients; the scaling is a code change either way.

**Intercept, PyMC-Marketing (K).** Normal(0.5, 0.5) per geo on per-geo
max-scaled revenue, where a geo's mean is 0.58-0.67 of its maximum
(weekly.csv). Today's Normal(0, 2) allowed the negative intercepts above.

### 4. Brand health: Option B, a smooth baseline

- **Awareness stays out of every model.** The data card says it is a
  mediator: as a control it would take the brand pathway out of the media
  channels.
- **Every engine gets a baseline that can move slowly**, with knots one
  quarter apart (13 weeks, as in point 2): **13 knots counting both end
  weeks, 12.9 weeks apart** over weeks 0-155 (155 / 12). *Config decision,
  2026-12-09, by the user, before any plan fit: this replaces "12 knots",
  which Meridian 2.2.2 would space 14.1 weeks apart (it places integer
  knots with `linspace` including both end weeks, confirmed in its
  source).*
  - **Why** (from the diagnosis): with only a linear trend (hb) or no time
    effect (PyMC-Marketing), the slow brand stock had no home. In hb one
    video channel took it as near-flat 13-week carryover, TV in one chain
    and OLV in three. Giving it a baseline removes the reason for the
    swap.
  - **The cost:** the brand effect then counts as baseline. That is why
    recovery is judged against the direct part (above).
- **hb (C):** replace the linear trend with a national B-spline on the
  same 13 knot positions as Meridian (11 interior knots plus the two end
  weeks, 12.9 weeks apart; the first draft's "12 interior knots" would
  have been 11.9 weeks apart) whose coefficients follow a random walk, Normal(0, 0.05)
  steps on the scaled outcome. Keep each geo's intercept and linear trend
  around it.
- **PyMC-Marketing (K if it builds):** `time_varying_intercept: true` (an
  HSGP over time with PyMC-Marketing's default priors). First check
  without sampling that it builds with `dims=("geo",)` in 1.5. If it
  doesn't, it needs code and goes back to the reviewer.
- **Meridian (K):** `knots: 13` (12.9 weeks apart). Its knots are this
  baseline, and the positions hb's spline uses. Business C
  showed a national control needs knots below n_time (LEARNINGS, engines).
- **Check after each fit:** each geo's residuals against awareness lagged
  4 weeks, and residual lag-1 autocorrelation. A clear correlation means
  the baseline didn't take the brand stock.

### 5. Pooling

- **hb (K: keep):** `geo_sd ~ HalfNormal(0.2)`, kept in v0.9 because 0.1
  failed criteria fixed in advance.
- **PyMC-Marketing (K):** switch on `model_spec.geo_pooling` (sd 0.2, the
  approved v0.9 feature).
  - Each channel's curve shape is shared, each geo's coefficient is
    pooled, and spend and revenue are scaled per geo.
  - The media parameters drop from 378 free cells to 7 alpha, 7 lam,
    7 + 7 for the pooled coefficient's mean and sd, and 126 non-centred
    geo offsets.
  - **Why:** 18 regions of 0.66-6.2 million people under one national plan
    with regional heavy-ups (data card), and 378 free media parameters
    that never mixed.
- **Meridian (K):** its default hierarchical geo effects.

### 6. Tuning

- **hb (K: keep 4 chains × 500 draws, 1,000 tune, target_accept 0.95):**
  good mixing within each mode and no divergences.
- **PyMC-Marketing (K: tune 500 → 1,000; keep 4 × 500, 0.95, max tree
  depth 10):** step sizes differed 2.5x between chains. The plan doesn't
  raise the tree depth, because 100% at the limit is a geometry problem
  (points 3 and 5).
- **Meridian (K):** the settings of business C's Meridian run (4 chains),
  seed 1.
- **Every engine:** seed 1, `yearly_seasonality` 2 where the engine has
  it. Record the per-chain log-likelihood in each run's STATUS line.

### 7. Meridian (added; fitted off this laptop)

Meridian needs AVX2, so the user fits it on Linux or Colab, as for
business C. The config follows this plan:

| Setting | Value |
|---|---|
| Geos | 18, with populations from `geos.csv` |
| Media | seven spend channels |
| Controls | the five; not awareness |
| Anomalies | 4 indicator controls (3 low, 1 high geo-week), read from `anomaly_check.json` |
| Adstock | `max_lag` 12 (13 weights) |
| ROI prior | default LogNormal(0.2, 0.9) (`media_prior_type` "roi", no custom prior) |
| Baseline | `knots` 13 (12.9 weeks apart; was 12, changed 2026-12-09 before any plan fit) |
| Sampling | as business C: 4 chains, n_prior 500, n_adapt 500, n_burnin 500, n_keep 1,000 |
| Seed | 1 |
| Output | `data/business_d/meridian_fit/` |

**Where it is** (written 2026-12-09, R24):

- **Config:** `data/business_d/configs/meridian.json`, in the shape of
  business C's `meridian_before.json`. JSON has no comments, so the notes
  are here and in `fit_plan.json` `engines_added.meridian`.
- **Input data: a derived CSV, not an in-memory merge.**
  `scripts/business_d_meridian_data.py` writes `meridian_weekly.csv`:
  `weekly.csv` plus each geo's population from `geos.csv`, plus one
  indicator column per flagged geo-week, read from `anomaly_check.json`.
  It drops `awareness` (a mediator), so no config can use it as a control.
  `weekly.csv` doesn't change, and the derived file is only ever
  regenerated: a test fails if it differs from the script's output.
  - This replaces the "built in memory by the exporter" in the first
    draft: the same indicators, with no exporter code change.
- **Fit script:** `scripts/business_d_meridian.py`, modelled on
  `business_c_meridian.py`. It regenerates the CSV, checks it, fits,
  scores recovery and writes `data/business_d/meridian_runs.json`.
  - `--check` runs everything that doesn't need Meridian: the CSV is
    the script's output, every configured column is there, numeric and
    complete, one row per geo-week, positive populations, each indicator
    is 1 in exactly one geo-week. It passes here.
  - **Untested until the cloud run:** Meridian's own loading
    (`CsvDataLoader`), building the model and sampling. Meridian needs
    AVX2, so they can't run on this laptop.

**Baseline speed (R23 condition 2): 13 knots.** *Config decision made by
the user on 2026-12-09, before any plan fit.*

- Meridian 2.2.2 places an integer number of knots with `linspace` over
  the first and last week, both included (the user confirmed this in its
  source). The 12 knots first written here would be 155 / 11 = **14.1
  weeks** apart.
- `knots` 13 gives 155 / 12 = **12.9 weeks**, the one-quarter rule that hb
  and PyMC-Marketing use. hb's spline uses the same 13 positions, and
  PyMC-Marketing's HSGP lengthscale prior is matched to the same spacing.
- `configs/meridian.json` has `knots` 13; `fit_plan.json`
  `config_decisions` records the change. Read the fitted model's knot
  locations on the cloud run as a check.

Its export is checked in this repo like any other: convergence standard,
recovery labelled as above. There is no Meridian "before" fit to record:
it had no first config.

### 8. Plan changes after the Meridian fit (recorded 2026-12-09, before any refit)

*Plan changes made after seeing the Meridian plan fit (Results below),
asked for by the user, recorded before any refit. Each says which problem
it is meant to fix, so the refits show which fixes worked. Business E's plan
(`business_e.md`) makes the same changes.*

| Change | Meant to fix (Meridian result) | Shows it worked if |
|---|---|---|
| A. Carryover priors by channel type | TV/OLV swap: chains split TV alpha 0.98 / 0.19 and OLV 0.17 / 0.60 | ~~chains agree on TV's and OLV's alpha (R-hat on alpha below 1.05) and TV's carryover is longer than OLV's in every chain~~ *replaced 2026-12-09 (R25): met by construction.* The three checks under A, "Checks that can fail" |
| B. Search demand control | search ROI 17–21 in every chain (true direct 1.50) | not expected to: no proxy exists beyond the controls in (see B) |
| B. Audio: what it moves with | audio ROI 2.5–2.8 in every chain (true direct 0.65) | audio's residual correlation with temperature and season falls |
| C. Video view (TV + OLV) | credit traded between TV and OLV | the combined figure is stable across chains even if the split isn't |

**A. Carryover priors by channel type (C, every engine).**

- **Source:** Robyn's reference manual (3.12) theta ranges by media type,
  TV 0.3–0.8, OOH / print / radio 0.1–0.4, digital 0–0.3. These are **its
  documented hyperparameter search bounds (a rule of thumb for where its
  optimiser looks), not empirical evidence.** Set before any refit, never
  from `truth.json`. *Disclosure:* the data card's search decay (alpha
  0.10) was seen while writing this; the priors follow the rule
  regardless.
- **Prior:** a Beta with 5th and 95th percentiles at the bounds (Claude's
  choice of shape): TV Beta(5.42, 4.31), median 0.56; audio (radio)
  Beta(4.78, 15.56), median 0.23; OLV, search, social, display and
  influencer (digital) Beta(1, 8.40), 95% at 0.3, median 0.08.
- **Mapping theta to each engine** (`rapid_mmm.carryover.from_robyn_theta`,
  `tests/test_carryover.py`): every engine decays geometrically, so theta
  is Meridian's `alpha_m` (alpha^l over max_lag + 1 = 13 weights,
  normalised), PyMC-Marketing's `alpha` (alpha^l over l_max = 13 weights,
  `normalize=True`, checked on a unit impulse) and hb's `alpha` (13
  weights, normalised). The engines keep the first 13 lags of Robyn's
  infinite decay and divide by their sum; that drops theta^13 of the
  carryover (5.5% at TV's upper bound 0.8). The test failed once with
  Meridian's count set to max_lag.
- **Code:** a per-channel `model_spec.adstock_prior` read by each engine.
- *Risk:* this puts the prior on the answer the swap is about (TV longer
  than OLV). If the refit's chains agree only because the prior decides,
  the prior-posterior shift will show it; report it per channel.
- **Expected consequence, written before the refit (R25).** The rule puts
  OLV under "digital", 95% below 0.3. The reviewer read `truth.json`'s
  adstock to check this and reports OLV's true carryover is well above
  that range; the prior is **not** moved towards it (ground rule 1). So
  OLV's carryover will come out too short: its effect is forced into the
  spend weeks, and any long-lag OLV effect goes to TV, the baseline or
  nowhere. OLV's and TV's ROI may move for that reason, not because the
  swap was resolved. In `fit_plan.json` `expectations_not_criteria`: "OLV
  carryover prior-bound short; OLV direct ROI may miss coverage for that
  reason."
- **Checks that can fail (R25), replacing the first draft's test:**
  1. **The prior pins OLV:** OLV's posterior alpha 95th percentile within
     0.05 of the prior's (0.30), or a small prior-to-posterior shift on
     TV's and OLV's alpha (from the prior-vs-posterior table, R26 c4).
     If so, report the carryover as "prior-decided".
  2. **Likelihood:** per-chain log-likelihood against the unconstrained
     modes of the earlier fits (hb 3,832–3,843; Meridian's per-chain
     values). Clearly worse means the prior traded fit for agreement.
  3. **The video view (C):** TV + OLV combined direct ROI against the
     earlier fits' combined figure (computed the same way from their
     saved draws). A large move means the prior changed the answer, not
     just the split.

**B. A demand control for search, and audio's co-movement (K).**

- **Search.** Business D has no query, organic or category-demand column;
  awareness is excluded (a mediator). The data card says search spend
  follows baseline demand (season, holidays, promotions, temperature)
  and awareness. Within region, temperature explains 43% of search spend,
  all five controls 55%, controls plus two seasonal modes 57%, awareness
  4%. **The best non-awareness proxy is that demand set, and it is already
  in** (the controls, plus the smooth baseline of point 4). So no new
  column; the limitation stays, search's over-credit stays an expectation,
  and the fix that would work is an experiment (a search go-dark), not a
  control. Business E has organic search and a search experiment; it tests
  this properly.
- **Audio.** Within region it moves with revenue 0.45, temperature 0.43
  and search 0.42 (national: revenue 0.51, search 0.48): it is flighted in
  the warm, high-demand season. Its controls are temperature (in) and the
  smooth baseline (point 4). Check after each refit: audio's residual
  correlation with temperature and with the baseline.

**C. A "video" view: TV + OLV reported alongside the split (C).**

- Direct: per draw, TV's plus OLV's own contributions over their combined
  spend (contributions are additive). Switch-off: both off together from
  the engine's model, never the sum of the two (exporter code). Truth:
  both off together in the generator, not in `truth.json` yet; written
  there before the refit (documentation only, as `roi_split` was).
- Reported next to TV and OLV, never instead; the models keep them
  separate. P1 stays about TV.

### 9. R23's reporting conditions (added 2026-12-09 for R26, before any refit)

- **c1, l_max note.** Next to TV's recovery in every results table:
  "l_max equals the generator's TV lag count; chosen first from the
  truth, kept on a generic rule (one quarter)". No l_max sensitivity
  refit.
- **c3, implied ROI prior per channel.** The prior predictive gate (gate
  3) also reports, for hb and PyMC-Marketing, each channel's ROI implied by
  the converted effect prior at its median on-air spend (through the
  curve, from prior draws), against LogNormal(0.2, 0.9): its median and
  90% interval beside the target's (1.22; 0.28–5.4). Reported, not a gate.
  Code: `rapid_mmm.priors.prior_check`.
- **c4, prior vs posterior per channel.** Each results table shows, per
  channel, the prior's and the posterior's ROI (median, 90%) and adstock
  alpha, and the posterior's shift. Display, influencer, search (Q1) and,
  after R25, OLV's carryover are expected to be prior-driven and labelled
  so when the shift is small. Code: the same module, fed with the
  posterior draws.
- **c5, expectation under the revised target.** With a 13-week adstock and
  a quarter-knot baseline, the part of the brand effect that arrives
  within about 13 weeks of spend may stay with media. So brand channels
  (TV, OLV, social, audio, influencer) may sit **above** `roi_direct` and
  miss P1/P2 coverage on that side. Recorded in `fit_plan.json`
  `expectations_not_criteria` before the refit.

### 10. The plan's code (built 2026-12-09, before any refit; nothing fitted)

Each change has tests in `tests/test_plan_changes.py`, and each test was
made to fail once by breaking the code it covers (STATUS.md lists the
mutations). The plan refits use new configs, so the first fits' configs
stay as they were: `configs/hb_plan.json`, `configs/pymc_plan.json`,
`configs/meridian_plan.json`.

| Change | Code | Config | Notes |
|---|---|---|---|
| Anomalies (point 1) | `export_common.anomaly_geo_weeks`; hb `obs_mask` and `event` term; `pymc_export.add_geo_week_indicators` | `exclude_geo_weeks`, `event_geo_weeks` (from `anomaly_check.json`) | Meridian keeps its derived CSV's indicators |
| ROI-scaled effect prior (point 3) | `priors.hb_effect_prior_mu` (exact at reference spend); `pymc_export.roi_beta_prior` | `model_spec.effect_prior: "roi"` | PyMC-Marketing's conversion goes through lam's prior median, so its implied ROI is approximate: median 5–15% below 1.22 on business D (gate report, R23 c3) |
| Control scaling, PyMC-Marketing (point 3) | `pymc_export.control_scaling`, national `gamma_control` Normal(0, 0.2) | `model_spec.control_scaling: "standardise"` | training rows only (a test perturbs held-out controls) |
| Intercept prior, PyMC-Marketing (point 3) | `model_config["intercept"]` Normal(0.5, 0.5) per geo | `model_spec.intercept_prior: {"mu": 0.5, "sigma": 0.5}` | added 2026-12-09; the prior on `intercept_baseline` under the time-varying intercept; needs geo pooling |
| Smooth baseline, hb (point 4) | `hb_export.spline_basis`, `spline_step` random walk | `model_spec.baseline: {"type": "spline", "knots": 13, "step_sd": 0.05}` | 15 cubic basis functions on Meridian's 13 knot positions |
| Prior predictive gate (gate 3, R23 c3) | `priors.hb_prior_check`, `pymc_export.pymc_prior_check_for`, `priors.enforce` | `prior_gate: true` | checked against PyMC-Marketing's own prior draws |
| Prior vs posterior (R23 c4) | `priors.prior_vs_posterior`, `views.posterior_roi_draws` | — | used in the report |
| Carryover priors (point 8A) | `priors.adstock_prior`; hb, PyMC-Marketing, `meridian_export.meridian_alpha_prior` | `model_spec.adstock_prior` | Meridian's part runs off this laptop: only its channel ordering is tested here. Fixed 2026-12-09 after the cloud run: alpha_m is built with Meridian's backend and float64 (it was float32 and rejected); `tests/test_meridian_plan.py` (`-m meridian`) checks dtype and per-channel means |
| Video view (point 8C) | `views.combined_view` / `write_views`, `python -m rapid_mmm.views EXPORT --view video=tv+olv` | — | truth: `truth.json` `views.video` |

**Prior check on business D (no sampling):**

| | Media share of revenue, 90% | Gate |
|---|---|---|
| hb, v0.9 prior (HalfNormal(0.25) at reference) | 49%–146% | fails |
| hb, ROI-scaled prior | 4%–19% | passes |
| PyMC-Marketing, default Normal(0, 1) on log beta, pooled | 308%–1,568% | fails |
| PyMC-Marketing, ROI-scaled prior | 4%–18% | passes |

**Video view on the earlier fits** (R25 check 3's reference; direct ROI,
posterior median and 90%):

| Fit | TV | OLV | Video (TV + OLV) |
|---|---|---|---|
| hb_before | 0.44 | 4.37 | 1.64 (1.11–2.09) |
| hb_fit (first fit) | 0.47 | 3.72 | 1.59 (1.05–2.04) |
| pymc_before (FAIL, not judged) | 0.56 | 1.79 | 0.94 (0.77–1.19) |
| meridian_fit (FAIL, chains pooled) | 0.53 | 0.79 | 0.86 (0.38–1.52) |
| Truth (`views.video`) | 0.80 | 0.70 | 0.77 direct, 1.49 switch-off |

In business D the brand pathway is linear in media, so the video
switch-off equals TV's and OLV's switch-off outcomes summed (tested). In
business E it doesn't (log units).

**PyMC-Marketing's baseline lengthscale (R23 c2), built 2026-12-09.**
`model_spec.intercept_lengthscale` (needs `time_varying_intercept: true`)
sets the HSGP lengthscale prior of the time-varying intercept, in weeks
(the time index steps one week per date), through
`intercept_tvp_config`. `configs/pymc_plan.json` uses
InverseGamma(mu 27.17, sigma 13.59) (`priors.INTERCEPT_LENGTHSCALE`): 5% at
12.9 weeks (hb's and Meridian's knot spacing), median 24, 95% at 52.
PyMC-Marketing's default here is InverseGamma(mu 5, sigma 10): 90% within
1.2–13.7 weeks, finer than the knots. The 12.9-week lower end follows from
the plan; the 52-week upper end was Claude's choice, approved by Youssef
on 2026-12-09 before any fit used it. A
test checks the quantiles and that the built model's lengthscale draws
match the configured prior (it fails when the option isn't applied).

### 11. Proposed after the Meridian plan refit (2026-12-09, before any refit; not built)

*Proposals for the reviewer, written after seeing the Meridian plan refit
(Results below): its media agree across chains, its baseline (`mu_t`)
doesn't. Nothing here is built or applied. Business E's plan point 8 makes
proposal A for business E.*

| Proposal | Meant to fix | Shows it worked if |
|---|---|---|
| ~~A. Yearly Fourier terms, the same in every engine, with a baseline too coarse to carry the year~~ *Not adopted 2026-12-09 (Youssef): the knots stay at 13; what the flighted channels absorb is diagnosed first (business E plan point 8).* | search and audio, flighted in the warm, high-demand season, taking seasonal demand (search 18.0, audio 2.50 against true direct 1.50 and 0.65) | R-hat on `mu_t` and the seasonal terms 1.05 or below; search's and audio's spend correlate less with the model's residuals than with the plan refit's |
| ~~B. Distribution relative to the other regions~~ *Superseded 2026-12-09 by C: the saved model shows distribution's coefficient agreeing across chains.* | the baseline split: R-hat 8.1 on `mu_t` | R-hat on `mu_t` 1.05 or below, and the chains agree on distribution's coefficient |
| C. Mask the anomaly weeks instead of indicator controls; longer warm-up; R-hat on identified quantities (decided; built) | the baseline split: the indicators act as extra intercepts per region, and `mu_t` shifts against them | R-hat on `mu_t` 1.05 or below |

**A. Yearly Fourier terms (K = 2, every engine).** *Not adopted
2026-12-09 (Youssef): the knots stay at 13, and no Fourier terms are added
to Meridian. Business E's plan point 8 diagnoses what TV absorbs instead.
The measurements below stand.*

- **Terms:** sine and cosine of 2πk·(day of year / 365.25) for k = 1, 2,
  four columns, as hb builds them now (`hb_export.prepare`).
  - hb and PyMC-Marketing already carry `yearly_seasonality: 2`.
  - Meridian has none: the four columns would be added to its data as
    national controls.
  - Before any refit, a test checks that PyMC-Marketing's terms are the
    same basis.
- **The problem it runs into:** the 13-knot baseline (point 4) already
  reproduces the yearly cycle. A 13-knot piecewise-linear basis fits
  sin1, cos1, sin2 and cos2 with R² 0.99, 0.99, 0.16 and 0.97 (business
  D's 156 weeks; business E's are the same). So the hb and PyMC-Marketing
  plan configs give the year to two near-collinear terms. Adding Fourier
  terms to Meridian beside 13 knots would do the same there, where `mu_t`
  has already failed to converge.
- **Proposal:** Fourier K = 2 in every engine, with the baseline widened
  to 4 knots, 51.7 weeks apart. That baseline fits the four terms with R²
  0.12, 0.00, 0.03 and 0.00, so the year belongs to the Fourier terms and
  the baseline keeps only movement slower than a year.

  | Knots (spacing) | 13 (12.9 wk) | 9 (19.4) | 7 (25.8) | 5 (38.8) | 4 (51.7) |
  |---|---|---|---|---|---|
  | Baseline's R² on sin1 / cos1 / sin2 / cos2 | .99 / .99 / .16 / .97 | .91 / .89 / .15 / .01 | .26 / .98 / .06 / .00 | .28 / .01 / .04 / .01 | .12 / .00 / .03 / .00 |

  This reverses point 4's 12.9-week spacing, a decided plan change (R23),
  so it is the reviewer's call. In the same change:
  - Meridian `knots: 4`;
  - hb's spline on the same 4 positions;
  - PyMC-Marketing's lengthscale prior moved from 5% at 12.9 weeks to 5%
    at 51.7.

  The alternative that keeps 13 knots is no Fourier terms anywhere,
  leaving the year to the baseline. But then the aim (separate seasonal
  demand from flighted media) isn't met.
- **Aim, stated before any refit:** search and audio. Expectation, not a
  criterion: their ROIs fall if they took seasonal demand. Search's
  over-credit is mostly demand the controls can't see (point 8B), so a
  large fall isn't expected.

**B. The baseline split: how much distribution and price vary, and a fix.**
*Superseded 2026-12-09 by C: the hypothesis was wrong. In the saved model
distribution's coefficient agrees across chains (0.25–0.29). The
measurements below stand; the fix isn't proposed.*

Measured on `meridian_weekly.csv` (18 regions × 156 weeks), within each
region:

| | Within-region sd | Common to all regions (share of within-region variance) | National part fitted by the 13-knot baseline (R²) | Smooth (13-week mean) share |
|---|---|---|---|---|
| `distribution_acv` | 2.6 points (mean 80.6) | 0.50 | 0.99 | 0.95 |
| `price` | 0.18 (5.7% of 3.15) | 0.53 | 0.72 | 0.39 |

- **Distribution is almost all slow movement.** Half of it is a national
  rise (77.6 to 82.9 points over the three years) that the national
  baseline reproduces exactly (R² 0.99, and still 0.95 with 4 knots, 0.90
  with a straight line). The other half is regional, mostly a Quebec step
  of about 8 points in the second half of 2024 (Quebec 88.8–90.8 against
  80.4–80.7 elsewhere).
  - So nothing in the data says whether the national rise is
    distribution's effect or the baseline's. That fits R-hat 8.1 on
    `mu_t` while every chain agrees on media.
  - This is a hypothesis: the per-chain distribution coefficient and
    `mu_t` in the saved model (off this laptop) would confirm it.
- **Price moves week to week** (39% smooth). Its weekly variation
  identifies its coefficient. Its national rise (2.92 to 3.28) is partly
  baseline-like (R² 0.72), less than distribution's.
- **Proposed fix (K, every engine):** replace `distribution_acv` with
  distribution relative to the other regions: each region-week minus that
  week's mean across the 18 regions.
  - The baseline then takes the national rise.
  - Distribution keeps the regional variation that identifies it, the
    Quebec step included.
  - Price stays as it is. Its relative form is a sensitivity only if the
    refit's chains still split on it.
- **Rejected:**
  - Dropping distribution: the Quebec step would go to media or the
    residuals.
  - Fewer knots alone: the national distribution trend stays
    baseline-like at every spacing.

**C. The baseline split: the indicator controls, a mask instead (decided
2026-12-09, Youssef; built, to be fitted off this laptop).**

- **What the saved model shows** (the user's read, off this laptop; not in
  the export):
  - Distribution's coefficient agrees across chains (0.25–0.29), so B's
    hypothesis was wrong.
  - The chains differ by a level shift. `mu_t`'s level is −1.16, −0.75,
    −1.20 and −1.03 by chain, while `mu_t` + mean `tau_g` is −0.80 to
    −0.87 in every chain. Media R-hat is 1.01–1.07 (TV 1.10); the
    combined regional baseline still reaches R-hat 2.0.
  - **The cause is the four anomaly indicator controls.** Meridian
    standardises each control column, so a 0/1 indicator for one
    region-week becomes a near-constant offset in every other region-week.
    With a coefficient per region (`gamma_gc`), each acts as an extra
    intercept. The chains disagree on them (Calgary's −2.6 to +0.6), and
    `mu_t` shifts to compensate: in the baseline region (`on_toronto`) the
    indicators move the level by up to 0.1 between chains.
- **Changes, one at a time** (`configs/meridian_plan_11c.json`; the plan
  refit's own config is unchanged, so its run record still matches):
  1. **Mask, not indicators:** the four indicator columns are dropped. The
     anomaly rule's four region-weeks (`anomaly_check.json`: Calgary
     2025-07-07, Southwest 2024-09-02/09/16) leave the likelihood through
     `exclude_geo_weeks`, which Meridian 2.2.2 takes as a per-geo holdout
     (`GeoHoldoutSpec`). That matches hb's and PyMC-Marketing's masking.
     - One difference: they give the one high week (Calgary) its own
       indicator, while Meridian masks it too.
     - Meridian's KPI scaling still includes masked weeks (the holdout
       leak). For 4 of 2,808 region-weeks this is negligible.
  2. **Longer warm-up:** `n_adapt` and `n_burnin` 1,000 (from 500).
  3. **Health reporting:** `health.identified_r_hat` gives split R-hat on
     ROI (`roi_m`) and on each region's baseline (`mu_t` + `tau_g`) beside
     the raw parameters. The verdict stays on the raw parameters.
- **Held: a tighter offsets' prior.** Meridian 2.2.2 takes it as
  `tau_g_excl_baseline` (one region's offset is fixed at 0), default
  Normal(0, 5), read from its `prior_distribution.py` at the v2.2.2 tag;
  there is no `tau_g` argument. It is proposed again only if the masked
  refit still shows the level shift.
- **Shows it worked if:** R-hat on `mu_t` is 1.05 or below, or the
  identified R-hat is 1.05 or below while the raw R-hat isn't (then the
  remaining shift is a level trade-off, and the held prior comes back).
- **Knowledge base:** `indicator-controls-become-region-intercepts` (the
  cause) and `baseline-level-tradeoff` (the symptom).

## Refit order

1. **The "before" record:** hb, then PyMC-Marketing, each once with the
   **old configs unchanged** (`data/business_d/configs/`) on the v0.9.0
   engines.
   - This separates the engine version from the plan: v0.9's hb has the
     half-saturation model, and hb has the alpha-underflow fix.
   - Saved as business D's "before" exports, judged by the convergence
     standard, with recovery reported and not judged if they fail.
   - **Folders (R24):** configs `configs/hb_before.json` and
     `configs/pymc_before.json`, byte-identical copies of `hb.json` and
     `pymc.json` (the output folder is `--out`, not a config field);
     exports in `data/business_d/hb_before/` and
     `data/business_d/pymc_before/`. Last night's `hb_fit/` and
     `pymc_fit/` stay as they are.
   - About 25 minutes for hb and 1 hour for PyMC-Marketing.
2. **The plan refit:** hb, then PyMC-Marketing, with this plan (after its
   code changes and their tests). Meridian runs off the laptop whenever
   the user has a slot.
3. **Report:** for each fit, convergence; then P1/P2 against `roi_direct`
   (primary); the same checks against `roi_switch_off` (upper reference);
   and the planned-window lifts.

## Gates before and after the refit

1. **Preconditions:** the reviewer's check (fix-ci is already in this
   worktree).
2. **Code changes** (anomaly handling, the ROI-scaled effect prior,
   PyMC-Marketing control scaling, hb's smooth baseline, Meridian
   indicators): each with a test that fails once, and the default suite
   green.
3. **Prior predictive check, before each plan refit:** media's share of
   revenue under the priors has a 90% interval inside roughly 1% to 30%.
   This is fixed here and not adjusted after seeing the check; a failure
   goes back to the reviewer.
4. **Convergence:** the one standard (R-hat 1.01 / 1.05, divergences 0 /
   1%, ESS 400 / 100). A failing fit's recovery is reported and not
   judged.
5. **Pass criteria:** P1 and P2 with unchanged thresholds, against direct
   ROI, with switch-off alongside (see "Criteria-target change").
6. **Fallback if a plan refit fails:** no retuning. Propose a simpler
   design for approval. The obvious candidate is merging TV and OLV into
   one video channel, but P1 is about TV, so that is a criteria question.

## Results

Recorded as they come in; the plan above is unchanged by them.

### Three engines on the same plan: they disagree on TV (R29, read first)

Every summary of business D leads with this table, not with Meridian's
pass. Recovery is judged against direct ROI.

| | Health | TV carryover | TV ROI (90%) | vs direct 0.80 | Covers direct | P1 / P2 |
|---|---|---|---|---|---|---|
| hb_plan | REVIEW, judged | 0.35 | 0.45 (0.31–0.63) | below | 4 of 7 | not met / not met |
| pymc_plan | REVIEW, judged | 0.35 | 0.43 (0.28–0.60) | below | 4 of 7 | not met / not met |
| Meridian 11C | REVIEW, judged | 0.93 | 1.23 (0.70–1.72) | covers | 5 of 7 | met / met |

- **P1/P2 are met by one engine of three.** hb and PyMC-Marketing agree
  with each other and both miss TV low.
- **Meridian 11C is a third fit** (see its section below and R30). hb and
  PyMC-Marketing got one plan fit each.
- **Every engine** puts search (15–18 against 1.50) and audio (1.8–2.6
  against 0.65) far above the truth.

### hb and PyMC-Marketing plan fits (laptop, 2026-12-10)

Configs `configs/hb_plan.json` and `configs/pymc_plan.json`, unchanged
after the plan; one fit each, threads pinned. Exports in
`data/business_d/hb_plan/` and `pymc_plan/`, each with `recovery.json`
and `chains_summary.json`.

- **Convergence:**
  - hb: REVIEW, judged. R-hat 1.016 (intercept), min bulk ESS 371, no
    divergences.
  - PyMC-Marketing: REVIEW, judged. R-hat 1.020
    (`intercept_latent_process_raw_ls`), no divergences.
  - The chains agree on every channel's carryover and ROI in both, and
    `split_chains` is silent. hb's TV/OLV swap is gone.
- **c1, l_max note** (next to TV): l_max equals the generator's TV lag
  count; it was chosen first from the truth, and kept on a generic rule (one
  quarter). No l_max sensitivity was run.
- **Recovery against direct ROI** (90%):

  | Channel | hb_plan | pymc_plan | True direct | True switch-off |
  |---|---|---|---|---|
  | TV | 0.45 (0.31–0.63) | 0.43 (0.28–0.60) | 0.80 | 1.57 |
  | OLV | 0.58 (0.20–1.10) | 0.63 (0.22–1.18) | 0.70 | 1.32 |
  | Social | 0.72 (0.22–1.51) | 1.42 (0.41–2.84) | 1.40 | 1.81 |
  | Display | 1.21 (0.26–2.71) | 1.36 (0.23–5.21) | 0.45 | 0.45 |
  | Influencer | 0.67 (0.20–1.24) | 0.79 (0.23–1.60) | 1.10 | 1.68 |
  | Audio | 1.92 (1.31–2.80) | 1.84 (1.19–2.58) | 0.65 | 1.24 |
  | Search | 17.03 (14.37–19.60) | 15.03 (12.54–17.75) | 1.50 | 1.50 |

  - Both cover display, influencer, OLV and social: 4 of 7.
  - P1 isn't met: TV is missed low.
  - P2 isn't met: 4 is fewer than 5.
- **c4, carryover prior against posterior** (alpha, 5th / median / 95th
  percentile):

  | | Prior | hb_plan | pymc_plan |
  |---|---|---|---|
  | TV | Beta(5.42, 4.31): 0.30 / 0.56 / 0.80 | 0.15 / 0.31 / 0.44 | 0.21 / 0.34 / 0.50 |
  | OLV | Beta(1, 8.4): 0.01 / 0.08 / 0.30 | 0.01 / 0.08 / 0.30 | 0.01 / 0.10 / 0.31 |

### R25's checks for every plan fit (R31)

**Check 1, does the prior pin the carryover?**
- **OLV is prior-decided in hb and PyMC-Marketing.** Its posterior equals
  the prior: 95th percentile 0.30 and 0.31, against the rule's 0.30 ±
  0.05. hb's three quantiles match the prior's to two decimals. In
  Meridian 11C, OLV is not pinned (its 95th percentile is 0.19).
- **TV sits at its prior's lower edge in hb and PyMC-Marketing.** The
  posterior median (0.31 and 0.34) is at the prior's 5th percentile
  (0.30). The data pull TV's carryover shorter than the prior allows, and
  the prior holds it up, so TV's carryover there is bounded by the prior,
  not decided by the data. In Meridian, TV (0.93) is above the prior's 95th
  percentile: decided by the data.
- **So the engines' TV split rests on carryover**, which the prior binds
  in two engines and the data decide in the third.

**Check 2, likelihood.** hb's per-chain log-likelihood is 4,010–4,013. The
earlier fits' 3,832–3,843 came from a different baseline model, so the two
aren't comparable and no conclusion is drawn. PyMC-Marketing's are
log-probabilities (means 42–54, sd about 50). Meridian 2.2.2's saved models
carry none.

**Check 3, the video view:** TV + OLV combined ROI, from each export's
draws, spend-weighted. The true combined direct ROI is 0.77; switch-off is
1.49.

| Fit | TV + OLV ROI (90%) | Covers direct 0.77 |
|---|---|---|
| hb_before | 1.64 (1.11–2.09) | no |
| hb_plan | 0.48 (0.37–0.64) | no |
| pymc_before | 0.94 (0.77–1.19) | yes |
| pymc_plan | 0.49 (0.37–0.65) | no |
| meridian_fit | 0.86 (0.38–1.52) | yes |
| meridian_plan | 1.07 (0.72–1.55) | yes |
| Meridian 11C | 1.05 (0.74–1.41) | yes |

**How R29 reads, given these checks:**
- **The engines disagree on the video total, not only on its split.** hb
  and PyMC-Marketing's plan fits put it at 0.48–0.49, and Meridian at 1.05.
  Their intervals don't overlap.
- **The plan's priors moved hb's and PyMC-Marketing's total down** (hb
  1.64 → 0.48, PyMC 0.94 → 0.49). By check 3's rule, a large move means
  the prior changed the answer, not just the split.
- **Likely cause** (not tested): with OLV's carryover held short and TV's
  bounded by its prior's lower edge, carryover-driven video effect goes to
  the baseline.
- **This is a model limitation under these priors at this noise.** It is
  reported, not tuned away (ground rule 4).

### The "before" record (refit order 1)

| | hb_before | pymc_before |
|---|---|---|
| Convergence standard | REVIEW (R-hat 1.017, 10 divergences = 0.5%, min ESS 319): judged | FAIL (R-hat 3.60 on `adstock_alpha`): not judged |
| Covers direct ROI | 3 of 7 (display, influencer, social) | 0 of 7 |
| P1 / P2 against direct | not met / not met | not met / not met (reported, not judged) |

### Meridian first fit (point 7; fitted off this laptop)

13 knots (12.9 weeks apart), `max_lag` 12 (13 weights), default ROI
prior, anomaly indicators; 4 chains × 1,000 kept draws, 40 minutes.
Exports in `data/business_d/meridian_fit/` (`model.binpb` kept off the
repo).

- **Convergence standard: FAIL, not judged.** R-hat 42 on `alpha_m`
  (above 1.05) and 1.1% of transitions divergent (above 1%).
- **The chains split the same way as hb's TV/OLV swap** (per-chain
  figures from the user's read of the saved model; the exports pool the
  chains):

  | | Chains 0-1 | Chains 2-3 |
  |---|---|---|
  | TV adstock alpha | 0.98 | 0.19 |
  | TV ROI | 1.5 | 0.4 |
  | OLV adstock alpha | 0.17 | 0.60 |

- **Search and audio are biased, not mixing:** search ROI 17-21 and
  audio 2.5-2.8 in every chain, against true direct 1.50 and 0.65.
- **Recovery, reported and not judged:** the pooled intervals cover
  direct ROI for 5 of 7 (display, influencer, OLV, social, TV); this
  comes from pooling two modes, so it says nothing about recovery.
  Pooled TV ROI 0.95 (0.31-1.85), against true direct 0.80.
- A TV/OLV swap appearing in a second engine with its own adstock and
  baseline (Meridian's spline) suggests it comes from the data, not from
  hb. Whether PyMC-Marketing shows it too is checked when its plan refit
  runs (per-chain TV and OLV carryover for hb and PyMC-Marketing).

### Meridian plan refit (point 8's changes; fitted off this laptop)

Config `configs/meridian_plan.json`: carryover priors by channel type (8A),
13 knots, the ROI prior, anomaly indicators. 4 chains × 1,000 kept draws,
seed 1, the float64 carryover-prior fix (`meridian_export.build_model`).
Exports in `data/business_d/meridian_plan/` with `recovery.json`, and the
run record in `runs/`. The run record's config hash matches the committed
config, and its data fingerprint matches `meridian_weekly.csv`.

- **Convergence standard: FAIL, not judged.** R-hat 8.14 on `mu_t` (the
  baseline's time effects). 14 of 4,000 transitions are divergent (0.35%,
  review band).
- **The media agree across chains; the baseline doesn't.** Per-chain
  figures are from the user's read of the saved model; the export pools
  the chains:
  - TV carryover 0.93–0.94;
  - TV ROI 1.13–1.35;
  - OLV ROI 0.71–0.83;
  - search about 18, audio about 2.5.

  The TV/OLV swap of the first fit is gone. The non-convergence moved to
  `mu_t`. Plan point 11C gives the cause read from the saved model (a
  level trade-off between `mu_t` and `tau_g`) and the proposals.
- **Point 8A's checks:**
  1. *Does the prior pin OLV?* No. OLV's carryover 95th percentile is
     0.19, not within 0.05 of the prior's 0.30. The data push it shorter
     still: mean 0.06, the expected prior-bound-short outcome. TV's
     carryover is 0.935 (0.88–0.97), above the prior's 95th percentile
     (0.80; median 0.56), so the data decide TV's long carryover, not the
     prior.
  2. *Likelihood:* per-chain log-likelihood isn't in this export; it
     needs the saved model (off this laptop).
  3. *Video view:* not computed yet.
- **8B, search and audio:** unchanged, as expected for search. Search is
  18.0 (13.8–21.6) against true direct 1.50; audio is 2.50 (1.93–3.44)
  against 0.65.
- **Recovery, reported and not judged** (fit failed health; pooled
  chains):

  | | ROI (90%) | True direct | True switch-off | Covers direct |
  |---|---|---|---|---|
  | TV | 1.23 (0.72–1.92) | 0.80 | 1.57 | yes |
  | OLV | 0.76 (0.34–1.24) | 0.70 | 1.32 | yes |
  | Search | 17.99 (13.75–21.61) | 1.50 | 1.50 | no |
  | Social | 0.78 (0.18–1.89) | 1.40 | 1.81 | yes |
  | Display | 1.34 (0.22–4.25) | 0.45 | 0.45 | yes |
  | Audio | 2.50 (1.93–3.44) | 0.65 | 1.24 | no |
  | Influencer | 0.63 (0.19–1.24) | 1.10 | 1.68 | yes |

  5 of 7 cover direct ROI, TV and social among them. P1 and P2 would be
  met, but they aren't judged on a failed fit. Unlike the first fit,
  this isn't two pooled modes: the media agree across chains.

### Meridian masked refit (point 11C; fitted off this laptop, 2026-12-10)

**This is Meridian's third fit on business D, and the first that
converged (R30).**
- **The sequence:** meridian_fit (FAIL, the TV/OLV swap) → meridian_plan
  (FAIL, R-hat 8.1 on `mu_t`) → 11C.
- **11C is a tuned refit after a failure.** Its changes (masking instead
  of indicator controls, warm-up 1,000 + 1,000) were chosen after seeing
  meridian_plan fail. Youssef approved them before 11C ran.
- **Ground rules 3 ("each fit runs once") and 4 ("if a plan refit fails,
  don't tune it") were relaxed for it by that decision.**
- **hb and PyMC-Marketing got no second attempt.** Their plan fits
  converged, so the rule for a second attempt never came up. The table at
  the top of Results compares one plan fit each with Meridian's third.

`configs/meridian_plan_11c.json`: the anomaly weeks masked, no indicator
controls, warm-up 1,000 + 1,000, no `tau_g` prior. Exports are in
`data/business_d/meridian_plan_11c/`.

- **Convergence: REVIEW, judged.**
  - Raw R-hat 1.025 (`knot_values`), down from 8.1 on `mu_t`.
  - 16 divergent of 4,000 draws (0.4%).
  - Identified R-hat 1.006 on ROI and 1.015 on `mu_t` + `tau_g`.
  - So the level shift is gone without the held prior.
- **Health, re-graded without refitting.** The export first graded the
  fit "Not reliable": Meridian's holdout carries the masked weeks, so the
  four anomaly weeks were scored as a test set (R² −2.19, MAPE 66%).
  Masked weeks are now scored nowhere. Fit on the fitted weeks: national
  R² 0.977, MAPE 2.3%. The export records the re-grade in `health.regraded`
  (date, reason, "no refit", original verdict "Not reliable"), written by
  `meridian_export.regrade_export`.
- **Recovery against direct ROI: P1 and P2 are met.**

  | Channel | ROI | 90% | Direct | Covered |
  |---|---|---|---|---|
  | TV | 1.23 | 0.70–1.72 | 0.80 | yes |
  | Social | 0.70 | 0.17–1.46 | 1.40 | yes |
  | OLV | 0.77 | 0.36–1.30 | 0.70 | yes |
  | Display | 1.31 | 0.23–3.29 | 0.45 | yes |
  | Influencer | 0.66 | 0.21–1.30 | 1.10 | yes |
  | Audio | 2.56 | 1.90–3.22 | 0.65 | no |
  | Search | 18.12 | 13.83–21.86 | 1.50 | no |

  - Against switch-off ROI (the reference): display and TV are covered.
  - Search and audio stay biased upwards, as in every engine.
- **Per-chain block:** carryover and ROI per chain. It has no log-density:
  Meridian 2.2.2's saved models carry no `target_log_prob`.

## Open questions for the reviewer

1. Is the ROI-scaled effect prior acceptable, given that it pulls search
   for a reason that isn't search-specific?
2. ~~P1/P2 against switch-off, or the same checks against direct?~~
   Decided 2026-12-09 by the user: direct is the primary target,
   switch-off the upper reference (see "Criteria-target change").
3. Should the anomaly indicators also be offered to users generally (the
   rule could become a data check in the server), or stay a fit-config
   option?
4. hb's smooth baseline: a national spline with per-geo trends (as
   proposed), or per-geo splines (more freedom, slower)?
5. ~~Point 11A: yearly Fourier terms with a 4-knot baseline, reversing the
   12.9-week spacing, or keep 13 knots and no Fourier terms?~~ Decided
   2026-12-09 (Youssef): the knots stay at 13; diagnose first.
6. ~~Point 11B: distribution relative to the other regions in every engine?~~
   Superseded 2026-12-09 by point 11C (the hypothesis was wrong).
7. ~~Point 11C: longer warm-up, `tau_g` Normal(0, 1), and R-hat on
   identified quantities reported beside the raw parameters?~~ Decided
   2026-12-09 (Youssef): mask the anomaly weeks instead of indicators,
   warm-up 1,000 + 1,000, identified R-hat in health; `tau_g` prior held.
