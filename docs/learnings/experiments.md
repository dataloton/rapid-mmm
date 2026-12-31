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

*2026-12-08, v0.9, PyFixest 0.70.1. A change to the approved plan, which
named the wild cluster bootstrap; recorded in CHANGELOG and
docs/experiments.md.* `Feols.wildboottest()` needs the
separate `wildboottest` package, which `pyfixest` doesn't install, and
gives a p-value rather than an interval. Geo tests have few clusters
(8 to 40 geos), where CRV1 standard errors are too small; CRV3 (the
cluster jackknife, `vcov={"CRV3": "geo"}`) is the standard small-G
alternative and PyFixest's `confint` uses t with G - 1 degrees of
freedom. On a balanced panel, the two-way fixed-effects coefficient on
outcome / pre-period mean equals the built-in difference in differences
exactly (tested), so the design's placebo check and the analysis measure
the same thing.

## CRV3 needs two geos in every group; one failing method mustn't stop the other

*2026-12-11, v0.10.0, PyFixest 0.70.1. A code fix; the inference is
unchanged (my decision).* Documenting `analyze_experiment` on business E's TV
go-dark (one treated region, Atlantic, against three) stopped on
"All regressors are collinear: ['treat_post']". The panel was fine: a
hand-computed two-way fixed-effects estimate gave −0.068, and so did
PyFixest with `iid` or CRV1 errors. CRV3 refits the model leaving out one
geo at a time; leaving out the only treated geo leaves `treat_post` all
zero, so that refit can't be estimated. Two treated geos run. Every test
in business E's registry has one treated region, so none could be
analysed, and since only `MethodUnavailable` was caught, the error also
stopped CausalPy, which handles one treated unit fine.

- `analysis.cannot_run` skips PyFixest when any group has fewer than two
  geos, with that reason and the v0.11 plan; CausalPy then reads the
  test alone (`single_method`).
- A method that fails is recorded in `unavailable` and the next one
  still runs. When none can run, `AnalysisFailed` gives every method's
  reason (`MethodUnavailable` only when every reason is a missing
  library).
- `test_pyfixest_crv3_really_fails_with_one_treated_geo` (`-m pyfixest`)
  watches the library: if a release handles one treated geo, it fails
  and the guard can be revisited.
