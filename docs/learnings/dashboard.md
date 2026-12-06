# Dashboard

Back to the [index](../LEARNINGS.md).

## One source of numbers

*2026-12-06, v0.5.* Every figure on the page is the output of the same
`results.py` and `compare.py` calls the tools make, embedded as JSON; a
test checks the JSON equals the tools' answers. The only maths ported to
JavaScript (the scenario planner, `mmm.js`) has a parity test under Node
to 1e-9, and CI requires Node so it can't be skipped there.

## Embedding JSON in HTML

*2026-12-06, v0.5.* A `<!--` inside the data produced invalid JSON, so
every `<` in the embedded data is written as `<`. The template had
duplicate placeholders, so rendering is a single regex pass.

## Round the same way in Python and JavaScript

*2026-12-06, v0.7.* Python's `:.0%` and JavaScript's `toFixed` rounded
0.985 differently. Both now round half up (`math.floor(v*100+0.5)` and
`Math.round`).

## Relabel every new text field

*2026-12-06, v0.7–v0.8.* Warnings and captions reached the page with raw
model names ("favours robyn"). Any new field that carries model or
channel names goes through the relabelling (PyMC, TV); look for raw
names in the built page before calling it done.

## Tight limits make plans coincide

*2026-12-06, v0.6.1.* At ±10–30% per channel the mean and cautious plans
are often identical because the limits bind. The Optimiser tab opens on
"No limit" when that's where they differ.

## Knock-on conflicts are one conflict

*2026-12-06, v0.4–v0.6.1.* With a fixed total budget, models that rate
two channels alike still "conflict" on them when they disagree on a
third, because money moves into or out of it. The summary names the
disputed channel and merges the knock-on conflicts into one sentence.

## The page is cached

*2026-12-06, v0.8.* When checking a rebuilt dashboard in a browser,
reload with a fresh query (`?v=2`): the old assets were served from
cache.
