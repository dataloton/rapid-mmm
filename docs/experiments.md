# Experiments on business C

Sample business C (`data/business_c/`) was planned as the demo for
closing the loop: design a test, analyse it, register it, refit every
engine with it, and compare. It's simulated from known parameters
(`truth.json`), so every step can be checked against the truth. Its data
stay as they are: they're a realistic stress test, and the problems below
are what real data look like. Back to [validation](validation.md) or the
[README](../README.md).

**What v0.9 ships (decided 2026-12-09).** No test is registered in v0.9.
It ships the "before" arm (each engine fitted without experiments) and the
carryover finding below: the
[carryover grid](#carryover-grid-dark-weeks--cool-down-2026-12-09), the
reconciliation of a go-dark test with switch-off ROI, and "no practical TV
design meets the rule". ~~Register the TV test, refit the data-only and
calibrated arms, and compare the three arms.~~ *Superseded 2026-12-09:*
the data-only and calibrated arms and the three-arm loop demo
[move to v0.11](#planned-for-v011), on the flagship business D, after
calibration targets what an experiment measures. The committed configs
`data/business_c/configs/*_data_only.json` and `*_calibrated.json` are
v0.11 inputs, not run in v0.9.

## What the data can't separate

Details and numbers are in
[validation.md](validation.md#identification-what-the-data-can-and-cant-tell).

- **TV's curve shape.** TV airs in the same weeks in every geo, at 2.0–2.6×
  its mean spend when on, so the data show its return at one spend level
  (and at zero). That's realistic for national TV. The return at that level
  is well identified; the curve's shape away from it isn't (3 distinct spend
  levels, 1.42× range: "not identifiable from this data").
- **Search against the baseline.** Search varies only 13% week to week
  within a geo, so its effect trades off against the intercept (correlation
  −0.37 in hb).
- **Search against the season.** Search spend follows national
  seasonality, so how a model fits the season decides how much it credits
  to search.
- **Geo data add little** when every geo follows the same national plan in
  fixed shares: 16 geos repeat one pattern rather than giving 16
  independent views.

## Decisions for the test plan

- **No fully converged posterior model of TV exists for this data.** Under
  the shared convergence standard, hb is "Not reliable" (2.3% divergent
  draws). The pooled PyMC-Marketing fit at tune 1,500 is "Usable with
  caution" (R-hat 1.014 and 0.65% divergent, both reviews). Meridian's
  before arm is "Usable with caution" (R-hat 1.024; its export had no
  divergence count, which the exporter now records). Robyn has no
  posterior.
- **The TV go-dark test: "designed from engines rated Usable with caution
  (Meridian, PyMC-Marketing); none fully converged".** "Usable with
  caution" counts for the design; "Not reliable" doesn't (my
  decision, 2026-12-08). It replaces the earlier label, "no engine passes
  health on this data; design based on the best-identified quantity". The
  quantity is still TV's return at its observed spend level, not its curve:
  a go-dark test measures exactly that return, so the design doesn't depend
  on the unidentified shape. Robyn's 0.70 is reported as a separate
  scenario, not the sizing rule. Scenarios and plans that move TV to new spend levels
  stay flagged (`extrapolation` and `curve_shape` on the channel's row).
- **The TV design waits for the half-saturation refit.** The committed hb
  fit (`data/business_c/hb_before`) was fitted with v0.8's `lam`
  parameterisation and re-exported only to add the new labels; its export
  says so (`notes.model_version`: v0.8, pre-half-saturation, superseded),
  and `design_experiment` warns when a superseded model feeds a design. It
  isn't used for the TV test design. That waits until the recovery tests
  pass with half-saturation and business C's hb arms are refitted with it.
- **A scale-up test would show TV's curve.** `recommend_next_measurement`
  adds a scale-up candidate for every channel whose shape fails the
  spend-level rule. Its ranking scores only what a test settles about ROI,
  so what a scale-up teaches about the curve is stated beside it, not given
  a made-up value.
- **Search: the models disagree in opposite directions.** Against a true
  switch-off ROI of 3.60, Meridian puts search at 9.57 and PyMC-Marketing
  at 8.98 (7.03 unpooled), both inflated by search's correlation with the
  season; Robyn puts it at 0.57 and hb at 1.46, both understated. Averaging
  can't fix that; a search test can. `recommend_next_measurement` names
  wide splits (highest at least 1.5× the lowest in size, or any
  disagreement on the sign).
- **A search test is ranked honestly, not by agreement alone.** With only
  the two "Usable with caution" engines, Meridian and PyMC-Marketing agree
  on search (8.7 and 8.0 per unit of spend in a 4-week test), so a ranking
  by disagreement puts the search test last of three. Agreement isn't
  evidence when both models see the same confounded data. Meridian's own
  review flags search (and social) for potential confounder bias, so the
  recommender now adds a bias check to flagged channels: it says the
  ranking understates the test, and gives the chance the test would show a
  true ROI of half the models' average. For search that chance is about
  100% (the truth, 3.60, is 43% of their average, 8.34).
- **Business C is the first test case for v0.11's confounding
  sensitivity**: search's correlation with the season is exactly what that
  check should catch.

## The TV go-dark design (not registered in v0.9)

No design meets the rule, so no TV test is registered in v0.9 (see the
carryover grid below).

Labelled **"designed from engines rated Usable with caution (Meridian,
PyMC-Marketing); none fully converged"**. The sizing rule (mine,
2026-12-08): the shortest test with assurance of at least 80% under the
more pessimistic usable engine (PyMC-Marketing, ROI 1.04) **and a false
positive rate of at most 5%**. Robyn's 0.70 is a separate scenario.
In v0.9 general designs kept `MAX_FPR` at 10%; this rule was stricter
because the test's result calibrates every engine's TV estimate and so
steers TV's budget, so a false "TV pays back" would spread to all of
them. From v0.10.0, 5% is the default for every design
([below](#the-v0100-defaults-5-and-every-placebo-window)).
Treatment and control are 8 matched geos each (g01, g03, g08, g09, g10,
g12, g13, g16 treated); the placebo-in-time check ran as usual (seed 0,
4,000 simulations).

**The error rests on 6 placebo windows** (v0.9's default). Every
assurance and false positive figure below comes from 6 pre-period windows
of business C's history, so treat them as approximate. The design output
says so (`reliability.placebo_windows`, `reliability.caveat` and the
summary). From v0.10.0 the default uses every window, worth 9
non-overlapping ones here
([below](#the-v0100-defaults-5-and-every-placebo-window)).

**This test answers "does TV pay back?", not "is TV's ROI 1.04 or
1.33?"** The chance that its 90% interval excludes the other engine's
expected effect when one engine is right (the design's own `separation`)
is 35% at 4 weeks and at most 50% (16 weeks). With twice the geos it would
be 44% to 60%, and with four times (64 comparable geos, which business C
doesn't have) 53% to 72%, both approximations. No size available here
reaches 80%.

**Only TV's on-air weeks count.** TV was on air in 45 of business C's 104
weeks, in 7 flights (median 5 weeks, longest 16). The spend saved is the
treated geos' average over TV's last 13 on-air weeks (4,416 a week), and
each engine's response is its period response over its 45 on-air weeks.
The test is assumed to run in weeks TV would be on air;
`design_experiment` states this as the test calendar, warns when a window
is longer than TV's median flight, and takes `planned_on_air` and
`planned_weekly_spend` to replace the history proxy with the real plan.

Checks on the 8-week design (`scratch/tv_design_checks.py`):

- **Expected lift by hand.** ROI × 4,416.09 × 8: Meridian 1.3323 → 47,068,
  PyMC-Marketing 1.0448 → 36,911. The design gives 46,987 and 36,913. The
  design averages the draws and reads the curve at the whole period's
  average on-air week, so it differs from the hand figure by at most 0.2%.
- **The on-air correction is applied once.** PyMC-Marketing's treated
  response over the period is 206,328 (national curve × the treated share
  of on-air spend, 0.4714). Over 8 on-air weeks that is 36,681 (÷45);
  with no correction it would be 15,871 (÷104), and with a double one
  84,773. The design's 36,913 matched the single correction; the gap was
  the draw average and a period-length bug (104 weekly rows read as 103.1
  weeks), since fixed, which put every design effect about 0.8% high.
- **The error is placebo-calibrated from business C's own history**, not
  model-based: the built-in difference in differences on 6 random
  pre-period windows of `weekly.csv` (16 geos, 104 weeks). Window
  estimates range from 377 to 15,955 (sds 5,388 to 12,273); the null model
  has mean +4,757 and structural spread tau 4,495 (90%: 371 to 11,245).
  Assurance and false positives simulate decisions with that spread.

### Superseded: the sustained-level sizing (2026-12-08)

*Superseded 2026-12-09 by [the carryover grid](#carryover-grid-dark-weeks--cool-down-2026-12-09):
these figures read each curve as a sustained spend level over the test
weeks, so they overstate a short test on TV. The engine assurances (89.6%
PyMC-Marketing, 97.0% Meridian at 4 weeks) share that flaw.*

After the period-length fix (`scratch/tv_design_sizing.py`,
`scratch/tv_design_sizing_v3.json`):

| Weeks | Spend saved | False positive | Meridian (1.33) | PyMC-Marketing (1.04) | Robyn scenario (0.70) | Separation |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | 8,832 | 12.9% | 87% | 76% | 45% | 39% |
| 3 | 13,248 | 6.6% | 93% | 83% | 44% | 38% |
| 4 | 17,664 | 1.3% | 97% | 90% | 40% | 35% |
| 5 | 22,080 | 1.0% | 97% | 91% | 38% | 36% |
| 6 | 26,497 | 1.3% | 98% | 93% | 41% | 38% |
| 8 | 35,329 | 2.5% | 98% | 93% | 50% | 46% |
| 12 | 52,993 | 2.6% | 99% | 96% | 40% | 50% |
| 16 | 70,657 | 4.8% | 98% | 92% | 47% | 50% |

By this table the rule gives 4 weeks. **But the table overstates short
tests, so the test isn't registered** (see the next section).

### Carryover grid: dark weeks × cool-down (2026-12-09)

`scripts/business_c_tv_grid.py` (committed, tested; output
`data/business_c/tv_carryover_grid.json`) designs TV dark for 2 to 5 weeks,
measured over the dark weeks plus a cool-down of 0, 2, 4 or 6 weeks. Spend
in the test weeks is the generator's (each geo's average over the last 13
calendar weeks, 6,667 a week nationally). Each engine's expected lift runs
the switch-off through its own adstock and then its curve, draw by draw
with the paired adstock draw (`rapid_mmm.carryover`; each engine's own
convention). The truth is the generator's (SEED 9101, noise-free, its own
functions; the generator is unchanged).

**Placebo windows (decided 2026-12-09).** In v0.9 this applied to the
grid only; from v0.10.0 `design_experiment`, `recommend_next_measurement`
and their server tools use it by default too. Each cell's error comes from
**every eligible placebo window** of the full measured length: every start
after the training share (placebo windows can't start in the first 30% of
the history, week 32 here), stride 1, ending before the test. That's 73
minus the measured weeks: 71 windows at 2 weeks, 62 at 11. Overlapping
windows aren't independent draws, so the null model weights each window's
likelihood by separate ÷ overlapping windows, and sees only the separate
(non-overlapping) windows' worth of evidence. The separate count is the
honest sample size, from 36 (2 weeks measured) down to 6 (11 weeks).
Each cell is also run on the separate windows alone as a sensitivity.
A cell is flagged when it has fewer than 6 separate windows, or when the
two estimates of the noise (null sd) differ by more than 25%. Neither
flag fires on this grid; the largest difference is 17%. Within a cell
every column shares one ROPE (the default from the engines), so the
false positive rate is the cell's. The JSON records sha256 hashes of the
code and exports it came from (`inputs_sha256`).

Engines: **Meridian** (adstock 0.52, 90% 0.41 to 0.62; 9 lags,
normalised; from its re-export, 2026-12-09) and **PyMC-Marketing**
(adstock 0.43, 90% 0.33 to 0.51; 8 lags, normalised). The generator's is
0.6 over 8 lags. Robyn is a separate scenario (point estimate).

| Dark | Cool-down | Windows (separate) | False positive | Meridian | PyMC-Marketing | Truth | True share captured | True lift | Meridian lift | PyMC-Marketing lift | Null sd | Separate windows: FP / Meridian / PyMC-Marketing / truth (null sd) | Flags |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | 0 | 71 (36) | 0.4% | 11.9% | 11.5% | 0.5% | 57% | -2,147 | -4,809 | -4,769 | 1,311 | 0.4% / 10.8% / 10.4% / 0.8% (1,410) | — |
| 2 | 2 | 69 (18) | 1.1% | 4.8% | 3.0% | 0.8% | 87% | -3,287 | -6,843 | -6,147 | 2,451 | 0.9% / 3.8% / 2.6% / 0.4% (2,303) | — |
| 2 | 4 | 67 (12) | 1.7% | 2.8% | 2.0% | 1.0% | 96% | -3,644 | -7,384 | -6,387 | 3,721 | 1.4% / 2.2% / 1.6% / 1.0% (3,742) | — |
| 2 | 6 | 65 (9) | 3.9% | 2.9% | 2.5% | 2.4% | 100% | -3,766 | -7,545 | -6,435 | 5,495 | 4.8% / 5.0% / 4.2% / 3.6% (6,484) | — |
| 3 | 0 | 70 (24) | 0.4% | 26.7% | 21.6% | 1.1% | 67% | -4,446 | -8,567 | -8,196 | 1,835 | 1.2% / 29.0% / 24.9% / 2.2% (2,114) | — |
| 3 | 2 | 68 (14) | 1.1% | 15.0% | 8.3% | 1.6% | 91% | -6,008 | -11,024 | -9,792 | 3,088 | 1.2% / 16.1% / 9.3% / 1.7% (3,314) | — |
| 3 | 4 | 66 (10) | 2.7% | 8.6% | 4.9% | 2.1% | 98% | -6,457 | -11,674 | -10,067 | 4,777 | 4.9% / 9.4% / 6.0% / 3.5% (5,758) | — |
| 3 | 6 | 64 (8) | 4.5% | 7.1% | 5.2% | 3.6% | 100% | -6,596 | -11,868 | -10,119 | 6,842 | 4.5% / 6.6% / 4.9% / 3.5% (7,286) | — |
| 4 | 0 | 69 (18) | 0.6% | 47.7% | 35.7% | 3.6% | 76% | -7,629 | -12,751 | -11,850 | 2,451 | 0.5% / 40.2% / 28.7% / 2.9% (2,303) | — |
| 4 | 2 | 67 (12) | 1.0% | 31.4% | 15.7% | 3.0% | 93% | -9,423 | -15,445 | -13,546 | 3,721 | 0.9% / 26.4% / 12.8% / 2.3% (3,742) | — |
| 4 | 4 | 65 (9) | 2.7% | 18.6% | 9.2% | 3.2% | 98% | -9,928 | -16,157 | -13,837 | 5,495 | 3.8% / 22.8% / 13.1% / 5.4% (6,484) | — |
| 4 | 6 | 63 (7) | 5.5% | 13.3% | 8.5% | 5.1% | 100% | -10,064 | -16,363 | -13,889 | 7,886 | 6.8% / 18.4% / 11.8% / 7.1% (8,633) | — |
| 5 | 0 | 68 (14) | 0.4% | 62.9% | 47.6% | 8.6% | 81% | -11,296 | -17,172 | -15,604 | 3,088 | 0.7% / 61.8% / 46.8% / 10.1% (3,314) | — |
| 5 | 2 | 66 (10) | 1.8% | 48.5% | 27.5% | 7.7% | 95% | -13,272 | -20,000 | -17,346 | 4,777 | 3.3% / 42.5% / 24.8% / 8.5% (5,758) | — |
| 5 | 4 | 64 (8) | 3.2% | 32.3% | 16.2% | 6.7% | 99% | -13,794 | -20,747 | -17,642 | 6,842 | 3.1% / 29.0% / 14.6% / 6.4% (7,286) | — |
| 5 | 6 | 62 (6) | 5.9% | 23.9% | 13.8% | 8.3% | 100% | -13,929 | -20,953 | -17,695 | 9,287 | 5.7% / 31.8% / 19.4% / 10.7% (8,646) | — |

#### Superseded: PyMC-Marketing only, before Meridian's re-export (2026-12-09)

*Superseded 2026-12-09 by* the table above. Meridian was left out ("no
adstock in export; re-export pending"). Adding it changes no lift, true
share or null sd. It does change the ROPE, which comes from the engines'
expected lifts: it rises 0–7% (at 5 dark weeks, 3,128 to 3,292 with no
cool-down and 3,546 to 3,789 with 6 weeks). So the false positive rates
and every assurance, the truth's included, move a little: the truth's
best goes from 9.4% to 8.6% (5/0).

| Dark | Cool-down | Windows (separate) | False positive | PyMC-Marketing | Truth | True share captured | True lift | PyMC-Marketing lift | Null sd | Separate windows: FP / PyMC-Marketing / truth (null sd) | Flags |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | 0 | 71 (36) | 0.4% | 11.5% | 0.5% | 57% | -2,147 | -4,769 | 1,311 | 0.4% / 10.4% / 0.8% (1,410) | — |
| 2 | 2 | 69 (18) | 1.1% | 3.1% | 0.8% | 87% | -3,287 | -6,147 | 2,451 | 0.9% / 2.8% / 0.4% (2,303) | — |
| 2 | 4 | 67 (12) | 1.8% | 2.0% | 1.1% | 96% | -3,644 | -6,387 | 3,721 | 1.5% / 1.6% / 1.1% (3,742) | — |
| 2 | 6 | 65 (9) | 3.9% | 2.5% | 2.4% | 100% | -3,766 | -6,435 | 5,495 | 4.9% / 4.3% / 3.7% (6,484) | — |
| 3 | 0 | 70 (24) | 0.4% | 21.9% | 1.2% | 67% | -4,446 | -8,196 | 1,835 | 1.2% / 25.1% / 2.2% (2,114) | — |
| 3 | 2 | 68 (14) | 1.1% | 8.7% | 1.7% | 91% | -6,008 | -9,792 | 3,088 | 1.4% / 9.7% / 1.8% (3,314) | — |
| 3 | 4 | 66 (10) | 2.8% | 5.0% | 2.1% | 98% | -6,457 | -10,067 | 4,777 | 5.1% / 6.1% / 3.6% (5,758) | — |
| 3 | 6 | 64 (8) | 4.5% | 5.3% | 3.7% | 100% | -6,596 | -10,119 | 6,842 | 4.7% / 5.0% / 3.6% (7,286) | — |
| 4 | 0 | 69 (18) | 0.7% | 36.8% | 3.7% | 76% | -7,629 | -11,850 | 2,451 | 0.5% / 29.6% / 3.1% (2,303) | — |
| 4 | 2 | 67 (12) | 1.0% | 17.1% | 3.2% | 93% | -9,423 | -13,546 | 3,721 | 1.0% / 13.6% / 2.5% (3,742) | — |
| 4 | 4 | 65 (9) | 2.8% | 9.7% | 3.3% | 98% | -9,928 | -13,837 | 5,495 | 3.9% / 13.6% / 5.7% (6,484) | — |
| 4 | 6 | 63 (7) | 5.7% | 8.8% | 5.2% | 100% | -10,064 | -13,889 | 7,886 | 6.9% / 12.2% / 7.3% (8,633) | — |
| 5 | 0 | 68 (14) | 0.5% | 49.3% | 9.4% | 81% | -11,296 | -15,604 | 3,088 | 0.7% / 48.8% / 10.8% (3,314) | — |
| 5 | 2 | 66 (10) | 1.8% | 29.1% | 8.3% | 95% | -13,272 | -17,346 | 4,777 | 3.4% / 26.0% / 9.0% (5,758) | — |
| 5 | 4 | 64 (8) | 3.3% | 17.1% | 7.0% | 99% | -13,794 | -17,642 | 6,842 | 3.3% / 15.5% / 6.8% (7,286) | — |
| 5 | 6 | 62 (6) | 6.1% | 14.4% | 8.5% | 100% | -13,929 | -17,695 | 9,287 | 5.9% / 20.2% / 11.2% (8,646) | — |

#### Superseded: six random placebo windows (2026-12-09)

*Superseded 2026-12-09 by* the table above. The figures below rest on 6
placebo windows drawn at random (seed 0), so they move with which windows
were drawn. The best truth assurance was 23% here; it is 9% on every
window and 11% on the separate windows.

| Dark | Cool-down | Windows available | False positive | PyMC-Marketing | Truth | True share captured | True lift | PyMC-Marketing lift | Null sd | All windows: FP / PyMC-Marketing / truth |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | 0 | 36 | 17.6% | 41.9% | 22.6% | 57% | -2,147 | -4,769 | 4,910 | 0.4% / 10.4% / 0.8% |
| 2 | 2 | 18 | 3.5% | 10.8% | 3.7% | 87% | -3,287 | -6,147 | 3,627 | 0.9% / 2.8% / 0.4% |
| 2 | 4 | 12 | 3.6% | 4.5% | 3.1% | 96% | -3,644 | -6,387 | 4,721 | 1.5% / 1.6% / 1.1% |
| 2 | 6 | 9 | 10.2% | 6.6% | 6.2% | 100% | -3,766 | -6,435 | 6,724 | 4.9% / 4.3% / 3.7% |
| 3 | 0 | 24 | 9.2% | 47.6% | 17.4% | 67% | -4,446 | -8,196 | 4,816 | 1.2% / 25.1% / 2.2% |
| 3 | 2 | 14 | 3.1% | 18.1% | 5.1% | 91% | -6,008 | -9,792 | 4,478 | 1.4% / 9.7% / 1.8% |
| 3 | 4 | 10 | 2.6% | 9.4% | 3.8% | 98% | -6,457 | -10,067 | 5,603 | 5.1% / 6.1% / 3.6% |
| 3 | 6 | 8 | 10.3% | 5.8% | 4.9% | 100% | -6,596 | -10,119 | 8,064 | 4.7% / 5.0% / 3.6% |
| 4 | 0 | 18 | 2.1% | 51.9% | 12.5% | 76% | -7,629 | -11,850 | 3,627 | 0.5% / 29.6% / 3.1% |
| 4 | 2 | 12 | 2.5% | 27.4% | 7.2% | 93% | -9,423 | -13,546 | 4,721 | 1.0% / 13.6% / 2.5% |
| 4 | 4 | 9 | 7.4% | 18.3% | 7.9% | 98% | -9,928 | -13,837 | 6,724 | 3.9% / 13.6% / 5.7% |
| 4 | 6 | 7 | 12.7% | 7.1% | 5.8% | 100% | -10,064 | -13,889 | 9,261 | 6.9% / 12.2% / 7.3% |
| 5 | 0 | 14 | 2.2% | 56.5% | 19.7% | 81% | -11,296 | -15,604 | 4,478 | 0.7% / 48.8% / 10.8% |
| 5 | 2 | 10 | 1.8% | 34.8% | 13.6% | 95% | -13,272 | -17,346 | 5,603 | 3.4% / 26.0% / 9.0% |
| 5 | 4 | 8 | 7.7% | 11.9% | 6.4% | 99% | -13,794 | -17,642 | 8,064 | 3.3% / 15.5% / 6.8% |
| 5 | 6 | 6 | 14.6% | 10.6% | 7.4% | 100% | -13,929 | -17,695 | 10,610 | 5.9% / 20.2% / 11.2% |

The 2026-12-08 version of this table rounded two shares up by hand (4/2 as
94% for 93.5%, 4/4 as 99% for 98.5%); this one is generated from the JSON.

**No practical design reaches 80%** (FPR ≤ 5% and assurance ≥ 80% under
the most pessimistic usable engine, and under the truth). That holds
under Meridian, PyMC-Marketing and the truth, on every window and on the
separate windows. The best is 5 dark weeks with no cool-down: 63% under
Meridian, 48% under PyMC-Marketing (the most pessimistic engine in every
cell) and 9% under the truth. A cool-down captures nearly all
the effect but lowers assurance, because the extra weeks add more
placebo noise than lift. At 5 dark weeks, going from no cool-down to 6
weeks:
- the true lift grows 23% (11,296 to 13,929);
- the spread of the simulated null effect (null sd) grows 201% (3,088 to
  9,287);
- the true lift still rises against the ROPE (3.4 to 3.7 ROPEs), but the
  noise rises faster.

With six random windows the false positive rate jumped between
neighbouring cells (dark 4: 2.1%, 2.5%, 7.4%, 12.7%); on every window it
rises steadily with the measured length (0.6%, 1.0%, 2.7%, 5.5%).

**The "most pessimistic model" rule wasn't conservative here.**
Both usable engines expect more than the true lift in every cell:
Meridian 1.50 to 2.24 times, PyMC-Marketing 1.27 to 2.22 times. Each
one's adstock keeps more of the effect inside a short window than the
truth's (at 2 dark weeks: Meridian 0.61, PyMC-Marketing 0.70, truth
0.57). So the minimum over the two engines is still above the truth's
assurance in every cell. Robyn's scenario also
expects more than the truth at 2 and 3 dark weeks (1.16 to 1.56 times),
and 0.79 to 1.00 times at 4 and 5. With one or two engines biased the
same way, a minimum over engines doesn't bound the truth; a design passing
the rule could still fail under the truth.

**Gaps.** ~~Meridian is left out until its re-export; the grid is rerun
then, but that can't rescue the decision, since truth assurance is far
below 80% in every cell.~~ *Superseded 2026-12-09:* rerun with Meridian
(table above). As expected, the decision didn't change. The planned spend (6,667 a week nationally) is
below every on-air week in the history (45 weeks, 7,075 to 11,217), so
the engines' lifts at that level rest partly on their curves' prior
shape; the truth is unaffected. Robyn's scenario (TV theta
0.506, a point estimate with no carryover uncertainty) is at most 8.0%
(32% with six random windows).
Robyn's theta is below the generator's 0.6, so it expects more of the
effect inside the window than the truth does (the conventions differ:
Robyn's is unnormalised and infinite, the generator's normalised over 8
lags).

Where the old 89.6% went (PyMC-Marketing, 4 weeks): 90.5% sustained at the
history proxy's spend; 76.7% sustained at the planned 6,667 (a smaller
spend change); 51.9% with the adstock ramp at 6,667. With the ROPE held at
the final cell's 2,375, the sustained planned design is 81.7%, so part of
each step is the ROPE shrinking with the expected effect.

**What the test measures is not switch-off ROI.** A 4-week go-dark
measures the revenue lost in the treated geos over the measured weeks,
from TV's state at the end of the history (on air at about 9,500 a week
nationally) at the planned spend. Per unit of spend saved, in the truth:
0.61 inside the 4 weeks; 0.80 eventually (the tail ends 7 weeks later);
1.22 for 18 weeks dark; 1.52 for a sustained switch-off at the test's
spend level in the treated geos (1.47 in all geos); 1.30 for truth's
switch-off ROI over the whole history. The level isn't what lowers it (a
sustained switch-off at 6,667 returns more than 1.30, since TV runs every
week in the test but on 45 of 104 weeks in the history). The cause is
that a short dark period only partly drains the adstock: in the dark
geos it falls to 0.75, 0.45, 0.27 and 0.16 of its steady level over the 4
weeks, and on TV's concave curve (the test level sits at 1.7 times the
reference against a half-saturation of 0.8) the first part drained is the
flat top, which is worth little. A go-dark returns switch-off ROI only
once it is long enough to empty the adstock. So a calibration from this
test must target the model's prediction of the same experiment (same
geos, weeks, spend and starting state, through the adstock and curve),
not switch-off ROI. How each engine's calibration input can do that is an
open decision; no design is chosen until it is settled.

### Carryover: short tests capture only part of TV's return

*The design's assurance column below is superseded 2026-12-09 by the grid
above (it was the sustained-level reading).*

The design reads each engine's curve as a sustained spend level: it
assumes the whole effect of going dark shows up inside the test window
(stated in its assumptions). TV has strong carryover (adstock 0.6 in the
generator), so after it goes dark its effect fades over several weeks, and
a short window catches only part of it. The generator's true lift for the
treated geos, per unit of spend saved, against a true ROI of 1.30:

| Weeks | True lift | Per unit of spend | Design's assurance | Assurance under the true lift |
| --- | --- | --- | --- | --- |
| 4 | -7,629 | 0.61 | 83% | 8% |
| 6 | -15,424 | 0.82 | 86% | 23% |
| 8 | -24,434 | 0.97 | 88% | 57% |
| 10 | -33,393 | 1.04 | 82% | 49% |
| 12 | -42,107 | 1.11 | 90% | 76% |
| 16 | -58,719 | 1.16 | 87% | 78% |

These rows design at the generator's test-week TV spend (each geo's
average over the last 13 calendar weeks, 6,667 a week nationally, passed
as `planned_weekly_spend`). That is below TV's lowest observed on-air
week, so the design flags it as extrapolation. A 4-week test would detect
TV's effect 8% of the time, and no length up to 16 weeks reaches 80%. The
design needs each engine's carryover to size this test; until it has it,
these figures are the honest ones.

