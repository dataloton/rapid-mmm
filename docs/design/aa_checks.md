# A/A-style placebo checks (0.12.1 item 3b): plan

Status: approved 2026-12-21 with three changes, which this page now
reads as:
1. The live A/A defaults to 2 weeks, or 4 when the design has a weak
   point (then marked "recommended"). Its purpose is to catch tracking,
   region set-up or data-feed problems before spend changes; the placebo
   windows already cover the statistics. The pass rule is the placebo
   null at the A/A's length.
2. P1–P3 approved as written. The fake channel never appears in grades,
   reports or any export outside the A/A check.
3. Not a registry design type. The A/A result is stored on the planned
   test's own record (`aa_check`: passed, failed or skipped, with its
   numbers) and is never used for calibration or grades.

Where a section below says otherwise, these changes win.

Decided 2026-12-21 while building, before any part 2 fit:
- **The fake channel shuffles 4-week blocks, a separate shuffle in each
  region, with the first seed from 0 that passes.** It isn't moved in
  time: a seasonal channel moved in time stays seasonal. TV moved by any
  amount correlated at least 0.29 with the season on business D and 0.20
  on E, and no channel on E passed.
- **The bound is 0.1, and 0.16 on business E.** With 4 regions, chance
  correlations are about that size: 2 / sqrt(4 regions × 39 blocks).
  Both businesses pass at seed 0 (F 0.085, E 0.158).
- **The prior gate is off for these fits only**, and each record says so.
  A channel the size of TV takes media's prior share of revenue past the
  gate's 30% (F: 6.9% to 33.7%). The gate guards a business's real
  priors, and the fake channel adds media by construction.
- **Business D is left out of part 2.** Its shipped hb and PyMC-Marketing
  fits fail the convergence standard and take about an hour each, so P3
  against them couldn't be judged. Part 2 runs on E and F.

Changed after code review, 2026-12-21:
- **A planned test now starts after its A/A weeks.** Before, the
  registered test started the week after the data, the same week as the
  A/A, so its window would have held the unchanged A/A weeks.
- **A 2×2 test compares every changed group with the group where neither
  channel changes**, each at 5% ÷ 3, so the three together raise a false
  alarm at most 5% of the time. The interaction contrast alone would miss a drift
  in one main-effect group.
- **"Flat" means a stuck feed**: the same outcome in every A/A week.
- **The range at the read uses the design's exclusion rule**
  (`design.tests_in_history`, the tests in these regions), so the range
  read is the one the design quoted.
- **An A/A read always saves its result, and only before the test has a
  result.** A read with `register=False` is refused, and so is a read on a
  record that has a lift.
- **Part 3's note gives the read's own interval at the shorter length.**
  Records don't keep the design's carryover levels, so the note says only
  that fewer weeks show less of any carryover. A registered early read
  keeps the warning on its revision.
