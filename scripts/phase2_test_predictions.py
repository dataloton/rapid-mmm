"""Each fit's prediction of business E's TV go-dark, for phase 2 of the
v0.11 plan (docs/fitting_plans/v0.11_plan.md, phase 2).

The prediction is the fit's own simulation of the registered test (its
geos, weeks and weekly spend change, through the fit's adstock and curve,
over the record's measured weeks), computed with the same function the
in-model likelihood observes: hb's ``predict_experiments`` and
PyMC-Marketing's ``add_experiment_likelihoods(observe=False)``. Every
posterior draw is used. A hand check per engine recomputes one draw from
the model's full mean with the change undone (hb: ``_predict`` on spend
less delta_x; PyMC-Marketing: ``channel_contribution`` with the spend data
swapped by ``pm.set_data``), so the shared function isn't checked against
itself.

The truth (``test_truth.json``, ``truth.json``) is read only to judge,
never given to a fit, and only in the final comparison step (``build``,
called after every prediction and hand check is computed). Nothing
upstream of a prediction reads it; a test checks that the prediction
functions open no truth file. The output records repository-relative paths of the
committed inputs and never the saved models' location, which is local and
git-ignored.

    python scripts/phase2_test_predictions.py --arm before \\
        --hb-model <saved hb folder> --pymc-model <saved pymc_model.nc>

writes results/phase2/e_tv_<arm>.json (git-ignored) unless ``--out`` names
another file; the committed baseline is
data/business_e/phase2/baseline_predictions.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
E = ROOT / "data" / "business_e"
RECORD = E / "experiments" / "e-tv-go-dark-atlantic.json"
TEST_TRUTH = E / "test_truth.json"
TRUTH = E / "truth.json"
EXPORTS = {"hb": E / "hb_fit", "pymc": E / "pymc_fit"}
MERIDIAN_CALIBRATED = E / "meridian_calibrated"
CHANNEL = "tv"
GAP_SHARE = 0.25                 # the plan's 25%-of-the-gap ROI rule
DEFAULT_OUT = ROOT / "results" / "phase2"


def rel(path: Path) -> str:
    """A committed input's path as the output records it: relative to the
    repository, forward slashes."""
    return Path(path).resolve().relative_to(ROOT).as_posix()


def load_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def record_test(record: dict) -> dict:
    """The in-model test the calibrated arm will observe (registry's own
    conversion), so both arms predict exactly the same experiment."""
    from rapid_mmm.registry import experiment_test
    return experiment_test(record)


def summary(draws, truth: float, measured: float) -> dict:
    """Median, 90% interval and mean of a prediction's draws, and the error
    the plan's primary check uses (|median - true lift|)."""
    import numpy as np

    d = np.asarray(draws, dtype=float)
    med = float(np.median(d))
    lo, hi = (float(v) for v in np.percentile(d, [5, 95]))
    return {"draws": int(d.size), "median": med, "ci90": [lo, hi], "mean": float(d.mean()),
            "error_vs_truth": abs(med - truth), "error_vs_readout": abs(med - measured),
            "covers_truth": bool(lo <= truth <= hi)}


def roi_reading(export_dir: Path, direct: float, switch_off: float) -> dict:
    """TV's ROI from the committed export: the median of its exported draws
    (the threshold, addition 2) beside the point ROI (a mean), and the
    25%-of-the-gap thresholds from each."""
    import csv
    from statistics import median

    from rapid_mmm.views import posterior_roi_draws

    draws = posterior_roi_draws(export_dir)[CHANNEL]
    with open(Path(export_dir) / "channel_summary.csv", encoding="utf-8", newline="") as f:
        point = next(float(r["roi"]) for r in csv.DictReader(f)
                     if r["channel"] == CHANNEL and not r.get("geo"))
    med = float(median(draws))

    def toward(now: float) -> float:
        return now - GAP_SHARE * (now - direct)

    return {"export": rel(export_dir), "draws": len(draws), "median": med, "point": point,
            "threshold_from_median": toward(med), "threshold_from_point": toward(point),
            "direction": "lower" if med > direct else "higher",
            "gap_to_direct": med - direct, "gap_to_switch_off": med - switch_off}


# ------------------------------------------------------------------ hb

def hb_prediction(model_dir: Path, test: dict):
    """(prediction draws, data with the test, posterior) for a saved hb fit."""
    import numpy as np

    from rapid_mmm import hb_export as hb

    data, post, meta, spec = hb.load_saved(model_dir)
    spec_t = hb.parse_hb_config({**meta["config"], "experiment_calibration": [test]},
                                meta["base_dir"])
    data_t = hb.prepare(spec_t, hb.read_panel(spec_t))
    for k in ("ymean", "scale", "lagged", "train"):
        if not np.array_equal(np.asarray(data[k]), np.asarray(data_t[k])):
            raise RuntimeError(f"adding the test changed the fit's data ({k})")
    n = next(iter(post.values())).shape[0]
    return hb.predict_experiments(data_t, post, range(n))[0], data_t, post


