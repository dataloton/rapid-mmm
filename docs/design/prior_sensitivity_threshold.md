# Prior sensitivity: the threshold (0.12.1 item 3)

*Approved 2026-12-20, before any sensitivity refit exists. The decision is
recorded in
[DECISIONS.md](../DECISIONS.md#a-channel-whose-return-depends-on-the-prior-is-capped-at-c-2026-12-20),
and no number in it moves after results are seen. Built in 0.12.1; the
result on business F is at the end.*

It extends the rule approved on 2026-12-10
([phase3_evidence.md](../fitting_plans/phase3_evidence.md), "Prior
sensitivity"): there, only the ROI prior was loosened, and the check ran
once on D and E. The 2026-12-20 clarification made it a note. This
decision makes it part of the grade.

## The refits

For each hb and PyMC-Marketing fit, three refits. Each loosens one prior
and keeps everything else (data, seed, sampler settings) unchanged.

1. **ROI:** the log-scale σ of every channel's ROI prior doubled (hb's
   LogNormal(μ, 0.9) → σ 1.8), with its median kept, as approved on
   2026-12-10.
2. **Carryover:** every channel's Beta(a, b) prior keeps its mean, with
   its concentration a + b cut to 4. Neither a nor b goes below 1, so no
   prior piles up at 0 or 1.
   - On business F, TV's Beta(5.42, 4.31) becomes Beta(2.23, 1.77).
   - The short-carryover Beta(1, 8.4) shared by online video, search and
     social becomes Beta(1, 3). Its 90% range is 0.02–0.63 instead of
     0.01–0.30, and with the floor on a, its mean moves from 0.11 to 0.25.
     Beta(1, 3) is PyMC-Marketing's own default.
3. **Saturation:** the spread doubled, median kept: hb's half-saturation
   LogNormal sdlog 0.7 → 1.4; PyMC-Marketing's lam Gamma(3, 1) →
   Gamma(0.75, 0.25) (same mean 3, twice the standard deviation).

## The rule

- **When it fires:** in any of the three refits, a channel's posterior
  median switch-off ROI moves by more than 25% of the original fit's 90%
  interval width (the 2026-12-10 threshold).
- **What it does:** identifiability is capped at C ("Blurred" in the four
  questions). The reason names the prior and the move, for example "the
  return moves 0.41, 38% of its range, when carryover is loosened".
- **Why 25% of the interval:** it is the threshold approved before any
  fit, on 2026-12-10, kept so that it isn't chosen after seeing results.
  Monte Carlo error is far below it. With bulk ESS at least 400 (the
  standard), a median's standard error is about 0.06 posterior standard
  deviations, while 25% of a 90% interval is about 0.8.

## When a refit can't be judged

- **A refit that fails the convergence standard, or doesn't run:** the
  check is *not assessed* for that fit, with the reason, and caps nothing.
  This is a stated exception to the 2026-12-13 rule (a check that can't
  be done caps at C). A refit with deliberately loosened priors can fail
  to converge for reasons that say nothing about the original fit, so
  that failure isn't read as weak evidence.
- **A fit whose sensitivity was never requested:** it stays a note
  ("prior sensitivity: not run") and caps nothing, as today. No existing
  grade changes until refits are run.

## Acceptance on business F

- **The check:** judged once, from the plan. The rule must flag online
  video and must not cap TV, search or social.
- **If it fails:** the check ships in 0.12.1 as a note only, with no cap.
  Its findings are listed with the grades, the result goes in DECISIONS,
  and nothing (threshold, priors, seed) is retuned this release.

## Cost and scope

- **Cost:** 3 refits × 2 engines on business F, 6 fits in all. The first
  is timed before the rest are started.
- **Out of scope for now:** Meridian (it needs an AVX2 run) and Robyn (it
  has no posterior).
- **Cite:** Gelman et al. (2020), Bayesian workflow, arXiv:2011.01808.

## Result on business F (2026-12-21)

The acceptance check failed: no judged refit moved any channel by more
than 7% of its range, so online video wasn't flagged. hb's ROI and
carryover refits stayed at REVIEW after a rerun with more tuning, a rule
decided before any move was read. As approved above, the check ships in
0.12.1 as a note (`prior_sensitivity.CAPS_GRADE` is off), and nothing was
retuned.

Two clarifications from building it. PyMC-Marketing's saturation refit,
Gamma(3, 1) → Gamma(0.75, 0.25), keeps lam's mean, not its median (2.67 →
1.82), as the parameters above give. And a refit the model wouldn't read is
refused: a wider ROI prior without the ROI-scaled effect prior, or a
carryover prior already at a + b ≤ 4. It would be the original fit again,
read as a pass. The numbers are in
[business_f.md](../datasets/business_f.md#prior-sensitivity-2026-12-21),
and the decision is in
[DECISIONS.md](../DECISIONS.md#prior-sensitivity-failed-its-acceptance-test-on-business-f-and-ships-as-a-note-2026-12-21).