- v0.11: a single-geo readout with placebo assignments over the
  untreated geos and past windows
  ([experiments](../experiments.md#planned-for-v011)).

**A result from one method is a readout, never a calibration** (decided
2026-12-11). Asked before the change, the code turned out to register a
`single_method` result and calibrate every engine on it: `matching` only
skipped `disagree`. That was already true whenever one library was
missing, and the skip above made it the normal case for one-region
tests. Now `analyze_experiment` (and the CLI) return such a result
unregistered with a `calibration` note, and `matching` skips any
single-method revision already in a registry. A record entered by hand,
with no `analysis` block (as business E's readouts are), is the manual
decision and stays usable. The fail-once test includes a two-geo,
CausalPy-only case, so it tests the registration rule and not only the
skip.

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

## Size a test under the smallest plausible effect, and believe the placebo

*2026-12-08, v0.9.* With no engine passing health on business C, the TV
go-dark test was sized under each engine's own estimate, aiming at 80%
assurance under the smallest (Robyn's). No length from 8 to 26 weeks gets
there (Robyn 7–21%, hb up to 63%): on pre-period windows, matched geos
drift apart by 5,000 to 12,000, as much as the effect, because each geo has
its own seasonality. Longer tests don't steadily help (the placebo spread
grows too). Report that and leave the bar where it is; lowering it would
be a criteria decision, made and recorded on its own.

*Superseded 2026-12-08 by* [the next section](#count-only-on-air-weeks-and-check-the-lift-by-hand):
the effect was understated by an off-air weeks bug, not swamped by the
placebo spread. Sizing under a stated estimate still holds.

## Count only on-air weeks, and check the lift by hand

*2026-12-08, v0.9.* Business C's TV is on air 45 of 104 weeks.
`design_experiment` took the spend saved from the last 13 calendar weeks
(off-air weeks included: 6,667 a week against 9,367 on air) and spread
each model's response over all 104 weeks. The go-dark effect per unit of
spend came out at about 0.61 of switch-off ROI for every engine, and that
was explained as carryover. It was the bug. Both now use on-air weeks: the
spend from the last 13 on-air weeks (or a planned flighting), the response
per on-air week (the model's period response over its own on-air weeks,
from its export's spend range). A 3-week test then reaches 82% assurance
under PyMC-Marketing's TV estimate, where no length up to 26 weeks reached
80% before.

Two checks catch this kind of slip. Compute the expected lift by hand
(ROI × on-air weekly spend in the treated geos × on-air test weeks; here
within 0.2% of the design). And look at the effect per unit of spend: for
a go-dark test it should be the switch-off ROI, so a constant ratio below
1 across engines points at the design, not the models.
`tests/test_experiments.py::test_go_dark_counts_only_on_air_weeks` fails
if either half of the fix is undone.

## Agreement isn't evidence under a shared confounder

*2026-12-08, v0.9.* On business C, Meridian (9.57) and PyMC-Marketing
(8.98) agree on search's ROI, both inflated against the true 3.60 because
search moves with the season. Ranked by how much a test would reduce the
models' disagreement, the search test comes last of three. Meridian's own
review flags search for potential confounder bias, so the recommender now
adds a bias check for flagged channels: it says the ranking understates
the test and gives the power to show a true ROI half the models' average
(about 100% for search). Robyn (0.57) and hb (1.46) understate search, so
"every engine inflates" isn't true here: the split runs in both
directions.

## Health is judged on sampling, not on the answer

*2026-12-08, v0.9.* hb's TV interval on business C covers the truth (1.19,
1.05 to 1.33, truth 1.30) while hb fails health on divergences. That's
consistent: health asks whether the sampler explored the posterior, which
is what makes an interval trustworthy in general; on real data the answer
can't be checked.


## Short go-dark tests capture only part of the effect

*2026-12-09, v0.9.* Short go-dark tests on carryover channels capture only
part of the effect: measure through a cool-down and size with the adstock.
The design used to read each curve as a sustained level, as if a dark week
lost a full week's effect at once. TV on business C has adstock 0.6 (8
lags): 4 dark weeks capture 76% of their eventual effect inside the window,
and a 6-week cool-down 99.8%. `design_experiment` now runs the change
through each engine's exported adstock and then its curve, draw by draw
(`rapid_mmm.carryover`), and `cooldown_weeks` measures after spend
resumes, with placebo windows of the full measured length. A cool-down
catches the effect but adds noise: on business C it lowered assurance at
every length. No design of 2 to 5 dark weeks with 0 to 6 cool-down weeks
reaches the rule; the docs' table is reproducible from
`scripts/business_c_tv_grid.py`.

## A go-dark test measures the experiment, not switch-off ROI

*2026-12-09, v0.9.* Per unit of spend, business C's 4-week TV go-dark
returns 0.61 inside the window and 0.80 eventually; switch-off ROI is 1.30,
and a sustained switch-off at the test's level 1.52. A short dark period
only partly drains the adstock (to 0.16 of its level after 4 weeks), and on
a concave curve the first part drained is the flat top. So a calibration
must compare the test with each model's prediction of the same experiment
(geos, weeks, spend, starting state, adstock and curve), not with
switch-off ROI, unless the two are shown equal. How each engine's
calibration input does that is still open.

## Leave out a model without adstock; never assume its carryover

*2026-12-09, v0.9.* When some models' exports carry adstock and one
doesn't, that one is left out of the expected effect and assurance with
the reason ("no adstock in export; re-export pending"), not given zero or
sustained carryover, and not mixed in on a different footing. When none
carry it, the sustained reading is used with a warning that it overstates
a short test. A model whose adstock varies by geo, or that applies
saturation before adstock, is left out with that reason too; business C's
fits all estimate one adstock per channel.

## The most pessimistic model doesn't bound the truth

*2026-12-09, v0.9.* The sizing rule asks for 80% assurance under the most
pessimistic usable engine, assuming the engines bracket the truth. On
business C's TV grid the only usable engine, PyMC-Marketing, expects 1.27
to 2.22 times the true lift in every cell (its adstock keeps more of a
short window's effect than the generator's), so its assurance is above the
truth's in every cell; Robyn's scenario is above the truth at 2 and 3 dark
weeks. When the engines share a bias, the minimum over them passes designs
that fail under the truth. Where the truth is known (simulated data), size
under it too; on real data, read engine assurance as an upper bound unless
the engines disagree in direction.

*Update 2026-12-09:* the rerun with Meridian's re-export confirms this
with two engines. Meridian expects 1.50 to 2.24 times the true lift, and
PyMC-Marketing 1.27 to 2.22 times, so the minimum over them is above the
truth's assurance in every cell. Adding an engine also moves the ROPE,
which is set from the engines' expected lifts, so every column's
assurance moves, the truth's included.

## A flag must count what the history supports

*2026-12-09, v0.9.* The grid's "fewer than 6 placebo windows" flag read
the number of windows the design used, which is always the 6 it asks for
(fewer raises an error), so it could never fire. It now reads
`placebo.windows_available`: the non-overlapping windows of the measured
length that fit after the training share (36 at 2 weeks, 6 at 11). Each
cell is also rerun on every non-overlapping window as a sensitivity: six
random, overlapping windows made the false positive rate jump between
neighbouring cells.

## Use every placebo window, weighted to the separate count

*2026-12-09, v0.9 (my decision, with the reviewer's refinements).* Six
random placebo windows made each grid cell depend on which windows were
drawn. At dark 2 with no cool-down, for example, the false positive rate
was 17.6% with the random draw and 0.4% on the separate windows. So the
grid's main figure now uses every eligible window, overlapping (stride 1,
after the training share).

Overlapping windows share weeks, so treating each as an independent draw
would make tau's posterior far too narrow, and the null predictive, the
false positive rate and assurance overconfident. The null model therefore
weights each window's log-likelihood by separate ÷ overlapping windows. k
copies of the same data at weight 1/k give exactly the one-copy
posterior; that is tested, as is a test that fails when the weight is
removed.

The separate count is reported as the honest sample size, and the
separate-windows figures as a sensitivity. The flag compares the two
noise estimates (null sd), not FPR or assurance: those can be fractions
of a percent, so a relative difference blows up. On business C the two
noise estimates agree within 17% in every cell, and the decision doesn't
change.

## A regional test changes only the regional buy

*2026-12-09, v0.10.* In business E, national buys are allocated to every
region and kept running during regional tests. Atlantic's TV in the data
is still about 4k a week while its regional TV is off, and West keeps
about 3.3k a week of national brand search while product and regional
search pause. A spend change read from the region's totals is wrong.

`scripts/business_e_experiments.py` takes it from the campaigns instead:

- a go-dark: the region's ratio to the other regions' regional spend
  over the 26 weeks before, times their spend in the test weeks;
- a doubling: half the doubled regional spend;
- a heavy-up: the booked test campaign.

Check the implied return (lift ÷ spend change) against the models before
calibrating. Business E's social doubling implies 19 per dollar (5.6–32),
far above every model; it is used as measured.

## Validate a readout against the exact test before calibrating

*2026-12-09, v0.10.* Business E's four readouts are the dataset's own
difference in differences (`generator/05_did_experiments.py`). Checked
against the generator's true lift for each exact test (region, weeks,
spend change; `scripts/business_e_test_truth.py`):

| Test | Readout | True lift, same weeks | Per added or removed dollar (readout / truth) | Used |
|---|---|---|---|---|
| TV go-dark, Atlantic | −177,364 | −176,028 | 3.2 / 3.2 | yes |
| Search pause, West | −933,257 | −476,187 | 5.8 / 2.9 | no: confounded |
| Social doubled, Quebec | +467,845 | +51,548 | 19.1 / 2.1 | no: confounded |
| OLV heavy-up, Ontario | −723,002 | not computed (OLV has message themes and no test multiplier) | −4.7 | no: negative |

- **The window:** the readout's post-period is the test weeks plus 2. The
  records first said the test weeks only; revision 2 sets
  `measured_weeks`.
- **The cause:** the readout compares the post weeks with 8 weeks up to 40
  before (holiday weeks and other tests excluded). Over that gap other
  drivers moved in the test region. Quebec: consideration +2.35, other
  media +0.84, app adoption +0.69 log points against the controls, beside
  social's own 0.45. West: app adoption −1.74, consideration −0.46, other
  media −0.38, beside search's −2.58.
- **Spend changes were right:** each matches the clean data to the
  dollar.
- **The data-only screen** (`scripts/business_e_readout_checks.py`; the
  entry `experiment-readout-confounded`) fires on social and search, and on
  TV too, whose readout matches the truth. It flags a readout for review;
  it doesn't decide. On simulated data the truth decides; on real data a
  flagged readout needs a re-read (a closer pre-period, the moved drivers
  as controls) before it calibrates anything.

## Convert a go-dark into a Meridian ROI prior through the model's own prediction

*2026-12-09, v0.10.* Meridian's ROI prior describes switch-off ROI. A
go-dark readout measures the experiment: in window, with carryover after.
So the uncalibrated fit's export predicts that exact experiment (region,
weeks at the test's spend, the readout's extra weeks back at x, curve and
adstock draw by draw). The channel's ROI draws are scaled by measured ÷
predicted, with the measured lift drawn from Normal(lift, se), and a
LogNormal is fitted to the product.

- Business E's TV: the model predicts −297k (median) against a measured
  −177k, a ratio of 0.58. The prior's median moves from 8.26 to 4.79
  (truth 3.34).
- A ratio positive on fewer than 90% of draws is refused: a LogNormal
  can't carry a sign the model disagrees with (OLV's negative heavy-up).
- It stays a labelled sensitivity: a scale ratio can't correct the
  carryover's shape.
- Lift ÷ spend as ROI is refused for go-darks unless named
  (`"lift_over_spend"`).

## A prior can't override strong confounded evidence