def hb_hand_check(data: dict, post: dict, test: dict, draw: int) -> float:
    """One draw's lift from hb's full mean (``_predict``): the data's spend
    less the same with delta_x undone in the test weeks, over the treated
    geos and the record's measured weeks."""
    import numpy as np

    from rapid_mmm import hb_export as hb

    p = hb._draw_params(post, draw)
    t0 = data["dates"].index(test["start_date"])
    cf = {**data, "lagged": np.array(data["lagged"], dtype=float, copy=True)}
    cols = [j for j, col in enumerate(data["spend_cols"])
            if data["columns"][col][0] == test["channel"]]
    if len(cols) != 1:
        raise RuntimeError(f"expected one spend column for {test['channel']}, found {len(cols)}")
    T = cf["lagged"].shape[-1]
    for g, dx in test["delta_x"].items():                          # lagged: L,J,G,T
        gi = data["geos"].index(g)
        for lag in range(data["l_max"]):  # week w's lag-l spend is week w-l's spend
            lo, hi = min(t0 + lag, T), min(t0 + test["weeks"] + lag, T)
            cf["lagged"][lag, cols[0], gi, lo:hi] -= dx
    diff = hb._predict(np, data, p) - hb._predict(np, cf, p)       # G,T
    gi = [data["geos"].index(g) for g in test["delta_x"]]
    return float(diff[np.ix_(gi, range(t0, t0 + test["measured_weeks"]))].sum())


# --------------------------------------------------------- PyMC-Marketing

def pymc_prediction(nc_path: Path, test: dict):
    """(prediction draws, fitted MMM) for a saved PyMC-Marketing fit."""
    import numpy as np
    import pymc as pm

    from rapid_mmm import pymc_export as px

    mmm = px.load_model(nc_path)
    names = px.add_experiment_likelihoods(mmm, [test], observe=False, prefix="baseline")
    pred = pm.compute_deterministics(mmm.idata["posterior"].to_dataset(), var_names=names,
                                     model=mmm.model, progressbar=False)
    return np.asarray(pred[names[0]].transpose("chain", "draw").values).ravel(), mmm


def pymc_hand_check(mmm, test: dict, draw: int) -> float:
    """One draw's lift from ``channel_contribution`` evaluated twice, with
    the spend data swapped by ``pm.set_data`` (not the graph clone the
    shared function uses), times the per-geo target scale."""
    import numpy as np
    import pymc as pm

    model = mmm.model
    post = mmm.idata["posterior"].to_dataset()
    ci, di = divmod(draw, post.sizes["draw"])    # draws are flattened chain by chain
    one = post.isel(chain=[ci], draw=[di])
    cd = model["channel_data"]
    dims = tuple(cd.type.dims)
    raw = mmm.xarray_dataset["_channel"].transpose(*dims).values.astype(float)
    dates = [str(d)[:10] for d in model.coords["date"]]
    geo_dim = next(d for d in dims if d not in ("date", "channel"))
    geos = [str(g) for g in model.coords[geo_dim]]
    c = [str(x) for x in model.coords["channel"]].index(test["channel"])
    t0 = dates.index(test["start_date"])
    ax = {d: k for k, d in enumerate(dims)}
    cf = raw.copy()
    for g, dx in test["delta_x"].items():
        idx = [slice(None)] * cf.ndim
        idx[ax["date"]], idx[ax[geo_dim]], idx[ax["channel"]] = (
            slice(t0, t0 + test["weeks"]), geos.index(g), c)
        cf[tuple(idx)] -= dx
    def contribution(x):
        with model:
            pm.set_data({"channel_data": x})
            out = pm.compute_deterministics(one, var_names=["channel_contribution"],
                                            model=model, progressbar=False)
        return out["channel_contribution"].isel(chain=0, draw=0).transpose(
            "date", geo_dim, "channel").values

    try:
        diff = contribution(raw) - contribution(cf)                 # T,G,C
    finally:
        with model:
            pm.set_data({"channel_data": raw})
    ts_var = model["target_scale"]
    if tuple(ts_var.type.dims) not in ((), (geo_dim,)):
        raise RuntimeError(f"target scale with dims {ts_var.type.dims} isn't handled")
    ts = np.asarray(ts_var.values.eval(), dtype=float)       # geo order: the model's coords
    scaled = diff[:, :, c] * (ts[None, :] if ts.ndim == 1 else ts)
    gi = [geos.index(g) for g in test["delta_x"]]
    return float(scaled[t0:t0 + test["measured_weeks"]][:, gi].sum())


# ------------------------------------------------------------------ build

