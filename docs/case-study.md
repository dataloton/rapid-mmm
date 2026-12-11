# Case study: usable with caution, and still wrong

What the grades did on a business where the true answer is known.
Back to the [README](../README.md).

> **All data in this repo is synthetic.** Businesses A to E are made-up
> or simulated, with the true answers kept beside them where they exist.
> None comes from a real model or a real business.

## Business E's TV

Business E is a synthetic consumer-goods brand where we know the true
answer: 156 weeks, 4 regions, 13 paid media channels, fitted as 10
grouped inputs. Three engines fitted it. On the repo's convergence
standard all three are "usable with caution". All three pass the checks
written before the fits: their 90% intervals contain the true direct
return for search and social, and for at least 7 of the 10 inputs.
Every one says TV returns six to eight dollars per dollar spent,
counting everything TV's spend brings in (its switch-off return):

| Engine | TV's switch-off return per dollar (90% interval) |
| --- | --- |
| Rapid MMM's own engine (hb) | 6.16 (5.08–7.40) |
| PyMC-Marketing | 6.14 (3.74–8.34) |
| Meridian | 8.12 (6.93–9.56) |

**The grades flag it.** Without reading the answer key, `grade_models`
gives TV a **D**: the engines don't agree on how much TV returns. The
action it gives is "run a test".

**The known answer shows why.** Even on the generous test, against
TV's full switch-off return of 3.34 per dollar, every engine's interval
sits above the truth: they give TV 1.8 to 2.4 times too much. Against
TV's direct effect on sales (1.36), which smooth-baseline models mostly
measure, they're 4.5 to 6 times too high. TV, online video and streaming video are bought in the same
weeks: once carryover and the seasonal baseline are taken out, TV's
spend moves with theirs at r 0.85 and 0.86. So the data can't tell the
three apart. In Meridian's fit, TV takes CAD 87.4 million, about the
whole video group's true switch-off effect (85.1 million).

Sources: the fits and criteria in
[business E's Results](fitting_plans/business_e.md#results), the
grades in [`data/business_e/grades.json`](../data/business_e/grades.json),
the true values in [`data/business_e/truth.json`](../data/business_e/truth.json),
and the video group in
[`data/business_e/tv_diagnosis.json`](../data/business_e/tv_diagnosis.json).

## How the grades do against known answers

We test the grades against known answers and publish the result.
Every channel gets a grade from A to D. On businesses D and E, where
the truth is known, no channel earned an A or a B. The C and D
channels' 90% intervals covered the true direct return 36 times out
of 51 (71%) and the true switch-off return 23 times out of 51 (45%),
against a nominal 90%. The models' smooth baselines absorb part of
the slow brand effect, so they mostly measure the short-term part,
close to the direct return; either way the intervals run narrow,
which is what a low grade warns about. Whether A and B intervals
cover the truth as they should isn't judged yet, because there are
no A or B results. Details:
[validation](validation.md#evidence-grades-cd-intervals-cover-the-truth-71-of-the-time).
