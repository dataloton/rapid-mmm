"""Evidence that isn't an MMM: the no-media ARIMA benchmark and MTA.

Hand-checkable attribution, the channel mapping, the benchmark export
(parsed without statsmodels, plus one real fit under ``pytest -m arima``),
"what media adds", and that neither kind of evidence ever enters the
models' agreement verdicts, ranking or optimiser.
"""

import csv
import json
import random
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from rapid_mmm import arima_benchmark as ab
from rapid_mmm import mta
from rapid_mmm.compare import compare_models
from rapid_mmm.evidence import (NOT_MEASURABLE, Benchmark, MTAEvidence, media_adds,
                                   mta_crosscheck)
from rapid_mmm.export_common import fit_stats
from rapid_mmm.models import ModelSet

from fit_data import WEEKS, config_for, perturb_holdout, write_weekly_csv

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def P(path, conv, non=0, rev=None):
    return {"path": mta.parse_path(path), "conversions": conv,
            "revenue": 10 * conv if rev is None else rev, "non_conversions": non}


@pytest.fixture(scope="module")
def ms():
    # Sample A, with its benchmark and MTA (v0.12: no longer the default).
    return ModelSet.from_env({"MMM_DATA_DIR": str(DATA)})


# ------------------------------------------------------------ attribution

def test_last_click_and_linear_by_hand():
    paths = [P("A>B", 1), P("B", 1), P("A>A>C", 3)]
    assert mta.last_click(paths) == {"B": 2, "C": 3}
    lin = mta.linear(paths)
    assert lin == pytest.approx({"A": 0.5 + 2, "B": 0.5 + 1, "C": 1})
    assert mta.linear(paths, "revenue")["A"] == pytest.approx(25)


def test_shapley_on_conversion_rates_by_hand():
    # Journeys: A>B 4 (3 convert), B 4 (2 convert), A 4 (1 converts).
    # v(A) = 1/4, v(B) = 2/4, v(AB) = 6/12.
    # phi_A = (v(A) - 0)/2 + (v(AB) - v(B))/2 = 1/8; phi_B = 3/8; sum = v(AB).
    # Times 12 journeys: A 1.5, B 4.5 of the 6 conversions.
    paths = [P("A>B", 3, 1), P("B", 2, 2), P("A", 1, 3)]
    assert mta.shapley_rate_values(paths) == pytest.approx({"A": 1 / 8, "B": 3 / 8})
    credit, clipped = mta.shapley(paths)
    assert credit == pytest.approx({"A": 1.5, "B": 4.5}) and clipped == []
    assert mta.shapley(paths, "revenue")[0] == pytest.approx({"A": 15, "B": 45})


def test_shapley_negative_value_gets_no_credit():
    # A's journeys never convert and A>B converts worse than B alone:
    # phi_A = (0 - 0)/2 + (5/30 - 1/2)/2 = -1/6, so A gets nothing.
    paths = [P("A", 0, 10), P("B", 5, 5), P("A>B", 0, 10)]
    assert mta.shapley_rate_values(paths)["A"] == pytest.approx(-1 / 6)
    credit, clipped = mta.shapley(paths)
    assert credit == pytest.approx({"A": 0, "B": 5}) and clipped == ["A"]
    _, warnings = mta.attribute_paths(paths, has_null=True)
    assert "negative" in warnings[0]


def _rate_brute_force(paths, key="conversions"):
    from itertools import combinations
    from math import factorial

    players = sorted({c for p in paths for c in p["path"]})
    n = len(players)

    def v(s):
        inside = [p for p in paths if set(p["path"]) <= s]
        j = sum(p["conversions"] + p["non_conversions"] for p in inside)
        return sum(p[key] for p in inside) / j if j else 0.0

    out = {}
    for i in players:
        others = [c for c in players if c != i]
        out[i] = sum(factorial(k) * factorial(n - k - 1) / factorial(n)
                     * (v(set(s) | {i}) - v(set(s)))
                     for k in range(n) for s in combinations(others, k))
    return out


