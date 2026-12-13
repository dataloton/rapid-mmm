"""The second planted check: search confounded with hidden demand (v0.11
plan, phase 2). It runs on hb (pytest -m hb) and PyMC-Marketing
(pytest -m pymc_fit).

Fixed 2026-12-11, before any fit on this scenario, and not tuned to results:

- Data: scripts/generate_hb_data.simulate with seed 15 (new, unused by any
  other check), 4 geos, 104 weeks, noise_sd 0.25, no synergy, the default
  8-week holdout, and the hidden demand driver on: per geo,
  d[t] = 0.8 * d[t-1] + e[t], stationary sd 0.06 of the base level, drawn
  from its own stream. It is added to the revenue level, and search spend is
  multiplied by max(1 + 2.5 * d, 0.05). Demand is never a column: only
  revenue and search spend carry it. Seed 14's scenario is untouched.
- Expected before any fit, from a regression stand-in with the true curve
  shapes (not an engine): a data-only fit overstates search, its
  coefficient about 1.9x the truth in north (1.9-3.1x across geos).
- The test: search in north, a cut from the week at index 40 for 6 weeks,
  measured over 9, weekly delta_x = -0.5 x north's mean search spend over
  those 6 weeks (as in seed 14's check). Measured lift: the simulator's own
  noise-free lift for that test on the actual (demand-driven) spend; demand
  doesn't change what a spend change does. sigma 2% of it.
- hb: the simulator's own config (creatives as written), no interactions.
  PyMC-Marketing: as in seed 14's check (channel totals; geometric adstock
  l_max 4, logistic, yearly seasonality 2, price_index, default priors).
- Sampling, both engines: 4 chains, 500 draws, 500 tuning, seed 1, and
  target_accept 0.95, each engine's product default (DECISIONS.md,
  "Planted checks sample at each engine's product default", decided before
  any fit on this scenario).
- Miss = |posterior median of the fit's prediction of the test - measured
  lift| / sigma, the same prediction for both arms.
- Criteria, the same three as seed 14's:
  1. With the experiment, the miss is at most 1.
  2. Without it, the miss is more than 1. If not, it is recorded as "not
     shown: data-only fit already finds this test (miss X sigma)", never
     as a pass.
  3. Neither arm's fit fails the shared convergence standard (R-hat <= 1.01
     pass, <= 1.05 review; divergences 0 pass, <= 1% review). R-hat
     follows one rule in both engines (health_rules.rhat_summary, since
     2026-12-11): elements constant across draws are left out and
     listed, and a NaN on a varying one fails. The hb runs on record
     used hb's earlier rule, which skipped non-finite values. With 4
     chains none arose, so their R-hat is the same under either rule.
- Reported, not judged: the direction and size of the data-only error
  ((median without - measured) / measured; above 0 overstates the cut's
  effect), each arm's 90% interval, the R-hat elements left out, and
  diagnose_data's confounding flags for search.
- Each run's fits and sampler statistics are saved under the git-ignored
  results/planted/seed15/<engine>/<UTC time>/.

Runs on record:

- hb, 2026-12-11, target_accept 0.95: met all three criteria. Measured
  -35,508 (sigma 710). Without the experiment: median -83,071, miss 66.98
  sigma, so the data-only fit overstates the cut's effect by 134%;
  REVIEW (1 divergence of 2,000, max R-hat 1.009 on geo_z). With it:
  median -35,537, miss 0.04 sigma, 90% -36,719 to -34,323; PASS (no
  divergences, max R-hat 1.007, min bulk ESS 621).
- PyMC-Marketing, 2026-12-11, target_accept 0.95: met all three criteria.
  Without the experiment: median -106,574, miss 100.07 sigma, so the
  data-only fit overstates the cut's effect by 200%; REVIEW (4 divergences
  of 2,000, max R-hat 1.013 on saturation_beta). With it: median -35,545,
  miss 0.05 sigma, 90% -36,753 to -34,443; REVIEW (4 divergences, max
  R-hat 1.008 on saturation_beta). No R-hat element left out or undefined.
"""