*2026-12-10, v0.10.* Business E's calibrated Meridian fit took the
converted TV prior, LogNormal(1.409, 0.774) (median 4.09), and TV's ROI
moved from 8.12 to 8.24; the true switch-off is 3.34. A prior moves a
posterior only where the likelihood is flat. Here TV, OLV and streaming
video run together, and the data give the group's effect firmly to TV. The
evidence is strong and wrong, so the experiment has to enter as a
likelihood (R13's in-model route, v0.11) to weigh against it directly.

Also check a fitted prior's stated quantiles against its own parameters.
The converted prior's median was reported as 4.79, the product draws'
median. The fitted LogNormal's median is exp(1.409) = 4.09, and its 90%
range is 1.15–14.6, not 0.98–9.21: the draws are skewed on the log scale.

## A contradiction must count the readout's own error

*2026-12-10, v0.10 (Phase 3 decision 14, R33)*

The first rule compared a readout's point estimate with the model's 90%
predicted interval. That ignores the readout's standard error, so a noisy
but validated test can cap a channel at D on noise.

**The rule now:**
- Measured-lift draws, Normal(estimate, se) (4,000, seed 0), minus the
  model's predicted draws for that exact test.
- It is a contradiction only when the difference's 90% interval excludes
  0 (`grades.contradiction`).

**Business E's TV go-dark** (−177k, se 101k) was the case the old rule
was built for.
- The point is outside three of the four models' 90%.
- The difference's interval includes 0 for all four: there is no
  contradiction.

## A false positive rate needs enough windows behind it

*2026-12-10, v0.10.0.* With every placebo window the default, each
design's false positive rate rests on its **effective windows**: the
non-overlapping windows the history holds (the overlapping ones are
weighted down to that count). Below **20** (`design.FPR_RESOLUTION_WINDOWS`)
the output says the rate rests on too few windows to tell 5% from 10%.
My example: 9 windows. The cutoff was fixed from that example
before it was applied, and the 5% line itself didn't change.

- **20 is a rule of thumb, not a derived limit.** The first wording, "one
  false positive would be 11%", read the rate as a count. It isn't: it
  comes from simulations of the null model fitted to the windows, so it's
  continuous (0.3%, say). A review caught this; the note now says "rests
  on 9 effective windows, too few to tell 5% from 10%". v0.11 is to
  measure the rate's own uncertainty (e.g. a bootstrap over windows)
  instead.
- Every rate is reported with its K (`effective_windows`) in designs,
  suggestions and recommendation candidates.
- With no separate window (possible once windows can be excluded), K is
  0 for every strategy; "random" must not claim its 6 drawn windows.
- Business C (104 weeks, no placebo window in the first 30%) holds 9 separate 8-week
  windows, so every 8-week design on it carries the note.

## Profile before cutting work: the null model's grid

*2026-12-10, v0.10.0.* The every-window default took
`recommend_next_measurement` from 9 s to 75 s on business D's plan fits,
over the 60 s limit. Screening with random windows was the fallback plan,
but a profile came first: `placebo.null_posterior` took 18.6 of a
design's 19.3 s, summing every window's normal log-density at each of
240 × 240 grid cells (5.9 million calls).

- The windows' log-likelihood at (mu, tau) is a quadratic in mu whose
  coefficients depend only on tau. Computing them once per tau gives the
  same sum, regrouped: 20 to 80 times faster.
- It matches the v0.9 loop within 1e-12 on the real folds of eight
  business C designs (channels, window lengths 4 to 12, both strategies,
  several seeds). The loop is kept verbatim in
  `tests/test_placebo_reference.py` as the reference.
- End to end: 4.4 s on business D, 2.0 s on business C, so no screening
  step was needed.

## One treated geo: take the interval from placebos, not a synthetic control's posterior

*2026-12-11, v0.11.* PyFixest's CRV3 can't read a test with one treated
geo. `placebo_did` keeps PyFixest's point estimate, the difference in
differences on outcome over the pre-period mean. Its interval comes from
the same estimate where there was no test:
- in space: the untreated geos, over the test's weeks;
- in time: the treated geo, over past windows;
- in space × time: the untreated geos, over past windows.

The past windows avoid every other registered test's weeks. The estimates
are pooled with `placebo.null_posterior`, weighted to the effective
count.

On business E, read over each test's measured weeks:
- **Estimates:** the two methods agree on the size. TV is −274,970
  against CausalPy's −283,245.
- **Intervals:** CausalPy's posterior is 5 to 17 times narrower. It
  covered the generator's true lift in 1 of 3 tests; the placebo
  readout's interval covered all 3.
- **Why:** with four regions, sales in a region move over past windows
  about as much as these tests' effects. A synthetic control's posterior
  counts its fit's noise, not that structural movement.
- **What it means:** with one treated region, a tight CausalPy interval
  alone is not evidence. All four tests come out `differ_in_certainty`,
  and phase 1's item 2 (register the more uncertain method, by se)
  decides what calibrates.

Social's estimate (about 660,000 under both methods, against a true
51,548) shows the limit of both methods. Other drivers moved in Quebec,
and the placebo interval covers the truth only because it is wide.

Testing note: a test that the interval covers an injected lift still
passed with the treated geo put into its own controls, because the
interval was wide enough. A test of the estimate's formula (the
difference in differences computed by hand) caught it. Test the formula,
not only coverage.

The held-out false-positive check fits one null model per placebo, about
250 on E. It uses a 120-point grid and 2,000 draws; the readout's own
interval keeps 240 and 4,000. On the tests' 110-week synthetic panel
that cut a readout from about 25 s to 10 s.

## A new revision must keep what the analysis doesn't produce

*2026-12-11, v0.11.* `analysis.build_record` rebuilds a record from the
design and the analysis, and `registry.register` stores that body as the
next revision. `exclude_from_calibration`, the reason a readout must not
calibrate, is set only by a person, and every re-analysis lost it.

In v0.10.0 a one-region test was never registered, so business E's
excluded OLV, social and search records were safe. Once the placebo
readout made them registrable, re-registering all four on a copy of E's
registry put all four into calibration. Now the exclusion carries
forward, and only TV calibrates.

`pre_period` is different. It describes the readout that produced the
lift, so carrying it forward would label a new readout with an old
readout's weeks. A new revision now records its own: the weeks before the
start that its methods compared against.

The same rebuild set a record's `weeks` to the weeks read. That was wrong
in two ways, the second found by the review of the first fix:
- E's records have `measured_weeks` but no `cooldown_weeks`, so reading
  them over their measured weeks would have spread the spend change over
  10 weeks instead of 8.
- A read shorter than the window was registered too. An interim read, or
  one whose cool-down weeks weren't in the data yet, set `weeks` lower
  for every later revision: 6 of 8 weeks overstates a calibrated ROI by
  8/6.

`weeks` is now always the spend weeks, and only a read of the whole
measured window is registered.

Rule: when a change makes a new path reach existing records, run it on a
copy of the real registry and check what calibration then uses.
`tests/test_experiments.py::test_business_es_excluded_tests_stay_out_after_a_placebo_readout`
does this for E.

## Rank by the uncertainty calibration uses

*2026-12-11, v0.11.* Under `differ_in_certainty` the registry first
took the method with the wider interval. Calibration never sees the
interval: it uses `sqrt(se² + tau²)`. The placebo readout's interval
comes from null quantiles and CausalPy's from posterior quantiles, so
neither has to be 3.29 se wide, and the wider interval can belong to the
smaller se. The rule now ranks by se (I clarified it). On business
E's four readouts both rankings pick the placebo readout.