def test_shapley_rates_match_the_coalition_formula():
    rng = random.Random(5)
    for _ in range(15):
        paths = [P(">".join(rng.choice("ABCDEF") for _ in range(rng.randint(1, 4))),
                   rng.randint(0, 9), rng.randint(0, 30), rev=rng.uniform(0, 500))
                 for _ in range(30)]
        for key in ("conversions", "revenue"):
            fast = mta.shapley_rate_values(paths, key)
            assert fast == pytest.approx(_rate_brute_force(paths, key))
            journeys = sum(p["conversions"] + p["non_conversions"] for p in paths)
            assert sum(fast.values()) * journeys == pytest.approx(sum(p[key] for p in paths))
            credit, _ = mta.shapley(paths, key)
            assert sum(credit.values()) == pytest.approx(sum(p[key] for p in paths))


def test_shapley_channel_limit():
    paths = [P(chr(65 + i), 1, 1) for i in range(13)]
    with pytest.raises(ValueError, match="12"):
        mta.shapley(paths)


def test_path_level_shapley_by_hand():
    # The fallback: v({A}) = 0, v({B}) = 1, v({A,B}) = 2, so A 0.5 and B 1.5,
    # the same as linear with repeat touches removed.
    paths = [P("A>B", 1), P("B", 1)]
    assert mta.shapley_path_level(paths) == pytest.approx({"A": 0.5, "B": 1.5})
    assert mta.shapley_brute_force(paths) == pytest.approx({"A": 0.5, "B": 1.5})
    assert mta.shapley_path_level([P("A>A>B", 2)]) == pytest.approx({"A": 1, "B": 1})
    assert mta.linear([P("A>B", 2)]) == mta.shapley_path_level([P("A>B", 2)])


def test_path_level_shapley_matches_the_coalition_formula():
    rng = random.Random(4)
    for _ in range(20):
        paths = [P(">".join(rng.choice("ABCDE") for _ in range(rng.randint(1, 4))),
                   rng.randint(0, 9), rev=rng.uniform(0, 500)) for _ in range(25)]
        for key in ("conversions", "revenue"):
            fast = mta.shapley_path_level(paths, key)
            assert fast == pytest.approx(mta.shapley_brute_force(paths, key))
            assert sum(fast.values()) == pytest.approx(sum(p[key] for p in paths))


def test_markov_removal_effects_by_hand():
    # start->A 4, start->B 2; A->B 2, A->null 2; B->conv 2, B->null 2.
    # P(conv) = 4/6 * 1/2 * 1/2 + 2/6 * 1/2 = 1/3.
    # Without A: 2/6 * 1/2 = 1/6, effect 1/2. Without B: 0, effect 1.
    paths = [P("A>B", 1, 1), P("B", 1, 1), P("A", 0, 2)]
    ch, counts = mta.markov_chain(paths)
    assert mta.p_conversion(ch, counts) == pytest.approx(1 / 3)
    assert mta.removal_effects(paths) == pytest.approx({"A": 0.5, "B": 1.0})
    # Two conversions shared 1:2.
    assert mta.markov(paths) == pytest.approx({"A": 2 / 3, "B": 4 / 3})


def test_markov_handles_loops():
    # A repeats: a self-transition the linear solve must handle.
    paths = [P("A>A>B", 2, 2), P("B", 1, 3)]
    re = mta.removal_effects(paths)
    assert re["B"] == pytest.approx(1.0) and 0 < re["A"] < 1
    assert sum(mta.markov(paths).values()) == pytest.approx(3)


def test_no_non_conversions_labels_markov_and_shapley():
    paths = [P("A>B", 1), P("B", 1)]
    att, warnings = mta.attribute_paths(paths, has_null=False)
    assert mta.MARKOV_INFLATED in att and "markov" not in att
    assert mta.SHAPLEY_PATH_LEVEL in att and "shapley" not in att
    assert att[mta.SHAPLEY_PATH_LEVEL]["A"]["conversions"] == pytest.approx(0.5)
    export = mta.build(att, {"A": 10, "B": 10}, None, "paths: x.csv", has_null=False,
                       method_warnings=warnings)
    assert {r["method"] for r in export["attribution"]} == set(
        export["model_info"]["methods"]) == {
        "last_click", "linear", mta.MARKOV_INFLATED, mta.SHAPLEY_PATH_LEVEL}
    w = export["model_info"]["warnings"]
    assert "inflated" in w[0] and any("path-level" in x for x in w)
    # With non-converting journeys, the plain names.
    att, _ = mta.attribute_paths([P("A>B", 1, 1), P("B", 1, 3)], has_null=True)
    assert set(att) == {"last_click", "linear", "markov", "shapley"}


