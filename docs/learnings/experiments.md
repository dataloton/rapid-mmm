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
