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

## Extrapolation compares weekly spend with weekly spend

*2026-12-08, v0.9.* A budget scenario scales every week by scenario /
current, so its implied average on-air week is that ratio times the
observed mean on-air week. Compare that with the lowest and highest weekly
spend in the training weeks (nationally, or the geo's own for a geo view),
never a period total with a weekly value. Exports record the range
(`spend_range`, `spend_range_geo`); the tests put scenarios just inside and
just outside it.

## Model splits compare magnitudes, and opposite signs always count

*2026-12-08, v0.9.* Go-dark effects are negative (outcome lost) and
scale-up effects positive, so a split check that only looked at positive
values never fired for go-dark tests. Compare sizes when the models agree on
the sign; flag any disagreement on the sign (the strongest kind).

## Restyling: no downloaded fonts, hex colours only

*2026-12-09, v0.9.* The page runs offline under a strict Content-Security-Policy
(`style-src 'unsafe-inline'`, no `font-src`), so a design's web fonts (DM Sans,
DM Mono) are named first in the font stack but never downloaded: installed
copies are used, otherwise Inter / system fonts and Consolas-style monospace.
Loading them would mean widening the CSP and sending every reader's request to
a font host. Keep every colour variable in `style.css` a six-digit hex value:
`app.js` reads them for Chart.js and appends an alpha (`css("--muted") + "99"`),
which breaks silently with `rgb()` or named colours. Charts keep the Okabe-Ito
channel palette for colour-blind readers; a restyle changes the page around them.

## A test named after a word a rule looks for tests pytest's folder

*2026-12-13, v0.11.* The refusal tests for truth files passed for the wrong
reason. pytest names `tmp_path` after the test, so
`test_a_run_file_with_a_truth_export_is_refused` ran in a folder whose name
had "truth" as a word. The reader refused that folder before it reached the
planted file. Under the old substring rule, every input in
`test_a_run_file_naming_a_truth0` was refused the same way.

The tests now name the planted file in the expected error
(`match="planted_truth.json"`), point every other input at real files, and
have names without the word. A test of a rule on paths must check which
path was refused, not only that something was.

The fail-once copies repeated the mistake: a copy named
`fo26_truth_substring` was refused whole, and so would have been under the
fixed rule. So the rule now looks only at what the run file names, below its
own folder (`is_truth_path(path, root)`). The folders a run sits in are the
user's filing, not inputs. The copies are numbered.

## A closed table is one click away, not on screen

*2026-12-13, v0.11.* The page reader counted the text of a closed
`<details>` (the "Show the numbers as a table" blocks) as visible. A reader
sees only the summary until they click. It now reports that text separately
as `collapsed`. So "beside every number" is checked where it is actually on
screen: the chart labels and the visible notes.

## Plant a failed model whose numbers are its own

*2026-12-13, v0.11.* To show a failed model reaches no number on the page,
plant one and compare the page with and without it. My first idea was to copy
one of sample A's models and give it a failing R-hat. That can't show a leak:
its numbers are already on the page under the passing original. The planted
model is business E's PyMC-Marketing fit instead, with an R-hat of 3.8. Its
channels and ROIs are its own, so any of them on sample A's page would be a
leak.

The test reads both pages as a reader sees them. Every chart's data, labels,
tooltips and annotations must be identical. Each tab's text must be identical
too, apart from the overview's "Left out" notice and the failed model's card
at the end of the health tab. Planted first, the model would have been the
default, so the test also covers falling back to the first model that passes.
Business E's run file gives a real case: its calibrated Meridian fit fails the
standard, and the dashboard leaves out exactly the fits the report does.

The first fail-once run let the two main tests through. They found sample A
through the package's default data folder, and in a broken copy of `src/`
that folder doesn't exist. So both tests errored in every broken copy
instead of failing, and the break meant for them (comparing all four
models) passed unnoticed. They now name `data/models.json` themselves.
Before counting a fail-once, I check that it reports failures, not errors.

## Check what the reader sees, not what the payload holds

*2026-12-13, v0.11.* The page builds itself in `app.js`, so the payload can
hold a sentence that never reaches the screen, or reaches it only on hover.
Business E's calibration note was one: it sat in a `title` attribute. A
claim about what the dashboard shows needs the page as a reader sees it.

`tests/js/page_text.js` runs a built page's own scripts in Node against a
small fake DOM written for them, with no new dependency. It opens every tab
and returns each tab's visible text, apart from hover-only titles and hidden
elements. A Chart.js stand-in draws nothing but records every live chart:
its tab, title, axis titles, labels, dataset labels and data. It also runs
each chart's tooltip callbacks and its plugins' drawing calls, to record the
text they would show. `tests/test_dashboard_page.py` checks the reader on a
made-up page with a known answer, then on sample A and business E.

Decode Node's output as UTF-8 explicitly. Windows defaults to cp1252,
which turns the page's R² into "RÂ²" without any replacement character, so
a check for U+FFFD alone would pass on garbled text. The test checks that R²
itself comes through.