# ---------------------------------------------------------------- mapping

def test_mapping_many_to_one_and_not_in_mmm():
    by = {"linear": {"g": {"conversions": 3, "revenue": 30}, "b": {"conversions": 1,
                                                                   "revenue": 10},
                     "email": {"conversions": 2, "revenue": 20}}}
    spend = {"g": 5, "b": 3, "email": 1}
    out, not_in, warnings = mta.apply_mapping(by, spend, {"g": "search", "b": "search",
                                                          "email": None})
    assert out["linear"] == {"search": {"conversions": 4, "revenue": 40, "spend": 8}}
    assert not_in == ["email"] and warnings == []
    # A channel left out of the mapping is not in the MMMs either.
    _, not_in, _ = mta.apply_mapping(by, spend, {"g": "search"})
    assert not_in == ["b", "email"]
    with pytest.raises(ValueError, match="radio"):
        mta.apply_mapping(by, spend, {"radio": "tv"})
    # No mapping: names pass through.
    out, not_in, _ = mta.apply_mapping(by, spend, None)
    assert set(out["linear"]) == {"g", "b", "email"} and not_in == []


def _write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return path


def test_import_paths_cli(tmp_path, capsys):
    paths = _write(tmp_path / "p.csv", ["path", "conversions", "revenue", "non_conversions"],
                   [["g>m", 1, 100, 1], ["m", 0, 0, 5], ["g", 2, 200, 2]])
    spend = _write(tmp_path / "s.csv", ["channel", "spend"], [["g", 100], ["m", 50]])
    (tmp_path / "map.json").write_text('{"g": "search", "m": "social"}', encoding="utf-8")
    mta.main(["--paths", str(paths), "--spend", str(spend), "--mapping",
              str(tmp_path / "map.json"), "--out", str(tmp_path / "out"), "--period",
              "2026-01-01/2026-06-30", "--currency", "USD"])
    assert "Wrote MTA evidence" in capsys.readouterr().out
    e = MTAEvidence.load(tmp_path / "out")
    assert e.methods == ("last_click", "linear", "markov", "shapley")
    # g>m ends on social; g alone converts twice.
    assert e.channels["search"]["last_click"] == {"attributed_conversions": 2,
                                                  "attributed_revenue": 200, "spend": 100}
    for meth in e.methods:
        assert sum(c[meth]["attributed_conversions"] for c in e.channels.values()) == \
            pytest.approx(3)


def test_import_needs_spend_for_paths_and_reads_pre_attributed(tmp_path):
    paths = _write(tmp_path / "p.csv", ["path", "conversions", "revenue"], [["g", 1, 9]])
    with pytest.raises(ValueError, match="--spend"):
        mta.import_mta(paths=paths)
    with pytest.raises(ValueError, match="either"):
        mta.import_mta()
    pre = _write(tmp_path / "a.csv", ["channel", "model", "attributed_conversions",
                                      "attributed_revenue", "spend"],
                 [["google", "data_driven", 10, 900, 100], ["bing", "data_driven", 2, 100, 20],
                  ["meta", "data_driven", 3, 60, 80]])
    (tmp_path / "m.json").write_text('{"google": "search", "bing": "search", "meta": "social"}',
                                     encoding="utf-8")
    export = mta.import_mta(attributed=pre, mapping=tmp_path / "m.json")
    rows = {r["channel"]: r for r in export["attribution"]}
    assert rows["search"]["attributed_revenue"] == 1000 and rows["search"]["spend"] == 120
    assert export["model_info"]["methods"] == ["data_driven"]


@pytest.mark.parametrize("text", ["a>>b", ">a", ""])
def test_bad_paths(text):
    with pytest.raises(ValueError):
        mta.parse_path(text)


# -------------------------------------------------------------- cross-check

