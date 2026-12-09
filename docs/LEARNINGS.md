# Learnings

One line per lesson: date, version, the rule, and a link to the
explanation in [`learnings/`](learnings/). Check here before debugging an
error or making a design decision. Add an entry in the same commit as the
fix, workaround, root cause or decision. If an entry turns out wrong,
don't delete it: strike it through, add *Superseded YYYY-MM-DD by* and a
link to the entry that replaces it.

## Engines

- 2026-12-06 · v0.3–v0.6 · Probe the installed library's API first; check every export against the library's own ROI and mROI. [→](learnings/engines.md#check-the-installed-api-and-match-the-librarys-own-numbers)
- 2026-12-06 · v0.3 · The server imports no numpy or modelling library; exporters import numpy inside functions. [→](learnings/engines.md#the-server-stays-light)
- 2026-12-05 · v0.2 · Meridian export: `incremental_outcome(use_posterior=True, …)` matches `Analyzer.roi()` exactly; export before `save_meridian`, fall back to `save_mmm`. [→](learnings/engines.md#meridian-export)
- 2026-12-06 · v0.4 · PyMC-Marketing: the holdout is the final weeks; score on a fit without them, export from a fit on every week. [→](learnings/engines.md#pymc-marketing)
- 2026-12-06 · v0.6 · Robyn 3.12.1: `quiet = FALSE` in `robyn_run`, fall back to 3 Pareto fronts, pass every window date, `mean_response_total` is weekly. [→](learnings/engines.md#robyn-quirks-3121)
- 2026-12-06 · v0.6 · Robyn's draws are model-selection spread: report a range and "k of N models", never a credible interval. [→](learnings/engines.md#robyn-has-no-posterior)
- 2026-12-06 · v0.6 · Limit PCHIP slopes so concave points stay concave; flag non-concave curves instead of smoothing them. [→](learnings/engines.md#smooth-curves-must-stay-concave)
- 2026-12-06 · v0.7 · Meridian's exported holdout matches its own `predictive_accuracy` within 10%, not exactly; say so. [→](learnings/engines.md#meridian-holdout-predictions)
- 2026-12-06 · v0.7 · An under-trained Robyn fit (300 × 2) loses to the benchmark; suspect the fit before the data. [→](learnings/engines.md#an-under-trained-robyn-fit-loses-to-the-benchmark)
- 2026-12-06 · v0.8 · Compute changes item by item so an unchanged budget gives exactly zero (Python and `mmm.js`). [→](learnings/engines.md#an-unchanged-budget-must-give-exactly-zero)
- 2026-12-06 · v0.8 · hb on simulated data: 2% noise is a best case, sample B is 19%; synergy units differ slightly from the generator; align geo order. [→](learnings/engines.md#hb-on-simulated-data)
- 2026-12-06 · v0.8 · Sample B: `target_accept` 0.95 cut divergences from 64 to 19; health stays REVIEW. [→](learnings/engines.md#hb-on-simulated-data)
- 2026-12-08 · v0.9 · Sample A is made-up exports with no weekly data, so calibration demos run on sample business C. [→](learnings/engines.md#sample-business-a-cant-be-recalibrated)
- 2026-12-08 · v0.9 · ROI is switch-off ROI for every engine (synergy included); compare uses each model as loaded. Changes the v0.4 curves-only compare decision. [→](learnings/engines.md#roi-means-switch-off-roi-for-every-engine)
- 2026-12-08 · v0.9 · Contributions stay own effect plus a synergy line (add to 100%); never sum switch-off outcomes. [→](learnings/engines.md#contributions-stay-additive-switch-off-outcomes-are-never-summed)
- 2026-12-08 · v0.9 · Meridian with a national control needs `knots` below n_time (10 on business C). [→](learnings/engines.md#meridian-with-national-controls-needs-fewer-knots)

## Experiments

- 2026-12-08 · v0.9 · Registry and run history keep one JSON file per record so runs from different machines never conflict in git; revisions stay inside the file. [→](learnings/experiments.md#one-file-per-record)
- 2026-12-08 · v0.9 · Calibrate with `sqrt(se² + tau²)`: the method's se plus the placebo check's structural spread. [→](learnings/experiments.md#a-calibration-is-only-as-precise-as-the-test-design)
- 2026-12-08 · v0.9 · Split a pooled geo lift by spend change with sigmas whose variances sum to the test's: no extra information. [→](learnings/experiments.md#splitting-a-pooled-lift-across-geos)
- 2026-12-08 · v0.9 · Placebo-in-time's Algorithm 1 centres each simulated posterior on the latent error, without sampling noise; both variants are checked against real null tests. [→](learnings/experiments.md#the-papers-algorithm-1-centres-posteriors-on-the-latent-error)
- 2026-12-08 · v0.9 · Match geos greedily, then swap partners, then re-randomise until balanced; with few geos report poor balance rather than hide it. [→](learnings/experiments.md#matching-geos-greedy-then-swaps-then-re-randomisation)
- 2026-12-08 · v0.9 · PyFixest 0.70.1: CRV3 by geo, not `wildboottest()` (a missing extra); its TWFE equals the built-in DiD exactly. [→](learnings/experiments.md#pyfixest-crv3-not-the-wild-bootstrap)
- 2026-12-08 · v0.9 · CausalPy 0.9: the effect is `post_impact` (chain, draw, obs_ind, treated_units); several treated units can share donors. [→](learnings/experiments.md#causalpy-09-where-the-effect-lives)
- 2026-12-08 · v0.9 · Every fit pulls matching registry tests into its own `calibration` list and stamps `calibration_experiments` in model_info; `"experiments": false` turns it off. [→](learnings/experiments.md#calibration-from-the-registry-is-automatic)
- 2026-12-08 · v0.9 · PyMC-Marketing 1.5's ROAS calibration is a period-average Normal (a floor, not a ceiling); use go-dark ROAS, geo rows at sigma·sqrt(k). [→](learnings/experiments.md#pymc-marketings-roas-calibration-is-a-period-average)
- 2026-12-08 · v0.9 · A 2x2 contrast is gamma·Δs_a·Δs_b in hb, so factorial results calibrate hb's synergy; engines without synergy skip them with a note. [→](learnings/experiments.md#a-factorial-test-calibrates-hbs-synergy-directly)
- 2026-12-08 · v0.9 · The loop compares three arms (before, data only, calibrated) so the test weeks' data and the calibration aren't confused. [→](learnings/experiments.md#the-loop-demo-has-three-arms-not-two)

## Holdout & leakage

- 2026-12-06 · v0.8 · Scale and normalise with training weeks only; hb leaked about 0.4% through its outcome scale. [→](learnings/holdout-leakage.md#the-hb-engine-leaked-through-its-outcome-scale)
- 2026-12-06 · v0.8 · ARIMA and PyMC-Marketing are clean; Robyn and Meridian leak inside the engine. [→](learnings/holdout-leakage.md#audit-of-the-other-engines)
- 2026-12-06 · v0.8 · Label leaky holdouts wherever their figures appear; Robyn reports only its test half; strict xfails watch for a fix. [→](learnings/holdout-leakage.md#labelling-the-leaks-we-cant-fix)
- 2026-12-06 · v0.8 · Check a perturbation test fails with the leak put back, mutating through a statistic. [→](learnings/holdout-leakage.md#a-perturbation-test-must-be-able-to-fail)

## Reproducibility

- 2026-12-06 · v0.8 · PyMC is bit-identical on one core only; exact-match tests use `cores=1`. [→](learnings/reproducibility.md#pymc-hb)
- 2026-12-06 · v0.8 · Local and Colab fits of one seed differ (median 5% of interval width); read coverage totals, not single calls. [→](learnings/reproducibility.md#across-environments-local-against-colab)
- 2026-12-06 · v0.8 · Pin `OMP_NUM_THREADS=1` and `OPENBLAS_NUM_THREADS=1` for studies, and check one seed reruns exactly. [→](learnings/reproducibility.md#pin-threads-next-time)
- 2026-12-06 · v0.8 · Seed every posterior-predictive draw (PyMC-Marketing's holdout was unseeded). [→](learnings/reproducibility.md#pymc-marketing)
- 2026-12-06 · v0.8 · Robyn is deterministic for a seed; Meridian isn't on CPU (`set_random_seed` is a no-op in JAX), so its checks build the model without sampling. [→](learnings/reproducibility.md#meridian)

## Testing

- 2026-12-06 · v0.8 · Fix seeds and pass criteria before any fit; never change them after seeing results without saying so. [→](learnings/testing.md#fix-seeds-and-pass-criteria-before-any-fit)
- 2026-12-06 · v0.8 · One 90% interval misses one time in ten; judge calibration by the coverage study. [→](learnings/testing.md#a-single-90-interval-misses-one-time-in-ten)
- 2026-12-06 · v0.6–v0.8 · Make a new test fail once before trusting it. [→](learnings/testing.md#a-test-must-be-able-to-fail)
- 2026-12-06 · v0.7 · `robyn`, `arima` and `hb` tests run only with `-m`; `meridian` and `pymc` skip without their library. [→](learnings/testing.md#slow-real-fits-are-opt-in)
- 2026-12-06 · v0.7 · Normalise line endings before comparing files (CRLF checkout). [→](learnings/testing.md#compare-text-with-line-endings-normalised)
- 2026-12-06 · v0.2–v0.7 · Put a claim in the docs only after a test or real fit shows it. [→](learnings/testing.md#a-claim-goes-in-the-docs-only-after-a-test-or-a-real-fit-shows-it)
- 2026-12-05 · v0.2 · Compute synthetic mROI from the point curve, or point and draws disagree. [→](learnings/testing.md#synthetic-mroi-comes-from-the-point-curve)
- 2026-12-08 · v0.9 · Compute truth the way exporters compute ROI (switch-off, same weeks and geos), with a test. [→](learnings/testing.md#truth-must-be-computed-the-way-the-exporters-compute-roi)
- 2026-12-08 · v0.9 · Never derive a published interval by hand; take it from tool output (estimated synergy varies per draw). [→](learnings/testing.md#never-derive-a-published-interval-by-hand)
- 2026-12-08 · v0.9 · After a definition change, check each failing test against an independent calculation; keep thresholds. [→](learnings/testing.md#failing-tests-after-a-definition-change)
- 2026-12-06 · v0.4 · Changing sample data to fit a rule is a data change; say so. [→](learnings/testing.md#changing-the-sample-data-to-fit-a-rule-is-a-data-change)

## Dashboard

- 2026-12-06 · v0.5 · Every number comes from the tools' code; the JS planner has a Node parity test to 1e-9. [→](learnings/dashboard.md#one-source-of-numbers)
- 2026-12-06 · v0.5 · Escape every `<` in embedded JSON as `\u003c`; render the template in one pass. [→](learnings/dashboard.md#embedding-json-in-html)
- 2026-12-06 · v0.7 · Round half up the same way in Python and JS. [→](learnings/dashboard.md#round-the-same-way-in-python-and-javascript)
- 2026-12-06 · v0.7–v0.8 · Relabel model and channel names in every new text field. [→](learnings/dashboard.md#relabel-every-new-text-field)
- 2026-12-06 · v0.6.1 · Tight limits make mean and cautious plans coincide; open on "No limit" when they differ. [→](learnings/dashboard.md#tight-limits-make-plans-coincide)
- 2026-12-06 · v0.4–v0.6.1 · With a fixed budget, merge knock-on conflicts into one sentence. [→](learnings/dashboard.md#knock-on-conflicts-are-one-conflict)
- 2026-12-06 · v0.8 · Reload with a fresh query (`?v=2`) when checking a rebuilt page. [→](learnings/dashboard.md#the-page-is-cached)

## Tooling

- 2026-12-05 · v0.1 · MCP SDK 2.x: `MCPServer`, pin `mcp>=2.3,<3`, schemas in `input_schema`. [→](learnings/tooling.md#mcp-sdk-2x)
- 2026-12-05 · v0.1–v0.2 · Commit with the account's noreply email and no Claude attribution; the contributor list updates hours later. [→](learnings/tooling.md#git-identity-and-attribution)
- ~~2026-12-06 · v0.3 · Meridian needs AVX2, so its real fits run on Colab.~~ *Superseded 2026-12-06 by* the next line: the v0.7 and v0.8 test runs weren't on Colab.
- 2026-12-06 · v0.3–v0.8 · Meridian needs AVX2: run its real fits off this laptop (Colab for v0.3, a Linux env with Meridian 2.2.2 for `-m meridian`). [→](learnings/tooling.md#meridian-runs-off-this-laptop)
- 2026-12-05 · v0.2 · Write committed CSVs with `lineterminator="\n"`. [→](learnings/tooling.md#committed-csvs-use-n)
- 2026-12-05 · v0.2 · `git format-patch` from a shallow clone applies with `git am` on the full repo. [→](learnings/tooling.md#patches-from-a-shallow-clone)
- 2026-12-06 · v0.3 · CI actions moved to Node 24 versions, probably for the Node 20 deprecation (not confirmed). [→](learnings/tooling.md#ci-actions-on-node-24)
- 2026-12-06 · v0.2–v0.5 · Verify GitHub state with `git ls-remote` or the API, and Pages in a real browser; cached pages can be hours stale. [→](learnings/tooling.md#verify-github-state-from-git-not-web-pages)
- 2026-12-06 · v0.8 · `gh` isn't on PATH: call `C:\Program Files\GitHub CLI\gh.exe`. [→](learnings/tooling.md#github-cli-isnt-on-path)
- 2026-12-06 · v0.8 · Windows: main guard for multi-core scripts, no `\n` in heredocs, binary I/O for patches, edit JSON configs as text. [→](learnings/tooling.md#windows)
- 2026-12-06 · v0.8 · PyMC runs without a C compiler here, slowly; at most two fits at once on 8 GB, one fit per process. [→](learnings/tooling.md#memory-at-most-two-fits-at-once)
- 2026-12-06 · v0.8 · Coverage study: environment, speed (local about 6× faster than Colab's free CPU) and history. [→](learnings/tooling.md#history-of-the-coverage-study)
- 2026-12-07 · v0.8 · GitHub shrinks Mermaid to the column width and wraps labels at 200 px: use `flowchart TB` with `wrappingWidth` 400, and preview in GitHub's own viewer. [→](learnings/tooling.md#mermaid-diagrams-on-github-top-to-bottom-wider-wrapping)
- 2026-12-06 · v0.8 · A new `.claude/settings.json` hook works from the next session; read hook fields from the installed version. [→](learnings/tooling.md#claude-code-hooks-need-a-new-session)
- 2026-12-08 · v0.9 · CausalPy 0.9.0 needs PyMC < 6, so it has its own `.venv-causalpy` and runs in a separate process; PyFixest fits in `.venv-pymc`. [→](learnings/tooling.md#causalpy-needs-its-own-environment)
- 2026-12-08 · v0.9 · JAX needs AVX2, so NumPyro cannot run here: test its fallback locally, time it on Linux. [→](learnings/tooling.md#no-jax-here-so-no-numpyro)
- 2026-12-08 · v0.9 · Rename a package with a shim whose meta-path finder aliases old submodules; reinstall the editable package in every environment. [→](learnings/tooling.md#renaming-a-package-without-breaking-old-imports)
- 2026-12-08 · v0.9 · Warm up before timing a fit (the first PyMC fit took 90 s, the next 25 s), then repeat 3 times and report median and min–max with the machine. [→](learnings/tooling.md#warm-up-before-timing-a-fit)
- 2026-12-08 · v0.9 · NumPyro is probed in a child process and falls back to PyMC with a note; fit commands pin threads before numpy loads. [→](learnings/tooling.md#numpyro-is-optional-and-falls-back)
- 2026-12-08 · v0.9 · NumPyro needs one JAX host device per chain, set before JAX loads, or chains run in series. [→](learnings/tooling.md#numpyro-needs-one-host-device-per-chain)
