# Data diagnosis

Lessons from building `diagnose_data` (v0.10 Phase 2,
[plan](../fitting_plans/phase2_diagnosis.md)).

## The checks live in the package; the scripts wrap them

`scripts/data_checks.py`, the anomaly rule (`scripts/business_d_anomalies.py`)
and business E's readout checks moved into `rapid_mmm.diagnose` (`panel`,
`anomalies`, `readout`). The scripts keep their command lines and call the
package. `tests/test_diagnose.py::test_moved_checks_still_write_the_committed_outputs`
reruns each and compares with the committed outputs:

- `readout_checks.json` byte for byte;
- `anomaly_check.json` as text;
- `checks.json` `main` as JSON.

So a later change to a check can't move a committed number unnoticed. The
anomaly rule now takes its controls as an argument. Business E's script
still sets `business_d_anomalies.CONTROLS`, which the wrapper reads when it
is called.

## A short-adstock mediator rule misses a slow brand stock

The mediator check regresses each control, within geo, on the channels'
spend, adstocked at decay 0.5 and lagged 0–4 weeks. It warns at R² ≥ 0.3,
a threshold fixed on 2026-12-10 before it was computed on business D.

- **Business E:** it flags organic search clicks (0.51) and app penetration
  (0.70). It also flags price (0.61) and distribution (0.48). Those are
  planned alongside media, not on the path from media to sales, which is
  why the wording offers both readings.
- **Business D:** it misses awareness (0.13), the mediator planted there.
  D's awareness is a slow stock (decay per week well under 0.5, built over
  months), and a short adstock can't reproduce it.

Silence on brand health isn't a clean bill. A strict xfail
(`test_business_d_awareness_is_found_undeclared`) records the miss. A
longer memory is the obvious change, but it is a threshold decision, and
it was not made after seeing the 0.13.

## The readout's pre-period rule decides the drift

Business E's readout checks use the dataset's own pre-period. That is the
last 8 weeks of the 40 before the test, skipping the weeks around year end
(week index mod 52 outside 2–42). The tool has no such rule for an
arbitrary dataset, so it skips the weeks flagged by the holiday control.

On E's search test, the pre-period drift moved from −2.37% (own rule) to
−0.01% (holiday weeks), and the pre-trend flag went with it. The readout is
still flagged for two other reasons:
- its measured window was revised (8 → 10 weeks);
- organic search clicks moved (z 3.48).

Organic clicks rising while paid search is paused may be the test's own
effect rather than a confounder. The check is a screen; read the flagged
readout before acting on it.

## Only a declared driver explains an anomaly, and only a low one

The first version let any control at its lowest 5% "explain" an event. It
explained away both of business D's planted anomalies. The +44% Calgary
spike was "explained" by a low promotion ACV, though a low driver can't
raise sales.

Now two conditions must hold. The driver must be declared under
`diagnosis.drivers` (OSA, distribution). The event must be low, as a
stock-out lowers sales. Every control still enters the anomaly regression.

## Fit configs resolve `csv_path` differently

- hb resolves `csv_path` against the config's folder (`../weekly.csv`).
- PyMC-Marketing and Meridian resolve it against the working folder
  (`data/business_d/weekly.csv`).

The diagnosis tries the config's folder first, then the working folder. It
also reads Meridian's `coord_to_columns` layout, so strict mode works with
every engine's config.

## Long mediator memories fit seasonal controls by chance

*2026-12-10, v0.10.* After business D's miss, the check was given two
more memories and took the best R²:

- adstock decay 0.8 with lags 0–13;
- adstock decay 0.95 with lags 0–13.

This was recorded in the plan as a change made after seeing the miss,
before it was run. Both of its guard conditions failed:

- The clean panel's temperature reached R² 0.34. It is seasonal, and slow,
  heavily lagged sums of media fit any slow series.
- Business D's undeclared awareness reached only 0.17.

Most of E's controls were flagged too. The check keeps the short memory.
`test_long_mediator_memories_fail_their_guard` pins the evidence, so the
decision is revisited if it changes.