def test_crosscheck_ratios_and_not_measurable(ms):
    x = mta_crosscheck(ms.mta["mta"], ms.models)
    rows = {r["channel"]: r for r in x["channels"]}
    tv = rows["tv"]
    assert tv["measurable"] is False and NOT_MEASURABLE in tv["note"]
    assert "ratio" not in tv and "mta" not in tv          # not a zero
    s = rows["search"]
    for meth, a in s["mta"].items():
        for m, r in ms.models.items():
            assert s["ratio"][meth][m] == pytest.approx(  # switch-off ROI (v0.9)
                a["roas"] / r.channel_roi("search")["roi"])
    # The synthetic data's story: search over-credited, social under-credited.
    # One exception since v0.9 (definition change, not data): Meridian's
    # switch-off ROI includes its supplied synergy, so its Markov search ratio
    # went from 1.553 to 1.553 x 3.5/3.8 = 1.430, read as "similar".
    assert s["ratio"]["markov"]["meridian"] == pytest.approx(1.430, abs=5e-4)
    assert s["reading"]["markov"]["meridian"] == "similar"
    assert all(q > 1.5 for meth, d in s["ratio"].items() for m, q in d.items()
               if (meth, m) != ("markov", "meridian"))
    assert all(q < 1 for d in rows["social"]["ratio"].values() for q in d.values())
    assert len(x["caveats"]) == 3 and "correlational" in x["caveats"][0]
    assert any("email" in w for w in x["warnings"])
    with pytest.raises(ValueError, match="radio"):
        mta_crosscheck(ms.mta["mta"], ms.models, method="radio")
    one = mta_crosscheck(ms.mta["mta"], ms.models, method="shapley")
    assert one["methods"] == ["shapley"]


def test_crosscheck_uses_conversions_for_a_non_revenue_mmm(ms):
    r = replace(ms.models["meridian"], outcome="conversions")
    x = mta_crosscheck(ms.mta["mta"], {"m": r})
    s = next(c for c in x["channels"] if c["channel"] == "search")
    a = s["mta"]["linear"]
    assert s["ratio"]["linear"]["m"] == pytest.approx(
        a["conversions_per_spend"] / r.channel_roi("search")["roi"])


# ---------------------------------------------------------- what media adds

def _bench(mape, window=None):
    return Benchmark(model_name="b", engine="", outcome="revenue", currency="USD",
                     holdout_window=window or {"dates": [["2026-05-04", "2026-06-29"]]},
                     primary={"label": "ARIMAX", "exog": ["price"],
                              "fit": {"test": {"mape": mape, "r_squared": 0.3}}},
                     secondary=None)


@pytest.mark.parametrize("bench_mape, verdict", [(0.14, "better"), (0.089, "about the same"),
                                                 (0.06, "worse")])
def test_media_adds_verdicts(ms, bench_mape, verdict):
    r = ms.models["meridian"]                      # holdout MAPE 8.7%
    a = media_adds("meridian", r, _bench(bench_mape))
    assert a["verdict"] == verdict and a["comparable"]
    assert a["mape_improvement"] == pytest.approx(1 - 0.087 / bench_mape, abs=1e-6)
    if verdict == "better":
        assert a["text"].startswith("meridian predicts held-out weeks 38% more accurately "
                                    "than a forecast using the same controls but no media")


def test_not_beating_the_benchmark_warns_and_downgrades(ms):
    import dataclasses
    # v0.12: pymc_sample records no bulk ESS or draw count, so it reads REVIEW.
    # Complete its health block so the downgrade starts from Healthy.
    r0 = ms.models["pymc"]
    r = dataclasses.replace(r0, health={**r0.health, "min_ess_bulk": 1000.0, "draws": 4000})
    assert r.model_health()["verdict"] == "Healthy"
    worse = ModelSet({"pymc": r}, {"b": _bench(0.05)})
    h = worse.model_health()
    assert h["verdict"] == "Usable with caution"
    assert h["what_media_adds"]["verdict"] == "worse"
    assert any("less accurately" in w for w in h["warnings"])
    # Meridian, not Robyn: Robyn reports only its test weeks, which this
    # stand-in benchmark (no weekly forecast rows) can't be rescored on.
    c = compare_models({"pymc": r, "meridian": ms.models["meridian"]},
                       evidence={"b": _bench(0.05)})
    assert any("pymc predicts held-out weeks" in w for w in c["warnings"])
    assert "do not beat" in c["summary"]