The first test couldn't tell the two rules apart: its fakes set
`se = width / 3.29`. The new test gives the wider interval the smaller
se, and it fails under the width rule.

## Fit the converted prior in a family that reaches the draws

*2026-12-11, v0.11.* Business E's TV product draws (5th, 50th, 95th:
0.984, 4.79, 9.21) lean left on the log scale. No LogNormal reaches
them: the best misses by 23%, and v0.10's log-moment fit by 59%. A Normal
truncated at zero misses by 0.3%.
- The fit minimises the worst relative error over the three quantiles,
  and is checked against scipy's `truncnorm`.
- A fit beyond 5% is refused, naming the fallback, rather than passed on
  silently.
- The family is a config field (`converted_prior_family`) and every
  export records it. The same committed config that built E's LogNormal
  export built a truncated Normal from that day (fallback (c) since the
  same day's Meridian fit; [below](#a-prior-that-matches-the-quantiles-can-still-break-the-sampler)),
  so the old family stays selectable and is tested against the committed
  export's prior.
- `statistics.NormalDist.cdf` loses the far lower tail (it returns 0 at
  −9). The quantiles use `erfc`, and upper-tail probabilities when loc
  lies many scales below zero, checked against scipy at −7.5, −9 and
  −20 scales.
- A config that asks for a calibration must stop when it finds none.
  The review of this item found that the GitHub fit, exporting to
  `out/`, would have looked for the registry at `out/experiments` and
  fitted E's calibrated config uncalibrated without a word.
- Meridian takes per-channel priors of mixed families as an
  `IndependentMultivariateDistribution` (read from Meridian 2.2.2's
  source). That path can't run here (no AVX2), so it is checked with
  stand-ins locally and by `-m meridian` on GitHub's runner before the
  fit.

## A prior that matches the quantiles can still break the sampler

*2026-12-11, v0.11.* The truncated Normal matched business E's TV draws
to 0.3%, and Meridian accepted it. But its one fit (GitHub run
48840477424) had 156 divergent transitions of 4,000 (3.9%, a FAIL on
the shared standard) and max R-hat 1.036 on `gamma_c`. The likely cause
is the hard bound at zero, where the prior puts weight; one run isn't
proof, since Meridian's CPU sampling can't be seeded.
- The next family, a Gamma, can't get within 13.4% of the three
  quantiles, so it got no run.
- The default is now fallback (c), a LogNormal with the median exact
  and the 90% log width, with both tails' misses recorded (59% each on
  E). The truncated Normal stays selectable by name.
- A family becomes a default only after a fit with it passes the
  standard, not when its quantiles match.
- *Then (same day):* fallback (c)'s own fit (run 48850764190) failed
  too, on R-hat (1.070 on `gamma_c`; 27 divergences, 0.7%). With the
  committed LogNormal fit also failing (R-hat 1.057) and the
  uncalibrated fit at REVIEW, Meridian's prior-based calibration on
  business E fails the standard regardless of the prior's shape, and TV
  stays at 8.06–8.24 in every one. The problem is the route, not the
  family: phase 2 puts the experiment into the likelihood instead.

## A route around the engine's calibration API must report the calibration itself

*2026-12-11, v0.11.* Meridian's export lists calibrated channels by
reading the calibration outputs that Meridian's own lift-test builder
attaches to the ROI prior. The converted route hands Meridian a plain
prior instead, so nothing was there to read, and business E's
calibrated fit reported TV as "Not calibrated", a gap a reader of the
report would notice at once.
- `calibrate.stamp` now adds each converted channel the engine's block
  doesn't list, keeping the engine's own entries.
