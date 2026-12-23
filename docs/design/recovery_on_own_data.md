# Recovery on your own data: plant a return, see if the model finds it (0.13)

*Draft, 2026-12-22, for my approval. Design only, no code. Every number
below was set before any of these simulations was run. The choices marked
**Decision** are open. Decided 2026-12-23: a failed recovery may cap a
channel at C, if the acceptance test passes ([below](#open-decisions)).*

## The question for a buyer

**With my media plan and my number of weeks, could this model tell a good
channel from a bad one at all?**

The grades already read spend patterns: how much a channel varies, whether
it moves with another. Those are warnings about what might go wrong. This
tries it. It takes the user's real spend, invents sales where every
channel's return is known, refits the model, and sees whether it finds
the returns that were planted.

## The method

**From Talts et al. (2018), simulation-based calibration:** draw true
values, simulate data from them, fit, and check that the fitted ranges
hold the truth as often as they claim. It is the standard way to test
whether a sampler and model agree with themselves.

**What I change, and why it isn't the full method.** The full method draws
truths from the priors and needs hundreds of fits. At 6 minutes a fit,
100 fits of hb on business F take 10 hours. That test of the engine
belongs offline, as the [coverage study](../validation.md#coverage-study)
does it (50 datasets, once). For one user's data I ask a narrower
question with far fewer fits, so the docs must never call this
"calibrated".

**The planted returns.** Every channel gets one of two true returns, one
**twice** the other, centred on the fit's own answer: its median return
divided or multiplied by √2. Two is a difference any buyer would act on.

**The runs.** Each simulated dataset sets every channel high or low, in a
balanced plan (Plackett and Burman 1946), so each channel is high in half
the runs and no channel's level follows another's:

| Channels | Simulated datasets |
|---|---:|
| 1 to 7 | 8 |
| 8 to 11 | 12 |
| 12 to 15 | 16 |

**The simulated sales.** The user's own spend, controls, weeks and
regions; the fitted model's own baseline, season, carryover, curves and
weekly noise (posterior medians); and the planted returns. A channel's
effect is scaled until its switch-off return, computed by the exporter's
own code, equals the planted one.

## What counts as recovered

Per channel and engine, two tests:

1. **Order: does it tell high from low?** Compare the estimate from every
   high run with every low run. At least 90% of the pairs must be in the
   right order. With 8 runs, guessing passes 2.9% of the time; with 12,
   0.8%.
2. **Range: do its 90% ranges hold the truth?** The approved coverage test
   on the runs (`grades.coverage_check`), with no new threshold: at least
   5 of 8, or 8 of 12.

| Order | Range | Result |
|---|---|---|
| Pass | Pass | **Recovered** |
| Pass | Fail | **Found, but misjudged**: it ranks returns correctly and gets their size wrong |
| Fail | Pass | **Can't tell**: ranges are honest but too wide, or set by the prior |
| Fail | Fail | **Not recovered** |

The typical size of the error (median, in percent) is shown beside the
result.

## The limit that must be said every time

**This is a best case.** The simulated sales follow the model's own rules.
Real sales don't. It can't see a cause the model leaves out, a curve of
the wrong shape, or search that follows demand nobody measured.

Business F shows it. Online video's estimate is 11% to 15% low in both
engines, most likely because the curve's shape differs from the
generator's. A simulation from the model's own curve would hide that. So:

- **Failing is informative:** if the model can't find a return under its
  own rules, it can't on real sales.
- **Passing is weak:** it shows the data could answer, not that the answer
  is right.

## How it runs in rapid-mmm

| Engine | 0.13 | Notes |
|---|---|---|
| hb | Yes | `_predict` already gives the model's mean for any set of parameters |
| PyMC-Marketing | Yes | Simulated sales come from its own model graph, with the parameters fixed |
| Meridian | Later | Needs an AVX2 machine and many runs |
| Robyn | Later | It has no predict function; the rebuild from saved parameters would be needed |

- **Fits:** the graded fit's config and sampler settings, on every week it
  covers, with no holdout. Geo tests are left out, so the result is about
  the spend data alone.
- **Seeds:** dataset *i* uses noise seed *i*, from 0. The fit keeps the
  config's own seed.
- **Files:** `scripts/recovery.py` with `build`, `fit` and `summarise`, as
  `scripts/aa_model_check.py` has them. The simulated data and fits stay
  in a working folder outside the repository, so invented sales never
  reach a `models.json`, the run history or a report. Only `recovery.json`
  is written beside the export: the planted and found returns, the
  result per channel, health, seeds and the hash of the data and config.
- **Tools:** `grade_models` reads the file. Nothing starts it from an AI
  app.
- **It resumes:** each finished fit is saved, so an interrupted run goes
  on where it stopped.
- **A run that fails the convergence standard** gets one rerun with more
  tuning, then is dropped. With fewer than 8 runs left, or no high or low
  runs for a channel, the check is "not assessed".

**Time on this laptop**, one engine, one fit after another:

| Business | hb | PyMC-Marketing |
|---|---|---|
| F (4 channels, 8 runs) | about 45 minutes | 1 to 2.5 hours |
| E (10 channels, 12 runs) | about 2 to 5 hours | about 3 to 5 hours |

These come from recorded fits: 5 to 6 minutes for hb on F and 17 to 19
for PyMC-Marketing, whose recorded time includes a second fit these runs
don't need. It is an overnight job for a real client, run once per
dataset rather than per question. The first fit is timed before the rest,
and at most two run at once (8 GB).

## How it feeds the four questions

It answers question 2, **"Can the data separate this channel?"**

| Result | Effect on question 2, once the cap is switched on |
|---|---|
| Recovered | None. It never raises an answer, because passing is a best case. |
| Found, but misjudged | A note with the size of the error. |
| Can't tell | At most C, "Blurred" |
| Not recovered | At most C, "Blurred" |
| Not run, or not assessed | A note. It caps nothing, so no existing grade changes. |

- **Why C and not D:** D says "Blind", and the existing rules reach it
  from the data itself. Eight runs aren't enough to overrule them.
- **Questions 1, 3 and 4** aren't affected. If most channels are "found,
  but misjudged", the model disagrees with itself: question 1 carries a
  note telling the analyst to review it.
- **It needs a clean fit.** A model that fails question 1 isn't simulated
  from.

## Acceptance test

Judged once. Cases 1 and 2 decide.

| # | Case | Engines | Must happen |
|---|---|---|---|
| 1 | Business F as it is | hb, PyMC-Marketing | All four channels "Recovered" |
| 2 | F with social's spend made constant in each region, at its own average | hb | Social isn't "Recovered"; TV, online video and search are |
| 3 | F with online video's spend a fixed share of TV's | hb | Reported, not judged |

- **Case 2 is the real test.** A check that passes everything is worth
  nothing. Constant spend looks exactly like a higher baseline, so a
  model that claims to find its return is reading its prior.
- **Case 3 isn't judged** because the two channels have different
  carryover priors, which may be enough to separate them. I don't know
  the answer.
- **Business D isn't used.** Its display channel (flat spend) and
  influencer (too small to measure) would suit, but D's shipped fits fail
  the convergence standard. Business E is run afterwards and reported.
- **What it costs:** 32 fits, 24 of hb and 8 of PyMC-Marketing, about 3 to
  5 hours in all.
- **If case 1 or 2 fails:** it ships as a note, or not at all, and caps
  nothing. Nothing is retuned.
- **Tests without fits:** the planted return equals the exporter's
  switch-off return to one part in a million; the plan is balanced for 1
  to 15 channels; shuffling the high and low labels makes "Order" fail.

## What a buyer sees

**Recovered.**
> We invented sales for your real media plan, where we knew social's true
> return, and asked the model to find it. It could tell a $1 return from a
> $2 return. Your data can answer this question.

**Can't tell, or not recovered.**
> Even with invented sales that follow the model's own rules, it couldn't
> tell a $1 return from a $2 return for display. Your spend on it hardly
> changes. Vary it by region or over time, or run a geo test.

**Found, but misjudged.**
> The model can rank this channel's returns, but it was typically 30% off
> on the size. Use the direction, not the exact figure.

**Always shown with it.**
> This is a best case. It shows what your data could reveal, not that the
> model's answer is right. Only a test can confirm that.

The dollar figures come from the channel's own planted returns, rounded.

## Open decisions

1. **Decision 1: how far apart are the planted returns?** *Recommended:
   twice.* Closer (1.5 times) is a harder test that many real channels
   would fail; four times is too easy.
2. ~~**Decision 2: note or cap?**~~ *Decided 2026-12-23, below.*
3. **Decision 3: how many runs?** *Recommended: 8, 12 or 16, as above.*
   Twice as many would separate borderline channels better and double an
   already long job.
4. **Decision 4: simulate with one engine and fit with another?**
   *Recommended: later, as a second version.* It would catch the kind of
   miss business F has, but a failure could mean only that the two engines
   define a curve differently.
5. **Decision 5: centre on the fit's answer or on the prior?**
   *Recommended: the fit's answer*, so the test is about returns this
   business might have. It does use the data twice, which the docs should
   say.
6. **Decision 6: realistic noise?** *Recommended: the model's own noise
   first.* Real errors run on from week to week, which makes recovery
   harder, so this adds to the best case.

**Decided 2026-12-23:** recovery may cap question 2 at C, for "Can't tell"
and "Not recovered", if its acceptance test passes (cases 1 and 2). If the
test fails, it caps nothing: it ships as a note, or not at all.

## Assumptions I made

- "Known effects" means a known switch-off return per channel, the return
  every tool reports. Curve shapes and carryover aren't scored.
- "Per channel" is per channel and engine; an engine's result affects only
  its own answer to question 2.
- Synergies, where a model has them, stay at the fit's own size, and the
  planted return includes them, as switch-off returns do.
- PyMC-Marketing can simulate sales with its parameters fixed. I haven't
  tried it; probe it before building.
- An overnight job is acceptable for a check run once per dataset.
- The engines rapid-mmm runs may be named here; no other product is.

## Sources

- Talts, S., Betancourt, M., Simpson, D., Vehtari, A. and Gelman, A.
  (2018). Validating Bayesian inference algorithms with simulation-based
  calibration. arXiv:1804.06788.
- Plackett, R. L. and Burman, J. P. (1946). The design of optimum
  multifactorial experiments. *Biometrika*, 33(4), 305–325.

In this repository: [validation.md](../validation.md),
[the do-nothing channel check](aa_checks.md) and
[business F's online video](../datasets/business_f.md#why-online-video-is-low-corrected-2026-12-21).
