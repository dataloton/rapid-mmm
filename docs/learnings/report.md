# Client report

Back to the [index](../LEARNINGS.md).

## Browsers measure Inter wider than its own metrics

*2026-12-11, v0.11.* The layout wraps and places text using Inter's
advance widths, read through reportlab, and the PDF matches them exactly.
Chrome drew the same strings about 2% wider. A 17 px line measured at 334
px drew at 340 px, so styled runs placed end to end overlapped by a few
pixels. Each SVG `<text>` now carries `textLength` set to the layout's
width, with `lengthAdjust="spacingAndGlyphs"`. The browser then fits each
line to the width the layout gave it, so HTML and PDF place every line
the same way.

## A year comparison needs whole years

*2026-12-11, v0.11.* Business C's data run from July 2024 to June 2026.
Grouped by calendar year, its "2024" has 26 weeks and "2026" has 25, so
"revenue grew from 2024 to 2025" compared half a year with a full one.
When any calendar year has fewer than 52 weekly dates, the report
compares 52-week years counted back from the last week, and it labels
them wherever they stand in for years:

- headlines say "the 52 weeks to 22 Jun 2026";
- axes and columns say "To 22 Jun 2026";
- a footnote names each period.

Calendar years stay when every year is whole, as on business E. Business
D's 2025 has 51 Mondays, so D gets 52-week years too.

## Check generated text on every business, not only the one it was written on

*2026-12-11, v0.11.* The headline rules were written against business E.
Running them on A, C and D found four problems E couldn't show:

- "fell from 9.00M to 9.00M": D's yearly budget is flat. The rule now has a "held at" case.
- Channel names lower-cased ("tv") where a run file gave no labels.
- A middle value off the end of the returns axis (D's paid search, 15–18 against an axis ending at 10).
- Table headers too wide for their column once years became 52-week labels.

The snapshots of A, C, D and E were recorded only after each render had
been checked by eye. Recording first and looking later would have frozen
these problems into the tests.

## The wheel ships every file under the package folder

*2026-12-11, v0.11.* Hatchling's wheel target includes every file under
`src/rapid_mmm`, not only Python files. The fonts, `OFL.txt` and
`SHA256SUMS` therefore ship without a package-data setting. I confirmed
this by building a wheel and listing it. `tests/test_report.py` checks
that nothing in `pyproject.toml` excludes them.

## Greedy allocation isn't optimal under linear constraints

*2026-12-12, v0.11.* The first scenario engine moved budget in small
steps to the best next dollar, then swapped pairs. On concave curves
with only per-channel bounds that finds the optimum. With region totals
and funnel shares it does not: removing business E's Atlantic minimum
gave a plan with 292k less revenue, which a correct optimum can never
do, because removing a constraint only widens the feasible set.

The plans are now solved exactly. Each pooled curve is cut into linear
pieces with falling slopes, and a linear program (scipy's HiGHS) picks
the spend on each piece under every constraint. The step search is kept
only for curves that aren't concave, or with synergy, where pieces don't
apply. `tests/test_report_scenarios.py` checks:

- the LP against an exhaustive grid on a three-channel case, with and
  without linear constraints;
- that relaxing any constraint that narrows the band never lowers
  revenue.

A constraint can also widen a band, for example a lock below the preset's
floor. Relaxing that one can lower revenue, so the slides say it "widens
the band" and never show a negative cost.

## Measure a spend change against its own scope

*2026-12-12, v0.11.* The region scenario slides plan each region on its
own curves. Their cards first computed the "biggest moves" against
national spend, so Atlantic's out of home showed −97% in a band whose
floor is −50%. Every number on the card was right except the one baseline.

Each card, region chart and A7 cell now records its scope and channel.
`scope_problems` in `tests/test_report_scenarios.py` recomputes every
shown change from that scope's own spend. It requires each change to lie
inside its preset's band unless a constraint widens it there; such a
change must carry the "widened by a constraint" flag. To make it fail
once, a test puts regional cards back on the national baseline (48
problems). Stripping the flags from the constrained slides gave 4
problems.

## Check a layout on the run with the most items

*2026-12-13, v0.11.* Stage 1b's slide 13 lists each region's scenario
results under the three cards. The reference has four regions and
business E has four, so the table fit in every check made against them.
Business D has 18 regions, and the table ran through the footnotes into
the footer. I checked D's deep dives and region pages by eye but not its
slide 13, so the overflow shipped in the stage 1b commit.

The table shrinks its type to fit, but only down to a floor, and past
the floor it overflows. A list whose length comes from the data
(regions, channels, vendors) needs a cap or a summary. The region cap
does both: slide 13 lists up to four regions, the appendix gives the
largest six their own pages, and one table holds the rest. Before
recording a snapshot, check each slide whose length depends on the data
on the run with the most items.

## A negative width draws nothing, silently

*2026-12-13, v0.11.* Business D's page logged 54 "negative width"
errors in the browser console. All of them came from A5, which gave each
region a panel of three yearly bars, every panel in one row. With 18
regions each panel is about 56 px wide. The bar width (the panel's
share minus an 18 px gap) came out at −13.19 px, so the browser drew
none of the bars. No value had lost its sign; the slide simply showed
no data on D, and the snapshot recorded it as fine.

A5 now keeps the panels up to the reference's four regions and puts
more in a table of the same figures. A test renders all four sample
runs and fails on any SVG shape with a negative width or height. Like
the region list, a count that comes from the data needs checking on the
run with the most items, and a shape that collapses must fail a test,
not just the console.

## A table that shrinks to fit hides a layout problem

*2026-12-13, v0.11.* With four regions, slide 13's table fit, but in 10
px type with 8 px ranges; the reference's is 15 px with 13 px ranges.
The table shrinks its type until its rows fit, so the scenario cards
above it, 395 px tall against the reference's 305 or so, silently took
the table's room. Nothing failed, and a glance at the slide shows a
table, not its size.

The fix makes room above rather than shrinking the type. The cards take
the reference's sizes (24 px figures, 12 px labels, 13 px model names).
Each figure column is as wide as its label and range need. The moves
run down two columns, and a flag goes under its move when it doesn't
fit beside it. The table sits 14 px under the cards with the
reference's tighter header. D's tallest card is now 341 px, and the
table keeps 15 px on D and E.

On a business slide, table text can no longer shrink below 13 px,
headers and ranges included. A test reads every table on a business
slide from the laid-out page and fails on text under 13 px, on a table
that runs into the footnotes, and on slide 13's table below 15 px. The
appendix may still shrink to 10 px.

## Name every verdict a slide reads

*2026-12-12, v0.11.* The cross-check slide (`business.diverge`) reads the
grades' agreement verdict and had wording for agree, disagree and
inconclusive. Grading later added "outlier" (the models disagree, with
one engine apart from the others), and the slide's fallback turned it
into "not compared". Its headline then counted TV among the channels
"too wide to compare" on business E, and on D, while both grades named
Meridian as the outlier. The slide now tags the engine ("Meridian
apart") and leads with it. An outlier the run doesn't hold can't be
named, so it reads "diverge", which is still true. The footnote lists
"one model apart" only on slides that use it, so other reports don't
change. The wording now lives in `compare` (`named_verdict`,
`agreement_tag`, `agreement_clause`), shared with the dashboard's
Channels tab, and raises on a verdict it has no words for. The Compare
tab, the grades' reason and A7b are plan item 7.

## The report checks its data before it builds

v0.12, from the messy-data runs. The report read whatever weekly file
the run named and never checked it. I built business C's current run
(`report_2026-12-14.json`) with its weekly data replaced by
`scripts/make_messy_data.py`'s duplicate_dates file (eight region-weeks
repeated, seed 20261214) and compared every slide text with the clean
build:

- "Revenue was flat" became "Revenue fell 1%" (the 52 weeks to June
  2025 against the 52 weeks to June 2026);
- media spend in the earlier year went from 630k to 634k, in the spend
  slide's headline and in two figures;
- the seasonality slide said the yearly shape "changes from year to
  year" instead of following the same shape (lowest correlation 0.78
  against 0.81).

Nothing said the data were off. The report also set models side by side
without the same-data check `compare_models` refuses on.

`report.data.load` now stops in three cases, each with what is wrong
and what to do:

1. The healthy models were fitted on different data (`compare.data_files`).
2. The weekly data aren't the file the models were fitted on: its
   fingerprint against each model's recorded one, or a checked
   derivation's source. This is what catches the case above, where the
   models were fitted on the clean file.
3. The weekly data fail a blocking structure check, the same
   `diagnose.checks.structure` rules `diagnose_data` runs. This catches
   models fitted on the messy file itself.

A fit on a checked preprocessing of another's file (business D's
Meridian 11C) is left out of both same-data checks, as `compare_models`
leaves it out. A weekly file without the config's date or outcome
column stops the report too, rather than skip the checks. C, D and E's
committed runs pass all three; sample A names no weekly data, so only
the first applies to it.

