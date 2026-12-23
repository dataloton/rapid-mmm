# Prior predictive check: can the priors produce sales like yours? (0.12.2)

*Status, 2026-12-23: **it ships in 0.12.2 as a trial that is shown
nowhere**, until the PyMC-Marketing priors are fixed. The acceptance test
below failed, so the exporters only record the numbers in
`prior_check.json`; no tool, grade, dashboard, report or fit reads them.
The result, the reasons and the next step are in
[DECISIONS](../DECISIONS.md#can-the-priors-produce-sales-like-yours-the-rule-fixed-before-any-result-2026-12-23),
which wins where this note differs.*

*Written 2026-12-22, before any code. Every number in the rule was set
before any of these simulations was run.*

It sits beside the media-share check that exists today (`gate` in
`prior_check.json`: media's 90% prior share of revenue inside 1% to 30%).
That check stays as it is, with its cap at D.

## The question for a buyer

**Before the model saw any results, were its starting assumptions
sensible for a business like mine?**

A model starts from assumptions (priors) about media, the season, the
trend and noise. If those can't produce a sales history that looks like
the real one, or mostly produce impossible ones, the answer leans on
assumptions that don't fit the business. The media-share check reads one
number from them. This one reads the whole sales line.

## The method

A prior predictive check: draw every parameter from its prior, simulate a
full sales history from each draw, and compare those histories with the
real one.

- **Gabry et al. (2019):** simulated data should cover extreme but
  plausible histories, with little weight on impossible ones.
- **Gelman et al. (2020):** the check belongs before the fit, and priors
  are judged together through the data they imply, not one at a time.

**What it can't say.** hb divides sales by each region's training mean,
and PyMC-Marketing by each region's maximum. The level of simulated sales
is therefore about right by construction, so matching the average is no
evidence. The check reads the *shape* of the sales line instead. It also
says nothing about whether a channel's return is right.

## The rule

1,000 simulated histories per fit, on the training weeks, summed to the
national week. Everything is divided by the observed training mean.

**Part 1, reach: could these priors produce this history?** Four facts,
each needing the observed value inside the middle 98% of the simulations:

| Fact | How it is measured | A failure above | A failure below |
|---|---|---|---|
| Swing | Standard deviation of weekly sales | Priors too tight | Priors too loose |
| Week to week | Median absolute change between weeks | Priors too tight | Priors too loose |
| Peak | Highest week minus the median week | Priors too tight | Priors too loose |
| Drift | Mean of the last 52 weeks minus the first 52 | Trend outside the priors | Trend outside the priors |

Drift needs 104 training weeks. With fewer it is "not assessed".

**Part 2, sense: do they mostly produce possible histories?**

- At most 5% of simulated region-weeks have sales below zero.
- At most 5% of simulated histories average more than three times the
  observed sales.

**Why these numbers.** They are my proposals, not published limits. The
98% range only fails a history the priors make very unlikely. The 5% is
"mostly possible", and matches the tail outside a 90% range on one side.

## How it runs in rapid-mmm

| Engine | 0.12.2 | How |
|---|---|---|
| hb | Yes | The fit's own model graph, sampled with `pm.sample_prior_predictive` as `hb_export.prior_roi` does today; then `_predict` plus the model's weekly noise, as `holdout_band` adds it |
| PyMC-Marketing | Yes | The same call on the built model, asking for simulated sales as well as the parameters |
| Meridian | Not assessed | It can draw from its priors, but importing it needs an AVX2 machine |
| Robyn | Doesn't apply | It has no priors |

- **Files:** a new `prior_predictive_trial` block in `prior_check.json`:
  the observed facts, the simulated ranges, the two shares, the draws, the
  seed and the result. Existing keys don't change.
- **Code:** the rule is in `priors.py` (numpy only, so it is tested
  without an engine). Each exporter supplies its simulated histories.
- **Tools:** none reads the block while it is a trial, and a test holds
  that. Once it is shown, `get_model_health` and `grade_models` would show
  it, and an older file without the block would read "not assessed".
- **When:** the last step of a fit or export, after everything else is
  saved. It never stops a fit; only the media-share gate stops one.
- **Existing fits:** it needs the data and the config, not the posterior,
  so a re-export adds it without a refit (PyMC-Marketing's needs
  `--config`).
- **Time:** no sampling, so seconds to a couple of minutes per fit. That
  is an estimate: I time the first run on business F and record it.

## How it feeds the four questions

It feeds none of them while it is a trial. Once it is shown:

| Question | Effect |
|---|---|
| 1. Did the model pass its checks? | A note under this answer. It caps nothing. |
| 2. Can the data separate this channel? | None. |
| 3. Do the models agree? | None. |
| 4. Has a test confirmed it? | None. |

It is a fact about the model, so it never differs by channel. A pass
never raises a grade: sensible starting assumptions aren't evidence for
an answer.

## Acceptance test

Judged once, with seed 0, for both engines unless a row says otherwise.
All five must hold.

**Result, 2026-12-23: it failed.** Rows 1 and 2 fail in both engines, and
row 4 fails in PyMC-Marketing. PyMC-Marketing's priors put 49% of F's
simulated region-weeks below zero (limit 5%). hb's put 4.7% there, but
allow more variable sales than F's. Nothing was retuned. The table of
results is in
[DECISIONS](../DECISIONS.md#can-the-priors-produce-sales-like-yours-the-rule-fixed-before-any-result-2026-12-23).

| # | Data and priors | Must happen |
|---|---|---|
| 1 | Business F, shipped configs | Passes every part |
| 2 | Business D, the planned configs (`hb_plan.json`, `pymc_plan.json`) | Passes every part |
| 3 | Business D, PyMC-Marketing's default priors | Fails part 2 |
| 4 | A copy of F with December 2024's sales multiplied by 10 | Fails part 1 on the peak |
| 5 | The same draws scored twice | Identical results |

- **What I already knew:** row 3 isn't a blind prediction. Its media share
  was measured in 0.10 (308% to 1,568% of revenue), which already puts
  most histories over three times the observed sales. It tests that the
  code works. Rows 1, 2 and 4 haven't been run.
- **The likeliest failure** is row 1 or 2 on sales below zero. hb's
  region baselines have a prior of Normal(1, 0.5), which is wide.
- **If it fails:** the block is still written, the result goes in
  DECISIONS, and nothing (threshold, prior or seed) is retuned in this
  release.
- **Each test is seen failing once:** halving the simulated noise must
  move the week-to-week fact, and leaving out the baseline must fail
  row 1.

## What a buyer sees

**Nothing, while it is a trial.** The wording below is the draft for when
it is shown.

**Passes.** It says no more than this, because row 4 showed that loose
priors can't flag a wild history.
> The model's starting assumptions can produce sales like yours.

**Fails part 1, too tight.**
> Your busiest week is bigger than this model's starting assumptions
> allow for. It may credit that peak to media. Ask your analyst to add
> what drove that week (a promotion or holiday) and refit.

**Fails part 2.**
> This model's starting assumptions often produce impossible sales, such
> as weeks below zero. Its answers may lean on the data less safely. Ask
> your analyst to review the setup and refit.

**Not assessed.**
> We couldn't check this model's starting assumptions: {reason}.

The dashboard would show the analyst's version with the numbers. Client
slides say "starting assumptions", never "priors".

## Decisions (2026-12-23)

1. **Note or cap?** Neither yet: a trial shown nowhere until the
   PyMC-Marketing priors are fixed. With today's priors every export like
   F's or D's would say "fail", and a warning on every model says little
   about any of them. The media-share check already caps the case known to
   do harm.
2. **The thresholds** (98%, 5%, 5%, three times): as above, fixed before
   the first run and unchanged after it.
3. **Which facts?** These four. A seasonal fact was left out because the
   swing already carries it.
4. **National or regional?** National for part 1, region-weeks for the
   below-zero share. Regional facts on 18 regions would raise false
   alarms.
5. **Meridian:** later.
6. **Can a failure stop a fit?** No. A deliberate experiment with loose
   priors should still run.

**Before it is shown:** find which part of PyMC-Marketing's model gives
the negative sales, then fix its priors, which changes fits. hb fails rows
1 and 2 as well, so fixing PyMC-Marketing alone won't make the acceptance
test pass.

## Assumptions I made

- "Alongside the media-share check" means that check, its limits and its
  cap at D don't change.
- "Sales like the observed ones" means the shape of the sales line, since
  the engines scale by observed sales.
- PyMC-Marketing's installed version can return simulated sales from its
  priors for new and saved models alike. *Checked 2026-12-23 on 1.5.0: it
  can.*
- The engines rapid-mmm runs may be named here; no other product is.

## Sources

- Gabry, J., Simpson, D., Vehtari, A., Betancourt, M. and Gelman, A.
  (2019). Visualization in Bayesian workflow. *Journal of the Royal
  Statistical Society: Series A*, 182(2), 389–402.
- Gelman, A. et al. (2020). Bayesian workflow. arXiv:2011.01808.

In this repository: [the prior sensitivity rule](prior_sensitivity_threshold.md),
[the grades framework](grades_framework.md) and
[the engine lessons](../learnings/engines.md#a-prior-predictive-gate-tells-the-priors-apart).