The ROPE (the effect size an answer must clear) scales with the design
engines' expected effect, about 23% of it, so it is the same decision rule
for every column. Robyn's assurance stays below 50% at every length
because its effect is about 60% of the design engines'.

**Expected narrowing of TV's interval**, from the sustained-level table
(calibrating with the test's noise, `sqrt(se² + tau²)`, 0.40 in ROI at 3
weeks and 0.25 at 8):

| Weeks | Meridian 90% width | PyMC-Marketing 90% width | Robyn 90% width |
| --- | --- | --- | --- |
| 3 | 0.63 → 0.57 | 0.26 → 0.25 | 0.13 → 0.13 |
| 8 | 0.63 → 0.50 | 0.26 → 0.25 | 0.13 → 0.13 |

The test settles whether TV pays back clearly, but it barely narrows the
engines' TV intervals: its noise (0.25 to 0.40 in ROI) is wider than
PyMC-Marketing's interval and close to the gap between the engines (1.04
against 1.33). PyMC-Marketing's interval, 0.92 to 1.18, misses the true
1.30, and a calibration this weak would hardly move it.

### Superseded: the first TV sizing (2026-12-08)

*Superseded 2026-12-08 by the table above.* These figures averaged TV's
last 13 calendar weeks, off-air weeks included (6,667 a week against 9,367
on air), and spread each engine's response over all 104 weeks rather than
its 45 on-air weeks. The effect per unit of spend came out at about 0.61 of
switch-off ROI, which was put down to carryover; it was this bug. Its
label was "no engine passes health on this data; design based on the
best-identified quantity".

