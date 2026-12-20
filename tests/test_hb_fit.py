"""Parameter recovery for the hb engine (pytest -m hb; needs PyMC).

Fits the hb model on data simulated from known parameters and checks the
90% intervals cover the truth. The seeds (scripts/generate_hb_data.py,
RECOVERY_SEEDS) and the pass criteria below were fixed before any fit was
run, and are not tuned to the results:

- with a synergy: every channel's ROI and the synergy lift are covered, and
  at most one of the creative and attribute effects is missed (ten
  intervals at 90%: one miss is expected about a third of the time);
- without one: the synergy interval includes zero and P(synergy > 0) is
  between 0.1 and 0.9, so no synergy is invented;
- the flagged creative is the one the data can't estimate, and the export
  round-trips through the server.

A 90% interval misses 10% of the time by design, so a single run is a
smoke test of calibration, not proof of it; examples/hb_recovery.ipynb
measures coverage over many datasets.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.hb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

if importlib.util.find_spec("pymc") is None:  # pragma: no cover
    pytest.skip("needs PyMC (pip install -e '.[hb]')", allow_module_level=True)

import generate_hb_data as gen  # noqa: E402

from rapid_mmm import hb_export  # noqa: E402
from rapid_mmm.export_common import write_export  # noqa: E402
from rapid_mmm.results import MMMResults  # noqa: E402

N_GEOS = 4


def _fit(tmp_path_factory, name: str, synergy: float, geo_spread: float = 1.0):
    folder = tmp_path_factory.mktemp(name)
    ds = gen.simulate(gen.RECOVERY_SEEDS[name], n_geos=N_GEOS, synergy=synergy,
                      geo_spread=geo_spread)
    cfg = gen.write_dataset(ds, folder / "data")
    hb_export.fit(cfg, folder / "model", folder / "data")
    data, post, meta, spec = hb_export.load_saved(folder / "model")
    export = hb_export.extract(data, post, meta, spec, n_draws=400)
    write_export(export, folder / "export")
    return ds["truth"], export, post, folder / "export"


@pytest.fixture(scope="module")
def with_synergy(tmp_path_factory):
    return _fit(tmp_path_factory, "synergy", 0.06)


@pytest.fixture(scope="module")
def without_synergy(tmp_path_factory):
    return _fit(tmp_path_factory, "no_synergy", 0.0)


def _roi_interval(export: dict, channel: str) -> list[float]:
    spend = next(r["spend"] for r in export["channel_summary"]
                 if r["channel"] == channel and "geo" not in r)
    vals = sorted(r["incremental_outcome"] / spend for r in export["response_curve_draws"]
                  if r["channel"] == channel and "geo" not in r
                  and abs(r["spend"] - spend) < 1e-6 * spend)
    n = len(vals)
    return [vals[int(0.05 * (n - 1))], vals[int(round(0.95 * (n - 1)))]]


def test_sampler_converged(with_synergy):
    _, export, _, _ = with_synergy
    h = export["model_info"]["health"]
    assert h["max_r_hat"] < 1.05, h
    assert h["divergences"] <= 0.01 * h["draws"], h


def test_channel_roi_covered(with_synergy):
    truth, export, _, _ = with_synergy
    for ch, roi in truth["roi"].items():
        lo, hi = _roi_interval(export, ch)
        assert lo <= roi <= hi, f"{ch}: true ROI {roi:.2f} outside [{lo:.2f}, {hi:.2f}]"


def test_synergy_covered(with_synergy):
    truth, export, _, _ = with_synergy
    (syn,) = export["model_info"]["synergies"]
    lo, hi = syn["lift_ci"]
    true = truth["synergy_lift"]["tv x search"]
    assert lo <= true <= hi, f"true synergy {true:,.0f} outside [{lo:,.0f}, {hi:,.0f}]"


def test_creative_effects_covered(with_synergy):
    truth, export, _, _ = with_synergy
    misses = []
    for r in export["creative_summary"]:
        t = truth["creative_effects"][r["creative"]]
        if not r["relative_effect_low"] <= t <= r["relative_effect_high"]:
            misses.append(f"{r['creative']}: {t:.2f} outside "
                          f"[{r['relative_effect_low']:.2f}, {r['relative_effect_high']:.2f}]")
    for r in export["creative_attribute_effects"]:
        t = truth["attribute_effects"].get(f"{r['attribute']}={r['level']}")
        if t is None:  # the reference level differs from the simulation's
            t = 1 / truth["attribute_effects"][f"{r['attribute']}={r['reference']}"]
        if not r["effect_low"] <= t <= r["effect_high"]:
            misses.append(f"{r['label']}: {t:.2f} outside [{r['effect_low']:.2f}, "
                          f"{r['effect_high']:.2f}]")
    assert len(misses) <= 1, misses


def test_flagged_creative(with_synergy):
    truth, export, _, _ = with_synergy
    flagged = [r["creative"] for r in export["creative_summary"] if r["flags"]]
    assert flagged == truth["flagged_creatives"]


def test_no_invented_synergy(without_synergy):
    _, export, _, _ = without_synergy
    (syn,) = export["model_info"]["synergies"]
    lo, hi = syn["lift_ci"]
    assert lo <= 0 <= hi, syn
    assert 0.1 <= syn["probability_positive"] <= 0.9, syn


def test_export_loads_in_server(with_synergy):
    _, export, _, folder = with_synergy
    r = MMMResults.load(folder)
    assert sorted(r.list_channels()) == ["search", "social", "tv"]
    nat = {x["channel"]: x for x in export["channel_summary"] if "geo" not in x}
    # Since v0.9 ROI is switch-off ROI (synergy included); the exported own
    # ROI is the labelled own_effect. TV is in the TV x search synergy.
    roi = r.channel_roi("tv")
    assert roi["roi"] == pytest.approx(nat["tv"]["switch_off_roi"], rel=1e-3)
    assert roi["own_effect"]["roi"] == pytest.approx(nat["tv"]["roi"], rel=1e-3)


def test_lift_test_adds_a_likelihood_term():
    """No sampling: the model builds with a lift test, which needs a geo."""
    import json

    cfg = json.loads((ROOT / "data" / "hb" / "hb_config.json").read_text(encoding="utf-8"))
    cfg["calibration"] = [{"channel": "search", "geo": "east", "x": 4000, "delta_x": 1000,
                           "delta_y": 3300, "sigma": 450}]
    spec = hb_export.parse_hb_config(cfg, ROOT / "data" / "hb")
    model = hb_export.build_model(hb_export.prepare(spec, hb_export.read_panel(spec)))
    assert [v.name for v in model.observed_RVs] == ["obs", "lift_test_0"]
    cfg["calibration"][0].pop("geo")
    spec = hb_export.parse_hb_config(cfg, ROOT / "data" / "hb")
    with pytest.raises(ValueError, match="needs a geo"):
        hb_export.build_model(hb_export.prepare(spec, hb_export.read_panel(spec)))


def _holdout_predictions(folder: Path, cfg: dict) -> list[dict]:
    hb_export.fit(cfg, folder / "model", folder / "data")
    data, post, meta, spec = hb_export.load_saved(folder / "model")
    return hb_export.extract(data, post, meta, spec, n_draws=100)["holdout_predictions"]


def test_period_weeks_is_the_weeks_the_totals_cover_with_a_holdout(tmp_path):
    """With a holdout, the totals cover the whole analysis period, held-out
    weeks included (2026-12-19; they covered the training weeks only), and
    period_weeks counts exactly those weeks. ROI's return and spend are
    summed over the same weeks: each channel's spend is the data's over them."""
    import csv as _csv

    ds = gen.simulate(gen.RECOVERY_SEEDS["synergy"], n_geos=3, n_weeks=60,
                      analysis_weeks=20, holdout_weeks=8)
    cfg = gen.write_dataset(ds, tmp_path / "data", sampling={
        "chains": 1, "draws": 50, "tune": 50, "seed": 3, "cores": 1})
    hb_export.fit(cfg, tmp_path / "model", tmp_path / "data")
    data, post, meta, spec = hb_export.load_saved(tmp_path / "model")
    out = hb_export.extract(data, post, meta, spec, n_draws=20)
    info = out["model_info"]
    lo, hi = info["period"].split("/")
    with (tmp_path / "data" / "weekly.csv").open(newline="", encoding="utf-8") as f:
        rows = [r for r in _csv.DictReader(f) if lo <= r["week"] <= hi]
    weeks = sorted({r["week"] for r in rows})
    assert info["total_outcome"] == pytest.approx(sum(float(r["revenue"]) for r in rows), rel=1e-9)
    assert info["period_weeks"] == len(weeks)
    # ROI's spend is the data's over the same weeks as its return and the totals.
    for row in (r for r in out["channel_summary"] if r.get("geo") is None):
        cols = [col for col, (ch, _) in spec["columns"].items() if ch == row["channel"]]
        want = sum(float(r[col]) for r in rows for col in cols)
        assert cols and row["spend"] == pytest.approx(want, rel=1e-9), row["channel"]
    h_lo, h_hi = ds["holdout"]["dates"][0]
    assert (~data["train"]).sum() == 8
    assert sum(h_lo <= w <= h_hi for w in weeks) == 8          # the held-out weeks are in
    assert info["period_weeks"] == 20


def test_no_holdout_leakage(tmp_path):
    """Changing the held-out weeks' outcomes must not change the model's
    predictions for them: the holdout stays out of everything the fit sees.
    Same seed and same training data, so the predictions should be identical,
    not just close."""
    import csv as _csv

    ds = gen.simulate(gen.RECOVERY_SEEDS["synergy"], n_geos=3, n_weeks=60,
                      analysis_weeks=20, holdout_weeks=8)
    # Chains run one after another in this process, so the two fits are
    # bit-for-bit comparable: any difference is the holdout leaking.
    sampling = {"chains": 2, "draws": 150, "tune": 150, "target_accept": 0.9, "seed": 3,
                "cores": 1}
    lo, hi = ds["holdout"]["dates"][0]
    base_cfg = gen.write_dataset(ds, tmp_path / "a" / "data", sampling=sampling)
    gen.write_dataset(ds, tmp_path / "b" / "data", sampling=sampling)
    path = tmp_path / "b" / "data" / "weekly.csv"
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(_csv.DictReader(f))
    for r in rows:
        if lo <= r["week"] <= hi:
            r["revenue"] = str(round(float(r["revenue"]) * 1.5 + 25_000, 2))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = _csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    a = _holdout_predictions(tmp_path / "a", base_cfg)
    b = _holdout_predictions(tmp_path / "b", base_cfg)
    assert [r["date"] for r in a] == [r["date"] for r in b]
    assert all(rb["actual"] > ra["actual"] for ra, rb in zip(a, b))   # the perturbation took
    for ra, rb in zip(a, b):
        assert rb["predicted"] == pytest.approx(ra["predicted"], rel=1e-6), ra["date"]
        # v0.12: the 90% predictive interval stays out of the holdout's reach too.
        for k in ("lower_90", "upper_90"):
            assert rb[k] == pytest.approx(ra[k], rel=1e-6), (ra["date"], k)
        assert ra["lower_90"] < ra["predicted"] < ra["upper_90"], ra


def test_curve_shape_is_identified_where_spend_varies(with_synergy):
    """Low-noise simulated data (3%) with spend varied across weeks: the
    channel seen at the widest range of spend levels must have an identified
    shape. Criterion fixed 2026-12-08 before this test was first run."""
    _, export, _, _ = with_synergy
    shape = export["model_info"]["notes"]["curve_shape"]
    widest = max(shape, key=lambda c: (shape[c]["distinct_spend_levels"],
                                       shape[c]["spend_range"]))
    assert shape[widest]["distinct_spend_levels"] >= 4, shape
    assert shape[widest]["shape_identified"], shape


@pytest.fixture(scope="module")
def zero_spread(tmp_path_factory):
    return _fit(tmp_path_factory, "zero_spread", 0.06, geo_spread=0.0)


def test_zero_geo_spread_is_recovered(zero_spread):
    """Every geo has the same effect (as in business C). Criteria fixed
    2026-12-08 before the first fit: every channel's ROI is covered, and hb
    doesn't invent regional differences: for every channel the geo spread's
    interval reaches below GEO_SD_DISTINGUISHABLE, so none is reported as
    "regions differ"."""
    truth, export, _, _ = zero_spread
    assert all(v == 0 for v in truth["params"]["geo_sd"].values())
    for ch, roi in truth["roi"].items():
        lo, hi = _roi_interval(export, ch)
        assert lo <= roi <= hi, f"{ch}: true ROI {roi:.2f} outside [{lo:.2f}, {hi:.2f}]"
    gd = export["model_info"]["notes"]["geo_differences"]
    assert not any(v["status"] == "differ" for v in gd["channels"].values()), gd


def test_half_saturation_parameterisation_is_used(with_synergy):
    """The v0.9 model: half-saturation with a spend-only prior centre."""
    _, export, post, _ = with_synergy
    assert "x_half" in post and "effect_at_ref" in post
