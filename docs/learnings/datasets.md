# Datasets

Back to the [index](../LEARNINGS.md).

## Business D has three ROIs

*2026-12-09, v0.10.* Business D (`scripts/generate_business_d.py`,
[data card](../datasets/business_d.md)) has a brand pathway: media build
awareness, which decays with a 19.5-week half-life and lifts sales four
weeks later. So "the" ROI depends on the window, and truth.json gives
three:

- `roi_direct`: the channel's own term over its spend (exact target
  without noise, by solving the betas);
- `roi_switch_off`: revenue lost with the channel off in every history
  week and geo, other spend as observed. This includes brand effects that
  reach sales within the 156 weeks and is what every engine's ROI means
  ([engines](engines.md#roi-means-switch-off-roi-for-every-engine)), so
  fits are compared with it;
- `roi_long_term`: switch-off plus the history's spend's effect in 104
  noise-free weeks after it, with spend repeating year 3 in both
  scenarios.

The tail repeats year 3's spend rather than stopping it, so the
saturation of carryover after week 156 is the continuing business's, not
an empty market's. The brand pathway is linear in awareness and there is
no synergy, so each channel's switch-off loss adds exactly to the
all-media loss (a test checks it to 1e-9).

Awareness starts at the steady state of year-1 media pressure; the
counterfactual starts from the same level and decays. That stock was built
before the window, so it is baseline, not any channel's effect.

## Awareness is a mediator, not a control

*2026-12-09, v0.10.* Media cause awareness and awareness causes sales.
Putting the `awareness` column in a model's controls takes the brand
pathway out of the media channels' ROI. Business D's configs leave it out;
a test fails if a config adds it. Using it on purpose (to separate
short-term from brand effects) is a different model and needs saying so.

## Anomalies and the truth

*2026-12-09, v0.10.* Business D has a reporting outage (Southwestern
Ontario, three weeks at 55% of actual revenue) and a one-off spike
(Calgary, a bulk order). The true ROIs use revenue as reported, because
that is what an engine fits and exports; the outage multiplies both
scenarios of every switch-off. The spike is a fixed amount (a share of
that week's baseline), the same in every scenario, so it cancels. A first
draft made the spike a share of the week's total revenue, which moves with
media and would have leaked into switch-off ROIs.

## Check a generator's scale before writing files

*2026-12-09, v0.10.* The first business D draft computed each channel's
direct term as `beta * base * sat` and then revenue as
`base * (1 + brand + sum(direct))`, multiplying the baseline twice:
weekly revenue came out at 42 billion instead of 3 million. Printing
revenue, media share, noise and the ROIs before writing any file caught
it; the ROI checks alone (ratios) would not have. The fix is
`(base * (1 + brand) + sum(direct)) * noise`.

## A property test must compute both sides

*2026-12-09, v0.10.* The additivity test first compared truth.json's
switch-off losses with a fresh all-media-off simulation. A mutation that
broke additivity (capping awareness) made it fail, but only because the
stored JSON no longer matched the mutated generator; any generator change
would have done the same. Now the test computes each channel's loss and
the all-off loss from the simulator, then also checks truth.json against
them. Under the same mutation the simulator's own sides disagree (33.0
against 36.9 million), so the test fails for the property. Every business
D test was made to fail once this way (a scratch mirror with one file or
constant broken per test).

## Test truth comes from the generator, not ROI x spend

*2026-12-09, v0.10.* A test's true lift is the generator run as it
happened minus the generator run with the change undone, noise-free,
summed over the treated geos and the measured weeks (changed weeks plus a
cool-down of the adstock length minus one). Business D's truth.json lists
it for every planned window (`planned_windows`); `window_truth` computes
it and a test rebuilds the Atlantic TV go-dark by hand. ROI x spend would
be wrong twice over: a window's spend sits at a different point of the
curve than the average, and the brand effect it starts runs past any
cool-down (the Atlantic go-dark's measured lift is CAD 35,215; another
23,144 comes later). The without-the-change spend keeps the same split,
jitter and yearly scale and doesn't re-scale the year to the budget, so
the windows differ from the history in those geo-weeks only.

## First fits on business D didn't converge

*2026-12-09, v0.10, engines at 0813e3a.* With the pre-registered configs
(business C's sampler settings, `l_max` 13, five controls, no awareness):

- PyMC-Marketing (4 x 500 draws, 500 tune, 62 minutes): max R-hat 3.80 on
  `adstock_alpha`, no divergences. The chains sit in different modes (one
  chain's log-probability about 300 below the others; display's
  saturation beta 0.23 to 1.00 across chains). The base code's verdict is
  "Usable with caution" because its PyMC-Marketing fail threshold is R-hat
  10; under the one convergence standard (fail above 1.05,
  [testing](testing.md)) it fails.
- hb (4 x 500 draws, 1000 tune, 23 minutes, after the alpha underflow fix):
  "Not reliable", bulk ESS 7 and R-hat 1.53, both on `alpha`.

By the plan fixed before fitting, a failing fit's recovery is reported
and not judged, and nothing was tuned. As reported, both engines
over-credit search heavily (hb 15.3, PyMC-Marketing 35 against a true
1.50), the designed confounding. Seven channels with long adstock need a
longer or reparameterised fit before business D can test recovery; that
is a config decision to take with the results in view, so it needs
recording as such.

## Anomalies come from a rule, not the data card

*2026-12-09, v0.10.* The data card describes business D's outage and
spike. A fitting plan that takes those weeks from it uses knowledge no
real analyst has. `scripts/business_d_anomalies.py` states a rule and
writes what it flags to `data/business_d/anomaly_check.json`:

- least squares of log revenue on week fixed effects, geo fixed effects
  and trends, and the controls, with no media, so regional flights can't
  hide an anomaly;
- each geo's robust z (1.4826 × MAD);
- flag |z| > 5, a threshold fixed before the first run.

It found exactly the two described events (4 geo-weeks, |z| 8 to 15), and
nothing else above |z| 4. The rule was written knowing the card, so its
output lists everything it flags.

## Judge a short-term model against the direct part

*2026-12-09, v0.10.* With a smooth baseline, slow movements in sales,
the brand pathway included, go to the baseline. Each channel's ROI then
estimates its direct part. `truth.json` has `roi_split` (direct, brand
within and after the window, switch-off, long-term), written by the
generator from figures already there. It is documentation:
`weekly.csv` is byte-identical.

The pre-registered P1/P2 name the switch-off ROI. Judging against the
direct part is a criteria question, so the report shows both, labelled,
until the reviewer decides. Brand attribution to media is v0.11.

## Business D's video view: switch-off adds, because brand is linear in media

*2026-12-09, v0.10.* The combined TV + OLV switch-off ROI equals TV's and
OLV's switch-off outcomes summed (1.494): business D's awareness is linear
in media inputs and brand linear in awareness, so nothing interacts. A
test first assumed it wouldn't add; the generator showed it does. In
business E, with log-scale effects, turning both off isn't the sum of
the two (`tests/test_business_e.py` checks the group against its parts).

## The packaged sample's geo data is business C, and says so

*2026-12-13, v0.12.* Sample business A is made-up exports with no weekly
data, so `design_experiment` and `recommend_next_measurement` failed
straight after install. The package now ships business C's weekly geo
data (`generate_business_c.py`, seed 9101: 16 geos, 104 weeks) and a
`workspace.json` that points at it.

Only files were added. `tests/test_sample_geo_data.py` holds the hashes
of the 22 sample files and business C's CSV as they were before, and the
packaged list is exactly those plus `workspace.json`. The wheel grew from
1,779,133 to 1,805,830 bytes (+1.5%).

The models and the geo data come from different made-up businesses, so
a design on them is an illustration, not a recommendation. Both tools'
answers start with a one-line `sample_data_note` that says so. A test
checks that the note is there on the sample and absent on a user's own
data (launch gate 10, no silent wrong answers).

## Same data is checked, through a rebuilt derivation if needed

*2026-12-13, v0.12.* Business C's Meridian fit read `meridian_weekly.csv`
(`a5d95057…`). That file is `weekly.csv` (`9646150f…`) with population = 1
added, built by `scripts/business_c_meridian.py`. The v0.11 design note
said no script builds it, and it was wrong. Rebuilt in memory, the file
matches byte for byte. A dated `data_derivation_<date>.json` beside the
export records the step. The check reruns it, and the fit counts as
fitted on `weekly.csv` only if the source's fingerprint, the rebuilt
file's and the export's own all match. Tests break one thing at a time:
another column changed, the source changed, the step's value or kind,
the source missing, a note for another file, no note. Each is refused,
and each check failed once.

Business D's Meridian input is a preprocessed file, not a derivation:
one more region-week left out (0.05% of revenue), indicator and
population columns added, awareness dropped. A `data_preprocessing_<date>.json`
names those changes, and the comparison leaves the fit out of same-data
agreement. Graded on hb and PyMC-Marketing alone, every headline grade
is unchanged. TV's reason changes: the two agree on TV, at 90% overlap.
I haven't tested whether the preprocessing causes Meridian's TV
difference.

## Sample A's models are generated, not fitted

*2026-12-13, v0.12.* Sample A's three exports come from
`scripts/generate_synthetic_data.py` (seeds 7, 11 and 23). They record no
data fingerprint, and their `notes.data` says "synthetic, for
demonstration only". 0.11's `compare_models` compared them without
saying the same data couldn't be confirmed. Now, when no model records a
fingerprint, it says so, and for generated models it names them. Business
C, whose models were fitted, is the default.

## Awkward files: one problem each, from a generator

*2026-12-14, v0.12.* To see what each command and tool does with a file a
real business would send, `scripts/make_messy_data.py` writes six copies
of business C's weekly data, each with exactly one problem: 8 repeated
region-weeks, shuffled rows, 4 missing weeks, numbers as text with
thousands commas, the last 12 weeks only, and a spend column named
`<b>tv</b>`. One problem per file, so a wrong result has one cause. The
seed, the counts and the column name are fixed in the script; the CSVs go
to the git-ignored `results/messy_data/` with a manifest of hashes, and
`tests/test_messy_data.py` holds each file to its one problem.

Two things about running paths on them:

- **Run the unchanged file through the same harness first.** Every result
  is then read as a difference from that baseline, and a harness mistake
  shows up there instead of as a finding.
- **A changed data file beside finished fits is refused before it is
  read.** With an awkward file put in place of the sample's `weekly.csv`,
  `compare_models` and `grade_models` stop at the same-data check
  (Meridian's derivation note no longer rebuilds), which is right, and
  which hides what grading does with the file. To reach that path, grade
  the three models that carry no derivation note.

## Business F: clean data and the WMAPE ratio

*2026-12-15, v0.12.* Business F (`scripts/generate_business_f.py`, seed
20261215) passes all 18 data checks. hb and PyMC-Marketing both pass
health. First graded under the approved rules, every channel was C: the
predictive check's coverage passed (10 of 12 weeks), but holdout WMAPE
was 1.54× and 1.64× an in-sample WMAPE under 1% (the national sum averages
away most of the regional noise), over the 1.5× limit. Social was D on
agreement (47% overlap). Amendments A and B (2026-12-15, in
[DECISIONS.md](../DECISIONS.md)) answer both, and F now grades B
everywhere: no experiment backing, plus social's inconclusive agreement.

The configs' holdout ended on 2025-12-29, a week past the data's last
date. Both engines accepted it and held out 12 weeks. Check a holdout's
end against the data's last date before fitting.

Details: [datasets/business_f.md](../datasets/business_f.md).

## A default sample needs its models to answer the same question

*2026-12-19, v0.12.* Switching the default sample from business C to F was
measured first on a copy with only the default folder changed. F's hb
export then covered 144 weeks and PyMC-Marketing's 156, so the README's
first budget question came back "not comparable": their current spend
differed (TV 18.5M against 20.4M). The switch waited for the exporters to
cover the whole analysis period with a holdout. Before making a sample the
default, ask it the questions the README quotes and check the answers are
the ones quoted.

The same trial showed 170 failing tests in 14 files, most of which used
the default folder as business C's data. They now name business C
(`models.BUSINESS_C_DIR`), so a later change of default moves only the
tests about the default.

## A third model regrades the first two

*2026-12-23, v0.12.2.* Grades compare the models, so Meridian joining
business F moved search from B to C in hb and PyMC-Marketing as well,
though neither fit changed. Two things follow. `report_2026-12-19.json`
named the shared `grades.json`, which now grades three models, so the
report refused it; it has its own grades now
(`data/business_f/grades_2026-12-19/`), graded again from the same two
exports and equal to the old ones except for `graded_at`. And tests of
rules approved on the pair (the four questions, prior sensitivity, the
report's wording) read that pair, while `tests/test_business_f.py`,
`test_default_sample.py` and `test_grades_questions.py` hold the grades of
all three. Changing the expectations to whatever the new grades say would
have lost the check that the rules leave the old grades alone.

Meridian's export also brought a derivation note (its file is
`weekly.csv` plus a `population` column), which named the source from the
repository's root, `data/business_f/weekly.csv`. That is found in the
repository and in the installed package, but not in a copy of the sample
folder elsewhere, so grading the copy stopped ("meridian_fit was fitted on
meridian_weekly.csv"). `test_grading_registry.py` grades such a copy and
caught it. The note now says `../weekly.csv`.

## A model's name is part of its grading seed

CI found four more tests that assumed business C after the switch: a
doctor test that expected "4 models load", a design test that built its
panel from business C while the server loaded F, a health test that asked
for `model='hb'` (F's models are `hb_fit` and `pymc_fit`; the subprocess's
error was `Unknown model 'hb'`, not a heavy import), and a packaging test
whose allowed set knew only business C's folder.

I kept F's names rather than renaming them to C's `hb` and `pymc`. No
README, guide or tool example calls either name on the default sample
(`docs/tools.md`'s `"pymc"` is sample A's output), businesses D and E use
`hb_fit` and `pymc_fit` too, and the grading bootstrap seed contains the
model name (`f"{BOOTSTRAP_SEED}:{m}:{ch}"`, for example `0:hb_fit:olv`).
A rename would change the seeds behind F's contraction grades, a seed
change, not a relabelling.

A test about the default sample now reads its names and count from its
`models.json`, and a test that uses another sample's data sets
`MMM_DATA_DIR` to it.

## A shared prior isn't a shared cause until a refit says so

0.12.0 said business F's online video is low in both models because both
configs give it the same short-carryover prior. I wrote that from the
configs, without a refit. The diagnosis
([business_f.md](../datasets/business_f.md#why-online-video-is-low-corrected-2026-12-21))
showed that the data had moved both models' carryover to 0.29, close to the
true 0.35. Centring the carryover prior on the truth closed under a tenth of
the gap, and centring the ROI prior on it closed none. Before naming a prior
as the cause of a bias: compare the fitted value with the prior and with the
truth, then refit once with the prior centred on the truth. Diagnostic only,
never shipped.
