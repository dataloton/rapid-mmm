# Case study: usable with caution, and still wrong

What the grades did on a business where the true answer is known.
Back to the [README](../README.md).

> **All data in this repo is synthetic.** Businesses A to E are made-up
> or simulated, with the true answers kept beside them where they exist.
> None comes from a real model or a real business.

## Business E's TV

Business E is a synthetic consumer-goods brand where we know the true
answer: 156 weeks, 4 regions, 13 paid media channels, fitted as 10
grouped inputs. Three engines fitted it. A fourth fit, Meridian
calibrated with the go-dark as an ROI prior, fails convergence (R-hat
1.057, above the standard's 1.05) and is left out of every number, as
the report and dashboard show. All three pass the repo's
convergence standard at REVIEW (usable with caution). PyMC-Marketing's
fit was calibrated in the model with the one usable experiment, a TV
go-dark in the Atlantic region; the other three registered tests were
set aside. All three pass the checks written before the fits: their 90%
intervals contain the true direct return for search and social, and for
at least 7 of the 10 inputs (the calibrated PyMC-Marketing fit exactly
7). Every engine says TV returns 5.7 to 8.3 dollars per dollar spent,
counting everything TV's spend brings in (its switch-off return). The
figures are posterior medians, as in the report and the dashboard:

| Engine | TV's switch-off return per dollar, median (90% interval) |
| --- | --- |
| Rapid MMM's own engine (hb) | 6.13 (5.08–7.40) |
| PyMC-Marketing, calibrated with the TV go-dark | 5.69 (3.57–7.52) |
| Meridian | 8.26 (6.93–9.56) |

**One regional test moved the grade more than the answer.** The go-dark
moved PyMC-Marketing's TV from 6.13 (3.74–8.34) to 5.69 (3.57–7.52),
against a truth of 3.34. The grades count two engines as agreeing when
their 90% intervals overlap by at least half of the narrower one.
Before calibration, PyMC-Marketing's interval overlapped Meridian's by
53% and hb's fully, while hb's and Meridian's overlapped by only 20%.
The engines disagreed with no single outlier, so `grade_models` gave TV
a **D**. Calibration narrowed PyMC-Marketing's interval and cut its top
from 8.34 to 7.52, until it overlapped Meridian's by only 22%, under
half. The rule then found hb and PyMC-Marketing agreeing and Meridian
apart, so TV's agreement, and its grade, rose to **C**. The grades
didn't read the answer key to do this.

**The known answer shows the agreement isn't accuracy.** TV's true
switch-off return is 3.34 per dollar, and every engine's interval sits
above it: they give TV 1.7 to 2.5 times too much. Against TV's direct
effect on sales (1.36), which smooth-baseline models mostly measure,
they're 4.2 to 6.1 times too high. TV, online video and streaming video
are bought in the same weeks: once carryover and the seasonal baseline
are taken out, TV's spend moves with theirs at r 0.85 and 0.86. So the
data can't tell the three apart. In Meridian's fit, TV takes CAD 88.9
million, more than the whole video group's true switch-off effect (85.1
million).

A go-dark in one region measures TV's effect in that region over those
weeks, not its national switch-off return, so it can't correct an
overstatement all three engines share. The grade itself says what to do
next: its "what would raise it" for TV is "run a test". More and
better experiments, not more agreement, are the honest next step. A
check that a calibrated model matches its own experiment is planned for
v0.11.x.

Sources: the fits and criteria in
[business E's Results](fitting_plans/business_e.md#results), the
grades in [`data/business_e/grades.json`](../data/business_e/grades.json)
(the uncalibrated fit's D is in its git history), the true values in
[`data/business_e/truth.json`](../data/business_e/truth.json), and the
video group in
[`data/business_e/tv_diagnosis.json`](../data/business_e/tv_diagnosis.json).

## How the grades do against known answers

We test the grades against known answers and publish the result.
Every channel gets a grade from A to D. On businesses D and E, where
the truth is known, no channel earned an A or a B. The C and D
channels' 90% intervals covered the true direct return 36 times out
of 51 (71%) and the true switch-off return 22 times out of 51 (43%),
against a nominal 90%. The models' smooth baselines absorb part of
the slow brand effect, so they mostly measure the short-term part,
close to the direct return; either way the intervals run narrow,
which is what a low grade warns about. Whether A and B intervals
cover the truth as they should isn't judged yet, because there are
no A or B results. Details:
[validation](validation.md#evidence-grades-cd-intervals-cover-the-truth-71-of-the-time).

The switch-off count was 23 of 51 (45%) before business E's run moved
to the calibrated PyMC-Marketing fit. Calibrating TV also moved search:
its interval (0.26–5.20) now just misses search's true switch-off return
(5.22), so calibration reaches beyond the channel tested. Source: the dated record
[`data/business_e/grades_validation_2026-12-12.json`](../data/business_e/grades_validation_2026-12-12.json);
round 1 stays in
[`grades_validation.json`](../data/business_e/grades_validation.json).