- Show a prior's quantiles computed from its parameters, not a stored
  field: v0.10 records hold the product draws' quantiles under
  `prior.q05_q50_q95`, so the first build showed E's TV prior median as
  4.79 when its LogNormal's is 4.09 (the same mistake as in
  [A prior can't override strong confounded evidence](#a-prior-cant-override-strong-confounded-evidence)).
- The loader does the same for exports written before, so committed
  exports stay as published and still read correctly.
- Tests: E's committed export lists TV, and `stamp` fills an empty
  block (both fail on the previous code).

## Simulate a test inside the model by undoing it

*2026-12-11, v0.11, phase 2.* In hb, a registered test now enters the
fit as a likelihood on the model's own prediction of that test
(`"calibration_method": "experiment_likelihood"`).
- **The data's spend already holds the change.** A test inside the
  data's weeks is in its spend, so the prediction is the channel's
  effect with the data's spend less the same with `delta_x` undone in
  the test weeks. It runs through the fit's adstock and curve, over the
  treated geos and measured weeks, plus any declared synergy with the
  channel. Adding the change again would count the test twice.
- **The prediction is checked against the simulator,** not against hb:
  `generate_hb_data`'s adstock and logistic with the true parameters
  give the same lift to 1e-9, synergy included. The test fails with the
  synergy term dropped or the change's sign flipped. My first version of
  the test compared geos in the simulator's order with hb's sorted order;
  `hb_export` sorts geos.
- **The planted check** (criteria fixed before the fits): seed 14, 4
  geos, noise 0.25, a 6-week search cut in one geo, measured over 9
  weeks with σ 2% of the simulator's true lift (−40,586). Without the
  experiment, hb's median prediction is −69,572 (35.7σ off); with it,
  −40,618 (0.04σ); not judged on convergence (target_accept 0.9). So
  the term is wired, and the data alone don't pin this test.
- Not built: a channel with creative columns (splitting the change
  across creatives needs an assumption). The test and its cool-down
  must lie inside the data.
- **A readout is held-out outcome data.** A test whose measured weeks
  overlap the holdout would leak those weeks' outcome into the fit, as
  scaling with held-out weeks did
  ([holdout-leakage](holdout-leakage.md#the-hb-engine-leaked-through-its-outcome-scale)).
  So it is refused by default. `"experiment_holdout_overlap": true` lets
  it in and marks the holdout as not clean (`health.holdout_leak`). The
  tests fail with the refusal removed, with the flag ignored, and with
  the mark dropped.

## PyMC-Marketing: the test graph must not follow a data swap

*2026-12-11, v0.11, phase 2.* PyMC-Marketing simulates a registered test
the way hb does: it predicts the channel's contribution with the data's
spend, less the same with `delta_x` undone, over the treated geos and
measured weeks. It does this by cloning the model's own
`channel_contribution` graph (`graph_replace` of `channel_data`).
- **Both arms are constants of the fit's own spend.** My first version
  kept the shared `channel_data` for the actual arm. The fit scores its
  holdout with `sample_posterior_predictive` on the held-out weeks, which
  swaps that data for 8 weeks, so the test's 9 measured weeks became an
  empty selection. A smoke run with 20 draws caught it ("SpecifyShape:
  dim 0 of input has shape 0, expected 9"). The constants hold every week
  of the fit's data, so the adstock carries spend from before the test
  into it. Each fit builds its own constants and scales: the
  holdout-scoring fit from the training weeks, the exported fit from
  every week. The fast tests fail with the lead-in zeroed.
- **Index 0 hides mix-ups.** The reviewer pointed out that my first numpy
  check tested geo "a" and channel "x1", both index 0, and only scalar
  target scaling. The check now also runs geo "b" (three times geo "a")
  with "x2", and geo pooling's per-geo scaling, both on every week and on
  training weeks whose maxima differ. Treating every geo as index 0
  fails the three geo-b cases; a mean target scale fails the two pooled
  cases.
- **Evaluate a graph at a point through its value variables.** A graph
  compiled on the random variables draws them afresh on each call and
  ignores the point passed in. `on_unused_input="ignore"` hid that, and
  two "identical" models gave different predictions. Call
  `model.replace_rvs_by_values` first, and check that a parameter comes
  back at the value set.
- **PyMC 6's posterior is a DataTree.** Single-variable indexing, `in` and
  `data_vars` work, but selecting a list of variables raises
  `NotImplementedError`; convert with `.to_dataset()` first. A tiny real
  fit with a holdout now runs `experiment_record` on the installed PyMC's
  posterior in the default suite where PyMC-Marketing is installed.
- **The planted check uses hb's data, seed and test.** PyMC-Marketing
  reads tv and social as channel totals (it has no creatives), so its
  fit of the untested channels differs from hb's. The tested channel
  (search) and its truth are identical.
- **First full run (2026-12-11): failed on convergence, so not judged.**
  Measured −40,586 (σ 812). Without the experiment the median prediction
  is −86,494 (56.6σ off; 90% interval 279σ wide). With it, it is −40,637
  (0.06σ; 3.3σ wide). Both fits fail the standard on divergences: 39 of
  2,000 (2.0%) without, 66 (3.3%) with, against a 1% limit. Max R-hat is
  1.012 and 1.029, and no R-hat was left out. So the misses go the way
  the check wants, but under the criteria written before the run neither
  fit is judged. Nothing was retuned. The 20-draw smoke run's 0.05σ
  "without" miss was not a fit to judge, and the full fit contradicts it.
- **Where the first run's divergences sit (diagnosis, nothing changed).**
  A refit with the same settings reproduced the counts exactly (39 and
  66). BFMI is 0.78–1.08 per chain, and one draw in 4,000 reached the
  maximum tree depth, so this is neither an energy nor a tree-depth
  problem. The divergent draws aren't concentrated in `gamma_fourier`: its
  largest shift is 0.61 posterior sd without the experiment and 0.29 with
  it. They gather on north search's `saturation_lam` and `saturation_beta`,
  the tested cell. Without the experiment they sit at high lam, high beta
  and high carryover. With it, the test pins the pair to a thin curved
  ridge: lam explains 97% of log beta's spread (16% without). Beta falls
  from 0.49 to 0.10 as lam goes from 0.27 to 2.42, then rises to 0.36 at
  lam 7.3. 36% of the divergences fall in lam's outer 10%, against 10%
  for an even spread: 12% of draws there diverge, 2.3% elsewhere.
  Scalar correlations miss the ridge (r = +0.01 with the experiment), so
  pair plots are what show it.
- **The planted checks had the wrong sampler setting.** They copied 0.9
  from hb's code default, while every shipped config of both engines
  samples at 0.95. Planted checks now use each engine's product default,
  and a test keeps the code defaults and the configs in step
  (`tests/test_sampler_defaults.py`).
- **Seed 14 across engines and runs** (measured −40,586, σ 812; the
  same criteria in every run). All runs stay on record:

  | Engine, run | target_accept | Miss without | Miss with | Divergences without / with | Max R-hat without / with | Judged |
  | --- | --- | --- | --- | --- | --- | --- |
  | hb (on record) | 0.9 | 35.7σ | 0.04σ | not recorded | not recorded | not judged on convergence (not checked at the time) |
  | hb, reproduction of the recorded run | 0.9 | 32.04σ | 0.00σ | 24 (1.2%) / 58 (2.9%) | 1.012 / 1.021 | no: both FAIL |
  | hb, run at the product default | 0.95 | 36.26σ | 0.02σ | 0 / 0 | 1.006 / 1.012 | met all three criteria (PASS / REVIEW) |
  | PyMC-Marketing, run 1 | 0.9 | 56.56σ | 0.06σ | 39 (2.0%) / 66 (3.3%) | 1.012 / 1.029 | no: both FAIL |
  | PyMC-Marketing, run 2 | 0.95 | 64.52σ | 0.01σ | 10 (0.5%) / 37 (1.85%) | 1.008 / 1.012 | no: with-experiment fit FAILs |

  At 0.95 the with-experiment fit keeps the same ridge: lam explains 97%
  of log beta's spread on north search, and 51% of its divergences fall
  in lam's outer 10% (46% at the high end). 9.5% of draws there diverge,
  against 1.0% elsewhere. BFMI is 0.83–0.93 per chain, with no
  maximum-depth hits. A higher target_accept roughly halves the
  divergences but doesn't remove the ridge, so I'm not tuning it further.
- **hb's reproduction (2026-12-11) isn't identical to the record**
  (medians −66,591 and −40,586 against −69,572 and −40,618). The
  settings and data are the same, but the check samples chains in
  parallel, and PyMC is bit-identical only on one core
  ([reproducibility](reproducibility.md#pymc-hb)). Its sampler
  statistics show that at 0.9 both of hb's fits fail the standard on
  divergences, so hb's seed-14 result on record wouldn't have been
  judged under the convergence criterion added since. The misses go the
  same way as the record's.
- **hb has the same ridge; at 0.95 it stays within the divergence
  limit.** With the experiment, north search's lam explains 98–99% of
  log beta's spread in hb too. At 0.9, 69% of that fit's divergences fall
  in lam's outer 10%. The fit without it diverges somewhere else: at a
  low intercept against a high search effect. At 0.95 neither hb fit has
  a divergent draw (BFMI 0.80–1.05), and the check meets all three
  criteria. The experiment fit is REVIEW (R-hat 1.012), not clean. PyMC-Marketing
  at 0.95 keeps 1.85% on the same ridge. So the ridge comes from the
  experiment in both engines, but only PyMC-Marketing's parameterization
  still breaks the sampler at the product default.
- **Seed 15: search confounded with hidden demand** (criteria written
  before any fit; both engines at target_accept 0.95). Measured −35,508
  (σ 710).

  | Engine | target_accept | Miss without | Miss with | Data-only error | Health without / with | Judged |
  | --- | --- | --- | --- | --- | --- | --- |
  | hb | 0.95 | 66.98σ | 0.04σ | +134% (overstates) | REVIEW (1 divergence, R-hat 1.009) / PASS (0, 1.007) | met all three criteria |
  | PyMC-Marketing | 0.95 | 100.07σ | 0.05σ | +200% (overstates) | REVIEW (4, 1.013) / REVIEW (4, 1.008) | met all three criteria |

  The expected overstatement was about 1.9× from the regression
  stand-in; the data-only fits predict 2.34× (hb) and 3.00×
  (PyMC-Marketing) the measured lift. Here the experiment fit stayed
  under the divergence limit (0.2%), unlike seed 14's, so the ridge
  doesn't always break the sampler. The
  experiment brings it to within 0.04σ. `diagnose_data` didn't flag
  search on this data (seasonal share 0.60), which is the limitation
  the v0.12 check addresses.

## A baseline prediction needs a hand check that doesn't share its code

Phase 2's baseline reads each before fit's prediction of business E's TV
go-dark with the same function the likelihood will observe. If that
function had a mistake, the baseline and the calibrated arm would share
it, and comparing them would hide it. So each engine has a hand check:
one draw recomputed from the model's full mean with the change undone.
- **hb:** `_predict` with the lagged spend changed in every lag.
- **PyMC-Marketing:** `channel_contribution` evaluated twice with
  `pm.set_data`, not the graph clone.

The checks agree to 4e-16 and exactly. With the shared function shifted
by one week, they disagree by 2.8e-2 and 1.1e-2, and a test that
recomputes the stored draws from the saved models fails too.

Details that cost a run:
- A loaded PyMC-Marketing model's `target_scale` is a graph variable.
  Read it with `.values.eval()`.
- One draw of a posterior is selected with `isel(chain=[c], draw=[d])`.
  Stacking and renaming back to `draw` conflicts with the existing
  coordinate.
- The truth is read only in the final comparison step. A test watches
  every file opened during the predictions for any name containing
  "truth".
- To look for absolute paths, reuse the committed-data scan's
  `LOCAL_PATH` instead of writing a new pattern.

## A calibrated fit must stop when it finds no usable test

`"experiments": "auto"` reads `MMM_EXPERIMENTS`, or else the folder
`experiments/` beside the output folder. Business E's registry is
`data/business_e/experiments`, so its exports go to
`data/business_e/<arm>`. Before the phase 2 refits, I checked the
registry pull with an output folder in `results/`. It found no registry,
and hb and PyMC-Marketing returned the config unchanged, so the
"calibrated" fit would have been the before fit again, with nothing
said. Only Meridian's converted prior stopped, and only for an empty
registry.

Now every engine follows one rule. A config that asks for calibration (a
`calibration_method`, or `"experiments"` set itself) and finds no usable
test stops. The error names the folder it looked in, how it chose it,
and each test's reason for not being used. `"allow_uncalibrated": true`
is the explicit way out, and it leaves a note in the export. Each run
record names the registry folder the fit read. Before a calibrated fit,
check the pull with the real output folder: which tests it uses, and
that they are the tests the plan names.

## A noisy go-dark fixes the test window, not the curve

On business E, I fitted hb and PyMC-Marketing with Atlantic's TV go-dark
as a likelihood (10 measured weeks; se 100,597 on a true lift of
−176,028). Each prediction of the test moved toward the readout by about
the share the prediction's own spread suggested: s² ÷ (s² + se²), 0.095
for hb and 0.262 for PyMC-Marketing. The observed shares were 0.102 and
0.284. hb's error fell 10% (small move). PyMC-Marketing's fell 28%,
against 25% needed, with its interval covering the truth ("helps", 3
points over the line).

TV's ROI barely moved: 6.13 → 6.05 (hb) and 6.13 → 5.69
(PyMC-Marketing). That is still about 4 times the true direct ROI
(1.36). Neither 90% interval covers the direct ROI or the switch-off ROI
(3.34). The fits matched the test through one region's 10 weeks and kept
the rest of the curve where the confounded data had put it.

- Before a calibrated refit, estimate how far it can move a prediction:
  s² ÷ (s² + se²). On E, that estimate was right within a few points.
- Judge what a test constrains: the lift in its own regions and weeks.
  A short, noisy go-dark doesn't correct a channel's average ROI. To
  move the curve, design a test that reaches the spend levels the
  average depends on (D's heavy-up).
- A "helps" just over the line on one run is weak evidence. Report the
  margin with it.

## A heavy-up on a saturated channel can't be measured

For business D, phase 2 needed a TV heavy-up whose true per-dollar lift
was at most half TV's direct ROI (0.40 or less against 0.80). Only then
would lift ÷ spend and the in-model likelihood point different ways.
The extra spend has to land on the flat top of the curve to meet that.
There it adds little lift: at most about 1.5 times the placebo noise's
sd, because the noise grows with the measured window as fast as the
lift does.

I sized every lever the design tool supports: flight, heavy-up size,
geo split, number of treated geos, cool-down, and several flights. The
best design reached assurance 0.12 under the true lift, against the 0.80
bar. The plan has the table.

- Before planning a calibration on a test, size the test under the
  truth where it's known. A condition that makes a test informative
  (a low per-dollar lift) can also make it unmeasurable.
- Don't move the bar or the condition to rescue a design. Record that no
  detectable design exists. That is a product result: the design tool
  flags the test before anyone pays for it.

## Read a percentage one way or refuse it

*2026-12-13, v0.12.* `max_change_pct` and `spend_change_pct` took
either a share or a percentage. The first rule, "decimals are shares,
whole numbers are percentages", read 1.5 as ±150% and 2 as ±2%: two
neighbouring inputs differing by a factor of 75.

The rule now:
- values in (0, 1) are shares;
- whole numbers of 2 or more are percentages;
- exactly 1, and any non-integer above 1, are refused, with a message
  that gives both spellings ("0.015 for 1.5%, or 150 for 150%").

`spend_change_pct` follows the same rule for either sign. -1 stays a
go-dark, and the result says "read as -100%: the channel goes dark".
`tests/test_change_limit.py` covers 1, 1.5, 2.5 and the go-dark. With the
refusal removed, five tests failed.

## A stand-in value sets the simulation's size

`design_experiment` handed the placebo check `alt or [0.0]` when it had no
expected effect, meaning "no effect to simulate". But
`placebo.operating_characteristics` ran min(null draws, effect draws)
simulations, so the one stand-in value cut 4,000 simulations to one. The
false positive rate, which doesn't depend on the effect at all, was then
the share of one decision: 0% or 100%. It showed on business C as
`"simulations": 1` for a tv x search 2x2 test read with a model that has
no synergy term, with a rope passed in; the design said "0% false
positive rate".

Now (2026-12-14, v0.12):

- the null is simulated on every null draw, whatever the number of effect
  draws; the alternative on the effect draws there are
  (`alternative_simulations` beside `simulations`);
- with no effect draws the alternative's rates (assurance, right sign,
  indeterminacy, called null) are None, and the design says only the
  false positive rate is known;
- a rate from a single simulation is refused in either arm.

With null and effect draws of the same length the results are unchanged
for a seed: the draws are taken in the same order, and a test recomputes
them by hand. One existing test passed a single effect draw for a check
of something else (the likelihood weight); its input is now 200 draws,
its assertions unchanged.

Tests: `tests/test_design_no_effect.py`. Before the fix seven of its
eight failed.

## A check nothing reads isn't a check

The placebo readout (`placebo_did`, for a test with one treated geo)
ended by writing two things about itself into its result: a
`false_positive_check` (each placebo held out in turn; do the intervals
exclude zero more often than 10% plus the binomial allowance?) and a
`warning` when it had fewer than 20 effective placebos. Only the script
that builds business E's validation table read them. `analysis.analyze`,
the tool and the command didn't, so a readout that failed its own check
was registered and the next fit of every engine calibrated on it.

Now (2026-12-14, v0.12) `placebo_did.check_problems` turns the two into
sentences, the readout carries `complete` and `check_problems`, the
analysis puts a failed one in its summary (`readout_complete: false`),
and `analysis.not_registered_note` keeps it out of the registry with the
reason. A check missing from the result counts as a problem: it wasn't
run, which isn't the same as passing. The decision and what was rejected
are in [DECISIONS.md](../DECISIONS.md).

What I'd do differently: when a check is added, its test should show that
a failure changes what happens next (here, that the registry is
unchanged), not only that the check's fields are present. The v0.11 test
asserted `fp["passes"] == (fp["excluded_zero"] <= fp["allowed"])`, which
is true whether or not anyone acts on it.

Tests: `tests/test_placebo_checks.py` (13 of 14 failed before the fix;
with the note switched off in memory, the four registration tests fail).
The stand-in placebo result in `tests/test_experiments.py` now carries
passing checks, as a real one always does; no assertion changed.

## A missing spread isn't a spread of zero

`registry.calibration_se` returns sqrt(se² + tau²), with
`tau = float(est.get("structural_sd") or 0.0)`. A record without the field
therefore calibrated on its method's standard error alone. That is what
the arithmetic should do, but nothing said it had happened, and the
module docstrings, the docs and the exports all describe the full
formula. `analysis.build_record` writes the field only when the design
carried a reliability check, and a record registered by hand or from a
CSV has it only if someone typed it. Business E's four readouts have
none.

I decided (2026-12-14, v0.12) the test still calibrates and the fit's
calibration record says so: `registry.spread_note` gives one note per
used test, added in `registry.calibration_for`, so every engine and route
that goes through it carries the note into `calibration_experiments`. A
recorded `structural_sd` of 0 gets no note: someone measured it. A test
that isn't used (out of period, excluded, refused by the engine) gets
none either.

Tests: `tests/test_calibration_inputs.py` (5 of 8 failed before the fix).

## A second route must call the first route's function

Meridian's converted prior (`converted_prior.convert`) draws the measured
lift, divides by the uncalibrated fit's prediction and multiplies the ROI
draws. It drew the lift from Normal(estimate, `lift.se`). Every other
route (lift rows, ROAS rows, the plain ROI prior, the synergy and
in-model likelihoods) takes its uncertainty from
`registry.calibration_se`, which adds the structural spread. So a test
with a `structural_sd` gave Meridian a narrower prior than the same test
gave the other engines. It went unnoticed because business E's records,
the only ones this route has run on, have no `structural_sd`.

Now (2026-12-14, v0.12) `convert` calls `calibration_se`. Two details:

- With no spread (absent, or 0) it passes `se` itself to the draw, not
  `sqrt(se * se)`, which can differ in the last digit. The committed
  business E export therefore still rebuilds exactly
  (`test_the_lognormal_family_still_reproduces_business_es_committed_export`).
- The converted record's `measured` block states `se`, `structural_sd`
  and `calibration_se` when the record has a spread, and is unchanged
  when it has none.

A wider lift can fail the route's own gate. With a spread the size of its
se, business E's TV go-dark has a positive ratio on 88% of draws, under
the 90% the route needs (97.5% as registered), and is refused with that
reason. That is the gate working: I found it because my first test used
that spread.

Tests: `tests/test_calibration_inputs.py` (6 failed before the fix): a
record with se 300 and spread 400 gets exactly the prior a record with se
500 gets, in all three families.

## An argument only tests pass

`registry.lift_rows(r, geo_level, national_x=None)` gives a national model
one lift row, at "the channel's national weekly spend before the test when
given, else the treated geos' total". `calibration_for` took a
`national_x` mapping and handed it down. `calibrate._pull`, the only
caller outside the tests, never passed one. The test that covered it
called `calibration_for` directly with `national_x={"tv": 50000}`, so the
feature looked tested.

The effect: a national PyMC-Marketing fit calibrated from the registry
told the model "raising weekly spend from the treated regions' total by
delta_x changes the outcome by delta_y", on a curve whose x axis is
national spend. That is a lower point than the test was run at. Robyn
gets the same row and ignores `x` (it reads the window and the spend
change), hb and geo-level PyMC-Marketing get a row per treated geo, and
the ROAS and in-model routes don't use `x`.

Now (2026-12-14, v0.12) `calibrate.pull_for_fit` gives the pull the data
file, the date column and each channel's spend columns when the model is
PyMC-Marketing without a geo column, and `calibrate.national_levels`
reads, for each matching test, the channel's average weekly spend over its
last 13 on-air weeks before the test's start. The definition and what I
rejected are in [DECISIONS.md](../DECISIONS.md). The calibration record
says which spend each row sits at. When the figure can't be read (an
empty value in the weeks used, no week before the test, or a national
figure below the record's treated spend) the test is left out with the
reason, and a config that asks for calibration stops. My first version
kept the row at the treated spend with a note; the review pointed out
that this calibrates on a level known to be wrong, which a note doesn't
fix.

Check for the next one: for each optional argument of a function in
`src/`, find a caller in `src/` that passes it. An argument only tests
pass is covered and unused at once.

Tests: `tests/test_calibration_inputs.py` (7 of 8 failed before the
first version of the fix; the tests of leaving a test out, the ROAS and
in-model routes on a national model, and a row the config supplies itself
were added after the review).

## A check at registration doesn't cover records already registered

"A check nothing reads isn't a check" (above) made a placebo readout that
fails its own checks a readout, not a record: it is no longer registered.
That closed the door for new results only. A registry written by 0.11
can hold such a record, complete with the failing counts in
`analysis.methods.placebo_did`, and `registry.matching` handed it to
every engine as before. I listed this as "not covered" at the time,
because `registry.py` wasn't mine to change that day.

Now (2026-12-14, v0.12) `registry.placebo_problems` runs
`placebo_did.check_problems` on the readout stored in a record, and
`matching` skips the record with the reason when it finds a problem: a
failed false positive check, fewer than 20 effective placebos, or either
check missing. It doesn't matter which method's estimate was registered:
under `differ_in_certainty` that can be CausalPy's, and the placebo
readout is still one of the two the result rests on. A record entered by
hand has no analysis block, so it isn't screened: that is the manual
decision the note tells people to make. `analysis.earlier_result_note`
asks the same function, so a refused analysis no longer says "calibration
still uses" a revision that calibration now skips.

The rule for next time: a check added where data is written needs its
twin where the data is read, or everything written before the check
passes unexamined.

Tests: `tests/test_calibration_inputs.py` (12 of 14 failed before the
fix; the test of the earlier-revision wording was written after it).

## A field with two forms has one reader

v0.12. `calibration_experiments` in `model_info.json` is a list of the
registry tests a fit used in older exports, and a dict (`used`,
`notes`, `registry`, `converted`) in newer ones. An earlier v0.12 fix
made grading and the carry-forward read it through
`export_common.calibration_tests`. Four readers still called `.get` on
it and stopped on a list:

- `calibrate.converted_channels`, when any export loads;
- `dashboard.calibration_payload`, the Channels tab's calibration column;
- `dashboard.register_payload`, the register's "calibrated" column;
- `history.build_record`, the run history.

A list now counts as the tests used, with the registry searched, so the
dashboard says "calibrated by …" for those channels, never "calibration
off".
`tests/test_calibration_list_form.py` writes business E's
`pymc_likelihood` export with its record as a list. Each of its three
tests failed before the fix: the load first, then the dashboard at the
calibration column, then the history.

When a field has two forms, grep for every reader of it, not only those
in the change at hand.

## A treated region left out of the spend

*2026-12-15, v0.12.* `registry._check_spend` refused a region in
`spend.x` or `spend.delta_x` that wasn't in the test, and never looked
for one that was in the test and missing from the spend. The lift is the
total over every treated region, so the return (lift ÷ spend change)
came out too high: 2.0 for a true 1.0 with half the spend left out. Both
maps must now name every treated region, with 0 where nothing changed.
Records written by 0.11 aren't validated when they are read, so
`matching` checks them again and skips one with the reason (the rule of
[A check at registration](#a-check-at-registration-doesnt-cover-records-already-registered)).
The four committed records name every region.

## A test must measure what the model explains

Calibration matched a test to a fit by channel, weeks and geos only. An
orders test in euros therefore calibrated a revenue model in dollars, with
no note. `registry.measured_for` now compares the outcome, the currency
and the source. Two things made this hard to see:

- Results registered from the geo data always said `"revenue"`, whatever
  the outcome column held. They now carry the column's name.
- Most configs give no currency. A missing value can't be compared, so
  the test is used and the note says what wasn't checked.

## CausalPy's score can't fail

`sc.score` is a Bayesian R² (a ratio of variances), which is above 0 even
for weights that follow nothing. A check on it could never fire. The
check uses the ordinary R² of the posterior mean on the weeks before the
test, which falls below 0 when the treated geos' own average would have
done better. On a made-up panel where the geos share a season, CausalPy
0.9 gives 0.92 on this measure and 0.90 on its own.

## One rule, every caller

Two rules existed and were applied in one place each: budget answers left
out unreliable models, and `analyze_experiment` kept placebo windows clear
of other tests. Test designs, the ranking and the analysis command did
neither. A rule about which models or weeks count belongs to everything
that pools models or picks placebo windows, so search for those when
adding one.

## Take each design type through to the registry

`design_experiment` and the readout both handle a creative swap, but
`registry.validate` refused its record: the spend check wants a change in
spend, and a swap has none. Each step had tests, and none took one design
through all of them. The registry now accepts the record and marks it
excluded from calibration, since every engine reads a test as outcome per
change in spend. `matching` leaves it out as well, for a record edited
later.

## A zero the data never measured

Four results read as "nothing there" when nothing had been looked at:

- Spend on a channel with no touchpoint in any journey gave a multi-touch
  return of 0. It now gets no figure and a warning. A channel seen only in
  journeys that didn't convert keeps its 0.
- `get_run_history` with a channel no run holds returned no flags, which
  reads as "no estimate moved".
- The ARIMA benchmark silences statsmodels' warnings, so a fit that didn't
  converge looked like any other. The fit's own record
  (`mle_retvals["converged"]`) is now exported.
- The dashboard matched one wording of the notes on tests left out, so a
  test refused for any other reason disappeared and its channel read "not
  calibrated".

Reading those notes had its own traps, found in review. One test can have
two: a caution ("is used, but…") and then the refusal, so the first note
isn't always the reason. A planned test was noted as outside the data
period, which hid that it hasn't run; `matching` now checks for a result
first. And a test the config supplies itself can be refused by the
registry and still have calibrated the fit.

Tests: `tests/test_silent_results.py`.

## A walk back that runs out of weeks says so

*2026-12-20, v0.12.1.* The audit logged the walk back over on-air weeks in
`calibrate.national_weekly_spend` as unbounded. It wasn't, in the sense of
looping: it goes over the weeks in the file before the test, newest first,
so it stops at the start of the data. But when the data started a few
weeks before the test, it averaged however many on-air weeks it found and
called the result the channel's level over its last 13. A test five on-air
weeks into the data calibrated at a level from five weeks, with nothing to
show it.

The walk now returns how many weeks it averaged (`national_on_air_spend`),
and the calibration record gets a note when that's fewer than 13. The level
is still used: five weeks of real spend are a better level than the
treated regions' spend, which is the only alternative. The note lets the
reader weigh it.

Tests: `tests/test_calibration_inputs.py::test_running_out_of_on_air_weeks_is_said_plainly`.

## A seasonal channel moved in time stays seasonal

For the model's A/A-style placebo check I planned a fake channel made from
a real channel's spend moved half the series later, checked to correlate
at most 0.1 with every column the model uses. On business F that passed
(TV, 78 weeks, |r| 0.073). On D and E it couldn't: moving a seasonal
series changes the phase of its season, not its power, so it always lines
up with the yearly sine or cosine. TV's best shift still gave 0.29 on D
and 0.20 on E, and no channel passed on E at any shift.

Shuffling 4-week blocks, a separate seeded shuffle in each region, breaks
the season and keeps flights within a block: D passed at seed 0 (0.049)
and F at seed 0 (0.085). E's bound needed raising before any fit. With 4
regions × 39 blocks, chance correlations alone are about 2 / sqrt(156) =
0.16, so a bound of 0.1 asks for luck (10 seeds gave 0.12–0.26).

Rule: check a constructed placebo against the season before relying on
it, and set its bound from the sample size, not a round number.

## The A/A weeks come before the test's own weeks

The design's A/A period started the week after the data, and so did the
planned record's test window. Reading the A/A by default would have read
the test's first weeks, and the test's window would have held the
unchanged A/A weeks, diluting the lift. The code review found it; no test
had, because each test checked its own half. `plan_record` now starts the
test after `aa_period.end_date`, and `tests/test_experiments.py` checks
the dates against the A/A weeks.

Rule: when a new step puts weeks before another, test both dates in one
assertion.

## A model can count one thing and return another

A Meridian config with a `revenue_per_kpi` column counts orders and gives
its ROI in revenue. The outcome check (0.12) compared a test with the count,
so it accepted the orders test, whose orders per unit of spend then became
an ROI prior in revenue: 0.025 for a true 2.0 at 80 per order. It refused
the revenue test. Before 0.12 nothing was compared, and the orders test went
in the same way, back to 0.9.0.

- **Compare units where the number is used.** What matters for a prior is
  the unit of the prior (ROI in revenue), not the column the model is
  fitted on.
- **Run each release to date a fault.** The check looked the same from
  0.12.0, which suggested the fault began there. Running every tagged
  release on the same two tests showed it was three minor versions older.
- **Guard where the prior is built as well as where tests are matched.** A
  test can also be written straight into a config, and scripts call
  `build_model` on their own.

## A sentence that drops a sign hides a wrong one

*2026-12-30 · v0.12.4.* A test that switches a channel off loses outcome and saves
spend. `recommend_next_measurement` divided the outcome lost by the size of the
spend saved, so `model_roi` gave TV −2.60 and −5.35 where both models say it
brings in money ([issue 188](https://github.com/dataloton/rapid-mmm/issues/188)).
The sentence beside it said 2.60 and 5.35, because `model_split` compares sizes. It
was written for those negative figures, so it hid the fault.

The division now keeps the sign of the spend, and the sentences print the figure as
it is. Otherwise a channel that every model says loses money would still read as one
that pays. A test asks for the same sign when a test adds spend and when it takes
spend away. Read a field next to the sentence about it: two that differ can't both
be right.

A sentence can also give the direction twice. `design_experiment` always wrote that
going dark is "expected to lose" outcome, and with a channel that takes outcome away
it said "lose -81,041" ([issue 197](https://github.com/dataloton/rapid-mmm/issues/197)).
When the verb says which way it goes, choose the verb by the sign and print the size.