| Weeks | Spend saved | False positive | Robyn (ROI 0.70) | PyMC-Marketing (1.05) | hb (1.19, superseded fit) |
| --- | --- | --- | --- | --- | --- |
| 8 | 25,218 | 6.7% | 11% | 26% | 40% |
| 10 | 31,522 | 10.2% | 7% | 14% | 21% |
| 12 | 37,827 | 7.8% | 7% | 17% | 29% |
| 16 | 50,436 | 11.3% | 13% | 27% | 38% |
| 20 | 63,044 | 12.4% | 21% | 40% | 53% |
| 26 | 81,958 | 5.6% | 18% | 45% | 63% |

~~No length reaches 80% under Robyn's estimate, or under any engine's.~~
The placebo spread itself was right; the understated effect made it look
as large as the effect.

## The v0.10.0 defaults: 5% and every placebo window

- **A clear answer needs a false positive rate of at most 5%**
  (`design.MAX_FPR`, 10% in v0.9). Assurance stays at 80%.
- **The placebo error uses every eligible window** (`fold_strategy="all"`,
  `design.DEFAULT_FOLD_STRATEGY`), each window's likelihood weighted to
  the number of non-overlapping windows the history holds, as the
  carryover grid has since 2026-12-09. `fold_strategy="random"` (6 random
  windows) stays available in `design_experiment`,
  `recommend_next_measurement` and both server tools, to reproduce v0.9's
  designs. It's no longer faster (see Speed below).