def meridian_carried(truth: float, measured: float, direct: float, switch_off: float) -> dict:
    """Meridian's prediction of the test, as recorded when its converted
    prior was built from the uncalibrated fit (seed 0; record revision 2,
    same estimate and se). Carried, labelled, not recomputed: Meridian
    can't run here. Its ROI reading is from the uncalibrated export it was
    predicted from. The converted-prior fit fails the shared standard, so
    it isn't judged. Called from build only (it takes the truth)."""
    info = load_json(MERIDIAN_CALIBRATED / "model_info.json")
    conv = info["calibration_experiments"]["converted"][0]
    q05, q50, q95 = conv["predicted"]["q05_q50_q95"]
    src = info["calibration_experiments"]["predicted_from"]
    return {"source": rel(MERIDIAN_CALIBRATED / "model_info.json"), "predicted_from": src,
            "record_revision": conv["revision"], "median": q50, "ci90": [q05, q95],
            "mean": conv["predicted"]["mean"], "error_vs_truth": abs(q50 - truth),
            "error_vs_readout": abs(q50 - measured), "covers_truth": bool(q05 <= truth <= q95),
            "roi": roi_reading(ROOT / src, direct, switch_off),
            "label": "carried from the converted-prior record (seed 0); not recomputed"}


def build(arm: str, predictions: dict, hand: dict) -> dict:
    """The output document from each engine's prediction draws and hand
    check. ``predictions``: engine -> draws; ``hand``: engine -> {draw,
    shared, full_mean}.

    The final comparison step, and the only place truth is read: every
    prediction is already computed when this runs, so the truth can't
    reach one."""
    record = load_json(RECORD)
    test = record_test(record)
    tt = load_json(TEST_TRUTH)["tests"][record["id"]]
    roi = load_json(TRUTH)["roi_split"]["channels"][CHANNEL]
    truth, measured = tt["true_lift_readout_window_cad"], test["lift"]
    out = {
        "note": "Each fit's prediction of business E's TV go-dark, for phase 2 of the v0.11 "
                "plan (scripts/phase2_test_predictions.py). Truth is read only to judge.",
        "arm": arm,
        "record": {"path": rel(RECORD), "id": record["id"], "revision": record["revision"],
                   "measured_lift": measured, "se": record["lift"]["se"],
                   "sigma": test["sigma"], "weeks": test["weeks"],
                   "measured_weeks": test["measured_weeks"], "delta_x": test["delta_x"],
                   "start_date": test["start_date"]},
        "truth": {"path": rel(TEST_TRUTH), "true_lift_readout_window": truth,
                  "roi_path": rel(TRUTH), "direct_roi": roi["direct"],
                  "switch_off_roi": roi["switch_off"]},
        "engines": {},
    }
    for eng, draws in predictions.items():
        out["engines"][eng] = {
            "prediction": summary(draws, truth, measured),
            "prediction_draws": [float(v) for v in draws],
            "hand_check": hand[eng],
            "roi": roi_reading(EXPORTS[eng], roi["direct"], roi["switch_off"]),
        }
    out["meridian_carried"] = meridian_carried(truth, measured, roi["direct"], roi["switch_off"])
    return out


def main(argv: list[str] | None = None) -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import checkout_guard
    checkout_guard.require(__file__)

    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--arm", required=True, help="before, or the refit arm's label")
    p.add_argument("--hb-model", type=Path, help="saved hb fit folder (meta.json, posterior.npz)")
    p.add_argument("--pymc-model", type=Path, help="saved PyMC-Marketing pymc_model.nc")
    p.add_argument("--hand-draw", type=int, default=0, help="the draw the hand check uses")
    p.add_argument("--out", type=Path, help="output file (default: results/phase2/, git-ignored)")
    a = p.parse_args(argv)
    test = record_test(load_json(RECORD))
    predictions, hand = {}, {}
    if a.hb_model:
        draws, data, post = hb_prediction(a.hb_model, test)
        predictions["hb"] = draws
        hand["hb"] = {"draw": a.hand_draw, "shared": float(draws[a.hand_draw]),
                      "full_mean": hb_hand_check(data, post, test, a.hand_draw)}
    if a.pymc_model:
        draws, mmm = pymc_prediction(a.pymc_model, test)
        predictions["pymc"] = draws
        hand["pymc"] = {"draw": a.hand_draw, "shared": float(draws[a.hand_draw]),
                        "full_mean": pymc_hand_check(mmm, test, a.hand_draw)}
    if not predictions:
        raise SystemExit("give --hb-model and/or --pymc-model")
    for eng, h in hand.items():
        h["rel_diff"] = abs(h["shared"] - h["full_mean"]) / abs(h["full_mean"])
    # Every prediction is computed above without the truth; build() is the
    # final comparison step and the only place it is read.
    doc = build(a.arm, predictions, hand)
    out = a.out or DEFAULT_OUT / f"e_tv_{a.arm}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    for eng, e in doc["engines"].items():
        pr = e["prediction"]
        print(f"{eng}: median {pr['median']:,.0f} (90% {pr['ci90'][0]:,.0f} to "
              f"{pr['ci90'][1]:,.0f}); error {pr['error_vs_truth']:,.0f}; covers truth "
              f"{pr['covers_truth']}; hand check rel diff {e['hand_check']['rel_diff']:.2e}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