from __future__ import annotations

import csv
import datetime
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

np = pytest.importorskip("numpy")

import generate_hb_data as gen  # noqa: E402

SEED, N_GEOS, NOISE = 15, 4, 0.25
DEMAND = {"rho": 0.8, "sd": 0.06, "search_response": 2.5}
GEO, T0, WEEKS, MEASURED, CUT = "north", 40, 6, 9, 0.5
SIGMA_SHARE = 0.02
# Both engines at their product default target_accept (0.95).
SAMPLING = {"chains": 4, "draws": 500, "tune": 500, "target_accept": 0.95, "seed": 1}


def _dataset():
    return gen.simulate(SEED, n_geos=N_GEOS, synergy=0.0, noise_sd=NOISE, demand=DEMAND)


def _true_lift(ds: dict, dx: float) -> float:
    """The simulator's lift for the planted test, on the data's spend."""
    inn = ds["internal"]
    g = gen.GEO_NAMES.index(GEO)
    actual = np.array([r["search_spend"] for r in ds["rows"] if r["region"] == GEO])
    cf = actual.copy()
    cf[T0:T0 + WEEKS] -= dx
    scale = actual.mean()

    def sat(x):
        return gen.logistic(gen.adstock(x[None, :], inn["alpha"]["search"]) / scale,
                            inn["lam"]["search"])[0]

    w = slice(T0, T0 + MEASURED)
    return float(inn["size"][g] * inn["beta_g"]["search"][g] * (sat(actual) - sat(cf))[w].sum())


def _test(ds: dict) -> dict:
    actual = np.array([r["search_spend"] for r in ds["rows"] if r["region"] == GEO])
    dx = -CUT * float(actual[T0:T0 + WEEKS].mean())
    lift = _true_lift(ds, dx)
    return {"channel": "search", "start_date": ds["dates"][T0], "weeks": WEEKS,
            "measured_weeks": MEASURED, "delta_x": {GEO: dx}, "lift": lift,
            "sigma": SIGMA_SHARE * abs(lift), "experiment": "planted-confounded"}


