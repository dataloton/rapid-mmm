"""The planted check that PyMC-Marketing's in-model experiment is wired
(v0.11 plan, phase 2; pytest -m pymc_fit; needs PyMC-Marketing). It
matches hb's (tests/test_hb_experiment_fit.py).

Fixed 2026-12-11, before any fit, and not tuned to the results:

- Data: hb's planted dataset, unchanged: scripts/generate_hb_data.simulate
  with seed 14, 4 geos, 104 weeks, noise_sd 0.25, no synergy; the
  simulator's default 8-week holdout. PyMC-Marketing has no creatives, so
  its CSV carries each channel's total (tv and social summed over their
  creatives; search, the tested channel, as simulated). So its fit of the
  untested channels differs from hb's; the tested channel (search) and its
  truth are identical.
- The test: hb's, unchanged: search in north, a cut from the week at index
  40 for 6 weeks, measured over 9, weekly delta_x = -0.5 x north's mean
  search spend over those 6 weeks. Measured lift: the simulator's own
  noise-free lift for that test (never PyMC-Marketing's code); sigma 2% of
  it. The measured weeks end well before the holdout.
- Model: geometric adstock with l_max 4 (the simulator's), logistic
  saturation, yearly seasonality of order 2, price_index as the control,
  PyMC-Marketing's default priors otherwise.
- Sampling, the same for both fits: 4 chains, 500 draws, 500 tuning,
  seed 1, and target_accept as in the run list below.
- The prediction, both arms: each exported fit's prediction of the same
  test, from the same graph (add_experiment_likelihoods; observe=False adds
  no term to the model), over its posterior draws.
- Miss = |posterior median of the prediction - measured lift| / sigma.
- Pass: with the experiment, the miss is at most 1. Must fail: without it,
  the miss is more than 1.
- Convergence: each arm's exported fit is judged on the shared standard
  (health_rules: R-hat <= 1.01 pass, <= 1.05 review; divergences 0 pass,
  <= 1% review); a FAIL in either arm fails the check, since a fit that
  fails the standard isn't judged. (hb's planted check recorded but didn't
  assert this; here it is part of the criterion.) R-hat is the export's own
  (pymc_export.rhat_summary): elements constant across draws are left out
  and listed; a NaN on a varying element fails.
- Reported, not judged: each arm's 90% interval for the prediction, and the
  R-hat elements left out. If the uncalibrated arm's miss is at most 1, the
  must-fail half is recorded as "not shown: data-only fit already finds
  this test", never as a pass.
- Amended 2026-12-11, before the full fits ran (after a 20-draw smoke run
  that isn't judged): the R-hat rule above, the reporting lines, and the
  "not shown" wording. The thresholds and the three criteria are as first
  written.

Runs on record (both kept; the criteria above are unchanged between them):

- Run 1, 2026-12-11, target_accept 0.9 (copied from hb's planted settings
  instead of PyMC-Marketing's product default): failed on convergence, so
  not judged. Off: miss 56.56 sigma, 39 of 2,000 transitions divergent
  (2.0%), R-hat 1.012 (gamma_fourier). On: miss 0.06 sigma, 66 divergent
  (3.3%), R-hat 1.029 (saturation_beta).
- Run 2, target_accept 0.95, PyMC-Marketing's product default (every
  committed C, D and E config), decided 2026-12-11 before it ran
  (DECISIONS.md, "Planted checks sample at each engine's product
  default"). Everything else as run 1. Result: failed on convergence, so
  not judged. Off: miss 64.52 sigma, 10 divergent (0.5%), R-hat 1.008
  (y_sigma), REVIEW. On: miss 0.01 sigma, 37 divergent (1.85%), R-hat 1.012
  (saturation_beta), FAIL. Divergences stay above 1% at the product
  default, so target_accept isn't tuned further (DECISIONS.md).
"""

from __future__ import annotations

import csv
import datetime
import importlib.util
import json
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.pymc_fit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

if importlib.util.find_spec("pymc_marketing") is None:  # pragma: no cover
    pytest.skip("needs PyMC-Marketing (pip install -e '.[pymc]')", allow_module_level=True)

import numpy as np  # noqa: E402

import generate_hb_data as gen  # noqa: E402

from rapid_mmm import pymc_export  # noqa: E402
from rapid_mmm.health_rules import sampler_checks  # noqa: E402

SEED, N_GEOS, NOISE = 14, 4, 0.25
GEO, T0, WEEKS, MEASURED, CUT = "north", 40, 6, 9, 0.5
# Run 2: PyMC-Marketing's product default target_accept (run 1 used 0.9).
SAMPLING = {"chains": 4, "draws": 500, "tune": 500, "target_accept": 0.95, "seed": 1}
RUN = "run2-ta0.95"
SIGMA_SHARE = 0.02


def _true_lift(ds: dict, dx: float) -> float:
    """The simulator's lift for the planted test (as in hb's check)."""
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


def _channel_csv(ds: dict, path: Path) -> dict:
    """The rows with each channel's total spend; returns the channel columns."""
    by_channel: dict[str, list[str]] = {}
    for col, (channel, _) in ds["columns"].items():
        by_channel.setdefault(channel, []).append(col)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["week", "region", "price_index", "revenue",
                    *[f"{c}_spend" for c in by_channel]])
        for r in ds["rows"]:
            w.writerow([r["week"], r["region"], r["price_index"], r["revenue"],
                        *[sum(float(r[c]) for c in cols) for cols in by_channel.values()]])
    return {f"{c}_spend": c for c in by_channel}