Fail-once: six of the eleven tests fail on main's code (it builds
without a word); the other five check the fixture and that committed
runs still load.

A run of a preprocessed fit alone, such as business D's Meridian 11C in
a run naming D's `weekly.csv`, is refused. 11C isn't left out there,
because no other model's file is its source. The report can't yet take
figures from the file the input was prepared from; that is 0.12.1 work.
Until then, the refusal says which model read a preprocessed version of
the weekly file and tells the user to "pass the preprocessed weekly
file the models were fitted on (meridian_weekly.csv) as weekly_data in
the run file, with the config that describes it". The test follows that
advice and the report builds. On the earlier code the refusal gave the
generic "name the data file … or refit".

Every refusal from these checks now passes a three-part check: the
labelled lines "What happened", "Why" and "What to do", each a sentence
ending in a full stop. All four already did, because `UserValueError`
requires the three parts. The check was shown to fail on a message
missing "What to do" and on a part with no full stop.

On the full report, 11C sits on the cross-check slide ("MODELS
CROSS-CHECKED"). Its data note there says Meridian's input "was prepared
from the same data with these changes: …", and
`test_the_engine_comparison_slide_names_a_derived_or_preprocessed_input`
holds that.

## Missing inputs never reach a slide

v0.12, from the sweep. Slides printed what they were missing:

- with no currency in the run or the exports, the cover's line ended in
  an empty item (" · ") and labels read "Spend over the period ()",
  "COST PER 1,000 IMPRESSIONS ()" and "CPM ()"; the spend footnote read
  "Spend in , from …";
- a region with no spend has no return (it divides by zero), shown as
  "nan";
- a readout without its method left the footnote "Readout: .".

Now `fmt` turns a value that can't be computed into "n/a", the deck's
existing word for it, in every number format and range (the code
review found `times` and `dollars_or_cents` missed at first). The
competitors' spend sentence is left out when the ratio can't be
computed. `fmt.unit`
leaves the currency out of a label when there is none. The footnotes
leave out what they lack.

`tests/test_report_text_gaps.py` builds business E's deck with no
currency and no readout methods, and scans every slide text for "()",
"None", "nan", "Readout: ." and empty separators. It failed on five
texts before the fix. Business D's run names no currency, so its slide
snapshot (`tests/data/report/business_d.json`) had recorded three of
them. I regenerated it with `UPDATE_REPORT_SNAPSHOTS=1`, and only those
three texts changed.

A registered test always has its length: the registry refuses a record
without `weeks`, and the experiment slide reads it directly, so the
sweep's "None weeks" only follows a hand-edited record and wasn't
changed. A grade of None still draws as "•" on a chip; what it should
say is open.

The "nan" region is tested end to end too
(`test_a_region_where_a_channel_never_spends_reads_n_a_end_to_end`),
not only through `fmt`. It builds business E's whole deck with CRM never
spending in the first region and that region's CRM return recorded as
NaN, as an export records a return it can't compute. A6's heatmap cell
reads "n/a" and no text on any slide reads "nan" or "inf". On the code
before the fix the cell read "nan".

Settled 2026-12-15: a grade of None reads "not graded", as a channel
without a grade does since the Sweep 2 fix. Only the top 10 passed None:
its findings that aren't one channel's claim (media's share of revenue,
the regions, channels that move together, the tests). They now carry
`rules.NOT_GRADED`, drawn as a grey "–" chip, and `layout.chip` draws
None the same way. The slide explains the chip:
- in a run without grades, with the Sweep 2 note;
- in a graded run, with "–: not graded. These findings are about media
  as a whole, the regions or the tests, not one channel, so they carry
  no evidence grade." (a draft for approval).

A channel finding can be "–" in a graded run too, when no model passes
for that channel. The code review found that the finding note then
explained that chip with the wrong reason. The top 10 now adds the
channel note as well whenever a channel finding is "–"
(`test_a_channel_without_a_grade_in_a_graded_run_gets_the_channel_note`;
on the earlier version it got only the finding note).

`draw_top10` never drew footnotes, so sample A's and business C's
earlier runs had the Sweep 2 note in the slide data but not on the
slide. It now draws them under the findings: business E's ten findings
and the note end at y = 661 of 848.

Test changes:
- `test_a_graded_run_shows_its_grades` used to assert that no slide of
  a graded run shows "–". It now leaves out the top 10's non-channel
  findings, because they have no grade to show, and checks the top 10's
  note.
- The five report snapshots were regenerated
  (`UPDATE_REPORT_SNAPSHOTS=1`). They change in 10 top-10 grades
  (null → "–") and in the note on the three graded runs (C, D, E).

Fail-once: on the earlier code the new test finds None grades in all
five runs. With only the old `draw.py`, sample A's note isn't drawn.

## Say what set the grade, not the component's name

v0.12 audit, items 37 and 38. Grades name the component that set a
level ("identifiability"), and the report had one client sentence per
component: "This channel's spend didn't change enough on its own, or
moved too closely with other channels". Identifiability is the lower of
a data part and a prior part. On business C the data part was A for
every channel; Meridian's identifiability was C because it has no prior
ROI draws, so the prior part couldn't be assessed. The deep dives for
search and social blamed the spend, and their DATA line, which said
"varies on its own" whenever no pair was recorded, contradicted it.

The report now words identifiability by the part that set it
(`grades.identifiability_reason`): the spend sentence when the data part
did, otherwise one of two drafts for approval:
- prior part not assessed: "We couldn't check how much of this estimate
  comes from the data rather than from the model's starting
  assumptions.";
- prior part weak: "The data moved this estimate only a little from the
  model's starting assumptions.".

grades.json keeps the reason "identifiability"; only the report's
wording changes. The DATA line reads the grades entry (drafts too): a
pair, too little variation, variation that couldn't be measured, or
"varies on its own"; then "It ran at too few spend levels to trace the
shape of its curve." when `curve_identifiable` is false. Without grades
it says the data checks weren't part of the report.

A16 said "None of the three channels moves with another, so the data
doesn't hold the grades back" on business C, whose TV and search curves
are capped for too few spend levels. Its heading now counts every data
limit (pairs, little variation, few spend levels) and names blocked data
first. Business D's heading now names six of seven channels, not four.

The rule: when a grade has parts, word the part that set it; and a
sentence that claims the good case must read the check that supports
it, never be the default when no problem was recorded.

Tests: `tests/test_report_grade_reasons.py`. All seven fail on the
earlier code, run with only the new constants added: the deep-dive
tests on the contradiction itself, the no-grades test on "varies on its
own", and the three A16 tests on the old heading. The five report snapshots were regenerated: the
changes are the deep dives' grade text and DATA lines, the top 10's
reason lines that used the spend sentence, and A16's heading.

## A footnote about every test counts the records

v0.12 audit, item 42. A15's footnote said "Every test is read with two
methods and checked for regions drifting apart before it started."
Business E's four records were written from the dataset's own readouts,
and each names one method (`lift.method`); a record the analysis tool
writes holds every method it ran (`analysis.methods`). The footnote now
counts both from the records (`appendix.methods_read`), and counts the
tests the drift check reached in the readout checks. Business E's now
reads "Each test is read with the one method its record names. Every
test is checked for regions drifting apart before it started." The
sentences are drafts for approval.

Tests: `tests/test_report_register.py`. Both fail on the earlier
footnote. Business E's snapshot changes in that footnote only.

## Test the report on every writer's records

v0.12 audit, item 39. The report's tests run on the committed registry
records, which carry a percentage lift (`lift.pct`) from each dataset's
own readout. A record written by the analysis tool
(`analysis.build_record`) has the lift in money and no percentage. The
test slide, the top 10's test line and A15 read only `lift.pct`, so
they showed no lift or range; the tested region's page read
`rec["lift"]["pct"]["estimate"]` and stopped with a KeyError. A
factorial record has `channels` and `interaction` instead of `channel`
and `lift`, and stopped the same pages.

One helper, `business.shown_lift`, now gives a record's lift as every
slide shows it: the percentage when there is one, else the lift in the
run's currency, with its range at the record's own interval level. The
test slide's record is a one-channel test (`Facts.test_record`); A15 and
the region page name a factorial's channels.

Writing `lift.pct` is the analysis tool's side (items 39, M7 and M14
share that cause), so the money fallback stays useful for any record
without one. The dashboard's call to `register_entries` passes no
currency yet, so there an amount shows without its currency.

