# Testing

Back to the [index](../LEARNINGS.md).

## Fix seeds and pass criteria before any fit

*2026-12-06, v0.8.* Every seed (sample B, the recovery tests, the 50
coverage-study datasets) and every pass criterion was fixed before any
fit ran, and none is changed after seeing results without saying so
first. When a fix is needed, say whether it is a code fix, a data change
or a test change. This is the rule in `CLAUDE.md`.

## A single 90% interval misses one time in ten

*2026-12-06, v0.8.* With about ten parameters, a test demanding every
90% interval covers the truth will often fail by chance. The recovery
criteria allow one creative miss, and the synergy miss on seed 11
(101,622 outside 122,448 to 535,684) was left failing rather than
re-seeded. Calibration is judged by the coverage study.

**Results** (full tables in [validation.md](../validation.md#coverage-study)).
Over 50 datasets every parameter's 95% Clopper-Pearson interval for
coverage contains the nominal 90%. Grouped: channel ROI 144 of 150 (96%,
91.5% to 98.5%), creatives 270 of 303 (89%, 85.0% to 92.4%), attribute
effects 142 of 150 (95%, 89.8% to 97.7%), synergy 48 of 50 (96%, 86.3% to
99.5%). So the creative intervals are about right, the ROI intervals
slightly conservative, and the synergy miss in the recovery test (seed
11) is within what a 90% interval allows. Fits were healthy: max R-hat
1.009; 13 of 50 fits had divergences, 53 in all, at most 33 in one fit.
All of this is at 2% noise, a best case.

## A test must be able to fail

*2026-12-06, v0.6–v0.8.* A check in `test_dashboard.py` held literal
backspace bytes where `\b` was meant, so it never ran. Each leakage test
was checked by putting the leak back (see
[holdout-leakage.md](holdout-leakage.md#a-perturbation-test-must-be-able-to-fail)).
Before trusting a new test, make it fail once.

## Slow real fits are opt-in

*2026-12-06, v0.7.* `tests/conftest.py` skips tests marked `robyn`,
`arima` and `hb` unless the marker is in `-m`, even where the engine is
installed. The `meridian` and `pymc` real fits skip when their library
isn't installed.

## Compare text with line endings normalised

*2026-12-06, v0.7.* The working tree is checked out with CRLF; a test
that compared regenerated files byte for byte failed on it. Normalise
line endings before comparing.

## A claim goes in the docs only after a test or a real fit shows it

*2026-12-06, v0.2–v0.7.* Every README number is checked against real
tool output. Two claims were caught before publishing: PyMC holdout
predictions were called verified before a test existed (a test and a
real fit then made it true), and holdout metrics were said to match the
file "exactly" when that holds for PyMC-Marketing and Robyn only.

## Synthetic mROI comes from the point curve

*2026-12-05, v0.2.* In the synthetic data, compute mROI from the point
curve, or the point value and the draws disagree.

## Changing the sample data to fit a rule is a data change

*2026-12-06, v0.4.* The inconclusive rule made the Meridian sample's TV
inconclusive instead of "disagree"; the sample's TV spread was narrowed
from 0.35 to 0.25, a data change made openly, and the README numbers
regenerated.

## Truth must be computed the way the exporters compute ROI

*2026-12-08, v0.9.* Sample business C's `truth.json` gave each channel's own
effect, while Meridian, PyMC-Marketing and Robyn report switch-off ROI, which
also contains the TV × search synergy (true TV: 1.20 own, 1.30 switch-off).
`roi_switch_off` is now computed by re-simulating with the channel off in
every week and geo, over the same weeks and geos as the fits, and
`tests/test_business_c_truth.py` checks that switch-off minus own effect is
exactly the synergy, on the history and on the 112-week test panel.

## Never derive a published interval by hand

*2026-12-08, v0.9.* Writing the switch-off docs, the TV interval was first
made by adding the synergy (30,000) to the own-effect interval. That happens
to be right for the Meridian sample, whose synergy is a fixed supplied value,
but with an estimated synergy the lift varies draw by draw and correlates with
the channel's own effect, so the interval isn't a shift. Take every published
number, intervals above all, from tool output.

## Failing tests after a definition change

*2026-12-08, v0.9.* When the ROI definition changed, 15 tests failed. Each was
checked against an independent calculation from the raw export files (own
outcome plus lift over spend; MTA ratios scaling by exactly 3.5/3.8) before
its expected value changed, and each change is commented with the reason.
Thresholds stayed: Meridian's Markov search ratio crossed 1.5 (1.553 →
1.430), so the test now expects "similar" for that one case, not a lower
threshold. A list assertion that broke only because a new warning came first
now checks membership.

## One convergence standard for every engine

*2026-12-08, v0.9. Approved criteria decisions, made after seeing results.*
R-hat ≤ 1.01 passes, ≤ 1.05 needs review, above fails; divergences: none
passes, ≤ 1% of draws review, above fail (any divergence indicates possible
bias; 5% was proposed and judged too lenient; set knowing it makes hb on
business C, at 2.3%, "Not reliable"); minimum bulk ESS ≥ 400 passes,
≥ 100 review, below fails. The rules live in `health_rules.py`, the
exporters write them, and `model_health` re-applies them to older exports.
Before, `model_health` and the PyMC-Marketing exporter used Meridian's
1.2 / 10 limits, so a pooled PyMC-Marketing fit at R-hat 1.093 passed while
hb was held to 1.01. Re-running every committed export, two verdicts
changed (hb and pooled PyMC-Marketing on business C → "Not reliable"). Three tests changed with the criteria (R-hat
1.02 now reviews, 1.5 now fails, the shared warning wording); each was
checked against the new rule, not loosened.

## Fix identification thresholds before applying them, and say what was seen

*2026-12-08, v0.9.* The curve-shape rule went through two versions the
same day, both with values I chose without a reference to set them by.
The first (on-air spend varying less than 1.5×, p90 / p10; the saturation
parameter's variance narrowed by less than half) was written before it ran
on any data and replaced before it was ever applied, when I changed the
check to use the number and range of distinct spend levels and the
half-saturation interval's width against its prior's. I then chose the
values in the code (4 levels 25% wide, each with at least 2% of on-air
weeks, spanning at least 2× p95 / p5; the interval at most 50% of the
prior's), with no outside source for them. They were fixed before the rule
was applied to business C or any fit. Record who chose a threshold and on
what basis, not only when.
Before both, business C's spend variation and hb's `lam` spread had been
seen: say so. The regional threshold (0.05) was set
before it was applied, but after sample B's geo-spread intervals had been
seen. Say that, and show the reading doesn't hinge on it: every channel
reads the same for any threshold from 0.018 to 0.159.

## A recovery criterion that fails under both priors is a model limitation

*2026-12-08, v0.9.* On sample B, per-geo deviations didn't track the truth
(C2: slope ≥ 0.5) under either geo_sd prior. Unless the criterion itself is
shown to be flawed (for example the true model failing it at that noise),
report it as a model limitation at realistic noise: "per-geo differences
are weakly identified at ~25% noise under either prior", and reflect it in
the outputs (`regional_note`), not as a limit of the check.

## The period's length comes from the export

*2026-12-09, v0.9.* Never infer a weekly export's length from its dates'
weekdays: a calendar range 2024-01-01/2024-12-30 has both ends on a Monday.
Every exporter writes `period_weeks`, the weeks its totals cover; without
it the period is read as a calendar range (the original formula, so sample
A doesn't move) and a warning asks for the export to be regenerated.

## A strict xfail waiting on a data file breaks the run when the file lands

*2026-12-09, v0.9.* `test_recommend_flags_a_shared_bias_the_ranking_cant_see`
was a strict xfail in the default suite, waiting for Meridian's business C
re-export to gain adstock. The re-export was made off this laptop and
committed with the release, and the default suite then failed with
XPASS(strict): the expected outcome, but nothing in the commit removed
the marker. When a commit brings in a data file that a strict xfail
waits on, remove the marker in the same commit, after reading its reason
(here the reason named the re-export). Then rerun the default suite on
the committed tree. Committed outputs built from that file need the same
rerun: the TV grid's `inputs_sha256` stopped matching the new export.

## Judge a fit by the standard's checks, not its label

*2026-12-09, v0.10.* Business D's recovery script decided whether a fit
was judged from the export's verdict string. The PyMC-Marketing exporter
at 0813e3a still used Meridian's old limits, so R-hat 3.80 came out
"Usable with caution" and `recovery.json` said `"judged": true` for a fit
whose chains never converged. The script now reads the health checks
themselves (`Convergence`, `Divergences`, `Effective sample size`) and
judges a fit only when none is FAIL and the verdict isn't a failure,
listing the reasons when it isn't judged.
`tests/test_business_d.py` failed with the old rule and passes with the
new one.

## Design ROI isn't realised ROI for flighted channels

*2026-12-09, v0.10.* Business E's answer key plants an ROI per channel as a
design value (target share × sales ÷ spend). Realised direct ROI, from
re-running the generator with the channel's term removed, is within 3% for
always-on channels (Search −0.5%, Social +1.3%) but 6–56% above for
flighted ones (Programmatic Video +56%): flights land in high-sales weeks
and a log-scale effect takes more revenue there (corr(sales, effect) 0.31
for Programmatic Video, 0.02 for Search). Judge recovery against the
realised figure, computed the way the exporters compute ROI, never the
design value. In log units a group's effect is also less than its members'
summed (TV + OLV: 0.9% less), so a group's truth switches members off
together.

## An anomaly rule without the known drivers flags them

*2026-12-09, v0.10.* Business D's rule (robust |z| > 5, unchanged) on
business E's raw sales caught all 12 unit-vs-case rows but missed 8–15%
restatements (product noise about 13%), and 4 of its 5 unplanted flags
were low-OSA weeks (0.55–0.59): OSA wasn't a control. The rule and
threshold stay fixed for this plan; Phase 2's data diagnosis must control
for known drivers like OSA, distribution and price before flagging, and
check at the grain issues are planted at.

## An assert must be able to fail: a guard scans for always-true ones

*2026-12-09, v0.10.* Twice a test was written with `assert ... or True`,
which passes whatever the code does. `tests/test_no_vacuous_asserts.py`
parses every test file and fails on an assert whose condition is a truthy
constant, an `or` with one, a non-empty tuple (`assert (x, "msg")`) or a
comparison of an expression with itself; it was shown to fail on a
planted `or True`. It doesn't replace making each new test fail once.

## Tests that need git-ignored files skip where they are absent

*2026-12-10, v0.10.* Five tests failed in a fresh clone of the Phase 1
commit, where git-ignored files are absent (as in CI, which installs only
`.[dev]` in another folder):

- `test_chain_summary.py::test_business_d_fits_read_through_the_block` reads
  `pymc_model.nc` and `hb_model/`.
- `test_knowledge.py`:
  - `test_split_chains_tells_stuck_from_modes_on_business_d` reads the same
    two.
  - `test_carryover_swap_fires_on_business_d_hb_fit` reads `posterior.npz`.
  - `test_low_driver_anomalies_fire_on_business_e` reads E's raw workbook.
  - `test_links_evidence_and_tests_resolve` asserts that a KB evidence path
    (`data/business_d/hb_fit/hb_model`) exists.

**The rule:**

- A test reads such files through `_local(path)`, which skips with
  "… is git-ignored and not in this checkout" when the file is absent.
- The link check accepts an absent path only when git ignores it **and** its
  parent folder (the committed export) is there.
- Git's folder rules (`hb_model/`) match a missing folder only through a
  path inside it, so the check asks about `path/x` too.
- Both kinds of typo still fail: a wrong export folder, which the wildcard
  rule alone would have accepted, and a wrong ignored name.

Three more tests failed only in an archive copy with no `.git`: the
repository-relative registry path and both checkout-guard tests. They pass
in a real clone, which is what CI has, so they were left as they are.

## Compare generated floats to 1e-9, not exactly

*2026-12-10, v0.10.* CI on the pull request failed two tests in
`tests/test_business_d.py`. A clean `.[dev]` install (numpy 2.5.5,
pandas 3.1.2) reproduced the failures.

**Cause.** The generated CSVs were byte-identical, but truth.json's floats
differed in their last digits:

- 534.3217059660988 against …986;
- `mroi_switch_off.social` by 1.4e-12, because it is a finite difference.

**Fix (a test change, not loosened in substance).**

- `test_committed_files_are_what_the_generator_writes` compares truth.json
  recursively:
  - keys, lengths, strings and ints exactly;
  - floats to `rel=1e-9, abs=1e-12`;
  - on failure, it names the path.
- The data files are still compared byte for byte.
- `test_truth_json_rois_are_switch_off_over_all_weeks_and_geos` compares
  ROIs and mROIs at `rel=1e-9`.

**Checks.**

- A CI-like install gives 572 passed, 0 failed.
- Nudging `roi_direct.tv` by 0.1%, a string, or an mROI by 1e-6 still
  fails, naming the path.
- A 1.4e-12 difference passes.

*2026-12-21, v0.12.1.* I broke this rule again. The prior sensitivity test
compared business F's committed `prior_check.json` (made on Windows) with
`==`, and it failed on Ubuntu. pytest's diff of the whole dict put two
numbers side by side that looked like one draw changed 3.5×: 0.7437 locally,
2.6270 on CI. Both are in the committed file, as online video's draw 562 and
social's draw 824. The diff had lined up items from two different lists. No
draw had changed; the rest was last-digit noise.

- **Fix (a test change):** compare through a helper that walks the tree.
  It compares keys, lengths and strings exactly and numbers at `rel=1e-9`,
  and gives each difference its own path.
- **Checks:** a seed of 2 instead of 1 gives 4,020 named differences, and
  one draw moved to another channel's value is reported at its index.
- **Rule:** before suspecting that draws aren't reproducible, search the
  local file for the "new" value.

## Judge holdout coverage by how improbable the count is

*2026-12-10, v0.10 (Phase 3, R33 item 3)*

A fixed band such as 80–97% fails a well-calibrated 90% interval most of
the time on short holdouts. At 8 weeks, 8 of 8 covered is the most likely
outcome. The approved rule is in `grades.coverage_check`:
- under-coverage fails when P(X ≤ k) < 2.5%, for X ~ Binomial(n, 0.9);
- over-coverage is tested only from 26 weeks;
- below 8 weeks the check is not assessed.

**The 26-week floor never changes an outcome.** With a 2.5% tail, even
every week covered passes until 36 weeks (0.9^35 = 0.025). Over-coverage
first fails at 36 of 36. The fail-once round found it: removing the floor
leaves every test passing. A test (`test_over_coverage_can_first_fail_at_36_weeks`)
records it.

**Decided 2026-12-10:**
- The approved rule stays for v0.10.
- For v0.11, test over-coverage on the 50% interval, where a calibrated
  model's improbable counts arrive on short holdouts: P(X ≥ 19 of 26) =
  0.014.

## An order test needs an asymmetric fixture

*2026-12-11, v0.11.* The test of the mixed-family `roi_m` first put the
converted channel in the middle of three: [LogNormal, TruncatedNormal,
LogNormal]. It still passed with the components reversed, because that
fixture reads the same both ways. With the converted channel last, the
reversal fails it. When a test checks order, make every position
distinguishable, and fail it once with the order broken.

## Docs links are checked by a test

*2026-12-12, v0.11.1.* Links in the docs were checked by hand, with a
scratch script, before each release. `tests/test_docs_links.py` now
checks every relative link and `#anchor` in `README.md` and the tracked
`docs/**/*.md`:
- **Anchors** follow GitHub's rule: lowercase, punctuation other than
  `-` and `_` dropped, spaces to `-`, a repeated heading gets `-1`,
  `-2`. Explicit `<a id>` and `<a name>` targets count too.
- **Code isn't links:** fenced blocks and inline code are skipped. The
  first scan flagged a PowerShell regex in `RELEASING.md` as a broken
  link.
- **Ignored files:** a link to a git-ignored path may be absent, as it is
  in CI, but only inside a folder that exists (the rule from
  [tests that need git-ignored files](#tests-that-need-git-ignored-files-skip-where-they-are-absent)).

It found no broken link in v0.11. It failed once on each of a misspelled
file, a missing anchor and a wrong slug rule, run in fresh clones.

## Code scanning alerts in test code: fix the pattern, don't dismiss it

*2026-12-13, v0.11.0.* CodeQL raised three alerts on test helpers that
read the dashboard's HTML: two script-tag patterns that matched only a
lower-case `<script>` closed by an exact `</script>`, and a single-pass
tag strip. None was a hole in the product, but each pattern read less
than it claimed to.

- **The rule:** match tags in any case and any closing form
  (`</script\b[^>]*>` with `re.I` or `/i`), and strip tags in a loop until
  nothing changes. The network check in `tests/test_dashboard.py` now
  reads every script body, attributes and case included; `page_text.js`
  still runs only bare `<script>` blocks, so the Chart.js tag and the JSON
  data block stay out.
- Each fix was failed once: a `fetch(` planted in `app.js`, and text
  planted in an icon's `innerHTML`.

## Core tests may not skip in CI

*2026-12-13, v0.12.* A test that skips on a new Python version looks like
a pass. With `REQUIRE_CORE=1` (CI, every Python), a skip fails the run
unless its reason matches `ALLOWED_SKIPS` in `tests/conftest.py`: an
engine extra that isn't installed, an opt-in fit, a git-ignored file, or
a test that applies elsewhere. The allowed reasons came from the 3.15
suite's `-rs` output. A probe test with a missing core package failed
the run, and an opt-in fit skip didn't.

## Find installed commands in the scripts folder, not next to python

v0.12. `test_installed_old_command_exists_next_to_the_new_one` looked
for `rapid-mmm-server` and `meridian-mcp` in `Path(sys.executable).parent`.
That works in a venv, where python.exe and the commands share `Scripts\`,
and on Linux and macOS. On a Windows Python that isn't a venv, such as
CI's setup-python, python.exe sits one level above `Scripts\`, so the test
skipped on every Windows run. Once `REQUIRE_CORE` turned unexplained
skips into failures, the Windows jobs failed.

The test now reads `sysconfig.get_path("scripts")`, the folder pip
installs console scripts into. It skips only when the `rapid-mmm`
distribution isn't installed (a plain checkout). On this laptop's editable
install it finds both commands. With `meridian-mcp` taken out of a copy of
the folder, it fails and names the missing command.
`scripts/smoke_wheel.py` still looks next to `sys.executable`; it runs
inside the venv it builds, where the two folders are the same.

## A record that hashes code by path fails when that code changes

`data/business_d/heavyup_sizing.json` stores the sha256 of `design.py`,
`placebo.py` and `carryover.py`, and `test_the_inputs_are_unchanged`
compares them with the files as they are. The test imports none of the
three, so picking affected tests by what a test imports missed it: Tier 2
item 15 changed `design.py` and `placebo.py`, my local runs passed, and CI
failed on every platform.

The record is historical and is not regenerated. When hashed code changes
without changing what it computes, I rerun the script with the new code
and the record's `n_sims`, compare every field except `inputs_sha256`
with the record, and only then add a dated note beside it
(`heavyup_sizing_code_update_<date>.json`: reason, new hashes, the proof
with its counts). For item 15: 17 rows, 803 values, all identical. A
change that moves a figure gets no note; the recomputation tests fail and
the record is redone on purpose.

`data/business_c/tv_carryover_grid.json` hashes the same files, but no
test reads its hashes: the release checklist does. I reran its script on
the code before item 15 and after it: all 1,492 values are identical, so
item 15 changes nothing there either. Both runs differ from the committed
grid in 64 `null_mean` values at the last digits (largest relative
difference 4e-15), which is older than item 15; I didn't trace which
earlier change moved them. `scripts/affected_tests.py`
now follows files named by path as well as imports, and is run before
every commit.

## A change to a shared module runs every test file that imports it

v0.12, sweep item 4. I ran the tests I judged affected (320 passed) and
CI failed on every platform in one I hadn't picked:
`tests/test_health.py::test_meridian_reexport_from_a_saved_model_keeps_fit_only_fields`.
`calibration_experiments` has two forms: a list of the registry tests a
fit used (older exports, and that test) and a dict with `used` and
`converted`. Item 4's `calibration_dropped` called `.get` on it, and
grading's `calibration_record` called `dict()` on it; both assumed the
dict. Both now go through `export_common.calibration_tests`, which turns
a list into `{"used": list}`, so a non-empty list counts as calibrated.

The same test asserts that a `--model` re-export keeps the calibration
record. Its saved model has no fit record, which item 4 treated as
another fit. A model saved before v0.12 now counts as the same fit when
the re-export checked its data against the replaced export's
fingerprint: Meridian's `--config` already refuses different data, and
the fingerprint is what the fit record would have shown, apart from the
config hash. Without that check the calibration is still recorded as
unknown. The test is unchanged and was the fail-first.

The rule: after changing a module other code shares (`export_common`,
`results`, `grading`, an exporter), grep `tests/` for every file that
imports it and run them all, with the inventory and the guards.

## A test that passes on Windows can fail on Linux

*2026-12-15, v0.12.* The first audit batch passed here and failed all
four Ubuntu jobs, for two reasons:

- Six tests start the real Windows PowerShell and skip elsewhere.
  `REQUIRE_CORE=1` fails any skip whose reason it doesn't know. The
  reason is now in `ALLOWED_SKIPS`, off Windows only, so a Windows job
  that skipped them would still fail.
- A test of the printed `claude mcp add` line looked for PowerShell's
  double quotes. On Linux `shlex.quote` prints single ones, which is
  right. The test now sets the platform, checks each one's quoting on
  every system, and reads the POSIX line back with `shlex.split`.

Before pushing a new test, look for shell quoting, path separators,
`os.name` skips and text encodings, and run it on Linux. Ubuntu under WSL
with `.[dev,report]` reproduced the CI failure exactly.

*2026-12-23, v0.12.2.* GitHub's Windows runners differ from this laptop
too: the repository is on D: and the temp folder on C:, and
`os.path.relpath` between two drives raises. Business F's Meridian driver
wrote its data note's path relative to the export folder, so four tests
passed here and on Ubuntu and failed on every Windows job. The note now
names the file from the repository's root, and `derived_data.source_file`
finds it from the export's folder upwards (without the leading `data/` in
an installed wheel, which ships `data/` as `sample_data/`).

## A test file must pass alone and after any other

*2026-12-23, v0.12.2.* Three tests passed or failed depending on which
file ran before them:

- `test_compare.py::test_compare_tool` failed after `test_evidence.py` or
  `test_results.py`. `server.get_models` caches the first models it loads
  for the whole process. Those files set `MMM_DATA_DIR` to sample A;
  monkeypatch put the variable back, but the cache still held sample A.
  Now `tests/conftest.py` empties the cache before and after every test.
- One test in `test_stale_exports.py` and one in `test_business_f.py`
  import from `scripts/` without adding it to the path, so they passed only
  after a file that did. `tests/conftest.py` now adds it once.

A fourth, a move-message case in `test_mcp_errors_reach_client.py`, failed
once in a full run and its error text wasn't kept. It passed 40 times out of
40 afterwards, so its cause isn't known. A test that starts a server now has
a limit on every wait and shows the server's standard error when it fails.

## A schema built from some of a tool's calls drops the others' fields

*2026-12-21 · v0.12.1*

`scripts/tool_responses.py` builds each tool's JSON Schema from the answers
it sees. analyze_experiment used to have one call, which needs pyfixest, so
CI (no pyfixest) skipped it and kept the committed schema. In 0.12.1 I added
an A/A read, which needs no extra, and an early read, which does. Without
pyfixest the script would have seen only the A/A answer and written a schema
with no `methods`, `verdict` or `early_read`: the "docs are current" test
fails in CI, and a local run there would publish the short schema.

Now a tool with any skipped call keeps its committed schema, exactly as a
tool with no answer does, and the answers that did run are still validated
against it (strict). Its meanings are left out of the stale-meaning check
for that run. The full schema is generated where every extra is installed:
`.venv-pymc` has pyfixest, and its run reproduces the committed files.
`tests/test_tool_responses.py` checks that the A/A read runs without any
extra and fits the committed schema, and that the early read carries its
warning where pyfixest is installed.
