# Sample business F: a media plan the data can read

Simulated, not a real business. Twelve Canadian regions over 156 weeks
(2023-01-02 to 2025-12-22), four channels (TV, online video, search,
social) and two controls (price, a late-November-to-December holiday
flag). It is built the way a well-run plan looks: each channel is
flighted on its own in each region, at six spend levels; search is always
on, at a varying level; no control is a mediator; no channel follows
demand; and flights aren't timed to the season. It is the business where
the data checks should all pass and the grades should be limited only by
what the models do.

- Generator: [`scripts/generate_business_f.py`](../../scripts/generate_business_f.py),
  **SEED 20261215**, fixed before any fit. It writes `weekly.csv` and
  `truth.json` byte for byte on every run.
- Data: [`data/business_f/`](../../data/business_f/): `weekly.csv`,
  `truth.json` (never read by grading), `configs/` (hb, PyMC-Marketing,
  Meridian and Robyn), `diagnosis/config.json`, `grading.json`, the
  default sample's three exports (`hb_fit`, `pymc_fit` and, from
  2026-12-23, `meridian_fit`), `grades.json`, `grades_summary.md`, the
  grades of the first two models alone (`grades_2026-12-19/`), the prior
  sensitivity refits' configs (`prior_sensitivity/`), and a Robyn export
  outside the default sample (`robyn_fit`,
  [results](#robyns-results-2026-12-23)).
- Tests: [`tests/test_business_f.py`](../../tests/test_business_f.py).

## Data checks

All 18 pass. The verdict is "ready with caution" only because there's no
readiness questionnaire (`readiness.json`), and no experiment is
registered, so the experiment checks don't apply.

The next three sections are about hb and PyMC-Marketing, as fitted and
graded before Meridian joined them. For the sample as it is now, see
[Meridian](#meridian-2026-12-23).

## Fits (2026-12-15)

The configs as received held out 2025-10-06 to 2025-12-29, a week past
the data's last date; I set the end to 2025-12-22, the last week. The
holdout is the same 12 weeks either way (the backtesting design's 13 would
start on 2025-09-29); nothing else in the configs changed.

Both exports cover all 156 weeks, holdout included. Until 2026-12-19
hb's covered its 144 training weeks, so budget questions across the two
weren't comparable; I re-exported it from the saved model (no refit), and
its ROIs moved by under 1% (TV 2.656 → 2.641). The grades didn't change.

| | hb | PyMC-Marketing |
|---|---|---|
| Health | PASS (R-hat 1.0088, 0 divergences, bulk ESS 599) | PASS (R-hat 1.0069, 0 divergences, bulk ESS 1,098) |
| In-sample WMAPE (training weeks) | 0.86% | 0.85% |
| Holdout WMAPE | 1.32% (1.54×) | 1.39% (1.64×) |
| Weeks inside the 90% interval | 10 of 12 (pass) | 10 of 12 (pass) |

## Grades

**Every channel is B, in both models and in the headline.** The
predictive check passes: coverage passes, and holdout WMAPE is over 1.5×
in-sample but under 5% (Amendment A, 2026-12-15). On TV, online video and
search every assessed component is A, and the grade is set by "no
experiment backing" (B). On social the two models' ranges overlap by 47%
of the narrower one: "inconclusive" (B) under Amendment B, also B.

## Against the truth (2026-12-15)

I checked the ranges against `truth.json` by hand; grading never reads it.
The 90% ranges for TV, search and social contain the true switch-off ROI
in both models. Online video's don't: the truth is 1.90, and the models
put it at 1.68 (hb, range to 1.879) and 1.61 (PyMC-Marketing, range to
1.814), 11% and 15% low. Grades can't detect a bias every engine shares:
the two models agree closely, and agreement is all the grades can see. A
geo test on online video is what would catch it. I shipped the fits as
they are, with no change to the prior or the data.

### Why online video is low (corrected 2026-12-21)

I first wrote that both configs give online video the same short-carryover
prior, Beta(1, 8.4) (mean 0.11), so both miss the same way. The diagnosis
doesn't support that:

- **The truth and the models measure the same thing.** Over the same 156
  weeks and the same spend, the true switch-off ROI is 1.90 as planted,
  1.903 with the noise and 1.906 counting the carryover tail as the models
  do. That closes none of the gap.
- **It isn't the carryover.** The data moved both models well past the
  prior: their fitted carryover is 0.29 (90% 0.22 to 0.36) against a true
  0.35, in the same form (normalised geometric). At 0.29 the true ROI
  would be 1.88, 1% lower. Refitting PyMC-Marketing with the carryover
  prior centred on 0.35 moved online video to 1.64, under a tenth of the
  gap.
- **It isn't the ROI prior.** Refitting PyMC-Marketing with online video's
  ROI prior centred on 1.9 instead of 1.08 (same spread) left it at 1.61.
  The data, not the prior, sets the answer.
- **It isn't another channel.** Online video's spend correlates at most
  0.04 with any other column.
- **The curve's shape is the best-supported cause.** The generator and
  both models use the same saturation form (logistic) and carryover form.
  But the generator sets the curve's bend region by region, and each model
  fits one per channel. PyMC-Marketing's fitted bend for online video,
  λ 2.44 (90% 1.56 to 3.27), is 0.76 of the true 3.20, so its curve is too
  straight, and it misses most at low spend: 0.81 of the true lift at a
  quarter of today's spend, 0.92 at three times. For the other channels
  the ratio is 0.87 to 1.16. hb's fitted half-saturation, 1.09 (0.87 to
  1.42) against a true 1.58, would make its curve bend too early, the
  other way, and hb is still low across the range (0.85 to 0.94 of the
  true lift). The two models may be low for different reasons, and for hb
  I haven't identified it.

Both diagnostic refits were for explanation only: neither changes a fit,
a grade or a default.

Before the amendments, the same fits graded C (the WMAPE ratio alone
failed the predictive check) and social D (agreement). See
[DECISIONS.md](../DECISIONS.md) for the amendments.

## Meridian (2026-12-23)

The third model is Google Meridian 2.2.2, fitted on Colab with
[the notebook](../../examples/meridian_business_f/README.md) and
`configs/meridian.json`: the same 12 held-out weeks, 13 baseline knots in
the training weeks, 2 yearly Fourier pairs (as in the other two configs),
Meridian's default ROI prior, LogNormal(0.2, 0.9), and 2,000 adaptation
draws. Its KPI scaling uses the training weeks only.

| | Meridian |
|---|---|
| Health | REVIEW, "Usable with caution": 12 of 4,000 draws diverged (0.3%). R-hat 1.009 and bulk ESS 1,201 pass |
| In-sample WMAPE (training weeks) | 0.79% |
| Holdout WMAPE | 1.21% (1.52×) |
| Weeks inside the 90% interval | 11 of 12 (pass) |

**What changed in the grades.** Grades compare the models, so adding one
can change every model's grade:

| Channel | Before | Now | Why |
|---|---|---|---|
| Search | B | C, in all three models | Meridian's range (4.21–6.42) doesn't overlap hb's (3.01–4.05) or PyMC-Marketing's (2.76–3.62). The next step is a geo test, and the buying limit falls from 15% to 5% per quarter |
| TV | B | B | Agreement falls from A to B: Meridian's range overlaps the others' by 5% of the narrower one |
| Online video | B | B | The models agree |
| Social | B | B | Still inconclusive |

For TV, online video and social the first step is now "Refit with longer
sampling", for Meridian's divergences; a geo test comes after it.

A search test would need to be long. On this data a go-dark in 6 treated
regions has 13% assurance at 8 weeks, 38% at 16 and 60% at 26, against a
target of 80% (`design_experiment`).

`configs/meridian.json` is a record of the fit, unchanged so that its hash
matches the export's. It isn't ready to run: it names the notebook's
`meridian_weekly.csv`, which isn't committed, and only the notebook's
script applies `kpi_scaling`. To fit again, use the notebook.

**Against the truth,** checked by hand; grading never reads it. Meridian's
ranges miss on two channels, both high:

| Channel | True switch-off ROI | Meridian (90% range) |
|---|---|---|
| Search | 3.4 | 5.30 (4.21–6.42) |
| TV | 2.6 | 2.81 (2.72–2.93) |
| Online video | 1.90 | 1.80, range holds the truth |
| Social | 1.6 | 1.54, range holds the truth |

hb and PyMC-Marketing are the closer pair on search, but on real data
nobody could know that, and the grades say only that the models disagree.
I shipped the fit as it came: no prior or setting was changed to bring
search nearer the truth. Why Meridian puts search high isn't diagnosed.

## Prior sensitivity (2026-12-21)

Six refits, each loosening one prior with the data and seed unchanged
([the design](../design/prior_sensitivity_threshold.md)). The configs are in
`prior_sensitivity/configs/`, and the results are in
`hb_fit/prior_sensitivity.json` and `pymc_fit/prior_sensitivity.json`. The
refit exports aren't committed: `scripts/prior_sensitivity.py` rebuilds them
from the configs. A refit at REVIEW was rerun once with tune 3000 and
`target_accept` 0.99, as decided before any move was read.

| Refit | Health (after a rerun, if one ran) | Largest move by share of the 90% range |
|---|---|---|
| hb, ROI σ 0.9 → 1.8 | REVIEW, R-hat 1.013 → 1.016: not assessed | – |
| hb, carryover a + b → 4 | REVIEW, R-hat 1.014 → 1.013: not assessed | – |
| hb, half-saturation sdlog 0.7 → 1.4 | REVIEW (1.011) → PASS (1.010) | online video −0.008 (2%) |
| PyMC-Marketing, ROI σ 0.9 → 1.8 | PASS (1.005) | online video −0.015 (5%) |
| PyMC-Marketing, carryover a + b → 4 | PASS (1.008) | social +0.023 (6%) |
| PyMC-Marketing, lam Gamma(3, 1) → Gamma(0.75, 0.25) | PASS (1.004) | online video −0.022 (7%) |

Each fit took 5–6 minutes for hb, 13–18 for an hb rerun, and 17–19 for
PyMC-Marketing, on this laptop. None had a divergence.

**The acceptance check failed.** It was fixed in advance: online video
flagged, and TV, search and social not. TV, search and social weren't
flagged, but neither was online video: no judged refit moved any channel
by more than 7% of its range, against the 25% threshold. That fits the
diagnosis above: the data, not the priors, sets online video's answer.
hb's ROI and carryover refits stayed at REVIEW and weren't judged. As
approved beforehand, the check ships in 0.12.1 as a
note only: the grades list it and it caps nothing, and nothing was
retuned. Every grade is unchanged. Online video's shared bias is still
something only a geo test would show.

## Robyn's config (2026-12-23, written before the fit)

`configs/robyn_f.json` makes the same choices as the hb and PyMC-Marketing
configs wherever Robyn has the setting: the same 156 weeks, the same four
channels, price and the holiday flag as controls, seed 1, no experiments,
and 2025-10-06 to 2025-12-22 held out. The carryover ranges are the ones
the other engines' priors were built from: 0.3–0.8 for TV and 0–0.3 for
the rest ([why](../learnings/engines.md#robyns-theta-is-each-engines-alpha-truncated)).
The curve ranges, 2,000 iterations and 5 trials are rapid-mmm's defaults.

What Robyn can't match:

| | hb and PyMC-Marketing | Robyn 3.12.1 |
|---|---|---|
| Regions | 12, partly pooled | One national series: spend and revenue summed, price and the holiday flag averaged. The regions' separate flights are lost |
| Holdout | All 12 weeks scored | The same 12 weeks held out, but Robyn's search uses the first 5, so only the last 7 are scored |
| Clean holdout | Yes | No: the trend, the season and the ridge penalty's range use every week's revenue, and the score that picks the final model uses the last 7 weeks ([found after the fit](../learnings/holdout-leakage.md#robyns-error_score-uses-the-test-weeks)) |
| Yearly season | Two Fourier pairs, fitted with the media | Prophet's yearly season, fitted to revenue before the media |
| Carryover | A prior, which the data can move past | Hard limits: no channel can go above 0.3 (TV: 0.8). Online video's true carryover is 0.35, so Robyn can't reach it (checked after the fit) |
| Saturation | Logistic | Hill |
| Effect size | A prior on ROI | None. Robyn instead favours models whose effect shares are close to the spend shares |
| Uncertainty | 90% credible interval | The spread over similar models, which isn't an interval |

### Where the config departs from Robyn's published advice

I compared the config with Robyn's
[feature guide](https://facebookexperimental.github.io/Robyn/docs/features),
its [demo script](https://github.com/facebookexperimental/Robyn/blob/main/demo/demo.R)
and its R documentation (read 2026-12-23). The iterations, trials and carryover ranges
follow them. Three settings don't, and I kept each on purpose. I wrote this
comparison after seeing a first run's results; the config is unchanged
since before that run.

| Setting | Robyn's advice | This config | Why |
|---|---|---|---|
| `train_size` | Search 0.5–0.8 by default; a fixed value is allowed | Fixed at 0.923 (144 of 156 weeks) | Every engine holds out the same 12 weeks. The cost: 5 weeks to steer the search and 7 to test it |
| Holidays | Prophet's trend, season and holiday terms for weekly data; an event can be a control instead, if it isn't in both | Trend and season, with the holiday flag as a control | The controls are the same in every engine |
| Choosing the model | Compare the candidates and pick the one that best reflects the business | The lowest `error_score` among the cluster representatives, picked by code | The choice is repeatable, and made without seeing the truth. The cost: nobody judges whether the model is plausible |

## Robyn's results (2026-12-23)

These are the results of one config on one simulated dataset, not a
finding about Robyn in general. The export is `robyn_fit/`. It isn't in the
default sample, and the committed grades don't count it.

On business F with this config, Robyn's selected model (`4_1714_1`, from
2,000 iterations × 5 trials, seed 1) puts every channel's ROI near 1. The
true ROIs are outside the ranges of the 13 models in its cluster:

| Channel | True ROI | hb | PyMC-Marketing | Robyn (range over 13 models) |
|---|---|---|---|---|
| TV | 2.6 | 2.64 (2.55–2.73) | 2.67 (2.59–2.77) | 1.00 (1.00–1.71) |
| Online video | 1.9 | 1.68 (1.53–1.88) | 1.61 (1.46–1.81) | 1.05 (0.77–1.34) |
| Search | 3.4 | 3.49 (3.01–4.05) | 3.20 (2.76–3.62) | 1.06 (0.90–1.48) |
| Social | 1.6 | 1.47 (1.27–1.63) | 1.65 (1.48–1.86) | 1.06 (0.68–1.32) |

- **The numbers are Robyn's own.** Its decomposition gives 1.02, 1.01, 1.05
  and 1.01, and a rebuild from the raw spend and the fitted parameters gives
  the same. The export differs by 0.7% to 4.3% because it reads Robyn's response
  curve at the average week's spend. TV's lower bound of 1.00 is the
  selected model itself, the lowest of the 13.
- **Why they are alike:** the selected model's effect shares almost equal
  the spend shares (DECOMP.RSSD 0.007), which makes the ROIs nearly equal.
  It credits media with 6.7% of revenue; the truth is 16.2%. I haven't
  tested which setting causes this.
- **Holdout:** R² 0.784 and WMAPE 1.97% on the last 7 weeks. On the same
  weeks hb has 0.971 and 0.91%, and PyMC-Marketing 0.970 and 0.92%. Robyn's
  weeks aren't unseen (see the table above), so its figures are, if
  anything, flattering.
- **Health:** REVIEW, for the holdout. The search converged on both
  objectives. Four values are near an end of their search range: TV's gamma
  (0.996, limit 1) and carryover (0.750, limit 0.8), and the carryover of
  online video (0.284) and social (0.280), both with a limit of 0.3. That
  is weak evidence that the ranges matter: of 12 values, two or three would
  be listed by chance.
- **Grades, if Robyn were added** to hb and PyMC-Marketing (worked out
  before Meridian joined): TV, online video and search would go from B to
  C, and social from B to D. The models' disagreement is enough for each
  of these. On TV, online video and search, Robyn would also hold
  the grade at C if it agreed: its results never grade above C, and it has
  no holdout interval to check.
- **Repeatable:** a first run was interrupted and is not used here. The
  committed run is a second one, and the two gave identical ROIs, curves
  and holdout predictions.

Meridian isn't in this comparison yet. Its own results are
[above](#meridian-2026-12-23).