Tests: `tests/test_report_register.py` strips `lift.pct` from business
E's records and adds a factorial. On the earlier code the three tests
fail: with KeyError: 'pct' on the region page and KeyError: 'lift' on
the factorial.

## "Used as evidence" comes from the grades

*2026-12-15, v0.12.* A15 and the dashboard's register called every record
that wasn't set aside "Used as evidence in the grades". On `main`, a
planned test (no `lift`) or a factorial without one crashed the register
(KeyError: 'lift'); `shown_lift` (above) already fixes that on this
branch. The claim was still wrong: grading gives an experiment level only
to a single-channel test it can compare with a model's prediction. Now a
record is "used" only when some model's experiment part gave it a level.
A planned test says it hasn't been analysed, a factorial says the grades
read one channel at a time, and any other unused test says the grades
couldn't compare it with the models. The headline counts them as "not
used". Business E's register is unchanged (its one test in use has a
level).

Tests: `test_a_test_the_grades_didnt_use_isnt_called_evidence` in
`tests/test_report_register.py` fails on the earlier code.

## A test calibration refused is a check, not calibration

*2026-12-16, v0.12.* Grading compares every registered single-channel test
not set aside with each model, whether or not calibration used it. A test
calibration refused (methods disagree, one method, no region history, a
ratio positive on too few draws) therefore got a level, and the register
said "Used as evidence in the grades", which reads as if a model was
calibrated on it.

Calibration records each refusal as a note in `calibration_experiments`.
The notes from `registry.matching` and the converted prior start
"experiment <id>"; Meridian's data-history errors didn't, so
`calibrate.refusal_note` now adds the id. `grading.refused_in_calibration`
reads the ids (never one the fit used), and a record row carries
`calibration_refused: true` only when refused, so earlier grades files
stay as written. When no model was calibrated on a refused test, the
register says it was used in the grades as a check on the models only.
No committed business has such a test (E's refused tests are set aside in
the registry), so no committed output changes.

Tests: `tests/test_calibration_refused.py` fails on the earlier code.

## Every reason grading can give has client wording

*2026-12-21 · v0.12.1.* The four answers' reasons in grades.json are pieces
joined with "; ", written by `grading.component_words`, the cap words, the
knowledge-entry titles, the set-aside reason and the exclusion words. The
report turns each piece into client wording in `report.answers`, and stops
with an InternalError on a piece it has no wording for, so a new reason
can't reach a slide in analyst words.