def _keep(engine: str) -> Path:
    p = (ROOT / "results" / "planted" / "seed15" / engine
         / datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _report(engine: str, test: dict, arms: dict, keep: Path) -> None:
    lift, sigma = test["lift"], test["sigma"]
    for a in arms.values():
        a["miss"] = abs(a["median"] - lift) / sigma
    arms["off"]["data_only_error"] = (arms["off"]["median"] - lift) / lift
    (keep / "summary.json").write_text(json.dumps(
        {"engine": engine, "measured": lift, "sigma": sigma, "sampling": SAMPLING,
         "arms": arms}, indent=2, default=str) + "\n", encoding="utf-8")
    print(f"\n{engine}: saved to {keep}; measured {lift:.1f}, sigma {sigma:.1f}")
    for name, a in arms.items():
        print(f"{engine} {name}: median {a['median']:.1f}, miss {a['miss']:.2f} sigma, "
              f"90% {a['ci90'][0]:.1f} to {a['ci90'][1]:.1f}; {a['status']}")
    print(f"{engine}: data-only error {arms['off']['data_only_error']:+.1%} of the measured lift")


def _judge(test: dict, arms: dict) -> None:
    assert arms["off"]["status"] != "FAIL" and arms["on"]["status"] != "FAIL", \
        {k: (v["status"], v.get("health")) for k, v in arms.items()}
    assert arms["on"]["miss"] <= 1
    assert arms["off"]["miss"] > 1, (f"not shown: data-only fit already finds this test "
                                     f"(miss {arms['off']['miss']:.2f} sigma)")


def _ci(draws) -> tuple[float, float]:
    lo, hi = np.percentile(draws, [5, 95])
    return float(lo), float(hi)


@pytest.mark.hb
def test_hb_confounded(tmp_path):
    if importlib.util.find_spec("pymc") is None:  # pragma: no cover
        pytest.skip("needs PyMC (pip install -e '.[hb]')")
    from rapid_mmm import hb_export
    from rapid_mmm.health_rules import sampler_checks

    ds = _dataset()
    test = _test(ds)
    cfg = gen.write_dataset(ds, tmp_path / "data", sampling=SAMPLING, interactions=())
    keep, arms = _keep("hb"), {}
    for arm, extra in (("off", {}), ("on", {"experiment_calibration": [test]})):
        model = hb_export.fit({**cfg, **extra}, tmp_path / arm, tmp_path / "data")
        shutil.copytree(model, keep / arm)
        data, post, meta, _ = hb_export.load_saved(model)
        data["experiment_calibration"] = [test]
        data["experiments"] = hb_export.experiment_arrays([test], data)
        n = len(next(iter(post.values())))
        draws = np.asarray(hb_export.predict_experiments(data, post, range(n))[0])
        d = meta["diagnostics"]
        order = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
        status = max((c["status"] for c in sampler_checks(d)), key=order.get, default="PASS")
        arms[arm] = {"median": float(np.median(draws)), "ci90": _ci(draws), "status": status,
                     "health": {k: d.get(k) for k in ("max_r_hat", "max_r_hat_parameter",
                                                      "divergences", "draws", "min_ess_bulk")}}
    shutil.copytree(tmp_path / "data", keep / "data")   # so the saved fits load
    _report("hb", test, arms, keep)
    _judge(test, arms)


@pytest.mark.pymc_fit
def test_pymc_confounded(tmp_path):
    if importlib.util.find_spec("pymc_marketing") is None:  # pragma: no cover
        pytest.skip("needs PyMC-Marketing (pip install -e '.[pymc]')")
    import pymc as pm

    from rapid_mmm import pymc_export
    from rapid_mmm.health_rules import sampler_checks

    ds = _dataset()
    test = _test(ds)
    by_channel: dict[str, list[str]] = {}
    for col, (channel, _) in ds["columns"].items():
        by_channel.setdefault(channel, []).append(col)
    with (tmp_path / "weekly.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["week", "region", "price_index", "revenue",
                    *[f"{c}_spend" for c in by_channel]])
        for r in ds["rows"]:
            w.writerow([r["week"], r["region"], r["price_index"], r["revenue"],
                        *[sum(float(r[c]) for c in cols) for cols in by_channel.values()]])
    cfg = {"csv_path": str(tmp_path / "weekly.csv"), "date_column": "week",
           "geo_column": "region", "target_column": "revenue",
           "channel_columns": {f"{c}_spend": c for c in by_channel},
           "control_columns": ["price_index"],
           "model_spec": {"adstock": "geometric", "l_max": gen.L_MAX, "saturation": "logistic",
                          "yearly_seasonality": 2},
           "holdout": ds["holdout"], "sampling": SAMPLING, "experiments": False}
    keep, arms = _keep("pymc"), {}
    for arm, extra in (("off", {}), ("on", {"experiment_calibration": [test]})):
        mmm = pymc_export.fit({**cfg, **extra})
        mmm.idata.to_netcdf(str(keep / f"{arm}.nc"))
        names = pymc_export.add_experiment_likelihoods(mmm, [test], observe=False, prefix="check")
        pred = pm.compute_deterministics(mmm.idata["posterior"].to_dataset(), var_names=names,
                                         model=mmm.model, progressbar=False)
        draws = np.asarray(pred[names[0]]).ravel()
        ss = mmm.idata["sample_stats"].to_dataset()
        h = {**pymc_export.rhat_summary(mmm), "divergences": int(ss["diverging"].sum()),
             "draws": int(ss["diverging"].size)}
        order = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
        status = max((c["status"] for c in sampler_checks(h)), key=order.get)
        arms[arm] = {"median": float(np.median(draws)), "ci90": _ci(draws), "status": status,
                     "health": h}
    _report("pymc", test, arms, keep)
    _judge(test, arms)
