# Design note: a calibrated model must match its own experiment

*Draft, 2026-12-12. Design only, no code. v0.11 plan item 5
([plan](../fitting_plans/v0.11_plan.md)). The choices marked **Decision**
are open.*

## The problem, with business E's numbers

After calibration on the Atlantic TV go-dark, business E's TV grade rose
from D to C. Every engine still overstates TV: the true switch-off ROI is
3.34, and the engines' medians run 5.7 to 8.3.

| Fit | TV ROI, median (90%) | Prediction of the go-dark, 90% (CAD) |
|---|---|---|
| Hierarchical Bayesian (`hb_fit`) | 6.16 (5.08–7.40) | −264k to −178k |
| PyMC-Marketing, uncalibrated (`pymc_fit`) | 6.14 (3.74–8.34) | not exported |
| PyMC-Marketing, calibrated (`pymc_likelihood`) | 5.70 (3.57–7.52) | −298k to −145k |
| Meridian (`meridian_fit`) | 8.12 (6.93–9.56) | −336k to −248k |

The readout is −177,364 (90% −342,183 to −11,247; se 100,597). The
generator's true lift over the same ten weeks is −176,028, so the test
itself is accurate. The predictions are grading's own (`grading.experiment_component`,
through `converted_prior.predict_experiment`). The exporter's in-model
prediction for the calibrated PyMC-Marketing is −241,370 (−323,178 to
−157,969), about 1.37 times the true lift.

The grade rose through agreement, not through the experiment.
Uncalibrated, PyMC-Marketing's interval overlaps Meridian's by 53%. With
no single outlier, the verdict is "disagree" (agreement D). Calibrated,
the overlap falls to 22%, Meridian becomes the outlier, and agreement is C.
The kb caps hold every other component at C, so TV's grade went from D to C.

## What exists today

The grades' experiment component already compares each model's prediction
with each registered test, by the contradiction rule: draws of measured
minus predicted, the measured lift ~ Normal(estimate, se), with a
contradiction when the difference's 90% interval excludes 0
([learning](../learnings/experiments.md#a-contradiction-must-count-the-readouts-own-error)).
Two things keep it from acting here:
- E's TV readout is flagged ("warn") by the readout checks, and a flagged
  readout can't contradict (`grades.experiment_level`): it gives B or "not
  assessed", never a cap.
- When the model was calibrated on the test, the component only notes "the
  match is not independent".

## Proposed rule

For each healthy model and each test it was calibrated on (listed in its
`calibration_experiments.used`, whatever the readout check said):
1. Predict the experiment as the grades already do: the same weeks,
   regions and spend change, over the measured weeks with the cool-down. A
   go-dark is compared as an experiment, never as switch-off ROI
   ([learning](../learnings/experiments.md#a-go-dark-test-measures-the-experiment-not-switch-off-roi)).
2. The check fails when the contradiction rule fires (the difference's 90%
   interval excludes 0). A flagged readout still counts here: the model
   was told to fit it, so failing to fit it means the calibration didn't
   take hold, whatever the readout's quality.
3. A failed check caps that model's channel grade at C. The reason names
   the test ("doesn't reproduce e-tv-go-dark-atlantic, which it was
   calibrated on"), and "what would raise it" says "run another test on
   the channel, or refit".

**Decision 1:** the cap level (C proposed; D would treat a failed
calibration like a failed fit).
**Decision 2:** the range. The contradiction rule is proposed, as the plan
says. The stricter alternative, "the predicted median lies inside the
readout's 90% range", makes no difference on E (see below).
**Decision 3:** whether a flagged readout counts (proposed: yes, for its
own model only).

## What it changes on E and D

- **E:** nothing. The calibrated PyMC-Marketing's difference interval is
  −139,784 to +238,236, which includes 0. Its predicted median (−221k from
  grading's simulation, −241k from the exporter's) also lies inside the
  readout's range. TV stays C. Meridian's calibrated fit fails health and
  is out of every number either way. Its prediction, −339k to −250k, would
  pass too.
- **D:** nothing. No model is calibrated.

The check catches a calibration that didn't take hold. It can't catch a
37% overstatement through a test whose 90% range spans 0.06 to 1.93 times
its own estimate. **This rule would not have stopped TV's rise from D to C.**

## What would have stopped it (Decision 4)

The rise came from agreement between a calibrated model and models that
weren't. Agreement is meant to count evidence the models don't share
([learning](../learnings/experiments.md#agreement-isnt-evidence-under-a-shared-confounder)),
and a calibrated model now shares the test. One option: **judge agreement
on each calibrated model's uncalibrated fit, and let the test act only
through the experiment component.** The grading spec already takes an
`uncalibrated` export per calibrated model. On E this gives
hb–PyMC-Marketing 100%, hb–Meridian 20% and PyMC-Marketing–Meridian 53%,
with no single outlier. That's "disagree", agreement D, so TV goes back to
D. Slide 11 would then say the models diverge on TV and a test must
decide. The dashboard's Compare summary would follow only if the page also
compared the uncalibrated fit, which is part of the same decision.

The cost: calibration could never raise a grade through agreement, only
through the experiment component (B for a flagged readout, A for a
validated one). That matches what slide 11 already tells the reader ("A
grade rises only with evidence the models don't share, such as a test"),
but it is a grading-rule change, so it waits for a decision.

## Tests (each must fail once)

- A unit test on a toy calibrated export whose prediction excludes its own
  readout: the channel is capped at C with the test named. Break: feed
  the readout's estimate as the prediction, and the cap must disappear.
- E's committed grades: TV's calibrated PyMC-Marketing passes the check,
  with the difference interval recorded. Break: shift the prediction by
  3 se, and the cap must appear.
- A flagged readout used in calibration is checked (fails if the code
  skips flagged readouts).
- If decision 4 is taken: E's TV agreement is computed on `pymc_fit`,
  verdict "disagree", grade D, and slide 11 and the grades summary say so.