def test_different_holdout_is_not_comparable(ms):
    a = media_adds("meridian", ms.models["meridian"],
                   _bench(0.14, {"dates": [["2026-06-01", "2026-06-29"]]}))
    assert a["comparable"] is False and a["verdict"] == "not comparable"


# Robyn is compared on its test weeks only (the second half of the holdout),
# where the benchmark happens to do well: about the same, honestly.
SAMPLE_VERDICTS = {"meridian": "better", "pymc": "better", "robyn": "about the same"}


def test_sample_models_against_the_benchmark(ms):
    for m in ms.names:
        a = ms.model_health(m)["what_media_adds"]
        assert a["verdict"] == SAMPLE_VERDICTS[m], m
        assert a["outcome_only"]["mape_improvement"] > a["mape_improvement"]
    robyn = ms.model_health("robyn")["what_media_adds"]
    assert "5 of the benchmark's held-out weeks" in robyn["weeks_compared"]
    assert robyn["holdout_clean"] is False and "favours robyn" in robyn["holdout_caveat"]
    assert "holdout_clean" not in ms.model_health("pymc")["what_media_adds"]


# ------------------------------------------------- evidence stays out of verdicts

def test_evidence_never_enters_verdicts(ms):
    plain = compare_models(ms.models)
    full = compare_models(ms.models, evidence=ms.evidence)
    for key in ("channels", "ranking", "optimizer", "fit"):
        assert full[key] == plain[key]
    assert {m["model"] for m in full["models"]} == set(ms.names)
    assert "benchmark" in full and "mta" in full and "benchmark" not in plain
    assert full["summary"].startswith(plain["summary"])
    assert "Other evidence, not part of the verdicts" in full["summary"]


def test_channel_tools_refuse_evidence(ms, monkeypatch):
    from rapid_mmm import server
    monkeypatch.setenv("MMM_DATA_DIR", str(DATA))     # sample A, as `ms`
    server.get_models.cache_clear()

    assert ms.names == ["meridian", "pymc", "robyn"] and ms.default == "meridian"
    for name, word in (("arima", "benchmark"), ("mta", "attribution")):
        with pytest.raises(ValueError, match=word):
            ms.get(name)
        with pytest.raises(ValueError, match="not an MMM"):
            server.get_channel_roi("search", model=name)
        with pytest.raises(ValueError, match="not an MMM"):
            server.optimize_budget(model=name)
    with pytest.raises(ValueError, match="not an MMM"):
        server.compare_models(models=["meridian", "mta"])


def test_evidence_only_is_not_a_model_set(tmp_path):
    (tmp_path / "models.json").write_text(json.dumps({"a": str(DATA / "arima_sample")}),
                                          encoding="utf-8")
    with pytest.raises(ValueError, match="no MMMs"):
        ModelSet.from_env({"MMM_DATA_DIR": str(tmp_path)})


# ----------------------------------------------------- benchmark (no statsmodels)

@pytest.fixture
def config(tmp_path):
    start = write_weekly_csv(tmp_path / "weekly.csv")
    return config_for(tmp_path / "weekly.csv", start)


def test_read_series_reads_a_file_saved_as_csv_utf8(config):
    """Excel's "CSV UTF-8" starts the file with a byte-order mark, which
    sticks to the first column's name (the date here) unless the file is
    read as utf-8-sig, as the other readers do."""
    path = Path(config["csv_path"])
    plain = ab.read_series(config)
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    assert path.read_text(encoding="utf-8").startswith("\ufeffweek,")
    assert ab.read_series(config) == plain


def test_read_series_and_holdout(config):
    s = ab.read_series(config)
    assert len(s["dates"]) == WEEKS and s["n_train"] == WEEKS - 8
    assert s["controls"] == ["price_index"] and s["seasonal"] is False
    assert "two full years" in " ".join(s["notes"]) and "2 geos" in s["notes"][0]
    with open(config["csv_path"], newline="", encoding="utf-8") as f:
        first = [r for r in csv.DictReader(f) if r["week"] == s["dates"][0]]
    assert s["y"][0] == pytest.approx(sum(float(r["revenue"]) for r in first))
    assert s["exog"][0][0] == pytest.approx(
        sum(float(r["price_index"]) for r in first) / len(first))


