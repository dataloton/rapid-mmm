# Fitting plan: business D (draft for review)

*Drafted 2026-12-09 for v0.9.1, revised the same day with the user's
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
  Brand attribution to media is v0.10.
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
  wording kept), the CHANGELOG (v0.9.1) and this plan.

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

**Adstock (K: each engine's default, one prior for every channel).** hb
keeps Beta(2, 2), PyMC-Marketing keeps Beta(1, 3), and Meridian uses its
default.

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