The route for brand health is to ask for it: a readiness question feeding
`diagnosis.mediators` (planned in the Phase 2 plan, change (e)).

## The readout's pre-period belongs in its record

*2026-12-10, v0.10.* The readout check's drift depends on the pre-period
(see above). A registry record can now carry
`pre_period: {start_date, end_date}`, validated to end before the test.

- The check uses it and reports `pre_period_source: "record"`.
- Without it, the check falls back to the generic rule and says so.
- Business E's four records got the pre-periods their readouts used, as
  revision 3 of each. On the record's pre-period, search's drift is −2.37%,
  the dataset's own figure, and its pre-trend flag returns.

## A design leans on past weeks: check them for anomalies

*2026-12-10, v0.10.* A proposed test's own weeks lie in the future, so an
anomaly can't fall in them. It can fall in the weeks the design is built
from:

- the matching pre-period (the 26 weeks the groups are matched on);
- each placebo-in-time window, together with the pre-period that window
  compares against.

`design_experiment(anomalies=...)` names each event in the test's geos that
falls in those weeks. The tool takes `diagnosis_config` and gets the events
from `diagnose_data`.

On business D, with a 70-week pre-period, the Southwest Ontario outage
falls in the matching pre-period. With the default 26 weeks only the
Calgary spike does.

## Data templates are tested through the diagnosis

*2026-12-10, v0.10.* `templates/data/` holds the CSVs, and
`docs/data_requirements.md` says what goes in them.
`tests/test_data_templates.py` checks that they agree:

- The templates are merged as the doc says, and pass every structure check
  but history (they are six weeks long).
- The brand-health columns arrive as declared mediators.
- Every template column is documented, and the history and mediator
  thresholds the doc quotes match the constants.
- The experiments CSV reads into valid registry records through
  `registry.records_from_csv`, whose errors name the row.

## The readiness questionnaire feeds the diagnosis

*2026-12-10, v0.10, my decisions.* What the business knows and the
data can't say goes in `readiness.json`, next to the config.

- **The file comes first.** It is the source of truth. An MCP tool that
  asks the questions and writes the file comes next.
- **Ten questions.** They live in `rapid_mmm.diagnose.questionnaire.QUESTIONS`,
  and each answer feeds a `diagnose_data` input:
  - brand metrics become declared mediators;
  - known drivers become declared drivers;
  - dated business events and data quirks become expected anomalies;
  - listed experiments go to the readout check;
  - aligned flights get a confounding warning;
  - competitor and seasonal columns must be controls;
  - the KPI and currency are checked against the config.
- **Bad answers are reported, not raised.** An unusable answer (a column
  not in the data, a week outside it) is a problem in
  `readiness.questionnaire`, which warns and never blocks.
- **Expected anomalies stay flagged.** They still need masking; they are
  only named.

**Consequence.** Without the file, the questionnaire check warns, so a
clean dataset is "ready with caution" until it is answered.

- This is a test change: the clean-panel test now writes an answered file.
- A new test shows that, without one, the readiness check is the only
  warning.
- The strict xfail on business D's undeclared awareness stays, and its
  reason points at the brand-metrics answer.

## The questionnaire tool writes only usable answers

*2026-12-10, v0.10.* `readiness_questionnaire` validates a call's
answers merged with the stored ones, against the data's columns, weeks and
geos.

- **Only this call's answers can refuse it.** A problem in an answer given
  in this call refuses the call, and nothing is written. Problems in
  answers stored earlier don't refuse a new, good answer; the rerun
  diagnosis reports them.
- **The rerun reads the file just written,** by path. With the default
  name that is the same as the default lookup, so a test writes to another
  name to show it.
- **Two breaks first survived.** Two fail-once breaks (replacing the stored
  answers instead of merging, and rerunning without the path) passed the
  first tests. Both now have a test.

## "Not applicable" is only for a check behind a block