def test_holdout_rules():
    dates = [f"2025-{m:02d}-01" for m in range(1, 13)] + [f"2026-{m:02d}-01"
                                                          for m in range(1, 13)]
    w, n = ab.split_holdout({"dates": [["2026-10-01", "2026-12-01"]]}, dates)
    assert n == 21 and w == {"dates": [["2026-10-01", "2026-12-01"]]}
    with pytest.raises(ValueError, match="needs the config's holdout"):
        ab.split_holdout(None, dates)
    with pytest.raises(ValueError, match="last date"):
        ab.split_holdout({"dates": [["2026-05-01", "2026-06-01"]]}, dates)
    with pytest.raises(ValueError, match="single"):
        ab.split_holdout({"dates": [["2026-10-01", "2026-10-01"],
                                    ["2026-12-01", "2026-12-01"]]}, dates)
    with pytest.raises(ValueError, match="too few"):
        ab.split_holdout({"dates": [["2025-03-01", "2026-12-01"]]}, dates)


def test_order_grids():
    assert len(ab.order_grid(1)) == 9 and all(o[1] == 1 for o in ab.order_grid(1))
    assert ab.seasonal_grid(False) == [(0, 0, 0, 0)]
    assert ab.seasonal_grid(True)[0][:3] == (0, 0, 0)   # first: no seasonal term
    assert {s[3] for s in ab.seasonal_grid(True)} == {ab.SEASON}


def _fake(n_train, n_test, scale):
    return {"label": "ARIMAX(1, 0, 0) on price_index, no media", "exog": ["price_index"],
            "order": [1, 0, 0], "seasonal_order": [0, 0, 0, 0], "aic": 10.0, "n_fits": 9,
            "n_failed": 1, "train_fitted": [100.0 * scale] * (n_train - 1),
            "forecast": [100.0 * scale] * n_test, "lower": [90.0] * n_test,
            "upper": [110.0 * scale] * n_test}


def test_export_round_trip_without_statsmodels(config, tmp_path):
    s = ab.read_series(config)
    export = ab.build_export(s, _fake(s["n_train"], 8, 1.0), _fake(s["n_train"], 8, 1.1),
                             "test engine", currency="USD")
    info = export["model_info"]
    assert info["kind"] == "benchmark" and info["holdout_window"] == s["window"]
    assert info["primary"]["fit"]["test"] == fit_stats(s["y"][s["n_train"]:], [100.0] * 8)
    out = ab.write_benchmark(export, tmp_path / "b")
    b = Benchmark.load(out)
    assert len(b.forecast) == 8 and b.forecast[0]["date"] == s["window"]["dates"][0][0]
    assert b.forecast[0]["forecast_arima"] == pytest.approx(110.0)
    assert b.primary["n_failed"] == 1 and b.secondary["label"].startswith("ARIMAX")
    assert b.describe()["kind"] == "benchmark"


def test_missing_statsmodels_is_a_clear_error(monkeypatch, config):
    import builtins

    real = builtins.__import__

    def fake(name, *a, **k):
        if name.startswith("statsmodels"):
            raise ImportError(name)
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake)
    with pytest.raises(ab.StatsmodelsNotAvailable, match=r"rapid-mmm\[arima\]"):
        ab.run(config)


@pytest.mark.arima
def test_real_arima_benchmark_fit(config, tmp_path, capsys):
    pytest.importorskip("statsmodels")
    (tmp_path / "cfg.json").write_text(json.dumps(config), encoding="utf-8")
    ab.main(["--config", str(tmp_path / "cfg.json"), "--out", str(tmp_path / "b"),
             "--currency", "USD"])
    assert "Wrote benchmark" in capsys.readouterr().out
    b = Benchmark.load(tmp_path / "b")
    assert b.primary["exog"] == ["price_index"] and b.secondary["exog"] == []
    assert b.primary["label"].startswith("ARIMAX") and "no media" in b.primary["label"]
    assert b.primary["n_fits"] == 9 and b.engine.startswith("statsmodels")
    assert len(b.forecast) == 8
    assert all(r["lower"] <= r["forecast"] <= r["upper"] for r in b.forecast)
    # The price control helps: the ARIMAX forecasts the holdout better.
    assert b.primary["fit"]["test"]["mape"] < b.secondary["fit"]["test"]["mape"]
    _check_forecast_metrics(tmp_path / "b")