- **Each false positive rate comes with its effective windows**
  (`reliability.effective_windows`, and `effective_windows` on each
  candidate and suggestion): the separate windows under "all", at most
  the separate windows under "random".
- **When they're too few to tell 5% from 10%, the output says so.** The
  cutoff is a **rule of thumb, not a derived limit: K ≥ 20** effective
  windows (`design.FPR_RESOLUTION_WINDOWS`; 1/20 = 5%), fixed on
  2026-12-10 from my example (9 windows) before it was applied.
  The rate itself is continuous: it comes from simulations of the null
  model fitted to the windows, not from counting false positives among
  them. The cutoff only says how little history it rests on. Below 20,
  `reliability.fpr_can_tell_target` is false, and both the caveat and the
  summary say, for example, "The false positive rate rests on 9 effective
  windows, too few to tell 5% from 10%". With no separate window at all
  the count is 0 for every strategy. v0.11 replaces the cutoff with a
  measure of the rate's own uncertainty
  ([below](#planned-for-v011)).
  `recommend_next_measurement`'s summary says it for the top test. The 5%
  threshold itself doesn't change. **Business C's 104 weeks give 9
  separate 8-week windows**, so every 8-week design on it carries this
  note: its false positive rates are rougher than the 5% line they're
  compared with.
- **Speed.** Every window made each design about 7 times slower (75 s for
  `recommend_next_measurement` on business D's plan fits). The null
  model's grid now regroups the same sum per tau (20 to 80 times faster,
  equal to the v0.9 loop within 1e-12 on eight business C designs; the
  v0.9 loop is kept as the test's reference). End to end, after a warm-up,
  the median of three runs (two for business D before the speedup) on
  this laptop (AMD, 8 logical cores, Windows):

  | `recommend_next_measurement` | "all" | "random" |
  |---|---|---|
  | Business C (sample A's models), before the speedup | 18.2 s | 3.5 s |
  | Business C (sample A's models), now | 2.0 s | 1.9 s |
  | Business D (plan fits), before the speedup | 75.2–75.5 s | 9.1–9.2 s |
  | Business D (plan fits), now | 4.4 s | 4.5 s |

  The two strategies now cost about the same, because the rest of a design
  (curves, matching, simulation) dominates.
- **Sample A's figures** (sample A's models on business C's geo panel,
  8-week go-dark tests, seed 0, 4,000 simulations). The verdicts don't
  change, and the 5% rule alone changes none of them:

  | Test | v0.9: 6 random windows | v0.10.0: 65 windows, 9 effective |
  |---|---|---|
  | TV | assurance 99.8%, FPR 0.3%: clear answer likely | 99.95%, 0.03%: clear answer likely |
  | Search | 99.4%, 1.5%: clear answer likely | 99.75%, 0.4%: clear answer likely |
  | Social | 62.2%, 4.8%: risky | 55.0%, 1.9%: risky |

  `recommend_next_measurement` (disagreement) still ranks go-dark TV
  first; go-dark search now ranks above go-dark social, and the 2x2
  search × TV test's false positive rate goes from 7.7% to 9.1%.

## Planned for v0.10

Promised during v0.9.0 for v0.9.1. v0.9.1 shipped the CI fix only
(decided 2026-12-10), so these moved to v0.10.0.

- ~~Make a 5% false positive rate the default (`MAX_FPR`, now 10%).~~
  Done in v0.10.0 ([above](#the-v0100-defaults-5-and-every-placebo-window)).
- ~~Make the weighted all-windows placebo error the default for
  `design_experiment` and the server's `design_experiment` tool (decided
  2026-12-09).~~ Done in v0.10.0, for `recommend_next_measurement` too
  ([above](#the-v0100-defaults-5-and-every-placebo-window)).
- ~~Align hb's exported window with the other engines: with a holdout, hb's
  totals and ROI cover its analysis period, holdout weeks included (a code
  fix; `test_period_weeks_is_the_training_weeks_the_totals_cover_with_a_holdout`
  is a strict xfail until then).~~ Done in v0.10.0: hb exports cover
  training weeks only (`data/hb/hb_sample` stays the v0.9 export).
- ~~Calibrate from a go-dark test against each model's prediction of the
  same experiment; the approach per engine is still to be decided.~~
  *Superseded 2026-12-09:* decided and moved to v0.11 (below).
- Places that still read a curve as a sustained level over a short window
  (listed in the CHANGELOG's known issues).
- ~~Rerun `scripts/numpyro_timing.py` in full on Linux: the committed
  `data/business_c/numpyro_timing.json` is partial and lacks PyMC-Marketing
  on NumPyro.~~ Done in v0.10.0 on a GitHub runner:
  `data/business_c/numpyro_timing_gha.json`, with timings in the
  CHANGELOG (v0.10.0). They are measured, but NumPyro's chains may have
  run sequentially, so they don't show either backend to be faster. The
  v0.9 file stays as the partial run it is. Proposed for v0.11, not
  decided: record JAX's device count in each NumPyro fit, so how its
  chains ran is shown rather than inferred.

## Planned for v0.11

Planned as v0.10 until 2026-12-10, when v0.10 became "Trust the inputs"
(businesses D and E, diagnosis, evidence grades) and this moved to v0.11.

Recorded, not built. Business C's TV test doesn't meet the sizing rule,
so this is about building and testing the method, not registering that
test.

- **The arms and the loop demo**: data-only and calibrated arms and the
  three-arm comparison, on business D.
- **Calibration targets what the experiment measures.** The registry
  stores the raw result: lift in the KPI over the measured window (dark
  plus cool-down), its SE, the spend change, the geos, `weeks` and
  `measured_weeks`. Each engine then uses it as follows:
  - hb: an exact likelihood on the simulated experiment, inside the fit.
  - PyMC-Marketing: an in-model likelihood, as for hb. The intervention
    (same geos, weeks and spend change) is simulated inside the model,
    through its adstock and curve, and the predicted lift is observed
    against the measured lift with its SE. Because this updates carryover
    and curve shape together, it can correct a shape error that a scaling
    factor can't. `add_lift_test_measurements` is never used for go-dark
    tests: it reads a sustained change with no carryover.
  - Robyn: **not calibrated by default** (decided 2026-12-09). It stays
    an uncalibrated scenario in the v0.11 loop. Robyn 3.12.1's
    `lift_calibration` (read from the installed package) compares the
    lift with the channel's decomposed contribution over the lift dates,
    and neither scope matches a go-dark test:
    - `calibration_scope = "total"` overstates it. It counts the channel's
      whole contribution in those weeks, including carryover from spend
      *before* the window, which keeps arriving while the channel is dark
      and so isn't lost.
    - `"immediate"` misses the carryover lost *after* the window. It
      counts only in-window spend's effect inside the window.
    - `"immediate"` over the dark weeks only may appear as a labelled
      sensitivity: a lower bound on the test's effect.
  - Meridian: a converted ROI prior, shown only as a labelled sensitivity,
    with the conversion's uncertainty carried draw by draw.
    - *Result (2026-12-11):* Meridian's prior-based calibration on
      business E fails the convergence standard regardless of prior
      shape. A LogNormal from the draws' log mean and sd, a Normal
      truncated at zero and a LogNormal with the median exact all fail
      (R-hat up to 1.070, or 3.9% divergences), while the uncalibrated
      fit is REVIEW. TV stays at 8.06–8.24 in each. This is why phase 2
      puts the test into hb's and PyMC-Marketing's likelihood
      ([the four fits](fitting_plans/v0.11_plan.md#phase-1-build-plan-2026-12-11-approved)).
- **Acceptance test**: an experiment simulated from the generator
  (TEST_SEED, `source: "simulated"`), calibrated this way, moves each
  engine towards the truth's switch-off ROI; the naive lift ÷ spend method
  moves it away. Report each engine's direction with numbers. If an engine
  still moves away, it comes back as a question; the test isn't loosened
  and the design isn't chosen to pass it.
- **Sizing rule (open question, no proposal yet).** "The most pessimistic
  engine" isn't conservative when the engines share a bias: business C's
  TV truth assurance is below both Meridian's and PyMC-Marketing's in
  every cell. Options include requiring the rule under a deliberately
  pessimistic effect scenario, or across engines with shrinkage towards a
  lower bound.
- **ROPE from a business threshold (to consider).** The default ROPE is
  20% of the median expected lift over the usable engines' pooled draws,
  so adding an engine moves it. Meridian's re-export raised business C's
  TV ROPE by up to 7%, moving every assurance, the truth's included.
  Defining it from a business threshold (e.g. breakeven ROI × the spend
  change) would keep it fixed when engines are added or refitted.
- **Meridian's TV carryover sits below the generator's**: `alpha_m` 0.52
  (90% 0.41 to 0.62) against 0.6, so Meridian keeps more of a short
  go-dark's effect inside the window than the truth.
- **The false positive rate's own uncertainty** (2026-12-10).
  v0.10.0 flags a rate resting on fewer than 20 effective windows by a
  rule of thumb. Measure the rate's uncertainty instead (e.g. a bootstrap
  over placebo windows), and judge the 5% line against that interval.
- **One "too few windows" rule** (2026-12-10). The carryover
  grid flags `few_separate_windows` below 6 (`MIN_PLACEBO_WINDOWS`) and
  doesn't carry v0.10.0's below-20 flag (`fpr_can_tell_target`), so a grid
  cell can meet the sizing rule on 9 windows while a design on the same
  history says 9 can't tell 5% from 10%. Align the two; unchanged in
  v0.10.0.
- **A readout for a single treated geo** (2026-12-11).
  PyFixest's CRV3 errors leave out one geo at a time, so with one treated
  geo the fit has nothing left to compare and stops; all four of business
  E's tests have one. v0.10.0 skips PyFixest with that reason and reads
  such a test with CausalPy alone (`analysis.cannot_run`). v0.11 adds a
  frequentist readout for one treated geo: the same difference in
  differences, with its null distribution from placebo assignments, each
  untreated geo treated in turn (permutation), and in time over past
  windows, reusing `placebo.py`. The inference for several treated geos
  stays CRV3. *Built on the v0.11 branch:* `rapid_mmm.placebo_did`
  ([below](#the-placebo-readout-for-one-treated-geo-v011)).
- **Calibrate a `differ_in_certainty` test on the wider interval**
  (2026-12-11). Such a test still calibrates in v0.10.0: the two
  methods agree on the size, but only one interval excludes zero.
  `analysis.build_record` registers PyFixest's estimate, se and interval
  whenever PyFixest ran, whatever the verdict, so calibration uses
  PyFixest's uncertainty even when CausalPy's is wider. Use the wider of
  the two methods' intervals (and its se) for these tests. Unchanged in
  v0.10.0. *Clarified 2026-12-11:* "wider" is the larger se, the
  uncertainty calibration uses, not the interval's width.

## The placebo readout for one treated geo (v0.11)

`rapid_mmm.placebo_did` reads a lift test with one treated geo and at
least two untreated ones. `analyze_experiment` runs it in PyFixest's
place, beside CausalPy. Verdict and registration follow the same
two-method rule as before.

- **Estimate:** the difference in differences on each geo's outcome over
  its 26-week pre-period mean, the treated geo against the untreated
  ones. With one treated geo this equals PyFixest's two-way fixed-effects
  coefficient.
- **Null:** the same estimate where there was no test:
  - **space:** each untreated geo, against the other untreated geos, over
    the test's weeks;
  - **time:** the treated geo over past windows of the same length;
  - **space × time:** each untreated geo over those windows, against the
    other geos.

  Past windows start after the 30% training share and the pre-period.
  They avoid every other registered test's measured weeks, in any geo.
  The placebo estimates are pooled with the placebo-in-time null model.
  Its likelihood is weighted to the effective count: the space placebos
  plus the separate windows times the geos read over them.
- **Interval:** the estimate minus the null predictive's 95th and 5th
  percentiles. It also reports a two-sided p-value, the placebo counts,
  and a warning below 20 effective placebos.
- **False-positive check (fixed 2026-12-11):** each placebo is held out
  in turn, with its interval built from the others. At most 10% of those
  intervals may exclude zero, plus the binomial 2.5% tail for that count.
  Placebos that share weeks aren't independent, so the allowance is
  approximate.
- **Both checks are read (v0.12):** a readout that fails the
  false-positive check, rests on fewer than 20 effective placebos, or
  carries neither check isn't complete. Its result says so
  (`complete: false`, with `check_problems`), the analysis says so in
  its summary, and it isn't registered, so nothing calibrates on it.
  More untreated geos or more weeks of history before the test give it
  more placebos.

**Business E** (`data/business_e/placebo_readouts.json`, from
`scripts/business_e_placebo_readouts.py`; CausalPy 0.9.0, seed 0). Each
test is read over its measured weeks. The truth (`test_truth.json`) was
read only after every readout. OLV's test has no true lift recorded.

| Test | Placebos: space / time / space × time (effective) | Placebo readout, 90% | CausalPy, 90% | True lift |
|---|---|---|---|---|
| Social, Quebec, 9 weeks | 3 / 64 / 192 (35) | 666,853 (−145,318 to 1,494,762) | 653,356 (605,263 to 703,355) | 51,548 |
| OLV, Ontario, 10 weeks | 3 / 61 / 183 (27) | −115,802 (−1,872,514 to 1,659,393) | −164,971 (−280,733 to −21,620) | not recorded |
| Search, West, 10 weeks | 3 / 58 / 174 (27) | −688,744 (−2,268,882 to 909,322) | −541,957 (−723,534 to −360,285) | −476,187 |
| TV, Atlantic, 10 weeks | 3 / 55 / 165 (27) | −274,970 (−559,218 to 12,399) | −283,245 (−344,725 to −223,871) | −176,028 |

- **Coverage of the true lift:** the placebo readout's interval covers
  it in all 3 tests that have one; CausalPy's in 1 of 3 (search).
- **False-positive check:** all four pass. Between 15 and 22 held-out
  intervals exclude zero, against 31 to 36 allowed.
- **Verdict:** all four are `differ_in_certainty`. Only CausalPy's
  interval excludes zero, and the two estimates are close.

The two methods agree on the size. They differ in how much the history
says a region's sales move without a test: in E, four regions over past
windows move about as much as these tests' effects. Social's estimate is
13 times its true lift under both methods (the readout check found
other drivers moving in Quebec, [readout checks](learnings/experiments.md#validate-a-readout-against-the-exact-test-before-calibrating)).
The placebo interval covers it only because it is wide.

## Which tests calibrate a fit (v0.12)

A fit takes a registered test only when the test measured what the model
explains. Beside the channel, weeks and geos, calibration compares:

| | From the test's record | From the fit config | When they differ |
| --- | --- | --- | --- |
| Outcome | `outcome` | `target_column` (Meridian: `coord_to_columns.kpi`) | not used |
| Currency | `currency` | `currency`, or `diagnosis.currency` | not used |
| Data | `source` (`real` or `simulated`) | `data_source` (`real` or `simulated`) | not used |

One exception: a Meridian model with a `revenue_per_kpi` column takes no
registered test yet, whatever it measured
([engines](engines.md)). Fit it with `"experiments": false`.

Outcomes are compared by name. Two names for money (`revenue` and
`net_revenue`) are the same outcome, and the note asks you to check that
they count the same sales; money and a count, or two counts (`orders` and
`signups`), are different. When a name doesn't say (`sales` against
`revenue`, or `orders` against `order_count`), or one side gives nothing,
the test is used and the note says what couldn't be compared. Results
registered by the tools before 0.12 say `revenue` whatever the data held,
so a model of orders leaves them out; analyse the test again to record its
real outcome. A simulated test is always named
in the notes; set `"data_source": "real"` in the config of a fit on real
data to leave simulated tests out. A config that asks for calibration and
is left with no usable test stops, as before.

## hb: the test simulated inside the model (v0.11)

With `"calibration_method": "experiment_likelihood"` in an hb fit config,
each registered one-channel test reaches the fit as an entry in
`experiment_calibration`, in place of lift-test rows:

```json
{"channel": "tv", "start_date": "2026-07-20", "weeks": 8, "measured_weeks": 10,
 "delta_x": {"atlantic": -6832.16}, "lift": -177364.0, "sigma": 100597.18,
 "experiment": "e-tv-go-dark-atlantic", "revision": 3}
```

- **What the model predicts:** the channel's effect with the data's spend,
  less the same with the weekly `delta_x` undone in the test weeks. The
  prediction covers the treated geos and the measured weeks (cool-down
  included), through the fit's own adstock and curve, plus any declared
  synergy with the channel. It is observed against `lift` with `sigma`
  (the registry's `sqrt(se² + tau²)`).
- **The export** lists each test's measured lift beside the fit's
  predicted median and interval (`calibration.experiments`). Phase 2's
  primary check reads it.
- **Limits:** the test and its cool-down must lie inside the data, and a
  channel with creative columns is refused.
- **The holdout stays clean:** a test whose measured weeks overlap the
  holdout is refused, since its readout is the outcome in held-out weeks.
  `"experiment_holdout_overlap": true` lets it in, and the export then
  marks the holdout as not clean.
- **Wired:** on a planted test the uncalibrated fit misses by 35.7σ, and
  the calibrated fit lands within 0.04σ; not judged on convergence
  (target_accept 0.9)
  ([learnings](learnings/experiments.md#simulate-a-test-inside-the-model-by-undoing-it)).

## PyFixest: CRV3 instead of the wild cluster bootstrap

**A change to the approved plan.** The plan named PyFixest's wild cluster
bootstrap for analysing geo tests, which have few clusters (8 to 40 geos).
PyFixest 0.70.1's `wildboottest()` needs the separate `wildboottest`
package, which `pyfixest` doesn't install, and returns a p-value rather than
an interval, while calibration needs an estimate with an interval. The
analysis uses CRV3 instead, the cluster jackknife
(`vcov={"CRV3": "geo"}`, t with G − 1 degrees of freedom), the standard
small-cluster alternative to CRV1, whose errors are too small with few
geos. Every PyFixest analysis goes through `methods/pyfixest_did.py`, so the
recovery study's PyFixest coverage measures CRV3 intervals; a test pins
that the method uses CRV3 and not the bootstrap.

## PyMC-Marketing: geo pooling (config change)

Fitted fully unpooled, PyMC-Marketing estimated every channel separately in
each of the 16 geos, which isn't comparable with the other engines' pooled
geo models. Its business C configs now set `model_spec.geo_pooling`
(`{"sd": 0.2}`): each geo's channel coefficient is drawn around a shared
channel-level effect (log scale, non-centred), the adstock and saturation
shapes are shared, and spend and outcome are scaled by each geo's own
maximum over the weeks the fit sees (training weeks only when a holdout is
set; a test checks it). This is standard practice for geo MMM. **It's a
config change I approved and made after seeing results.** Pooling
isn't expected to remove the search bias, which comes from the season, not
from the geos.

| Fit | R-hat | Divergent | search | social | TV |
| --- | --- | --- | --- | --- | --- |
| Truth (switch-off) | | | 3.60 | 2.00 | 1.30 |
| Unpooled (comparison point) | 1.014 | 1.8% | 7.03 (3.08–15.97) | 3.15 (1.66–7.42) | 0.97 (0.86–1.07) |
| Pooled, tune 500 | **1.093** | 1.8% | excluded | excluded | excluded |
| Pooled, tune 1,500 | 1.014 | 0.65% | 8.98 (1.74–24.51) | 5.56 (1.24–13.64) | 1.04 (0.92–1.18) |

The first pooled fit didn't converge (R-hat 1.093 on the intercept
contribution), so its numbers stay out of the comparison. One settings step
followed (tune 1,500; `target_accept` was already 0.95): the intercept
converged, and the fit is "Usable with caution" (R-hat 1.014 on the shared
channel effect, 13 divergent draws of 2,000, both reviews). It is the
committed `pymc_before`.

**Pooling didn't move PyMC-Marketing toward the truth.** Search stays
inflated (8.98 against 3.60), as expected from its confounding with the
season. Social, which isn't confounded with the season, moved further
away (3.15 unpooled → 5.56, against 2.00), so pooling doesn't help it
either. TV is unchanged (1.04 against 1.30).
