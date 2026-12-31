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

*2026-12-20, v0.12.1:* superseded. `optimize_budget` now has a default
limit, ±30% of each channel's share of the requested budget (Meridian's
fixed-budget rule and default), so the tab opens on ±30%:
the same plan the tool gives when no limit is asked. The plans can still
coincide there; the tab's text says so ("The cautious plan is the same").
The default lives in one place, `results.DEFAULT_MAX_CHANGE_PCT`, and
"No limit" is asked for as `"none"`, since leaving the limit out now
means the default.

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

## Export notes are not client text

Business E's in-model fits record why each registered test was set aside,
in `calibration_experiments.notes`. Those notes are my analyst's record: two
of them compare the readout with "the generator's true lift" and name
`test_truth.json`. The dashboard quoted them in its "Tests set aside" list,
so a public page read as if the model had seen the answer. Pages and slides
now give the register's reason (the report's A15 wording), and a test scans
every sample page's visible, hover, collapsed and chart text, and every
report slide, for "truth" and "true lift". It failed once with the notes
put back.

## What a page mustn't show can't be in its data either

*2026-12-30, v0.12.4.* The dashboard's file holds the tools' answers, and the
page picks what it shows. I first took file names, hashes and raw errors off
the Other evidence tab only, and left them in the data as "out of sight".
Anyone can open a page's source, and one of those details can be the path of
another client's folder.

`dashboard.plain_data_notes` pairs each of the tools' lines with the sentence
that a client reads, and `reworded` replaces them in the page's data too. The
test takes the details from the tools' own answers and searches the whole HTML
file for them, so it can't pass on a page that never had any.

## A rounded value must not cross its threshold

The standard calls R-hat above 1.01 REVIEW. Business E's calibrated
PyMC-Marketing fit has 1.0103, which printed as "1.010" beside REVIEW and
read as a pass. `health_rules.rhat_text` prints 3 decimals, and more only
when 3 would round onto a threshold the value is above. The standard's
message, the dashboard and the report's A17 all use it, and a test checks
every committed export's printed R-hat falls on the side of its status.

## A page for fits on different data

`compare_models` refuses models whose data fingerprints differ, and the
dashboard called it on every page with two models or more. Business D's
run file pairs Meridian, fitted on `meridian_weekly.csv` (D's data with the
anomaly region-weeks masked), with hb and PyMC-Marketing on `weekly.csv`.
The report reads that run, since it never calls `compare_models`, but
`--run` stopped with the comparison's error. I found it only when a test
tried every run file. Such a page now shows each model, has no Compare
tab, and says on the overview which models used which file. The Channels
tab still shows their ROIs side by side, as the report does.

## A calibrated fit can raise agreement without getting closer to the truth

Replacing E's uncalibrated PyMC-Marketing fit with the one calibrated by
the TV go-dark moved its TV return from 6.13 (3.74–8.34) to 5.69
(3.57–7.52). Hierarchical Bayesian and PyMC-Marketing then agree on TV, so
Meridian becomes the outlier and TV's agreement component rises from D to
C. TV's true switch-off return is 3.34, below every engine's interval
before and after. The go-dark measures the experiment, not switch-off ROI,
so calibrating on it can't fix the shared overstatement; read a grade
change against the known answer before publishing it.

## Links between published pages are relative

The dashboard is published as a GitHub Pages project site, under
`/rapid-mmm/`. A link to `/business-e/` would leave that folder for the
domain's root and find nothing, so `page_links` accepts an href only if
it's relative to the page (`business-e/`) or https. The same check
refuses `javascript:` and `//host` links. A synthetic business's note
links to the case study by its https address on GitHub, because the
Pages site doesn't serve `docs/`. The page reader
(`tests/js/page_text.js`) records each tab's links and the header's
links, so a test can check the href a reader would follow.

## Text that names engines comes from the models shown

