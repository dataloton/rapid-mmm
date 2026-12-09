# Experiments: design, analysis, registry and calibration

Lessons from building the v0.9 experiment loop. Back to the
[index](../LEARNINGS.md).

## One file per record

*2026-12-08, v0.9.* The registry (`experiments/<id>.json`) and the run
history (`runs/<time>_<model>_<hash>.json`) keep one file per record
rather than one appended file. Runs recorded on different machines (this
laptop, Colab, a Linux box) then never conflict in git. A test that
changes keeps its earlier revisions inside its own file, and every
calibration names the revision it used.

## A calibration is only as precise as the test design

*2026-12-08, v0.9.* An analysis method's standard error assumes its
identifying assumptions hold exactly. The placebo-in-time check
(Bugaev & Trujillo) estimates how far they don't: the structural spread
`tau`. The registry gives every engine `sqrt(se^2 + tau^2)` rather than
`se`, so a model isn't pulled harder than the design deserves.

## Splitting a pooled lift across geos

*2026-12-08, v0.9.* A geo test measures one total lift over the treated
geos. Geo models (hb, PyMC-Marketing with a geo column) take lift tests
per geo, so the registry splits the weekly lift by each geo's share of
the spend change. It sets the sigmas so that their variances add up to
the test's variance (`sigma_g = sigma * s_g / sqrt(sum s^2)`): together
the rows carry exactly the test's information about the total, no more.
The split itself is an assumption (lift in proportion to spend change),
and the docs say so.

## The paper's Algorithm 1 centres posteriors on the latent error

*2026-12-08, v0.9.* In Bugaev & Trujillo's pre-test simulation (Algorithm
1, and `compute_oc` in their reference code), each synthetic posterior is
`N(theta*, s^2)`: centred on the latent structural error `theta*` drawn
from the null predictive, with the estimator's sd as its width. Their
observable-estimate model (eq. obs-pred, and the post-test tail
probability) instead has the estimate itself at `theta + N(0, s^2)`.
Centring on `theta*` leaves out the sampling noise in where the estimate
lands, which can make the stated false positive rate lower than what
happens on real null tests when `s` is large against `tau`. rapid-mmm
implements Algorithm 1 as published (the default) and the noisy-centre
variant (`center_noise=True`), and the recovery study measures both
against realised null tests, with its pass criteria committed in
`tests/recovery_criteria.json` before any run.

## Matching geos: greedy, then swaps, then re-randomisation

*2026-12-08, v0.9.* Greedy pairing (closest pair first) leaves the last
geos to be paired with whatever remains; on a toy panel it put the
smallest geo with the largest. A swap pass (exchange partners between two
pairs while the total distance drops) fixes that cheaply. Randomising
within pairs still can leave the groups unbalanced, so the design
re-randomises with its seed until every standardised difference is at
most 0.1 (Morgan & Rubin 2012), up to 2,000 draws, and otherwise keeps the
best draw and warns. With 8 geos of spread sizes no split balanced
(level 0.38, trend 0.49 standard deviations) and the design reported
"poor"; with 16 geos every seed tried balanced within 25 draws. Few geos
is a real limit: the design says so rather than hiding it.

## PyFixest: CRV3, not the wild bootstrap

*2026-12-08, v0.9, PyFixest 0.70.1.* `Feols.wildboottest()` needs the
separate `wildboottest` package, which `pyfixest` doesn't install, and
gives a p-value rather than an interval. Geo tests have few clusters
(8 to 40 geos), where CRV1 standard errors are too small; CRV3 (the
cluster jackknife, `vcov={"CRV3": "geo"}`) is the standard small-G
alternative and PyFixest's `confint` uses t with G - 1 degrees of
freedom. On a balanced panel, the two-way fixed-effects coefficient on
outcome / pre-period mean equals the built-in difference in differences
exactly (tested), so the design's placebo check and the analysis measure
the same thing.

## CausalPy 0.9: where the effect lives

*2026-12-08, v0.9, CausalPy 0.9.0.* `SyntheticControl` keeps the effect
as `post_impact` (dims chain, draw, obs_ind, treated_units), observed
minus counterfactual per week; the total is `post_impact.sum("obs_ind")`.
Several treated units can share one donor pool, which the factorial
analysis uses (both on, A only, B only against the neither group).
CausalPy runs in its own environment (it needs PyMC < 6), so rapid-mmm
calls it in a subprocess through `RAPID_MMM_CAUSALPY_PYTHON`.

## Calibration from the registry is automatic

*2026-12-08, v0.9.* Every fit command (`rapid-mmm-fit`, `-fit-pymc`,
`-fit-robyn`, `-fit-hb`) reads the registry before fitting: the fit
config's `experiments` folder, else `MMM_EXPERIMENTS`, else
`experiments/` beside the export folder (the same workspace as `runs/`).
Matching tests are appended to the config's own `calibration` list in
the engine's form, never twice (a test already given by hand, with its
`experiment` id, is skipped), and the export's `model_info.json` gets
`calibration_experiments` with the ids and revisions used and why others
weren't. `"experiments": false` switches it off. hb keeps the record in
its saved meta, so a later `rapid-mmm-export-hb` carries it too; the
other engines record it at fit time only.

## PyMC-Marketing's ROAS calibration is a period average

*2026-12-08, v0.9, PyMC-Marketing 1.5.0.* `add_cost_per_target_calibration`
with `target_per_cost=True` calibrates mean(contribution) / mean(spend)
over the whole fit period, per dims cell (per geo in a geo model), with a
Normal likelihood by default. The docstring itself warns that a Normal on
a ratio is a floor on ROAS, not a ceiling: its penalty is capped as the
ratio falls to zero. A go-dark test's ROAS is the right quantity for it (a
scale-up test's isn't: that's marginal). For a geo model the registry
writes one row per treated geo with sigma * sqrt(k), so k rows carry the
test's information once. Lift-test rows (`add_lift_test_measurements`)
stay the default (`"calibration_mode": "lift"`): they calibrate the curve
at the tested spend rather than the period average.

## A factorial test calibrates hb's synergy directly

*2026-12-08, v0.9.* In hb the synergy term is gamma * s_a * s_b on the
saturated series. A 2x2 test's interaction contrast (both changed − A
only − B only + neither) is then exactly
gamma * (s_a' − s_a) * (s_b' − s_b) per geo where both changed, in
outcome units ymean_g times that. hb adds it as a Normal likelihood
(`synergy_test_i`) with the test's weekly sigma. Engines without a
synergy term (Meridian, PyMC-Marketing, Robyn) skip factorial tests with
a note rather than force them onto a channel's curve.

## The loop demo has three arms, not two

*2026-12-08, v0.9.* A geo test runs after the history, and the registry
only calibrates a model with tests inside its data period, so a model
refitted after the test also sees the 8 test weeks, and those weeks are
informative on their own: a geo model sees TV switched off in half the
geos. Comparing "before" with "calibrated" would mix the two. So
business C's loop fits every engine three times: `before` (104 weeks, no
calibration), `data_only` (112 weeks, no calibration) and `calibrated`
(112 weeks, the registered test). Configs and seeds are in
`data/business_c/configs/`, fixed before any fit.

