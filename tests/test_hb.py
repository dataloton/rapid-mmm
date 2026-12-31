"""The hb engine without PyMC: config checks, creative flags and attribute
design (standard library), and everything the server and dashboard do with
an hb export: geos, creatives, estimated synergy with per-draw lift, and
the data-fingerprint guard."""

from __future__ import annotations

import asyncio
import csv
import json
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from rapid_mmm import hb_export
from rapid_mmm.compare import compare_models
from rapid_mmm.evidence import Benchmark, media_adds
from rapid_mmm.export_common import data_fingerprint, fingerprints_differ, write_export
from rapid_mmm.models import ModelSet, read_models_json
from rapid_mmm.results import Interaction, MMMResults

ROOT = Path(__file__).resolve().parents[1]
HB = ROOT / "data" / "hb"
HB_EXPORT = HB / "hb_sample"


@pytest.fixture(scope="module")
def hb():
    return MMMResults.load(HB_EXPORT)


@pytest.fixture(scope="module")
def config():
    return json.loads((HB / "hb_config.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------ config (stdlib)

def test_parse_config_resolves_paths_and_columns(config):
    spec = hb_export.parse_hb_config(config, HB)
    assert spec["csv_path"] == HB / "weekly.csv"
    assert spec["channels"] == ["search", "social", "tv"]
    assert spec["columns"]["search_spend"] == ("search", None)
    assert spec["columns"]["tv_promo_30s_spend"] == ("tv", "tv_promo_30s")
    assert spec["interactions"] == [("tv", "search")]


@pytest.mark.parametrize("change, message", [
    ({"interactions": [["tv", "radio"]]}, "unknown channel 'radio'"),
    ({"interactions": [["tv", "search"], ["search", "tv"]]}, "declared twice"),
    ({"interactions": [["tv", "tv"]]}, "two different channels"),
    ({"channel_columns": {"search_spend": "search", "tv_brand_30s_spend": "tv"}},
     "both a channel and a creative column"),
    ({"model_spec": {"saturation": "exp"}}, "saturation"),
    ({"holdout": {"random_ratio": 0.1}}, "date holdout"),
    ({"calibration": [{"channel": "radio", "x": 1, "delta_x": 1, "delta_y": 1,
                       "sigma": 1}]}, "unknown channel"),
])
def test_config_errors(config, change, message):
    with pytest.raises(ValueError, match=message):
        hb_export.parse_hb_config({**config, **change}, HB)


def test_creative_flags_and_attribute_design(config):
    spec = hb_export.parse_hb_config(config, HB)
    panel = hb_export.read_panel(spec)
    assert len(panel["geos"]) == 8 and len(panel["dates"]) == 104
    flags = hb_export.flag_creatives(spec, panel)
    assert [n for n, why in flags.items() if why] == ["social_static_b"]
    assert "of social spend" in flags["social_static_b"][0]
    design = hb_export.attribute_design(spec, panel)
    # The reference is each attribute's most-spent level.
    assert sorted(design["columns"]) == [("format", "static", "video"),
                                         ("length", "15s", "30s"),
                                         ("message", "promo", "brand")]


def test_reference_level_from_config(config):
    cfg = json.loads(json.dumps(config))
    cfg["creatives"]["reference_levels"] = {"length": "15s"}
    spec = hb_export.parse_hb_config(cfg, HB)
    design = hb_export.attribute_design(spec, hb_export.read_panel(spec))
    assert ("length", "30s", "15s") in design["columns"]


def test_attribute_not_compared_within_a_channel_is_dropped(tmp_path, config):
    """An attribute level only ever seen in one channel against nothing
    else can't be told from the channel's own effect."""
    for name in ("weekly.csv",):
        shutil.copy(HB / name, tmp_path / name)
    rows = list(csv.DictReader((HB / "creatives.csv").open(encoding="utf-8")))
    for r in rows:
        if r["channel"] == "tv":
            r["message"] = "brand"          # tv no longer compares brand with promo
        if r["channel"] == "social":
            r["message"] = "promo"          # social is all promo
    with (tmp_path / "creatives.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    spec = hb_export.parse_hb_config(config, tmp_path)
    design = hb_export.attribute_design(spec, hb_export.read_panel(spec))
    assert not [c for c in design["columns"] if c[0] == "message"]
    assert any("message=promo" in n for n in design["notes"])


def test_hb_export_module_imports_without_pymc_or_numpy():
    code = ("import sys, rapid_mmm.hb_export; "
            "print([m for m in ('numpy', 'pymc', 'pytensor', 'arviz') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == "[]"


def test_server_uses_hb_export_without_numpy_or_pymc(tmp_path):
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"hb": str(HB_EXPORT), "arima": str(HB / "arima_hb")}))
    code = ("import os, sys; os.environ['MMM_MODELS'] = sys.argv[1]; "
            "import rapid_mmm.server as s; s.get_model_summary(); "
            "s.get_creative_effectiveness(); s.get_channel_roi('tv', geo='north'); "
            "s.run_budget_scenario({'tv': 1.0}, geo='east'); s.get_model_health(); "
            "print([m for m in ('numpy', 'pymc', 'pytensor', 'arviz', 'scipy', "
            "'rapid_mmm.hb_export') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code, str(models)], capture_output=True,
                         text=True, check=True).stdout.strip()
    assert out == "[]"


# --------------------------------------------------------- the export, loaded

def test_national_and_geo_results(hb):
    assert hb.list_geos() == ["central", "coast", "east", "metro", "mountain", "north",
                              "south", "west"]
    assert hb.list_channels() == ["search", "social", "tv"]
    north = hb.for_geo("north")
    assert north.list_geos() == [] and north.n_draws == hb.n_draws == 100
    # Geos add up to the nation: spend exactly, outcome to the exported rounding.
    for ch in hb.list_channels():
        geo_spend = sum(hb.for_geo(g).channels[ch].spend for g in hb.list_geos())
        assert geo_spend == pytest.approx(hb.channels[ch].spend, rel=1e-6)
        geo_inc = sum(hb.for_geo(g).channels[ch].incremental_outcome for g in hb.list_geos())
        assert geo_inc == pytest.approx(hb.channels[ch].incremental_outcome, rel=1e-4)
    assert hb.for_geo(None) is hb and hb.for_geo("") is hb
    with pytest.raises(KeyError, match="Known geos: central"):
        hb.for_geo("atlantis")


def test_geo_argument_on_a_national_only_model():
    r = MMMResults.load(ROOT / "data" / "pymc_sample")
    with pytest.raises(ValueError, match="no geo-level results"):
        r.for_geo("north")


def test_estimated_synergy_with_interval(hb):
    (i,) = hb.interactions
    assert (i.channel_a, i.channel_b, i.source) == ("tv", "search", "estimated")
    assert len(i.lift_draws) == hb.n_draws
    syn = hb.synergy(i)
    lo, hi = syn["lift_ci"]
    assert lo < syn["lift"] < hi
    assert 0 <= syn["probability_synergy_positive"] <= 1
    roi = hb.channel_roi("tv")
    assert roi["synergies"][0]["with"] == "search"
    assert roi["synergies"][0]["lift_ci"] == syn["lift_ci"]
    assert hb.summary()["interactions"][0]["source"] == "estimated"


def test_synergy_uncertainty_flows_into_scenarios(hb):
    """With per-draw lift the synergy's change interval is wider than with
    its mean lift on every draw, and P(gain) can differ."""
    plan = {"tv": hb.channels["tv"].spend * 1.5}
    with_draws = hb.run_scenario(plan)
    (i,) = hb.interactions
    fixed = replace(hb, interactions=(replace(i, lift_draws=()),))
    without = fixed.run_scenario(plan)
    a, b = with_draws["interactions"][0]["change_ci"], without["interactions"][0]["change_ci"]
    assert a[1] - a[0] > b[1] - b[0]
    assert with_draws["total_change"] == pytest.approx(without["total_change"])


def test_unchanged_budget_is_exactly_no_change(hb):
    out = hb.run_scenario({})
    assert out["total_change"] == 0
    assert out["total_change_ci"] == [0, 0]
    assert out["probability_change_positive"] == 0


def test_creative_effectiveness(hb):
    out = hb.creative_effectiveness()
    assert out["available"] and len(out["creatives"]) == 7
    assert out["flagged"] == ["social_static_b"]
    flagged = next(r for r in out["creatives"] if r["creative"] == "social_static_b")
    assert flagged["reading"].startswith("Not estimated on its own")
    assert flagged["estimated_from"] == "attributes only"
    tv = hb.creative_effectiveness("tv")
    assert {r["channel"] for r in tv["creatives"]} == {"tv"}
    assert hb.creative_effectiveness("search")["available"] is False
    assert {a["attribute"] for a in out["attributes"]} == {"format", "length", "message"}
    with pytest.raises(KeyError):
        hb.creative_effectiveness("radio")
    r = MMMResults.load(ROOT / "data" / "meridian_sample")
    assert r.creative_effectiveness()["available"] is False


def test_server_tools_take_geo(monkeypatch, tmp_path):
    from rapid_mmm import server

    monkeypatch.setenv("MMM_MODELS", str(HB / "models.json"))
    monkeypatch.delenv("MMM_DATA_DIR", raising=False)
    server.get_models.cache_clear()
    try:
        roi = server.get_channel_roi("tv", geo="north")
        assert roi["geo"] == "north"
        g = server.get_results(geo="north")
        tv = g.channels["tv"]
        syn = sum(i.lift for i in g.interactions if "tv" in (i.channel_a, i.channel_b))
        assert roi["roi"] == pytest.approx((tv.incremental_outcome + syn) / tv.spend)
        assert roi["own_effect"]["roi"] == pytest.approx(tv.roi)
        assert server.get_model_summary()["geos"][0] == "central"
        out = server.optimize_budget(max_change_pct=0.2, geo="east")
        assert out["geo"] == "east"
        ce = server.get_creative_effectiveness(channel="social")
        assert {r["channel"] for r in ce["creatives"]} == {"social"}
        listed = server.list_models()[0]
        assert listed["geos"][0] == "central" and listed["creatives"] == 7
        assert listed["synergies"] == [{"channels": ["tv", "search"], "source": "estimated"}]
        names = {t.name for t in asyncio.run(server.mcp.list_tools())}
        assert "get_creative_effectiveness" in names
    finally:
        server.get_models.cache_clear()


# ---------------------------------------------------------------- the files

def test_write_export_geo_and_new_files(tmp_path):
    export = {
        "model_info": {"model_name": "m", "total_outcome": 10, "baseline_outcome": 1},
        "channel_summary": [
            {"channel": "a", "spend": 1.0, "incremental_outcome": 2.0, "roi": 2.0, "mroi": 1.0},
            {"channel": "a", "spend": 0.5, "incremental_outcome": 1.0, "roi": 2.0, "mroi": 1.0,
             "geo": "g1"}],
        "response_curves": [],
        "interactions": [{"channel_a": "a", "channel_b": "b", "lift": 1.0,
                          "source": "estimated"}],
        "interaction_draws": [{"channel_a": "a", "channel_b": "b", "draw": 0, "lift": 1.0}],
        "creative_summary": [{"creative": "c", "channel": "a", "spend": 1.0,
                              "incremental_outcome": 1.0, "roi": 1.0, "relative_effect": 1.0,
                              "relative_effect_low": 0.9, "relative_effect_high": 1.1,
                              "probability_above_channel": 0.5,
                              "estimated_from": "own spend and attributes", "flags": ""}],
    }
    write_export(export, tmp_path)
    lines = (tmp_path / "channel_summary.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "channel,spend,incremental_outcome,roi,mroi,geo"
    assert lines[1].endswith(",") and lines[2].endswith(",g1")
    assert (tmp_path / "interactions.csv").read_text(encoding="utf-8").splitlines()[0] == \
        "channel_a,channel_b,lift,source"
    assert (tmp_path / "interaction_draws.csv").exists()
    assert (tmp_path / "creative_summary.csv").exists()
    assert not (tmp_path / "creative_attributes_effects.csv").exists()


def test_supplied_interactions_are_marked_input(tmp_path):
    src = ROOT / "data" / "meridian_sample"
    for f in src.iterdir():
        shutil.copy(f, tmp_path / f.name)
    (tmp_path / "interactions.csv").write_text("channel_a,channel_b,lift\ntv,search,1000\n",
                                              encoding="utf-8")
    r = MMMResults.load(tmp_path)
    (i,) = r.interactions
    assert i == Interaction("tv", "search", 1000.0)
    assert i.source == "input" and i.lift_at(3) == 1000.0
    s = r.synergy(i)
    assert "lift_ci" not in s and s["note"].startswith("Supplied")


def test_interaction_draws_must_match_curve_draws(tmp_path):
    for f in HB_EXPORT.iterdir():
        shutil.copy(f, tmp_path / f.name)
    path = tmp_path / "interaction_draws.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(l for l in lines if ",99," not in l) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="interaction_draws.csv has 99 draws"):
        MMMResults.load(tmp_path)


# ------------------------------------------------------------ fingerprints

def test_fingerprint_ignores_line_endings(tmp_path):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    a.write_bytes(b"x,y\n1,2\n")
    b.write_bytes(b"x,y" + bytes((13, 10)) + b"1,2" + bytes((13, 10)))
    assert data_fingerprint(a)["sha256"] == data_fingerprint(b)["sha256"]
    assert not fingerprints_differ(data_fingerprint(a), data_fingerprint(b))
    assert not fingerprints_differ(None, data_fingerprint(a))


def test_hb_and_its_benchmark_share_a_fingerprint(hb):
    bench = Benchmark.load(HB / "arima_hb")
    assert hb.data_fingerprint == bench.data_fingerprint == data_fingerprint(HB / "weekly.csv")
    assert media_adds("hb", hb, bench)["comparable"] is True


def test_media_adds_refuses_different_data(hb):
    bench = replace(Benchmark.load(HB / "arima_hb"),
                    data_fingerprint={"sha256": "0" * 64, "file": "other.csv"})
    out = media_adds("hb", hb, bench)
    assert out["comparable"] is False and "different data" in out["text"]


def test_compare_models_refuses_different_data(hb):
    pymc = MMMResults.load(ROOT / "data" / "pymc_sample")
    other = replace(pymc, data_fingerprint={"sha256": "f" * 64, "file": "weekly.csv"})
    with pytest.raises(ValueError, match="fitted on different data"):
        compare_models({"hb": hb, "pymc": other})


def test_compare_models_warns_when_a_fingerprint_is_missing(hb):
    pymc = MMMResults.load(ROOT / "data" / "pymc_sample")
    assert pymc.data_fingerprint is None
    out = compare_models({"hb": hb, "pymc": pymc})
    assert any("recorded no data fingerprint" in w for w in out["warnings"])


def test_models_json_for_sample_b():
    ms = ModelSet.load(read_models_json(HB / "models.json"))
    assert ms.names == ["hb"] and list(ms.benchmarks) == ["arima"]
    assert ms.model_health("hb")["what_media_adds"]["comparable"] is True


def _assert_sample_truth(actual, expected):
    """Allow platform rounding only in floating-point values, never in the seed."""
    assert type(actual) is type(expected)
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys()
        for key in expected:
            _assert_sample_truth(actual[key], expected[key])
    elif isinstance(expected, list):
        assert len(actual) == len(expected)
        for a, b in zip(actual, expected):
            _assert_sample_truth(a, b)
    elif isinstance(expected, float):
        assert actual == pytest.approx(expected, rel=1e-12, abs=0)
    else:
        assert actual == expected


def test_sample_b_regenerates_from_its_seed(tmp_path):
    """data/hb matches the generator apart from floating-point rounding in truth.json."""
    pytest.importorskip("numpy")
    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_hb_data as gen

    gen.write_dataset(gen.simulate(gen.SAMPLE_SEED, noise_sd=gen.SAMPLE_NOISE_SD), tmp_path,
                      sampling=gen.SAMPLE_SAMPLING)
    _assert_sample_truth(
        json.loads((tmp_path / "truth.json").read_text(encoding="utf-8")),
        json.loads((HB / "truth.json").read_text(encoding="utf-8")),
    )
    for name in ("weekly.csv", "creatives.csv", "hb_config.json"):
        a = (tmp_path / name).read_bytes().replace(bytes((13, 10)), bytes((10,)))
        b = (HB / name).read_bytes().replace(bytes((13, 10)), bytes((10,)))
        assert a == b, name


@pytest.mark.parametrize("seed, n_geos", [("sample", 8), ("synergy", 4)])
def test_truth_uses_the_exporters_definitions(tmp_path, seed, n_geos):
    """The true parameters run through the exporter's own forward pass give
    exactly truth.json's ROI and synergy lift: same weeks, geos, spend and
    counterfactual, so recovery tests compare like with like."""
    np = pytest.importorskip("numpy")
    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_hb_data as gen

    s = gen.SAMPLE_SEED if seed == "sample" else gen.RECOVERY_SEEDS[seed]
    ds = gen.simulate(s, n_geos=n_geos,
                      noise_sd=gen.SAMPLE_NOISE_SD if seed == "sample" else 0.03)
    cfg = gen.write_dataset(ds, tmp_path)
    spec = hb_export.parse_hb_config(cfg, tmp_path)
    data = hb_export.prepare(spec, hb_export.read_panel(spec))
    t, i = ds["truth"], ds["internal"]
    order = [list(gen.GEO_NAMES).index(g) for g in data["geos"]]
    size, ym = i["size"][order], data["ymean"]
    params = {"alpha": np.array([i["alpha"][c] for c in data["channels"]]),
              "lam": np.array([i["lam"][c] for c in data["channels"]]),
              "beta": np.stack([i["beta_g"][c][order] * size / ym for c in data["channels"]], 1),
              "gamma": [(i["synergy"] * size / ym)[:, None]]}
    w = np.array([i["weights"][n] for n in data["creatives"]])
    _, effects, syn = hb_export.media_terms(np, data, params, w)
    per = data["period"]
    for c, name in enumerate(data["channels"]):
        spend = sum(data["spend"][col][:, per].sum() for col in data["cols_of"][name])
        roi = (ym[:, None] * effects[c])[:, per].sum() / spend
        assert roi == pytest.approx(t["roi"][name], rel=1e-6), name
    lift = (ym[:, None] * syn[0])[:, per].sum()
    assert lift == pytest.approx(t["synergy_lift"]["tv x search"], rel=1e-6)


def _by_creative(folder: Path, config: dict, split: list[str], whole: list[str]) -> dict:
    """Business B's data, prepared for the fit: one spend column per creative
    for the channels in ``split``, and one column for each in ``whole``."""
    columns = config["creatives"]["spend_columns"]
    with (HB / "weekly.csv").open(encoding="utf-8", newline="") as f:
        weeks = list(csv.DictReader(f))
    for row in weeks:
        row.update({f"{ch}_spend": sum(float(row[c]) for c, (of, _) in columns.items() if of == ch)
                    for ch in ("social", "tv")})
    with (HB / "creatives.csv").open(encoding="utf-8", newline="") as f:
        attributes = [row for row in csv.DictReader(f) if row["channel"] in split]
    folder.mkdir()
    for name, rows in (("weekly.csv", weeks), ("creatives.csv", attributes)):
        if rows:
            with (folder / name).open("w", encoding="utf-8", newline="") as f:
                table = csv.DictWriter(f, list(rows[0]))
                table.writeheader()
                table.writerows(rows)
    cfg = {k: v for k, v in config.items() if k not in ("creatives", "interactions")}
    cfg["channel_columns"] = {f"{ch}_spend": ch for ch in whole}
    if split:
        cfg["creatives"] = {**config["creatives"], "spend_columns": {c: v for c, v in columns.items() if v[0] in split}}
    spec = hb_export.parse_hb_config(cfg, folder)
    return hb_export.prepare(spec, hb_export.read_panel(spec))


@pytest.mark.parametrize("effect_prior", ["default", "roi"])
@pytest.mark.parametrize("split, whole, creatives", [(["tv"], ["search", "social"], 3), (["social"], ["search", "tv"], 4),
                                                     (["social", "tv"], ["search"], 7), (["social", "tv"], [], 7)])
def test_splitting_a_channels_spend_doesnt_drop_it_from_the_prior_check(tmp_path, config, split, whole, creatives,
                                                                        effect_prior):
    """The check counted a creative's spend as zero, so a model could fail that
    should pass, and pass that should fail. The same spend gives the same
    range now, but for what the creatives' own weights add."""
    pytest.importorskip("numpy")
    from rapid_mmm import priors
    config = {**config, "model_spec": {**config["model_spec"], "effect_prior": effect_prior}}
    one = _by_creative(tmp_path / "one_column_each", config, [], split + whole)
    many = _by_creative(tmp_path / "by_creative", config, split, whole)
    assert (len(one["creatives"]), len(many["creatives"])) == (0, creatives)
    a, b = (priors.hb_prior_check(d, seed=1)["gate"]["media_share"] for d in (one, many))
    assert [*b["ci"], b["median"]] == pytest.approx([*a["ci"], a["median"]], rel=0.03)


def test_the_prior_check_draws_the_creatives_weights_as_the_model_does(tmp_path, config):
    """A creative's log weight is what its attributes add, sd 0.3 for each, plus
    a part of its own, whose scale is a half-normal of 0.15, unless too little
    is known of it. A channel's weights average 1 over its spend. Only these
    draws are new: a model without creatives is checked as before."""
    np = pytest.importorskip("numpy")
    from rapid_mmm import priors
    one = _by_creative(tmp_path / "one_column_each", config, [], ["search", "social", "tv"])
    many = _by_creative(tmp_path / "by_creative", config, ["social", "tv"], ["search"])
    before, drawn = priors.hb_prior_draws(one, 4000, 1), priors.hb_prior_draws(many, 4000, 1)
    assert "creative_weight" not in before
    for name in before:
        assert np.allclose(drawn[name], before[name]), name
    by_channel = drawn["creative_weight"] @ many["share_mat"].T                  # draws, channels
    assert np.allclose(by_channel, [0, 1, 1])                                    # search has no creatives
    log = dict(zip(many["creatives"], np.log(drawn["creative_weight"]).T))
    assert np.std(log["tv_promo_30s"] - log["tv_brand_30s"]) == pytest.approx((0.3 ** 2 + 2 * 0.15 ** 2) ** 0.5, rel=0.05)
    # Two static ones: the attributes add the same to both, and social_static_b is too small for a part of its own.
    assert "social_static_b" not in many["free_creatives"]
    static, video = (np.abs(log[f"social_{a}"] - log[f"social_{b}"]) for a, b in (("static_a", "static_b"),
                                                                                 ("video_15s", "video_6s")))
    assert np.mean(static ** 2) ** 0.5 == pytest.approx(0.15, rel=0.05)
    # The scale is drawn once for all creatives, and is often small: a fixed one gives a median of 0.10 here, and
    # one for each creative no correlation.
    assert np.median(static) < 0.08 and np.corrcoef(static, video)[0, 1] > 0.2


def test_the_prior_check_uses_each_draws_own_weights(tmp_path, config):
    """Weights of 1, or another draw's, move the range by less than 2%, so
    the range alone can't tell them apart."""
    np = pytest.importorskip("numpy")
    from rapid_mmm import priors
    data = _by_creative(tmp_path / "by_creative", config, ["social", "tv"], ["search"])
    drawn, train, share = priors.hb_prior_draws(data, 20, 1), data["train"], []
    for i in range(20):
        params = {name: drawn[name][i] for name in ("alpha", "lam", "beta")}
        effects = hb_export.media_terms(np, data, params, drawn["creative_weight"][i])[1]
        share.append((effects[:, :, train] * data["ymean"][None, :, None]).sum() / data["y"][:, train].sum())
    assert priors.hb_prior_check(data, 20, 1)["share_draws_mean"] == pytest.approx(np.mean(share), rel=1e-9)


def test_creatives_without_their_weights_are_an_error(tmp_path, config):
    """Their spend counted as zero, and nothing said so."""
    np = pytest.importorskip("numpy")
    data = _by_creative(tmp_path / "by_creative", config, ["tv"], ["search", "social"])
    with pytest.raises(hb_export.InternalError, match="pass their weights"):
        hb_export.column_weights(np, data, None)


def test_export_weeks_are_the_whole_period_holdout_included(tmp_path):
    """2026-12-19 (v0.10.0 to v0.12 left the holdout out): with a holdout
    inside the analysis period, the export's totals, ROI and contributions
    cover the whole period, held-out weeks included, by the shared rule
    (the real-fit version is in test_hb_fit.py, -m hb)."""
    np = pytest.importorskip("numpy")
    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_hb_data as gen

    ds = gen.simulate(gen.RECOVERY_SEEDS["synergy"], n_geos=3, n_weeks=60,
                      analysis_weeks=20, holdout_weeks=8)
    cfg = gen.write_dataset(ds, tmp_path)
    spec = hb_export.parse_hb_config(cfg, tmp_path)
    data = hb_export.prepare(spec, hb_export.read_panel(spec))
    period, train = np.asarray(data["period"]), np.asarray(data["train"])
    assert period.sum() == 20 and (period & ~train).sum() == 8   # the holdout sits in the period
    weeks = hb_export.export_weeks(data)
    assert weeks.sum() == 20 and (weeks == period).all()
    assert (weeks & ~train).sum() == 8                            # the held-out weeks are in
    data["period"] = np.zeros_like(period)
    with pytest.raises(ValueError, match="no weeks"):
        hb_export.extract(data, {"x": np.zeros((4, 1))}, {}, spec)
