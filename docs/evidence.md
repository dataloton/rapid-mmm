# Evidence beside the models

The no-media benchmark and multi-touch attribution: what they are, how
to produce them, and how they are kept out of the models' verdicts. The
tools that read them are in [tools.md](tools.md). Back to the
[README](../README.md).

## How the pieces fit

Four kinds of evidence answer different questions, and the tools keep them
apart:

| Piece | What it is | What it's for |
| --- | --- | --- |
| **MMMs** (Meridian, PyMC-Marketing, Robyn) | Models of the outcome from media, controls and seasonality | The decision engines: ROI, scenarios, budget plans. Only MMMs enter `compare_models`' verdicts, ranking and optimiser |
| **No-media benchmark** (`rapid-mmm-benchmark-arima`) | An ARIMAX forecast using the same controls but no media | A floor: an MMM should predict held-out weeks better than it, or its media effects aren't helping |
| **MTA** (`rapid-mmm-import-mta`) | Credit for digital conversions by path | A cross-check on digital channels' ROI: correlational, over-credits lower-funnel channels, blind to offline media |
| **Experiments** (lift tests) | Randomised or geo tests | Ground truth: they calibrate the MMMs, and settle where the MMMs disagree |

So: use the MMMs to decide, check they beat the benchmark before trusting
them, read MTA as a hint about digital channels (it will usually rate search
higher and social lower than the MMMs do), and run an experiment where the
evidence conflicts.

## No-media benchmark (ARIMA)

```powershell
rapid-mmm-benchmark-arima --config my_fit_config.json --out exports/arima
```

It needs the `[arima]` extra, which `rapid-mmm[standard]` includes from
0.12.4. In any other install, `rapid-mmm doctor` gives the command that adds
it. Its currency is the config's, as for a fit; add `--currency USD` when the
config names none. Its outcome is read from the column's name, also
[as for a fit](engines.md#the-outcome-money-or-a-count).

It reads the same fit config as the MMMs (any of the three engines' configs
works: it uses `csv_path`, `date_column`, `target_column`, `geo_column`,
`control_columns` and `holdout`), sums geos to one national series, and
fits on the weeks before the holdout, which must be one date range ending on
the last date. With no holdout in the config it holds out the last 13 weeks,
or the last 8 when the file has under 117, and says which. It can then only
be compared with a model that held out the same weeks:

- **Primary: ARIMAX** with the config's controls as exogenous regressors and
  no media. The gap between it and an MMM is what media adds.
- **Secondary: pure ARIMA** on the outcome alone, for context.
- **Order:** d (0 or 1) by a KPSS stationarity test, since AIC can't compare
  models with different differencing; then p and q in 0..2 by AIC; with at
  least two full years of training weeks, a seasonal AR/MA term at lag 52 by
  AIC, otherwise non-seasonal with a note. Failed fits are skipped and
  counted (`n_failed`).
- **Forecast** of the holdout weeks with a 90% interval. Like the MMMs, the
  ARIMAX uses the held-out weeks' actual control values.
- **Every week before the holdout counts,** also one that a model leaves out of
  its own fit (`exclude_geo_weeks`), since the regions are summed to one series.
  Without it the comparison could come out differently, so the tools and the
  dashboard say how many weeks the forecast kept, and in which regions (or in how
  many, above five; [issue 145](https://github.com/dataloton/rapid-mmm/issues/145)).

It writes `model_info.json` (`"kind": "benchmark"`, both orders, AIC, train
and test fit, the holdout window) and `holdout_forecast.csv` (`date, actual,
forecast, lower, upper`, and `*_arima` columns for the secondary line). Add
the folder to `models.json`, or name it as `"benchmark"` in the
[report's run file](commands.md#report). A real run on the test data in
[`tests/fit_data.py`](../tests/fit_data.py) (52 weeks, 8 held out, a price
control), about 15 seconds:

```
primary: ARIMAX(0, 1, 0) on price_index, no media (AIC 894.2); holdout MAPE 4.8%, R² -0.39
secondary: ARIMA(0, 1, 0), outcome only (AIC 940.5); holdout MAPE 9.9%, R² -3.32
Wrote benchmark to exports/arima
```

The price control halves the error of the outcome-only forecast, which is
why the primary benchmark keeps the controls: an MMM should be judged on
what its media adds beyond them. `pytest -m arima` runs this fit;
statsmodels is needed only here, never by the server.

## Multi-touch attribution (MTA)

```powershell
rapid-mmm-import-mta --paths paths.csv --spend spend.csv --mapping mapping.json --out exports/mta --period 2026-01-01/2026-06-30 --currency USD
rapid-mmm-import-mta --attributed attributed.csv --mapping mapping.json --out exports/mta
```

Standard library only. Two inputs:

- **Raw paths:** `path, conversions, revenue[, non_conversions]`, one row
  per distinct path, channels separated by `>` (`meta>google_ads`), plus a
  required `--spend` file (`channel, spend`). Attribution is computed by four
  methods:
  - **last click:** each conversion to the path's last channel;
  - **linear:** split equally over the path's touchpoints;
  - **Markov:** a first-order chain over start, channels, conversion and
    null; a channel's removal effect is 1 − P(conversion without it) /
    P(conversion), and conversions and revenue are shared in proportion;
  - **Shapley:** the coalition value v(S) is the conversion rate (or revenue
    per journey) of the journeys that use only channels in S, so journeys
    that didn't convert count. Values are exact over every coalition (up to
    12 channels; map channels into fewer groups beyond that) and sum to the
    overall rate; multiplied by the number of journeys they share out the
    total conversions. A channel whose value is negative (journeys with it
    convert worse than those without) gets no credit, with a warning.

  Without `non_conversions` every journey converts, so neither method can
  work as intended, and both say so in their names wherever their numbers
  appear:
  - Markov removal effects are inflated: `markov (no non-converting paths —
    inflated)`.
  - Every conversion rate would be 1, so Shapley falls back to v(S) =
    conversions of the paths whose channels all lie in S:
    `Shapley (path-level, equivalent to deduplicated linear)`. That game is
    a sum of one unanimity game per path (a path's conversions count for
    exactly the coalitions that contain all its channels), and a unanimity
    game's Shapley value splits it equally among its members. So each path's
    conversions are split equally over its distinct channels, which is
    linear attribution with repeat touches removed (`A>A>B` gives A and B
    half each, where linear gives A two thirds). It adds nothing beyond
    linear, and the name says so.
- **Pre-attributed:** `channel, model, attributed_conversions,
  attributed_revenue, spend` from an analytics tool; `model` is the method.

`--mapping` maps MTA channels to MMM channels, many to one, with `null` (or
leaving a channel out) for "not in the MMMs", which are listed in a warning:

```json
{ "google_ads": "search", "bing_ads": "search", "meta": "social", "tiktok": "social", "email": null }
```

It writes `model_info.json` (`"kind": "mta"`) and `attribution.csv` (one
row per MMM channel and method). The sample in `data/mta_sample/` was
imported this way from the synthetic
[`data/mta_paths_sample.csv`](../data/mta_paths_sample.csv) (60,000 journeys,
3,824 conversions), which the generator script writes.