The verdict counts blocks and warnings and ignores "not applicable",
which is right when a check is skipped because an earlier one blocked:
the block already makes the data "not ready". The anomaly check also
answered "not applicable" for a reason nothing else reported. Its rule
regresses the outcome on the drivers, so it stops on an empty value in
any of them. `structure.values` looks at the outcome, the channels and
the controls. A driver declared under `diagnosis.drivers` (or in the
readiness questionnaire) that isn't a control, such as on-shelf
availability, is in neither list, so three empty OSA values gave: every
structure check passed, anomalies "not applicable", verdict "ready". No
anomalous week had been looked for.

Now (2026-12-14, v0.12) the anomaly check tells the two cases apart:

- an empty or non-positive outcome, or an empty control: "not
  applicable", as before, behind `structure.values`' block;
- an empty value only in drivers that aren't controls: a warning, "The
  anomaly check couldn't run", with the column and the count. The verdict
  becomes "ready with caution". It doesn't block, because no fit reads
  that column.

Both carry `details.ran: false`, `reason` and `empty`; a check that ran
carries `ran: true`.

Tests: `tests/test_diagnose_missing.py` (three of five failed before).

## An empty list must mean "looked and found nothing"

`design_experiment` takes a `diagnosis_config` and warns about each
anomaly event that falls in the weeks the design leans on. It got the
events from `diagnose.anomaly_events`, which ended in
`details.get("events") or []`. When the anomaly check couldn't run (an
empty value in the outcome or a driver) its details held no events, so
the function returned `[]`, the same as for clean data, and the design
came back with no anomaly warnings. A reader who had passed a diagnosis
config would take that as "none found".

Now (2026-12-14, v0.12):

- `diagnose.anomaly_report(config)` returns `ran`, `events` and, when it
  didn't run, `reason`;
- `design_experiment`'s result carries `anomaly_check`, and when the
  check didn't run a warning and the summary say "Anomaly check not run",
  why, and that no warning doesn't mean none was found;
- `diagnose.anomaly_events` still returns the list, and refuses with a
  three-part message when the check didn't run, so no other caller can
  get an empty list for that reason.

The general rule: a function that returns a list of findings needs a
separate way to say it didn't look. `x.get("events") or []` on a result
that may not have the key removes exactly that.

Tests: `tests/test_diagnose_missing.py` (six of the eight for this item
failed before; the other two are the unchanged cases).

## A sum hides an empty value

A config can give a channel several columns (`channel_columns` mapping
two columns to `tv`, or a creative's column under
`creatives.spend_columns`). The data check adds them into one column per
channel and then looks for empty values in the channels. It added them
with `df[members].sum(axis=1, min_count=1)`. `min_count=1` makes the sum
empty only when every column in the row is empty; with one of two empty,
the other's value is the sum. So the channel had a number in every row,
`structure.values` passed, and a week with half its TV spend missing was
read as a week of low TV spend.

Now (2026-12-14, v0.12) the columns are added with `skipna=False`: the
channel is empty wherever any of its columns is, and `structure.values`
blocks. The finding names the column ("TV (2 rows in column tv_promo)") and
`details.empty_columns` holds the counts per column, because the summed
channel's name isn't a column in the reader's file. Nothing is filled in.

*2026-12-29, v0.12.4:* the finding read "TV (2: 2 in column tv_promo)", with
the channel's rows and then each column's. It now gives each column's rows
and no total, because one row can be empty in two columns and the counts
then don't add up. So every column has to be counted, one with the channel's
own name too: it used to be left out.

This covers the data check only. Each engine reads the columns its own
way; a fit run with strict data mode is stopped by this check first.

Tests: `tests/test_diagnose_missing.py` (four of the five for this item
failed before).

## A check needs something to check

The data check dropped what it couldn't find and judged the rest: a
column named in the config but missing from the file, a channel with no
spend, a readout with no other region to compare with, an event without
dates. With one region the anomaly check has nothing to compare it with
and found nothing. Each is now a finding that counts in the verdict, and
the anomaly check says it didn't run.

Tests: `tests/test_diagnose_silent.py` (19 of 24 failed before).

## A count takes its noun in the right number, and a finding names only the business checked