*2026-12-12, v0.11.* The Compare tab's intro was a fixed sentence,
`compare.BASIS`, written for sample A: "Meridian, PyMC-Marketing and
Robyn report this directly; hb adds its synergy to the channel's own
effect." Business E's page has no Robyn, and calls hb "Hierarchical
Bayesian". `compare.basis_text` now builds it from the models being
compared, split by behaviour: a model with a synergy term adds it to the
channel's own effect, and any other reports switch-off ROI directly.
Sorting by engine name would be wrong both ways: E's hb fits have no
synergy term, and sample A's Meridian was given one. The dashboard calls
the same function with the page's labels rather than relabelling the
key-named sentence, since relabelling also rewrites any channel name that
happens to appear in the text. The labelled sentence goes in its own
field (`compare_basis`, as `compare_summary` does): the first version
overwrote `compare["basis"]`, and the parity test
(`test_embedded_numbers_match_the_tools`, the page's `compare` equals the
tool's) failed in the clean clone. A page-only wording never edits a
tool's block.

## Negative numbers take the minus sign

*2026-12-12, v0.11.1.* The dashboard's `money` already wrote "−", but the
report's `fmt` and the dashboard's `num`/`pct` wrote "-", so A15 and the
Experiments tab said "drifted -2.20%". The sign now goes in where the
numbers become text:
- the report: `fmt._fixed` and `fmt.compact` (every report number goes
  through them); `change` and `signed_pct_points` test for `fmt.MINUS`;
- the page: `minus()` in app.js wraps `num`, `pct` and a tooltip, and drops
  the sign from a value that rounds to zero ("0.0%", never "−0.0%");
- text the tools write themselves: the calibration note
  (`results.signed_int`) and an export's own health text, which the
  dashboard passes through `dashboard.minus_signs` (a hyphen after a space
  or bracket and before a digit; "R-hat", "lags 0-4" and dates stay).

The guard (`tests/test_minus_signs.py`) scans every string of every slide
and every visible, hover, closed-table and chart text of the pages for a
hyphen before a number. Before re-recording the snapshots, every changed
field was checked to equal the old one with "−" turned back into "-": 40
slides changed and nothing else did.

A run file's `notes` go through `report.data.run_notes` for both A19's
footnotes and the Overview, with channel keys as labels, so the two show
the same text.

## Phone layouts: lines for chart labels, cards for wide tables

*2026-12-12, v0.11.1.* Business E's ROI chart labels each row "channel
· model · grade", up to about 35 characters. At 390 px Chart.js gave
the axis what it could and cut the rest off on the left.
- **Chart labels:** below 600 px each label is an array (channel, model,
  grade, flag), which Chart.js draws as lines. The y axis turns off
  `autoSkip`, so no row loses its label, and the box's height comes from
  the line count. On E the axis takes 121 of the canvas's 322 px.
- **Wide tables:** the register's eight columns become a card per test
  below 600 px. Each cell carries `data-label` (its column's name) and
  CSS draws it with `::before`. The DOM text is identical, so the page
  reader's visible text, and every test on it, doesn't depend on width.
  The header row is hidden visually but kept for screen readers.
- **Testing:** the page reader's `--narrow` makes every `max-width` query
  match and records a multi-line label as a list. The tests check each
  line's length against a cap fixed from the layout, not the output (24
  characters at 11 px, under half the canvas), and that the lines join
  back into the desktop label.

## One long word widens a grid on a phone

*2026-12-12, v0.11.* At 390 px business E's Model health tab scrolled
sideways (459 px). PyMC-Marketing's R-hat line names its worst parameter,
`intercept_latent_process_raw_hsgp_coefs_offset`, one unbreakable word,
and `dl.meta`'s `1fr` column can't shrink below its content's minimum.
The column is now `minmax(0, 1fr)` and its values take
`overflow-wrap: anywhere`; cards take `overflow-wrap: break-word`. The
same minimum-content rule made the Compare tab 467–540 px wide (the
phone grid's `1fr` sized each card to its content), and kept the sample
page's Dataset dropdown 2 px past the screen: a flex item (the header's
controls, then their label) doesn't shrink below its content unless it
has `min-width: 0`, and the select's 6 px margin sits outside its
`max-width`. Fixing the select alone did nothing; each box from the
overflowing element up to the page needed it. The page reader runs no
layout, so this is checked by eye: measure `scrollWidth` against the
viewport on every tab of every page at 390 px, and compare it with the
same page's `clientWidth` (a scrollbar changes the latter between tabs).

## Names on the page are the reader's, not the data's

*2026-12-13, v0.11.1.* The live check of v0.11.0 found two places where
the page showed the data's own names: business E's Geo picker listed
"atlantic" and "ontario", and D's data note named an export folder
(`meridian_plan_11c`), a data file and region keys.

- **The rule:** anything a reader sees goes through the function the
  report uses for it. Regions: `report.data.region_label` (the run file's
  `region_labels`, else the key in words: "AB Calgary"). The key stays in
  the URL (`?geo=atlantic`). Notes: written for the client in the run file;
  `tests/test_dashboard_header.py` fails on a snake_case key or a file
  name in any committed run file's notes.
- Reading a note's numbers back from the data before publishing caught a
  vague claim: "less than 0.1% each" became "0.08% and 0.05% of revenue".
- **Say only what the exports record.** D's "Not compared" note named its
  two data files. The obvious rewording ("Meridian left out one extra
  week") would have been wrong twice: the files differ in their columns,
  not the masked weeks (masks are in the fit configs), and
  PyMC-Marketing's export doesn't record its left-out weeks at all. A
  model that records nothing is unknown, not "none left out"; the note
  then says only that the data differed and points to the data note.

## Screenshots at phone width need device emulation

*2026-12-13, v0.11.1.* Headless Chrome on Windows won't make a window
narrower than about 500 px: `--window-size=390,844` lays the page out
wider and crops it, so a phone screenshot looks broken when the page is
fine. Set the viewport through the DevTools protocol instead
(`Emulation.setDeviceMetricsOverride`, width 390), and check
`innerWidth` in the page before trusting a shot.

## A free-text column keeps a readable width on a phone

*2026-12-14, v0.12.* The Channels table scrolls sideways on a phone
inside `.table-wrap`. Its Evidence column holds sentences (grade, what
sets it, what else limits it, what would raise it). At 390 px the browser
gave that column 107 px, so a 143-character reason ran to about 16 lines
of one or two words.

`table()` now takes the free-text columns (`proseCols`), whose cells get
the class `prose`. Under 768 px they keep `min-width: 35ch` and
`line-height: 1.5`. That follows the UI/UX Pro Max guidance for long
text in a table on mobile: keep the table scrolling in its wrapper, and
keep lines around 35–60 characters. At 390 px the same reason reads in
5 lines of about 29 characters, in a 257 px cell, with the table
scrolling 322 of 868 px. At 1366 px the rule is off and nothing changes:
the cell is 515 px wide and the table fits.

The page reader (`tests/js/page_text.js`) has no layout, so the test
checks the cells' class and the stylesheet's rule. I measured the widths
in a browser.

## "Every" counts only what was checked

Two takeaways on the dashboard were written as a search for a
counter-example: "is any marginal ROI below 1?" and "does any compared
model fail to beat the benchmark?". When the search found nothing, the
sentence said "every": "Every channel's next unit of spend still returns
more than it costs", "Every model predicts the held-out weeks better".

But the search skipped what it couldn't judge. A channel whose marginal
ROI is `None` was skipped by `mroi is not None and mroi < 1`, and a model
whose benchmark result was "not comparable" was in neither the "better"
list nor the "comparable but not better" one. So a page could say every
channel pays back when one had no number, and "Both models predict
better" beside a third that was never compared.

The rule: a sentence that says "every", "both", "all" or "none" is
written from three lists, not two (passed, failed, not judged), and the
universal word is used only when the third list is empty. Otherwise the
ones that passed are named and so are the ones not judged:

- "Where a marginal ROI was estimated, the next unit of spend still
  returns more than it costs. No marginal ROI for TV in Meridian."
- "Meridian and PyMC predict the held-out weeks better than ...: ...
  lower MAPE. Robyn couldn't be compared with it (its row says why)."

The same fix found a made-up reason. With no model comparable the line
said none "held out the same weeks as the benchmark", but `media_adds`
has four reasons (other data, no holdout window, other weeks, no holdout
error exported). The line now points to each model's row, which carries
its own reason.

Tests: `tests/test_dashboard_takeaways.py`, on sample A with a stand-in
benchmark Robyn can't be compared with. Seven of its nine tests failed
on the old code; the two that passed hold the wording that stays.

## A default read from a file beside the models

From 0.12.1 the optimiser's default limit per channel comes from the
channel's grade (decision 2026-12-21): `grades.json` and
`buying_limits.json` beside `models.json`. `results.py` knows nothing of
grades, so the limits come in as an argument (`channel_limits`), read by
one function, `grade_limits.read` (or `from_grades` for the dashboard's
run file). The server tool, `compare_models` and the dashboard all call
it. Had each read the files its own way, the chat's plan and the page's
plan could have been worked out under different limits.

- When the file isn't there, the answer says so ("No grades file was
  found, so each channel's spend stays within 30%…") instead of quietly
  falling back: a reader can't tell a 30% chosen from a 30% by default.
- The dashboard computes its plans in Python, one per Optimiser tab. A
  default that isn't one of the tabs (±10%, ±20%, ±30%, no limit) would
  never be shown, so the grade limits are a tab of their own, "By grade",
  which the page opens on when it has grades and leaves out when it
  doesn't. A "By grade" tab on a page without grades would be ±30% under
  another name.
- `max_change.share` used to mean the one limit, null for none. With a
  limit per channel there is no one limit when grades differ, so `share`
  stays the common limit when every channel has the same one and is null
  otherwise; `by_channel` beside it says which channel has which. An app
  that reads null as "no limit" can check `by_channel`.
- Read where the tools write. The first version read only the models
  folder's `grades.json`, while `grade_models` writes to `grades_output/`
  (or the user folder for the bundled sample) by default, so grading in
  chat never reached the next plan, and the answer said "No grades file
  was found". Review caught it, along with the dashboard built from a
  folder giving another default than the tool for the same folder; both
  now go through `grade_limits.for_models_folder`.
- A file read by default must be checked against what is loaded: reading
  `grades_output/` first meant grades of other models (business C's,
  graded into a folder now holding F) would have set F's limits. Each
  loaded model must now be a graded export fitted on the same data, or
  the grades are ignored and the note says so. A first version matched
  by folder name, resolving export paths from the grades file's folder:
  export paths are relative to the graded folder, so C's `hb_fit` label
  resolved to F's own `hb_fit` and passed (found by review). Names can't
  say which data a fit saw, so `grade_models` now records each export's
  data fingerprint and the check compares it; a file without them can't
  be confirmed. Regenerating the committed grades for the new field was
  checked by removing it and comparing each file with the old one: equal.
  C's had been written by `grade_models`, not `grade_businesses.py`, whose
  run changed its dataset label and export paths, so C was rewritten the
  way it was made.

## A page that contacts nobody

*2026-12-27, v0.12.4.* Up to 0.12.3 the page loaded Chart.js from jsDelivr.
It is now in the package and copied into each page.

- The npm file matched the hash the page already pinned, so the charts run
  the same code as before.
- Its last line names a source map the page doesn't have, and a browser's
  developer tools would ask for it. `chart_library` drops that line from the
  page and leaves the vendored file as released.
- The licence of a bundled file covers only its own project. Chart.js's
  build includes @kurkle/color, also MIT, whose notice has to ship as well.
- `tests/js/page_text.js` records every way a script can reach the network
  (`fetch`, an image's `src` and so on) as an error, so every test that reads
  a page checks it. It also runs the page's own copy of Chart.js before it
  swaps in the stand-in.
- The fake page can't show that charts are drawn. I opened business F's page
  in Chrome with every connection sent to a proxy that isn't there, and the
  charts drew.

## A best of needs something above zero

*2026-12-31, v0.12.4.* The page's sentences picked the channel with `max()`,
which gives a winner on any run. On copies of business F's Robyn fit with no
return above zero, the page said:

- "Online video has the highest ROI in the model", with all four channels equal;
- "Online video is the largest media contributor at 0%";
- "Robyn would move about C$6.11M out of TV and most into Online video", when the
  plan cut every channel and left the money unspent;
- "Online video is closest to saturation: its next unit of spend returns −0.09,
  against −0.20 on average", and that returns "rise before they fall". A curve
  that only falls does neither.

The last one appears only below zero. At exactly zero there is no ratio of the
two returns, so the sentence was already left out, and a check at zero alone
missed it.

A model with nothing above zero now gets sentences of its own, and beside other
models it is named. Channels at or below zero are left out of the sentences on
saturation, also when another channel is above it. With one channel above zero
and the others at zero the page reads as before, which a test holds word for
word.

"No channel's ROI is above zero in both models" can be read as "one of them has
one", so it says "in either model", and "in PyMC or Robyn" for two of three.

Tests: `tests/test_dashboard_zero_return.py`.