@pytest.mark.arima
def test_arima_benchmark_has_no_holdout_leakage(config):
    """Changing the held-out weeks' outcomes must not change the forecast of
    them: the order search and the fit see the training weeks only. The fit
    is deterministic, so the forecasts must match exactly."""
    pytest.importorskip("statsmodels")
    before = ab.read_series(config)
    start = before["window"]["dates"][0][0]
    assert perturb_holdout(config["csv_path"], start) == 8 * 2   # 8 weeks x 2 geos
    after = ab.read_series(config)
    n = before["n_train"]
    assert after["y"][:n] == before["y"][:n]
    assert all(b > a for a, b in zip(before["y"][n:], after["y"][n:]))  # the change took
    for use_exog in (True, False):
        a, b = ab.fit_forecast(before, use_exog), ab.fit_forecast(after, use_exog)
        assert (a["order"], a["seasonal_order"]) == (b["order"], b["seasonal_order"])
        for k in ("forecast", "lower", "upper", "train_fitted"):
            assert b[k] == pytest.approx(a[k], rel=1e-9), (use_exog, k)


# ------------------------------------------- holdout metrics match their files

def _check_predictions(folder: Path) -> None:
    info = json.loads((folder / "model_info.json").read_text(encoding="utf-8"))
    with (folder / "holdout_predictions.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    got = fit_stats([float(r["actual"]) for r in rows], [float(r["predicted"]) for r in rows])
    want = info["health"]["fit"]["national"]["test"]
    for k in ("r_squared", "mape", "wmape"):
        assert got[k] == pytest.approx(want[k], rel=1e-6, abs=1e-9), (folder, k)
    window = info["health"]["holdout_window"]["dates"]
    assert all(any(a <= r["date"] <= b for a, b in window) for r in rows)


def _check_forecast_metrics(folder: Path) -> None:
    info = json.loads((folder / "model_info.json").read_text(encoding="utf-8"))
    with (folder / "holdout_forecast.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    actual = [float(r["actual"]) for r in rows]
    for which, col in (("primary", "forecast"), ("secondary", "forecast_arima")):
        if not info.get(which):
            continue
        got = fit_stats(actual, [float(r[col]) for r in rows])
        for k in ("r_squared", "mape", "wmape"):
            assert got[k] == pytest.approx(info[which]["fit"]["test"][k], rel=1e-9), \
                (folder, which, k)


def test_every_holdout_file_matches_its_metrics(tmp_path):
    from rapid_mmm import robyn_export as rx
    from rapid_mmm.export_common import write_export

    preds = sorted(DATA.glob("*/holdout_predictions.csv"))
    assert {p.parent.name for p in preds} == {"meridian_sample", "pymc_sample", "robyn_sample"}
    # And one written by the Robyn exporter from a real Robyn run.
    raw, job, extras = rx.load_saved(ROOT / "tests" / "fixtures" / "robyn_3_12_1")
    out = write_export(rx.extract(raw, job, extras), tmp_path / "robyn")
    for folder in [p.parent for p in preds] + [out]:
        _check_predictions(folder)
    forecasts = sorted(DATA.glob("*/holdout_forecast.csv"))
    assert [p.parent.name for p in forecasts] == ["arima_sample"]
    for p in forecasts:
        _check_forecast_metrics(p.parent)


def test_samples_regenerate_identically(tmp_path, monkeypatch):
    """The committed evidence samples are what the generator writes."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "gen", ROOT / "scripts" / "generate_synthetic_data.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    copy = tmp_path / "data"
    shutil.copytree(DATA, copy)
    monkeypatch.setattr(gen, "DATA", copy)
    gen.write_arima()
    gen.write_mta()
    for rel in ("arima_sample/model_info.json", "arima_sample/holdout_forecast.csv",
                "mta_sample/model_info.json", "mta_sample/attribution.csv",
                "mta_paths_sample.csv"):
        # Line endings aside: a Windows checkout may turn LF into CRLF.
        def lf(path):
            return path.read_bytes().replace(bytes((13, 10)), bytes((10,)))
        assert lf(copy / rel) == lf(DATA / rel), rel
    assert "Synthetic" in json.loads((DATA / "mta_sample" / "model_info.json")
                                     .read_text(encoding="utf-8"))["notes"]["data"]