Plan item: [v0.12.1 plan, 3b](../fitting_plans/v0.12.1_plan.md#3b-aa-style-placebo-checks).

Three A/A-style placebo checks. Each asks one question: when nothing
changes, do we see nothing? None touches `grading.py`, `grades.py`, the
exporters or business F's docs.

## 1. A live A/A period before a geo test

**What the user sees.** `design_experiment` gains an `aa_period` block and a
sentence in its summary, for example: "Before the test, run both groups
unchanged for 2 weeks and check the data: that every region reports, that
the groups' gap stays where past weeks put it, and that nothing changed in
tracking or set-up. It delays the test by 2 weeks." With a weak point
(any balance warning, or fewer than 20 effective placebo windows) it is
4 weeks and marked **recommended**, with the reason; otherwise 2 weeks,
**optional**. The text says plainly that it checks the set-up and the data
feed, not the test's statistics, which the placebo windows already cover.

**After the A/A weeks.** `analyze_experiment` with `aa="read"` on the planned
test's record reads the A/A weeks with the same estimator and stores the
result on that record as `aa_check`: `passed`, `failed` (with the gap,
the range and which regions are missing or flat), or `skipped` (the
user didn't run it). It is never used for calibration or grades.

**Thresholds.** The pass range is the central 95% of the placebo null for
a window of the A/A's length (placebo windows of 2 or 4 weeks, pooled as
the design pools them), so groups that really move together fail 5% of
the time, the false positive rate a design must already meet
(`design.MAX_FPR`, 0.05). The weeks are new numbers: 2 and 4, set
2026-12-21 (approved). "Recommended" uses existing flags: `SMD_POOR` 0.25,
`MIN_SERIES_CORR` 0.8 and `FPR_RESOLUTION_WINDOWS` 20. A region with no
outcome in an A/A week fails the check whatever the gap.

**Where.** `design.py` (the `aa_period` block), `analysis.py` (the A/A
read), `registry.py` (the `aa_check` field), `server.design_experiment`
and `analyze_experiment`.

**Tests.**
- On business C's and F's geo data, an A/A window from past weeks where
  nothing changed passes.
- The same window with a planted shift in the treated regions fails.
- A region with no data in the A/A weeks fails.
- A design with a weak point gets 4 weeks, recommended; a well-balanced
  one gets 2 weeks, optional.
- A record with `aa_check` is calibrated on exactly as without it, and
  grades read nothing from it.

## 2. A/A for the model: a fake spend change must show no effect

**What the user sees.** A dated record per business and engine, with a
short section in `docs/validation.md`: "We added a channel that does
nothing. The models gave it X, which is (or isn't) what no effect looks
like." It's evidence for the README's claims, not a tool.

**How.** For each of businesses D, E and F, add one fake channel:
- **Its spend:** a real channel's weekly spend per geo, shifted by
  half the series, so it has realistic levels and flighting but no tie to
  the outcome. It is checked for correlation with every channel, control
  and season before any fit (|r| ≤ 0.1).
- **The data:** written as a derived data file with a recorded
  derivation (`derived_data`), never over the business's data. The
  outcome is unchanged, so the true effect is exactly zero.
- **The fits:** hb and PyMC-Marketing refit with the fake channel added,
  with seeds and settings copied from the shipped configs. Meridian and
  Robyn are out of scope here: they need another machine and R.

**Pass criteria, fixed before any fit (my proposal; please approve or
change):**
- **P1.** The fake channel's posterior median ROI is at or below its
  prior median: the data adds no evidence of an effect. ROI priors are
  positive, so "the interval includes 0" can't be the test.
- **P2.** The fake channel's 90% interval for its share of revenue
  reaches below 0.5%, a small effect against the prior gate's 1% floor
  for all media.
- **P3.** No real channel's median ROI moves by more than its own
  posterior sd from the shipped fit: adding noise mustn't shift the real
  answers.

A failure is reported as found, with the numbers. Nothing is retuned
afterwards. The fake channel never appears in grades, reports or any
export outside the A/A check: its fits are written under `aa_check/`,
never listed in a `models.json`, and a test fails if its name appears
anywhere else in the committed data.

**Where.** `scripts/aa_model_check.py` (makes the fake channel, writes
the configs, runs the fits, writes `data/business_<x>/aa_check/*.json`).
The fake channel's maker lives in a small module, `src/rapid_mmm/fake_channel.py`.

**Tests.**
- The maker gives an uncorrelated series with the source's spend level,
  checked on businesses E and F (D is left out, above).
- A test reads each committed record and checks it holds P1–P3 as
  recorded.
- The record's inputs are hashed, so a change to them fails the test, as
  `heavyup_sizing.json` does.

**Cost.** Six fits. I'll time one F fit first and say how long the rest
will take before starting them. At most two fits run at once (8 GB).

## 3. An early-read warning

**What the user sees.** When `analyze_experiment` reads a test that ran
shorter than it was designed for, the answer starts with a warning. For
example: "This test ran 5 of its 8 designed weeks. The design gave it an
80% chance of a clear answer at 8 weeks. Past weeks give a 5-week read
of this kind a wider error, and on a channel with carryover, 5 weeks
show only part of the effect. Read it as an early readout." This covers
two cases:
- The record's weeks are fewer than its design's.
- The data so far covers fewer weeks than the record's window.

The second case is already refused for calibration (`window_note`), but
today it says nothing about what the shorter length costs.

**Thresholds.** None new. The warning fires whenever the weeks read are
fewer than the designed measured weeks. The error at the shorter length
comes from the placebo check the readout already runs, at the length
read. The share of effect captured comes from the design's own carryover
levels (`carryover.py`), when the design recorded them.

**Where.** `analysis.py` (an `early_read` block and note, beside
`window_note`), shown by `server.analyze_experiment` and the readout
commands.

**Tests.**
- A registered 8-week design read at 5 weeks warns, giving both numbers.
- The same design read at 8 weeks doesn't warn.
- A record whose weeks are fewer than its design's warns even when the
  data covers its own weeks.
- A hand-entered record with no design gives the weeks only, never a
  made-up assurance.

## Order

1. **Part 3 first.** It's small, reads what records already hold, and
   has no threshold to decide.
2. **Part 1 next.**
3. **Part 2 last.** It runs the fits, after one F fit is timed.
