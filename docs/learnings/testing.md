# Testing

Back to the [index](../LEARNINGS.md).

## Fix seeds and pass criteria before any fit

*2026-12-06, v0.8.* Every seed (sample B, the recovery tests, the 50
coverage-study datasets) and every pass criterion was fixed before any
fit ran, and none is changed after seeing results without saying so
first. When a fix is needed, say whether it is a code fix, a data change
or a test change. This is the rule in `CLAUDE.md`.

## A single 90% interval misses one time in ten

*2026-12-06, v0.8.* With about ten parameters, a test demanding every
90% interval covers the truth will often fail by chance. The recovery
criteria allow one creative miss, and the synergy miss on seed 11
(101,622 outside 122,448 to 535,684) was left failing rather than
re-seeded. Calibration is judged by the coverage study.

**Results** (full tables in [validation.md](../validation.md#coverage-study)).
Over 50 datasets every parameter's 95% Clopper-Pearson interval for
coverage contains the nominal 90%. Grouped: channel ROI 144 of 150 (96%,
91.5% to 98.5%), creatives 270 of 303 (89%, 85.0% to 92.4%), attribute
effects 142 of 150 (95%, 89.8% to 97.7%), synergy 48 of 50 (96%, 86.3% to
99.5%). So the creative intervals are about right, the ROI intervals
slightly conservative, and the synergy miss in the recovery test (seed
11) is within what a 90% interval allows. Fits were healthy: max R-hat
1.009; 13 of 50 fits had divergences, 53 in all, at most 33 in one fit.
All of this is at 2% noise, a best case.

## A test must be able to fail

*2026-12-06, v0.6–v0.8.* A check in `test_dashboard.py` held literal
backspace bytes where `\b` was meant, so it never ran. Each leakage test
was checked by putting the leak back (see
[holdout-leakage.md](holdout-leakage.md#a-perturbation-test-must-be-able-to-fail)).
Before trusting a new test, make it fail once.

## Slow real fits are opt-in

*2026-12-06, v0.7.* `tests/conftest.py` skips tests marked `robyn`,
`arima` and `hb` unless the marker is in `-m`, even where the engine is
installed. The `meridian` and `pymc` real fits skip when their library
isn't installed.

## Compare text with line endings normalised

*2026-12-06, v0.7.* The working tree is checked out with CRLF; a test
that compared regenerated files byte for byte failed on it. Normalise
line endings before comparing.

## A claim goes in the docs only after a test or a real fit shows it

*2026-12-06, v0.2–v0.7.* Every README number is checked against real
tool output. Two claims were caught before publishing: PyMC holdout
predictions were called verified before a test existed (a test and a
real fit then made it true), and holdout metrics were said to match the
file "exactly" when that holds for PyMC-Marketing and Robyn only.

## Synthetic mROI comes from the point curve

*2026-12-05, v0.2.* In the synthetic data, compute mROI from the point
curve, or the point value and the draws disagree.

## Changing the sample data to fit a rule is a data change

*2026-12-06, v0.4.* The inconclusive rule made the Meridian sample's TV
inconclusive instead of "disagree"; the sample's TV spread was narrowed
from 0.35 to 0.25, a data change made openly, and the README numbers
regenerated.

## Truth must be computed the way the exporters compute ROI

*2026-12-08, v0.9.* Sample business C's `truth.json` gave each channel's own
effect, while Meridian, PyMC-Marketing and Robyn report switch-off ROI, which
also contains the TV × search synergy (true TV: 1.20 own, 1.30 switch-off).
`roi_switch_off` is now computed by re-simulating with the channel off in
every week and geo, over the same weeks and geos as the fits, and
`tests/test_business_c_truth.py` checks that switch-off minus own effect is
exactly the synergy, on the history and on the 112-week test panel.

## Never derive a published interval by hand

*2026-12-08, v0.9.* Writing the switch-off docs, the TV interval was first
made by adding the synergy (30,000) to the own-effect interval. That happens
to be right for the Meridian sample, whose synergy is a fixed supplied value,
but with an estimated synergy the lift varies draw by draw and correlates with
the channel's own effect, so the interval isn't a shift. Take every published
number, intervals above all, from tool output.

## Failing tests after a definition change

*2026-12-08, v0.9.* When the ROI definition changed, 15 tests failed. Each was
checked against an independent calculation from the raw export files (own
outcome plus lift over spend; MTA ratios scaling by exactly 3.5/3.8) before
its expected value changed, and each change is commented with the reason.
Thresholds stayed: Meridian's Markov search ratio crossed 1.5 (1.553 →
1.430), so the test now expects "similar" for that one case, not a lower
threshold. A list assertion that broke only because a new warning came first
now checks membership.