The coverage test (`tests/test_report_answers.py`) lists every piece those
sources can produce and parses each one. It failed the first time it ran: one
knowledge title holds "; " itself ("a prior can't override …; add the
experiment as a likelihood"), so splitting the reason broke the title in two
and neither half had wording. The parser now joins parts back together when
they form a known title. A prefixed piece ("the models can't be compared: …")
can also hold "; " (business D's preprocessing notes), so it takes the
following unknown pieces as part of itself.

The rule: when text is joined with a separator and parsed back, enumerate
every producer's output in a test, including text that can contain the
separator, and make an unknown piece stop the build rather than pass
through.

The review of the change found three more things a passing suite hid.
grades.json's model ids aren't the run file's model names (business C grades
`hb` for the run's `hb_tuned`), so a map keyed on run names printed `pymc`
and `robyn` on client slides: `appendix.grade_model_labels` now matches the
graded export's folder to a run model, and a test checks C's pages for every
grades.json id. A clause built from every model's figure, not the piece's
own, printed "narrowed by only −45–2%": each piece now says its own figure,
and the figures are merged into one span. And the dashboard grouped its
steps by grades.json's fix strings while the report grouped them by action,
so the same channel had one step in the report and two on the page: the page
now takes its steps and buying line from `answers.answer_block`.

## A grade word comes from the channel's grade

*2026-12-21 · v0.12.1.* The business slides said "not decision-grade" of
D channels (and slide 13 of D or not-graded ones), a phrase that reads as
any grade below A, while the grade key and the four answers used Confident,
Likely, Unclear and Unreliable; mapping the old phrase to "Unreliable"
would have called C channels D. Each sentence now names the grade it read
(`rules.graded`: "graded Unreliable (D)"; `rules.grade_tag` after a name),
and a sentence about several channels names each one's grade. The C hedge
moved from "likely" to "probably", since "Likely" is B's word.

`test_no_slide_calls_a_channel_by_another_grade` reads every sentence on
the sample reports and fails on the old words, on "likely" as a hedge, on
a grade word that isn't its letter's, and on a letter that isn't the
grade of a channel it is said of. A bracketed tag is said of the name
before it; any other form of every channel listed before it ("TV and CRM
are graded …"), of the deep dive's own channel when none is named, or of
a count ("four of the six are …"), which is checked only against how many
channels have that grade. A grade said of nothing fails, so a new form
can't pass unread. The first version checked only the nearest name and
skipped sentences without one (the review found the deep dive's
saturation line and every list unchecked). Checked against the real
slides with C and D swapped, it flagged every sentence that names a
grade but one, a count form on business E (A7).

The rule: a word that stands for a grade is produced from the grade, not
written into the sentence, so it can't drift from the letter.

## Measure text as it is drawn

*2026-12-22, v0.12.1.* A table sets each row's height from the lines its
wrapped texts take, then draws them. The two steps used different widths.
A grade chip moves its cell's text 32 px to the right, and the height was
measured as if it didn't. On business E's TV grade page, "No test yet: the
test may have measured more" measured one line and drew two, so "more"
landed below the row's line. The row only shows the fault when no other
cell in it needs as many lines, so the other 19 grade pages on businesses
C, D and E looked right. Bold cells had the same fault in waiting: they
were measured in the regular weight, which is narrower.

`draw_appendix._cell_lines` now measures in the room the chip leaves
(`CHIP_ROOM`, which the drawing uses too) and in the cell's own weight. Of
223 slides in the five sample runs, only that page is redrawn. The
snapshots hold the slides' content, not positions, so they couldn't catch
this and didn't change.

`test_no_table_text_spills_below_its_row` in `tests/test_report.py` reads
every table from the laid-out page and fails on a text that ends below its
own row's line. On the earlier code it fails on business E, on that word.

The rule: whatever moves or styles a text when it is drawn must be in the
measurement too, from one shared constant, and a layout check reads the
laid-out page.

## Read the wording on the run with the fewest items

*2026-12-23 · v0.12.2.* The report's sentences were written on runs with
three or four models and channels at C or D. Business F, the default
sample since 0.12, has two models, every channel graded B, and models that
agree closely, and its report showed five faults no other run could:

- "TV clears profit breakeven in all two models" and "Re-fit all two models
  with the test". Counts of every one of something now go through
  `fmt.all_count` ("the model", "both models", "all three models"), in the
  business section and in the two appendix notes that said "All N regions".
- "16%–16% of all revenue": both models put media at 16%. `fmt._range`
  shows one value when the two ends read the same after rounding, for
  money, ratios and percentages alike. That is right for a span across
  models (the lowest and highest model's figure), not for one model's 90%
  interval, where one value would read as certain: the review of this
  change found the deep dive's by-model column, A17 and the grade answers
  printing intervals through the same formatter. Those use
  `fmt.ratio_interval`, which always shows both ends.
- "Act on TV, paid search, paid social and online video; test the rest."
  with no channel left. The decision now names the channels left over
  ("hold X until the evidence is in", summarised past three) and drops the
  clause when there are none. It says "hold", not "test": some of those
  channels need spend variation or a grade, not a test, and the steps
  below the decision say which.
- "Aim: TV B → B". A test on a channel already at A or B raises no grade, so
  the aim says what it settles ("Aim: confirm TV's return"); "D → B" stays
  for a channel the test can raise, and a channel with no grade reads "TV
  graded", never "– → B".
- "Media earned about $2 for every $1" beside 2.41–2.43. The headline
  rounded to whole dollars. `fmt.about_per_dollar` rounds to one decimal
  and shows cents ("about $2.40"). Rounding each end to the nearest tenth
  put business C's range outside the one shown ("about $0.60–4.40" beside
  0.61–4.36), so a two-ended range is rounded inward ("about $0.70–4.30").
  A single value stays at the nearest tenth: F's $2.40 is just below 2.41,
  and no one-decimal figure sits inside 2.41–2.43.
- Slide 12's "the next dollar of paid search still returns about $3"
  beside 2.52–2.67: the same rounding in `fmt.dollars_or_cents`, which now
  gives "about $2.60" ("about $1.00" where cents would say 100).

The five slide-model snapshots changed in the two headlines only.
`tests/test_report_wording.py` has one test per rule, each checking the
formatter or builder and business F's whole deck; each failed on the
earlier code. A scan of F and C compared every "about $N" with the range
shown beside it.

The rule: read a new run's generated text for the small cases (one or two
models, nothing left over, a grade already reached) as well as the large
ones, and give each counted or ranged phrase one formatter.

## A second language: numbers once, and read the page

*2026-12-23 · v0.12.2.* What the French report and dashboard taught me.

- **Compute once, write twice.** Building the dashboard once per language
  would have run the optimiser twice and could have given two answers. The
  numbers are computed once, the sentences are written per language on
  them, and the build stops if any value that isn't text differs.
- **A made-up language finds text outside the catalogue, not English
  inside it.** Every check passed while the French page said "None", "Also
  needed" and the optimiser's method in English, and its ROI axes "0.5":
  the made-up language marks a tool's own sentence as if it were
  translated, a line with one French word isn't an English line, and
  Chart.js writes its own axis numbers. I saw them only by opening each
  tab. Now a test looks for English words inside French lines, and the
  charts take the page's language.
- **Hedges are what a translation loses.** "Backs" had become "garantir".
  The test that every hedged sentence stays hedged, and that no absolute
  word appears, found it.
- **"Every model's average" isn't "the average of every model".** The
  French budget-cut rule read "le rendement moyen de tous les modèles",
  a looser rule than the one applied. A review found it, not a test; a
  test now looks for that turn.
- **Compare figures as sign, value and unit.** My first check compared
  digits alone, so "+4.1%, 1.5M" equalled "−41 %, 15 k". The new one reads
  each language's own marks, on businesses D, E and F.
- **A PowerPoint has words outside its slides' text.** The document's
  title and the series names in each chart's data sheet were still English
  in the French deck, and without a proofing language PowerPoint
  underlines every French word.
- **Text stored in a finished sentence can't be matched halfway.** A tool's
  sentence with no pattern stays in English and says so; a half-translated
  one could change the claim.
- **A comparison needs both sides to be new.** My script compared a build
  with its baseline after the build had crashed, so it read the old files
  and printed "same". It now moves the old output away before building.

Tests: `tests/test_languages.py`
(`test_no_english_is_left_inside_a_sentence`,
`test_no_slide_text_bypasses_the_catalogue`), `tests/test_i18n.py`.

## A decision says which way, and a summary says which reason

*2026-12-23 · v0.12.2.* Business F's executive decision read "Act on TV,
paid search, paid social and online video": every channel is graded B,
so all four were "graded high enough to act on", but paid social and
online video are below profit breakeven in every model and the budget
scenarios slide cuts them. "Act on" let a reader add to them. The
decision now splits the A and B channels: "cut" those below profit
breakeven on average in every model, "add to" those whose next dollar
clears it in every model (marginal ROI, with the average above too), and
"hold" the rest: one whose models put it on both sides, which can't
honestly be called either, and one that pays back on average but not at
the margin. Channels below B keep "hold … until the evidence is in".

My first version added where the average ROI was above breakeven, and
the review of it found that wrong on F itself: TV earns 2.64–2.68 per $1
on average against 2.50, but its next dollar returns 2.07–2.10, so adding
to TV loses profit. Slide 13's best plan, the 20% budget cut, trims TV by
5%, and the 20% increase loses 462k a year. F now reads "Add to paid
search; cut paid social and online video; hold TV (it pays back on
average, but its next dollar returns less than breakeven)." "Cut" can stay
on the average: below breakeven on average means the next dollar is below
too, on a concave curve. The questions slide's "Which channels deserve
more budget?" used the same average rule and named TV; both now take the
channels from `Facts.add_to` and `Facts.margin_holds`. A channel with no
next-dollar return in some model, or one exactly at breakeven, is held
with its own reason ("not every model shows its next dollar clearing
breakeven", `Facts.margin_unclear`), since "returns less than breakeven"
would claim what no model showed (found by the second review). On F the decision
agrees with slide 13's headline plan and the roadmap's TV test. A7 still
says the same-budget plan moves money from paid social and online video to
TV and paid search, which is true of that plan: a dollar moved out of a
channel returning about 1.0 earns more in TV, even though new money in TV
doesn't pay back.

The comparison summary had the same fault in another form: every
inconclusive channel was "inconclusive: the ranges overlap by less than
half, or one is wider than its ROI", two reasons joined by "or" where only
one applied. It now gives each channel the reason `channel_verdict` gave
it: an ROI range wider than the ROI in a named model (checked first), or
the overlap it measured ("overlap by 42% of the narrower one, less than
50%"). An overlap that rounds onto the bar reads "just under 50%", as
R-hat's does (`health_rules.rhat_text`).

The rule: a sentence that tells someone what to do says which way, judged
on the figure the move depends on (the next dollar, for adding), and one
that explains a verdict gives the reason that applies, with its number;
"X, or Y" is a list of possible reasons, not an explanation.

Tests: `tests/test_report_wording.py`
(`test_the_exec_decision_says_which_way_to_move_each_channel`,
`test_no_slide_says_act_on_without_a_direction`,
`test_the_more_budget_answer_uses_the_decisions_rule`) and `tests/test_compare.py`
(`test_the_summary_gives_each_inconclusive_channels_own_reason`).

## The PowerPoint draws the same primitives

2026-12-23, v0.12.2. Stage 3 of the report plan. The PowerPoint
(`report/powerpoint.py`) is drawn from `draw.lay_out`, the same rectangles,
lines and text the HTML and the PDF draw. A number can't differ between
the three formats, because all three draw the same strings at the same
places.

Charts are the exception: the deck should hold charts a person can edit.
Each draw function that draws a chart PowerPoint has (columns, stacked
columns, bars, lines and scatters) records it with `Canvas.chart`, giving
its plot box in slide pixels, its axis range and its series. It draws the
marks inside `Canvas.marks`, which tags them with the record's id. The
HTML and PDF draw the tagged marks as before. The PowerPoint leaves them
out and puts a native chart in the box, with the plot area set to the
whole frame (a manual inner layout), the axes at the layout's range and
hidden, and no fill. The slide's own tick labels, gridlines and value
labels, which are slide-model strings, stay text and lines over and under
it.

Adding a primitive the HTML and PDF don't draw changed the PDF anyway:
`pdf._draw` wraps every primitive in `saveState`/`restoreState`, so each
chart record added a `q Q` pair to the page. The HTML writer skips unknown
kinds without writing anything, so only the PDF moved. It was found by
building businesses F and C before and after the change and comparing the
files byte for byte: HTML and slide models identical, PDFs not. `render_pdf`
now skips the records, and the PDFs are identical again.

The rule: after a change to the shared layout, compare the old and new
HTML and PDF byte for byte on more than one business. Every renderer that
walks the primitives must skip, not half-handle, a kind it doesn't draw.

Text placement: each paragraph is one text box whose lines are the
layout's lines, wrapping off, with exact line spacing (the layout's
`lh` × size). The box's top is the first baseline less Inter's ascent
share (1984 / (1984 + 494) = 0.80) of the line. That is how DrawingML
places exactly-spaced lines, as far as I know; I haven't checked it in
PowerPoint itself.

Tests: `tests/test_report_pptx.py` (slide count and titles against the
slide model, numbers and words slide by slide against the HTML, footers,
fill and grade colours, native charts, identical bytes, font names).

## What the first render of the deck found

2026-12-23, v0.12.2. The reviewer rendered all 100 slides of business F's
and C's decks in LibreOffice. Every python-pptx test passed on them,
because reading the file back shows what is there, not how it draws. Two
faults were the deck's own.

**A title wrapped though its lines were already broken.** The box was
exactly as wide as Inter's metrics measure the text, and wrapping was off
(`wrap="none"`). LibreOffice wrapped "Here is where to put it." anyway,
and "it." landed on the subtitle. A renderer whose font runs a little
wider than Inter, or that wraps a title placeholder in spite of the flag,
can't be ruled out. So every text box now has 12% room beyond the
measured text, on the side its anchor leaves open, and a title's box runs
to the slide's right edge. A test checks every title against the slide's
edge and every text box against 1.1 × its measured width.

**A native chart covered labels.** A chart goes into the drawing order
where one of its marks was (the last, unless it says `z="first"`). A1
draws each model's bars and then its labels, so the first model's labels
came before the chart. The chart's bars are opaque, so they hid "Base 84%"
and "Media 16%". The same test found slide 6's bar values under its
charts, which the reviewer hadn't flagged because they sit above the bars.
Text that meets a chart's frame now moves to just after the chart, in its
own order. Moving text later only puts it over more, never under. A test
fails on any text box before a chart that meets the chart's frame.

The rule: a check that reads the file back can't see what a renderer
does with it. Render the deck before calling it done, and turn each
rendering fault into a test on the file's structure.

## Say what the engines agree on

*2026-12-23, v0.12.2.* With Meridian in business F, slide 11 said it sits
apart from the other models on paid search, and A7b said "The engines
agree on four channels". Both were right: slide 11 compares returns, and
A7b compares which way each engine would move the budget. A client reads
them as a contradiction. A7b's headline now names its subject: "The
engines agree on which way to move four channels' budget."

A channel the engines move the same way by different amounts agrees on the
way, so it is in that count and named after it. Business E's "agree on six
channels, move two the same way by different amounts" became "agree on
which way to move eight channels' budget, two of them by different
amounts". The verdict column on the slide is unchanged.

## A new model brings new sentences

*2026-12-23, v0.12.2.* The French page had been checked on business F with
two models. With Meridian added, ten of its lines showed English marked
"(en anglais)": the sentences of Meridian's own review, its train-only
KPI scaling label, and the grade reason that quotes the label. The slides
had none, and the language tests still read the two-model run, so they
couldn't see it.

Each sentence now has a `tool.*` entry. The label has two sentences, so
the reason that quotes it has an entry with the label written out: a value
in a pattern never runs past the end of a sentence. The language tests and
business F's slide snapshot now read the run the package ships
(`report_2026-12-23.json`).

The rule: when the default sample gains a model, build its page in every
language and look for the "in English" mark. Other findings of Meridian's
review (a failed check, a fit with no holdout) have no entry yet and stay
marked as English on the pages that show them.

## A recommended test is one the design tool would fund

2026-12-23, v0.12.2. The report named the biggest-spending channel whose
grade asked for a test, and never sized the test. On business D that was
online video, whose best design has a 9% chance of a clear answer; on
business E it was streaming video, at 19%. The design tool would have
advised against both. The same line said "a test is the only way to raise
its grade" for channels whose first step is a refit.

`report/next_test.py` now runs `design_experiment` on the report's own
models and weekly data (the rule is in
[DECISIONS.md](../DECISIONS.md)). Five things that came up:

- **The tool's warnings.** The first version kept the tool's figures and
  dropped its warnings. Business E's TV read "91% chance", which assumed TV
  on air for all 20 weeks. It runs in flights: timed to its best stretch of
  the last year, 17 weeks are on air and the chance is 83%; on two other
  stretches it was 71% and 44%. Business D's TV went from 39% to 20%. The
  report now sizes a flighted channel on its own calendar, and repeats the
  warnings that change how far to trust a figure. When code reads a tool's
  answer, read its warnings too.
- **The page.** The longer answer ran off the questions slide, in English
  too, and no test looked. The last box now takes the empty column beside
  it, type steps down only when a page wouldn't fit, and a test checks that
  the pages naming a test end above the footer in both languages.
- **Speed.** A report tries up to ten designs a channel. Two channels at
  the same length share their past windows, so the null model's fit is kept
  (`placebo._null`), and `rates_only` skips what the report doesn't show.
  Neither changes a figure; a test compares them with a full design.
- **Few windows.** A 20-week design on three years of data rests on two to
  five separate past windows. The slide says how many, and says to size the
  test again before funding it.
- **100%.** Business D's paid search design came out at 0.9993, which a
  slide would round to "100% chance". It is a simulated share, so the
  report never shows more than 99%.

## A high chance on unmatched regions isn't a test to recommend

Two of the design tool's warnings still didn't reach the report. Business
E's slide recommended a 20-week TV pause with an 83% chance of a clear
answer, on regions 0.78 standard deviations apart in level and 0.37 in
trend (the tool's limit is 0.25). The chance is simulated, so it doesn't
show that the two groups weren't alike to begin with.

- **Balance is part of the target now**, not a footnote. The split doesn't
  depend on the channel, so on business E every design fails.
- **A remedy is named only if it works on the run's own data.** All six
  splits of E's four regions fail, on up to 104 weeks of history, so
  suggesting "another split" or "a longer pre-period" would have been wrong.
  With every split tried, the number of regions is the limit, and the
  report says so. With more than 12 regions only some splits are tried, so
  it doesn't blame their number.
- **Rule out the other cause before naming one.** The first version blamed
  the number of regions whenever every split failed. The review showed that
  one region twenty times the size of eleven others does that too, and
  leaving it out works. The report now tries that first.
- **A remedy that changes the regions needs its own figures.** The report
  said to leave regions out beside a chance worked out on all of them. The
  chance and the false alarms now come from a run on the remaining regions,
  and the slide says what share of revenue the test wouldn't cover. The
  regions are chosen on their balance before the test, never on what the
  test would find.
- **Follow a withdrawn recommendation through the whole deck.** With the
  test gone, the headline still said "test first", two answers leaned on a
  test, the roadmap aimed at its grade and half of the experiments slide
  was empty. Search the deck for every text that assumes the thing removed.
- **A chance with no range behind it.** When no model has draws, each
  expected effect counts as certain, so the chance figure leaves out how far
  off the estimate could be: too high for a likely result, too low for an
  unlikely one. The report says so wherever it prints one.
- **Speed.** With no design to stop at, E's report tried 105. Few regions
  give few distinct splits, so `assign_groups` now skips a split it has
  already scored: the same choice, about a third of the time.

## A column doesn't say its unit

*2026-12-24, v0.12.2.* Business D's slide 6 gave on-shelf availability as
"from 7806% to 8193%". The report formatted the column as a share from 0 to
1, as business E records it (0.79 to 0.95). D's `distribution_acv` is in
percent (72.4 to 93.7), and it isn't availability but distribution.

- **State the unit where the column is named.** The run file says "share" or
  "percent"; a share above 1 stops the report with what to write instead,
  and so does a percent that never passes 1 (0.78 would read 1%).
  Guessing from the values would turn one bad value in a share column into a
  wrong unit for all of it.
- **A snapshot holds whatever was recorded.** D's snapshot test passed with
  7806% in it. Read the figures on a new snapshot before recording it; a
  percentage over 100 on a measure that can't pass 100 is worth a search.
- **A known fault kept "as it was" stays a fault.** English wrote "\$1" for
  every currency, and two tests held it. They now expect the run's symbol.
  The word "dollar" is still in 18 English sentences.

## A tool's refusal mustn't stop the report

Once the report sized its own tests, one closed region stopped it: the
design tool refuses a region with no revenue in the 26 weeks before the
test, and tells the reader to use its `geos` argument, which the report
command doesn't have (issue 94).

- **Leave out what the tool would refuse, and say so.** The report drops
  the region from every design, works out the figures on the others and
  names the region and the reason on the slide.
- **Look for the same zero elsewhere.** The tool checks a test on past
  windows, each with its own 26 weeks before it. A region that opened
  recently has windows with no revenue before them, and that was a bare
  division by zero.
- **Ask the tool which weeks it reads.** My first rule was 26 weeks in a
  row without revenue, anywhere. The review showed it wrong both ways: on a
  history under 86 weeks the first windows have fewer than 26 weeks before
  them, so the report still stopped, and a region that opened before the
  first window was left out for nothing. The rule now takes the tool's own
  windows, and a test compares it with the tool on 19 cases.
- **Keep what the region still spends in the national total.** The models'
  effect is national, and the treated regions get their share of it.
- **No sample business has such a region**, so the tests zero one in
  business F's data and build the whole report, in both languages.

## One series has no regions to speak of

*2026-12-26 · v0.12.3.* On national data the grades said "its spend barely
varies within regions" ([issue 111](https://github.com/dataloton/rapid-mmm/issues/111)).

- **Build the case and scan every output before fixing the sentences found
  by reading.** The issue listed five. A business with no region column gave
  22 to 30 texts naming regions in each output, and one with a single region
  32 to 61: headings, footnotes, next steps, a cover that said "1 regions".
- **A choice of one isn't a choice.** A model with one region brought region
  pages, a regional table and a region picker, all repeating the national
  figures. Dropping its regions as it is read removed them all at once.
  They also took a figure with them: the spend levels came from "the model
  that exports regions", so the count vanished from the channel's page. After
  removing something, compare the figures too, not only the words.
- **A corrected sentence can be wrong in a new way.** "Barely varies from
  week to week" is false of a channel on air every other week: the figure
  covers the weeks on air. Read what the number measures before wording it,
  and test on a channel that would show the difference.
- **Decide from the data, not from a sentence.** The report knows its weekly
  data, so it also corrects a grades file written before the fix.
- **The scan found more than words**: with no region column, the chart of a
  channel's weekly spend was empty under its heading.
- **Say what may still name regions, and allow only that.** Advice about a
  geo test does. The tests list those phrases and fail on any other.
- **pdftotext writes Latin-1 unless told otherwise** (`-enc UTF-8`): a scan
  for "région" found nothing in the French PDF and looked like a pass.

## "In every model" is checked model by model

Slides 3 and 5 called one channel the strongest "in every model". The channel
came from the highest middle value across the models, and nothing compared
the models' own rankings (issue 138, 0.12.4).

- **A range that holds in every model doesn't make a ranking hold.** "5.7–8.3
  per $1 in every model" was true of business E's TV. "Strongest" wasn't: hb
  has CRM at 31.41 and TV at 6.13.
- **A middle value has a side of breakeven even when the models don't.**
  Sample A's TV is at 1.32 in the middle, with one model at 2.76 against a
  breakeven of 2.50, and the headline said "below".
- **A list picked by one rule needs that rule's words.** Slide 4 listed the
  channels above breakeven in every model and said they "look strongest". No
  model ranks business E's radio and print first.
- **"No channel is graded A or B" was printed when there was nothing to add
  budget to.** A channel graded B and below breakeven leaves nothing to add
  to as well, and the next answer on the slide named it.
- **Keep the pick for a chart apart from the pick for a sentence.** The
  bubble drawn highest can be another channel than the one most models rank
  first. Name both, or a reader takes them for one.
- **Ask what the list was filtered by first.** The report keeps only the
  channels every model has. With CRM missing from one of business E's models,
  TV was again first "in every model", though hb ranks CRM first.

On all seven sample runs, the tests compare the strongest channel, the map's
headline and the channel pages with the models' own figures. Slide 4 and the
map's box are checked as exact sentences on business C, D and E and sample A,
and on made-up returns for each case.

Tests: `tests/test_strongest_channel.py`.

## A channel one model lacks still costs money

*2026-12-29, v0.12.4.* The report compared the channels every model has, which
is right for a comparison. It used the same list for the spend, and that was
wrong ([issue 141](https://github.com/dataloton/rapid-mmm/issues/141)). With
CRM taken out of business E's Meridian results, the cover said nine channels
and 74.3M, and nothing in the report said a channel was missing.

- **Two lists, two uses.** `Inputs.channels()` is what can be ranked and
  graded. `Inputs.every_channel()` is what the business spent money on.
  `missing_channels()` is the difference, with the models that lack each one.
- **A total needs a model with every channel.** A model without TV may credit
  TV's effect to another channel or to its base sales. Its revenue from media
  is then about something else, so the report leaves that model out of the
  totals and says which ones it used.
- **Name it where the reader looks.** The missing channel can be the largest
  budget. The summary says so in its findings, and a footnote isn't enough.
- **Two names for one channel look like two missing channels.** With `social`
  in one model and `facebook` and `instagram` in another, no model has every
  channel. The report stops and asks for one name. Adding the three would
  count the same spend twice.
- **A bar of zero width can't be hovered.** The dashboard's contributions
  chart gave 0% for a channel the model doesn't have. It now has no bar, and
  the line above the chart says "TV: not in this model".

Tests: `tests/test_missing_channel.py`, `tests/test_report_text_gaps.py`.

## A slide is laid out for the longest name

*2026-12-30, v0.12.4.* Slide 16 gave each region a card in a single row
([issue 85](https://github.com/dataloton/rapid-mmm/issues/85)). Four regions
fitted, 12 covered each other and ran off the page. Slide 12 left room for one
line of its notes, and the longer ones took two
([issue 191](https://github.com/dataloton/rapid-mmm/issues/191)).

- **The drawing says whether it fits.** `breakdown` asks
  `draw_appendix.region_cards_fit`, which draws the slide on a spare canvas, and
  takes three regions fewer until it does. A fixed number of cards would be
  wrong as soon as a name takes two lines or a note on a missing model needs
  room.
- **The type stays the same size.** What gives is the height of the cards, then
  their number. When one name needs two lines, every card gets room for two, so
  the percentages stay level.
- **Real names are longer than they look.** A card has 208 px for the name.
  "Newfoundland and Labrador" takes 237 and "Provence-Alpes-Côte d'Azur" 243.
  They break at a space or after a hyphen.
- **A shortened name still has to name its region.** "…" is only for a name that
  two lines can't hold. Two names that start alike keep their last words, then
  their last letters, and at worst their place in the list.
- **The search for a cut that fits has to end.** The first version tried one cut
  after another until one fitted. On a card without room for a single letter it
  never stopped, and its memory grew to 7 GB. It now goes through a fixed list,
  and when nothing fits the name is "… 3", its place in the list. No card is
  that narrow today, but a change to the layout could make one.
- **Regions that share a card share a total.** Its percentage divides their
  media revenue together by their revenue together. For the eight smallest on
  business D that gives 15%, where the average of their percentages gives 16%.
- **Right words can still be drawn over each other.** The first tests read every
  name and figure and passed with the revenue on top of a name's second line.
  They now check that no two texts on a card touch, that a note is clear of the
  cards above it, and that the plots on slide 12 are shorter only when a note
  needs the line.

Tests: `tests/test_slide_layout.py`.

## A limit stated on one page binds the others

*2026-12-29, v0.12.4.* Business E's TV is graded C, and its page says to move
at most 5% of its spend a quarter. The scenarios slide raised TV by 50% with no
flag, because only a D had one
([issue 143](https://github.com/dataloton/rapid-mmm/issues/143)).

- **The flag gives the pace.** The scenarios are yearly plans and the limits
  are per quarter, so a move past the limit isn't wrong, only slower. Each step
  is a share of the spend at the time: a 23% rise at 15% a quarter takes two
  quarters, a 50% cut at 5% takes 14. The note says the yearly figures apply
  once every move is complete.
- **Compare what the reader sees.** "+15%" beside "at most 15% a quarter" would
  look like a mistake, so the limit is judged on the rounded figure.
- **Explain only what is shown.** The note says "Moves graded D are flagged"
  only when a D flag is on the slide. Business F has no D and used to say it.
- **More flags need more room.** Business D's cards grew by two lines and its
  region table would have run into the note. A fixed four rows was only what
  fitted at the time. The slide now measures the page it laid out, shows as
  many regions as fit, and counts the rest in the note.
- **Colour is a second signal.** Amber for the pace, red for "test first" and
  "beyond observed spend". The words carry the meaning, and the amber text has
  a contrast of 5.7 to 1.

Tests: `tests/test_quarterly_limits.py`.

## No currency isn't the dollar

*2026-12-30, v0.12.4.* The report took its currency from the run file, else from
the first model that passed its health check. If that model named none, English
and French wrote "$"
([issue 144](https://github.com/dataloton/rapid-mmm/issues/144)). So one export
from an older version was enough to put a business in euros in dollars, although
its other models said EUR.

- **Ask every model.** `currencies.of_run` takes the currency any model names,
  else the run file's. Two models that differ stop, since nothing converts them.
- **A run file can't relabel an amount.** The first version let it win over
  models that agreed, so amounts recorded in EUR were shown as CAD without a
  word. It now stops and names both.
- **Stop only for what is shown.** The first version also stopped for a model
  left out for its health, on a page that holds none of its amounts. It is asked
  last, and only for the currency's name: it was fitted on the same data.
- **Print nothing rather than a guess.** With no currency the amounts have no
  symbol, "$1" becomes "unit spent", and a note says why.
- **A word can hold a currency too.** English said "the next dollar" and "each
  media dollar" under a € sign. The catalogue now chooses by the run's currency,
  through words that `i18n.t` fills in by itself (`i18n.MONEY`), so no caller
  can forget them.
- **A test can hold a fault.** One expected "$1" for a run with no currency,
  because 0.12.2 had written that rule down. The rule was wrong, so the test
  changed with it.
- **A rare wording is laid out too.** "unité dépensée" is longer than "$", and in
  French one line of the executive slide ran out of its card. The test for text
  that leaves the slide passed. It now checks the card as well.

The check on translations asks for each value the English shows. It now takes any
of the four words for money where the English has one, since French says "1 $ de
plus" for "the next dollar". A translation with none of them still fails.

Tests: `tests/test_run_currency.py`, `tests/test_i18n.py`.

## A report written for money stops on a count

*2026-12-30, v0.12.4.* The report never read the outcome's label. For a model of
orders it wrote "Media earned about $2.40 for every $1 spent"
([issue 153](https://github.com/dataloton/rapid-mmm/issues/153)). Labelling the
exports correctly didn't help: business C's report on copies labelled `revenue`
and then `kpi` had the same 1,723 texts.

- **Stop, and say where the figures can be read.** Profit, breakeven and the
  budget advice have no meaning without the value of an order, so the report
  can't be repaired by changing words. The dashboard shows a count properly.
- **One rule for every page.** The stop asks `outcomes.counts`, as the dashboard
  and a scheduled refresh do, so they can't disagree about the same export.
- **Ask every model in the run,** also one left out for its health. They all
  explain the same outcome.
- **The advice has to work.** `--outcome revenue` settles hb, PyMC-Marketing and
  Robyn. Meridian has no such option, and for a column such as `Commandes` its
  config can't settle it either, so the message then says to rename the column.

Tests: `tests/test_report_counts.py`.

## A return of zero or less

*2026-12-30, v0.12.4.* Slide 10 draws returns on a logarithmic scale, and the
logarithm of zero stopped the whole report
([issue 123](https://github.com/dataloton/rapid-mmm/issues/123)). Robyn can give
a channel no effect at all, and a short trial fit can do the same.

The crash was the smallest part of it. With it fixed, reports on business F's
Robyn fit, with some channels set to zero or below, showed four more faults:

- slide 12 divided by zero when the channel with no effect was the largest
  budget;
- a curve below zero ran off slide 12, and the channel's page drew it flat at
  zero;
- the channel's page said "The next dollar returns 0.00, at or above the average
  0.00 […]: room to grow";
- with no channel above zero, the headlines still named one that "drove the most
  revenue".

The bubble sits on the bottom edge and a sentence says why. The curves' axes go
below zero when a curve does. With no return above zero the report stops, since
no wording saves a page that ranks channels when there is nothing to rank.

A stop's advice is a claim too. This one sends people to the dashboard when the
result is right, and the dashboard for such a run said "Online video has the
highest ROI" when all four channels tied. The advice went in only once
[the page was right](dashboard.md#a-best-of-needs-something-above-zero).

Tests: `tests/test_zero_return.py`.

## A space at the end of a text

*2026-12-30, v0.12.4.* The cover drew "prepared for " and then the client's name
beside it. A browser drops a space at the end of an SVG text, so the web page
read "prepared forBusiness F". The PDF and the PowerPoint keep the space, and the
tests on the text saw it too, so only the page itself showed the fault.

The label now ends one space's width before the name. Two texts that read as one
line get their gap from where they are placed.

Test: `test_the_space_before_the_clients_name_is_in_the_place_not_the_text` in
`tests/test_prepared_by.py`.

## A headline speaks for every answer under it

*2026-12-31, v0.12.4.* "Your questions" said of every question without a yes that
it had "a path to yes", in the headline and over each next step
([issue 202](https://github.com/dataloton/rapid-mmm/issues/202)). On business E
the box under one of them lists what would help its test: twice as many regions,
or twice the spend. Each ends at a chance of about 28% against a target of 80%.
The recorded reports held that headline, so their tests passed.

- **Check it against each answer.** My first fix marked the answers whose next
  step falls short. It still missed several, such as a step that says to hold the
  spend.
- **When a promise needs a flag for each answer, drop the promise.** "Two of five
  questions are answered now." needs no figure to be right.
- **A recorded page only shows that nothing changed.** Read it once as its reader
  would, and again when a sentence beside it changes.

Tests: `tests/test_next_test.py`.

## Two figures side by side are one measure

*2026-12-31, v0.12.4.* A channel's page said "next €1 returns 1.97, average
0.67". The average was the median of the draws and the next euro was the slope of
the mean curve, so a flattening channel had "room to grow". The dashboard showed
about 3.9 for the same model's average, because it used the mean. Each figure was
right on its own.

Both now come from `results.at_median`, and the curves from `middle_curve`.
A ranking and a summary sentence repeat the figures of a table, so they follow the
same measure: on the first try the Comparison tab still put CRM first by the mean,
beside a table of medians with TV first. What has to add up stays a mean ([decision](../DECISIONS.md#a-channels-return-is-the-median-everywhere-a-client-reads-it-2026-12-31)).

## A reason comes from the part that set it

*2026-12-31, v0.12.4.* Every channel graded D got one sentence: its budget "moved
too little over three years". One was shown running in flights on the slide
before, and another page said that no channel was held back by its data. The grade
has two parts, the spend and how far the data narrowed the estimate, and only the
first was ever read. `Facts.narrowing` reads the second, for the summary, the
channel's page and the data page alike. 134 weeks were also "three years":
rounding to years needs a limit on what it rounds away.

An answer rests on its evidence as well. "Does media pay back?" said Yes with
every channel graded D, because the rule only read the models' ranges.

## A column name is read from the config

*2026-12-31, v0.12.4.* The report parsed a column called `date` before it looked
at the config, so a file with `week` stopped it, and so did every Meridian
config, which keeps its column names in `coord_to_columns`. `column_names` turns
each engine's config into one form, and it now runs first.

Tests: `tests/test_client_statements.py`.