*2026-12-23 · v0.12.2.* The data check said "4 finding(s) to weigh" and
"1 repeated geo-week row(s)". Every count in the `diagnose` package now
goes through `diagnose.count(n, word)` ("1 finding", "4 findings"), with
the verb agreeing where one follows ("1 event falls"). A test reads every
string literal in the package (through `ast`, so code such as `len(s)`
isn't counted) and fails on "(s)".

The readiness check's reason, written from business D's missed awareness
measure, said "(business D's awareness)" on every business's data, so a
reader checking business C was told about another sample. It now
describes the case ("an awareness measure that builds over months"). A
test runs the check on business C and fails on any other business named.

Tests: `tests/test_diagnose.py` (four tests at its end).

## A hash of a figure doesn't hide it

*2026-12-23, v0.12.2.* Exports should say which weeks of the data have
changed since a fit without holding any weekly figure. A plain SHA-256 of
each figure would look safe and isn't: spend has two decimals and a
likely range, so anyone with the export can hash every amount in it until
one matches. With one national region that is a few million tries.

- **Key the hash.** `data_profile.json` uses HMAC-SHA256 with 32 random
  bytes kept in the user folder. Without them a guess can't be tested.
- **Hash the week and the channel with the figure.** Otherwise every week
  a channel was off has the same fingerprint, and the export shows its
  flighting.
- **Hash the number, not the text** (`0.00` is `0`), and give an empty
  cell a mark of its own.
- **Pin the hashed text in a test, built by hand.** A later version has to
  work out the same fingerprints from new data. A tidy-up of the format
  would make every week look changed, and a test that calls the code on
  both sides wouldn't notice.
- **Put the weeks, regions and columns inside the hashed text.** New weeks
  always change the one fingerprint over all other columns, so new data
  has to be cut to the old profile's weeks and regions before it is hashed
  again.
- **Read the file before the fit, not after.** Every engine takes the
  export's own fingerprint after the sampling. My first check compared
  the file with that, both read after the fit, so a file rewritten during
  a long fit agreed with itself. The test had written the mismatch by
  hand and passed; it now changes the file inside each engine's fit.

Tests: `tests/test_data_changes.py`.

## A competitor's spend isn't my media

*2026-12-25 · v0.12.3.* `init` guesses channels from the end of a column's
name (`_spend`, `_cost`, `_spent`). On a national retail file made with the
R package dammmdatagen it offered `competitor_a_spend`, `_b_` and `_c_`
beside TV and radio. Business C, D and F's data have no such column, so no
test had shown it.

- `rapid_mmm.competitors` reads the name, for `init`'s suggestions, for
  `init`'s warning and for the data check (`structure.competitor_media`).
- It splits the name into words, so `arrival_spend` isn't a rival and
  `compliance_cost` isn't a `comp_`. `comp_sales`, `comp_store_growth` and
  the like are a retailer's own comparable sales: offered as a control,
  they would explain sales with sales.
- The data check refused a file with no region column, so its warning would
  never have reached this file. `init` prints it as well.
- French spend names once worked only for the suggestions. The shared
  check now removes accents before splitting words and pairs `concurrent`,
  `concurrents` or `concurrence` with a word for spend. This catches
  `concurrence_coût` while leaving `concurrent_users` alone.

Tests: `tests/test_competitor_columns.py`, `tests/test_cli_init.py`.

## One national series is short for a rule tuned on regions

*2026-12-25 · v0.12.3.* The data check refused a file with no region column,
and `init` named the check as the next step all the same. Letting the file
in was easy: it gets a region column with one value, in memory. What each
check then says took more care.

- **The mediator rule fired by chance.** It explains each control with five
  lags of every channel and warns at R² ≥ 0.3. With 12 regions chance
  explains 1–4%. With one series it explains far more. Simulated controls
  unrelated to media, by how much each week resembles the last (persistence
  0 to 0.99):

  | Channels, weeks | Warned on plain R² | Warned on adjusted R² |
  |---|---|---|
  | 3, 52 | 55–81% | 3–36% |
  | 4, 52 | 89–96% | 5–49% |
  | 6, 52 | 100% | not judged |
  | 3, 104 | 1–28% | 0–11% |
  | 4, 104 | 6–48% | 0–17% |
  | 6, 104 | 49–83% | 0–34% |
  | 3, 156 | 0–7% | 0–3% |
  | 4, 156 | 0–17% | 0–5% |
  | 6, 156 | 2–47% | 0–14% |

  (`scripts/mediator_chance.py`, seed 0, 1,000 simulations for each case and
  persistence.) So one
  series is judged on the adjusted R², which allows for the number of
  inputs: the rank of the design, since spend that never changes adds one
  input, not five. The 0.3 is unchanged, and so is every result by region. A
  control that drifts slowly can still be flagged by chance.
- **A short file can't be judged at all.** The adjustment gets shakier as
  the weeks run out, and with 52 weeks and 10 channels there are more inputs
  than weeks. Under two weeks for each input the check now warns that it
  couldn't tell. My first version passed those files, which breaks the rule
  that a check that can't run isn't a pass. A review found it.
- **One caller kept its own exception.** `rapid-mmm schedule run` skipped the
  check on national data and went on to the fit. When a refusal is lifted,
  grep for every place that worked around it.
- **A missing week had nothing to be missing from.** Gaps were found by
  comparing regions; one series is compared with the calendar.
- **Anomalous weeks aren't looked for.** The rule compares regions in the
  same week, so the check warns that it couldn't run, as it did for a file
  with one region. *(Until 0.12.4, which compares each week with
  [the ones around it](#a-figure-can-be-readable-and-wrong).)*
- **A pair of channels** is flagged from r 0.5 on one series: the lower of
  the two existing limits (0.5 within regions, 0.6 nationally) decides.
- A file whose region column holds one region is the same case, and now gets
  the same answers.
- A control written as text (`na`, `promo`) stopped the check with a
  `TypeError`, by region too. It is refused with the column's name, and a
  date that can't be read (a blank last row, `16/01/2023`) with its row.
- **Still plain R²:** the shares that say which channels drive a flagged
  control. On one series chance evens them out, so grading can hold back a
  channel that has little to do with that control. It can only lower a grade.

Tests: `tests/test_national_data.py`, `tests/test_cli_init.py`.

## Five readers of one file disagree

*2026-12-28, v0.12.4.* Each engine opened the weekly file its own way and
applied some of the data check's rules. After issue 120 all of them refused
missing weeks, and still only hb refused negative spend. PyMC-Marketing and
Meridian read `$5,564.17` as text and passed it on.

- **One reader** (`rapid_mmm.data_file`) returns the rows, or the list of
  problems. The data check blocks on that list, so it can't stop a file an
  engine accepts, or the other way round.
- **Test the agreement, not each rule.** `tests/test_data_file.py` writes
  random files and asks two things: do all readers and the check give the same
  answer, and if they read the file, are the totals those in it? The list of
  damage I had written by hand missed two faults it found within a minute:
  - `5` followed by a no-break space. Python's `float()` reads it. Pandas
    doesn't, makes the whole column text, and summing it joins the digits.
  - A Meridian config that names a region column the file doesn't have.
    Meridian falls back to national data when `geo` isn't there, which is
    right only when the config didn't name it.
- **A clean file's text is passed on as it is.** Only a file with something to
  tidy (empty rows at the end, midnight times) is written again, so fits on
  clean files can't move.
- **Row numbers count the header as row 1**, as a spreadsheet does.

Tests: `tests/test_damaged_files.py`, `tests/test_data_file.py`,
`tests/test_data_check.py`.

## A figure can be readable and wrong

*2026-12-28, v0.12.4.* `5,144.33` typed as `5145330` is a plain number, so
every reader took it. It made one week 94% of the social spend in its region.

- **Compare a series with itself.** What is large for one channel is normal for
  another, so each week is compared with the other weeks of its own column and
  region. The week in question is left out of the comparison, or it hides
  itself.
- **Write the rules down before running them,** with their thresholds, then run
  them on every clean sample, including the ones nobody named. The samples I
  had listed raised no block. Sample B, which I hadn't listed, did: the rule
  looked at each creative, and one with 0.15% of its channel's spend stopped the
  fit. It now looks at the whole channel, which is what the message talks about.
- **A made-up clean panel is a sample too.** The test panel built to come out
  "ready" has channels that go off air in 4-week blocks, and the zero-run rule
  named them. A pause is now compared with the channel's own other pauses.
- **When a rule changes after its results, measure it on data it hasn't seen.**
  `scripts/zero_run_chance.py` draws new channels and puts both versions side by
  side, with the misses beside the false alarms. The new version named far fewer
  flighted channels, and can't see two lost stretches of similar length
  ([the figures](../DECISIONS.md#two-of-the-wider-checks-changed-after-results-2026-12-28)).
- **Check a typo at each level the data can have.** The same 5,145,330 is 94% of
  its region's social spend and 39% of the national figure, so by region it
  stops the fit and on the national file it only warns.
- **A promise needs a test through to where it is kept.** `--skip-check` said
  the reason would be shown in the report. The report stopped on the same
  problem before it got there. The test had written the record into finished
  exports and left the weekly file clean.
- **A warning printed by a fit is lost when nobody is watching.** A scheduled
  refresh keeps what a fit prints in `log.txt`, which nobody opens when all went
  well. It now copies the data warning to `summary.txt`. The warning is also
  kept with the finished fit, since a refresh that stops halfway is picked up by
  the next one, which reuses the fit and prints nothing.
  A reason given for a short history also gets a later typing mistake past the
  check, so the fit's note about the reason is copied too.
- **An export's record of its data has no figures** (since 2026-12-23), and a
  finding can carry one. The spike's finding is kept a second time without the
  figure, for the record and for `grades.json`.
- **"The same problem" means the same channel and region, too.** The report
  compared only the kind of problem, so models fitted past one channel's week
  also got a second channel's week past it. An empty value was hidden in the
  same way, because it shares a finding with a zero outcome.
- **A total can take the place of a column it is made of.** With `social` and
  `social_test` both in a channel called `social`, the total was written over
  the column, and adding the columns up again counted `social_test` twice. From
  0.10.0 to 0.12.3 the same overwriting could give a channel the spend of one
  that had its column's name, and the grades read it: on business F with one
  column renamed that way, TV and online video fell from B to C. The data check
  and the report now add up channels in one function, which keeps the figures
  it writes over.
- **Check a rule against its text, written twice.** `tests/content_rules.py` is
  the rules again in plain Python, from the text in DECISIONS, and random series
  go through both.

Tests: `tests/test_diagnose_contents.py`, `tests/test_damaged_files.py`,
`tests/test_report_data_checks.py`, `tests/test_grading_blocked_data.py`.

## A mistake in the config isn't one in the data

*2026-12-29, v0.12.4.* `rapid-mmm check` now stops on a region that the
config names and the file doesn't have, as every fit does. As an ordinary
blocking finding, it would also have:

- **capped every grade at D.** `grade_models` takes a blocking finding to mean
  that the data can't be trusted. Here the data are sound and a name is wrong,
  so grading leaves out `structure.region_names`;
- **hidden the other findings.** The check stops looking once the file's
  structure is broken. A wrong name in the config doesn't break it, so the
  other checks still run.

Before adding a finding, list everything that reads the verdict: `init`,
`check`, every fit, the report and the grades.

Two checks can also look at one gap. With a week missing from every region,
`structure.cadence` blocked while `structure.gaps` passed with "Every geo has
every week", which held only for the weeks in the file. Each gap now belongs to
one check, and the line for a passed check says what was compared.

Tests: `tests/test_missing_weeks.py`, `tests/test_na_region.py`,
`tests/test_grading_blocked_data.py`.

## Check the printed limit

*2026-12-30, v0.12.4.* On business D, online video's week-to-week
variation was 0.097. The warning rounded it to 0.10 and then said it was
under 0.10. Show one more decimal when the two figures would read alike.
For 20 weeks on air out of 201, even one decimal gives 10.0%, so the
warning says “just under 10%”. The checks and their thresholds stay the same.

Tests: `tests/test_diagnose.py`.