def _status(mmm) -> tuple[str, dict]:
    """The export's own R-hat rule (pymc_export.rhat_summary: constant
    elements left out and listed, a NaN on a varying one fails) and
    divergences, judged on the shared standard."""
    ss = mmm.idata["sample_stats"].to_dataset()
    h = {**pymc_export.rhat_summary(mmm),
         "divergences": int(ss["diverging"].sum()), "draws": int(ss["diverging"].size)}
    order = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
    return max((c["status"] for c in sampler_checks(h)), key=order.get), h


@pytest.fixture(scope="module")
def planted(tmp_path_factory):
    import pymc as pm

    folder = tmp_path_factory.mktemp("planted_pymc")
    ds = gen.simulate(SEED, n_geos=N_GEOS, synergy=0.0, noise_sd=NOISE)
    channels = _channel_csv(ds, folder / "weekly.csv")
    actual = np.array([r["search_spend"] for r in ds["rows"] if r["region"] == GEO])
    dx = -CUT * float(actual[T0:T0 + WEEKS].mean())
    lift = _true_lift(ds, dx)
    test = {"channel": "search", "start_date": ds["dates"][T0], "weeks": WEEKS,
            "measured_weeks": MEASURED, "delta_x": {GEO: dx}, "lift": lift,
            "sigma": SIGMA_SHARE * abs(lift), "experiment": "planted"}
    cfg = {"csv_path": str(folder / "weekly.csv"), "date_column": "week",
           "geo_column": "region", "target_column": "revenue", "channel_columns": channels,
           "control_columns": ["price_index"],
           "model_spec": {"adstock": "geometric", "l_max": gen.L_MAX, "saturation": "logistic",
                          "yearly_seasonality": 2},
           "holdout": ds["holdout"], "sampling": SAMPLING, "experiments": False}
    out = {}
    # Each run's posteriors and sampler statistics go to a git-ignored
    # folder, so divergences can be diagnosed without refitting.
    keep = (ROOT / "results" / "planted" / "seed14" / "pymc" / RUN
            / datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    keep.mkdir(parents=True, exist_ok=True)
    for arm, extra in (("off", {}), ("on", {"experiment_calibration": [test]})):
        mmm = pymc_export.fit({**cfg, **extra})
        mmm.idata.to_netcdf(str(keep / f"{arm}.nc"))
        # The same prediction for both arms, from the same test and graph.
        names = pymc_export.add_experiment_likelihoods(mmm, [test], observe=False, prefix="check")
        pred = pm.compute_deterministics(mmm.idata["posterior"].to_dataset(), var_names=names,
                                         model=mmm.model, progressbar=False)
        draws = np.asarray(pred[names[0]]).ravel()
        status, h = _status(mmm)
        lo, hi = np.percentile(draws, [5, 95])
        out[arm] = {"median": float(np.median(draws)),
                    "miss": abs(float(np.median(draws)) - lift) / test["sigma"],
                    "ci90": (float(lo), float(hi)), "status": status, **h}
        if arm == "on":   # the observed graph's prediction is the same quantity
            own = np.asarray(mmm.idata["posterior"].to_dataset()["experiment_0_lift"]).ravel()
            out[arm]["own_median"] = float(np.median(own))
    (keep / "summary.json").write_text(json.dumps(
        {"measured": lift, "sigma": test["sigma"], "sampling": SAMPLING, "arms": out},
        indent=2, default=str) + "\n", encoding="utf-8")
    print(f"\nsaved to {keep}")
    print(f"measured {lift:.1f}, sigma {test['sigma']:.1f}")
    for arm in ("off", "on"):
        o = out[arm]
        lo, hi = o["ci90"]
        print(f"{arm}: median {o['median']:.1f}, miss {o['miss']:.2f} sigma, 90% {lo:.1f} to "
              f"{hi:.1f} (width {hi - lo:.1f} = {(hi - lo) / test['sigma']:.2f} sigma; "
              f"reported, not judged); {o['status']} (R-hat {o.get('max_r_hat', float('nan')):.3f}"
              f" on {o.get('max_r_hat_parameter')}, {o['divergences']} divergences of "
              f"{o['draws']}; R-hat left out as constant: {len(o['r_hat_constant'])} "
              f"{o['r_hat_constant']}; undefined on varying: {o.get('r_hat_undefined', [])})")
    return test, out


def test_both_fits_meet_the_convergence_standard(planted):
    _, out = planted
    assert out["off"]["status"] != "FAIL" and out["on"]["status"] != "FAIL"


def test_the_experiment_pulls_the_prediction_to_the_measured_lift(planted):
    _, out = planted
    assert out["on"]["own_median"] == pytest.approx(out["on"]["median"], rel=1e-9)
    assert out["on"]["miss"] <= 1


def test_without_the_experiment_the_check_fails(planted):
    _, out = planted
    assert out["off"]["miss"] > 1, (f"not shown: data-only fit already finds this test "
                                    f"(miss {out['off']['miss']:.2f} sigma)")
