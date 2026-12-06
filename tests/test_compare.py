"""compare_models: agreement rules, ranking, optimiser directions, warnings."""

import json
import shutil
from pathlib import Path

import pytest

from meridian_mcp.compare import (
    channel_verdict,
    compare_models,
    direction,
    is_inconclusive,
    overlap_share,
)
from meridian_mcp.models import ModelSet
from meridian_mcp.results import MMMResults

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def samples():
    return ModelSet.from_env({}).models


@pytest.fixture(scope="module")
def result(samples):
    return compare_models(samples, max_change_pct=0.3)


# ------------------------------------------------------------------- rules

def test_overlap_share():
    assert overlap_share([0, 2], [1, 3]) == 0.5
    assert overlap_share([0, 1], [2, 3]) == 0.0
    assert overlap_share([0, 10], [4, 5]) == 1.0  # narrow one fully inside
    assert overlap_share([1, 1], [0, 2]) == 1.0  # a point inside


def test_inconclusive_rule():
    assert is_inconclusive(1.2, [0.63, 2.12])  # width 1.49 > 1.2
    assert not is_inconclusive(1.2, [0.8, 1.8])
    assert not is_inconclusive(1.2, None)


def test_inconclusive_is_checked_before_overlap():
    # Intervals overlap almost entirely, but one is wider than its ROI.
    rows = {"a": {"roi": 1.0, "roi_ci": [0.2, 1.9]}, "b": {"roi": 1.1, "roi_ci": [0.3, 1.8]}}
    v = channel_verdict(rows)
    assert v["verdict"] == "inconclusive"
    assert "too uncertain in a" in v["reason"]


def test_agree_and_disagree():
    agree = {"a": {"roi": 2.0, "roi_ci": [1.6, 2.4]}, "b": {"roi": 2.1, "roi_ci": [1.8, 2.5]}}
    assert channel_verdict(agree)["verdict"] == "agree"
    apart = {"a": {"roi": 2.0, "roi_ci": [1.6, 2.4]}, "b": {"roi": 2.6, "roi_ci": [2.3, 3.0]}}
    v = channel_verdict(apart)
    assert v["roi_overlap"] == pytest.approx(0.1 / 0.7, abs=1e-3)
    assert v["verdict"] == "disagree"


def test_three_models_need_every_pair_to_agree():
    rows = {"a": {"roi": 2.0, "roi_ci": [1.6, 2.4]}, "b": {"roi": 2.1, "roi_ci": [1.8, 2.5]},
            "c": {"roi": 2.8, "roi_ci": [2.4, 3.2]}}
    assert channel_verdict(rows)["verdict"] == "disagree"


def test_point_estimates_fallback():
    v = channel_verdict({"a": {"roi": 2.0}, "b": {"roi": 2.2}})
    assert v["verdict"] == "agree" and "No posterior draws" in v["reason"]
    assert channel_verdict({"a": {"roi": 1.0}, "b": {"roi": 2.0}})["verdict"] == "disagree"


def test_direction_band():
    assert direction(0.05) == "increase"
    assert direction(-0.3) == "decrease"
    assert direction(0.01) == "hold"


# ------------------------------------------------------- synthetic samples

def test_samples_agree_on_search_and_social_disagree_on_tv(result):
    verdicts = {c["channel"]: c["verdict"] for c in result["channels"]}
    assert verdicts == {"search": "agree", "social": "agree", "tv": "disagree"}
    tv = next(c for c in result["channels"] if c["channel"] == "tv")
    assert tv["roi_overlap"] == 0.0
    assert set(tv["models"]) == {"meridian", "pymc", "robyn"}
    assert {"roi_ci", "mroi_ci", "share_of_total_ci"} <= set(tv["models"]["pymc"])
    # Three models: pairwise verdicts, and PyMC named as the outlier on TV.
    assert tv["pairwise"] == {"meridian vs pymc": "disagree", "meridian vs robyn": "agree",
                              "pymc vs robyn": "disagree"}
    assert tv["outlier"] == "pymc"
    search = next(c for c in result["channels"] if c["channel"] == "search")
    assert set(search["pairwise"].values()) == {"agree"} and "outlier" not in search


def test_outlier_needs_the_rest_to_agree():
    rows = {"a": {"roi": 1.0, "roi_ci": [0.8, 1.2]}, "b": {"roi": 2.0, "roi_ci": [1.8, 2.2]},
            "c": {"roi": 3.0, "roi_ci": [2.8, 3.2]}}
    v = channel_verdict(rows)
    assert v["verdict"] == "disagree" and "outlier" not in v
    assert "pairwise" not in channel_verdict({k: rows[k] for k in "ab"})


def test_ranking(result):
    r = result["ranking"]
    assert r["same_order"] is False
    assert r["swapped_pairs"] == [["social", "tv"]]


def test_optimizer_directions(result):
    rows = {r["channel"]: r for r in result["optimizer"]["channels"]}
    assert rows["tv"]["directions"] == {"meridian": "decrease", "pymc": "increase",
                                        "robyn": "decrease"}
    assert rows["tv"]["verdict"] == "conflict"
    assert result["optimizer"]["max_change_pct"] == 0.3
    assert result["optimizer"]["objective"] == "mean"


def test_objective_is_passed_to_every_optimiser(samples):
    out = compare_models(samples, max_change_pct=0.2, objective="p10", min_prob_gain=0.8)
    opt = out["optimizer"]
    assert opt["objective"] == "p10" and opt["min_prob_gain"] == 0.8
    for m, r in samples.items():
        plan = r.without_interactions().optimize_budget(
            max_change_pct=0.2, objective="p10", min_prob_gain=0.8)
        assert opt["objective_value"][m] == pytest.approx(plan["optimizer"]["objective_value"])


def test_summary_names_tv_and_explains_knock_on(result):
    s = result["summary"]
    assert "agree on search and social" in s
    assert "meridian and robyn agree on tv; pymc is the outlier" in s
    assert "Before moving budget on tv, run a lift test" in s
    assert "every model's calibration" in s
    # social's and search's conflicting advice is a side effect of tv, told
    # once, not a reason to test them.
    assert "Search and social conflicts follow from tv (meridian would increase them" in s
    assert s.count("follow") == 1
    assert "conflicts on search" not in s and "conflicts on social" not in s
    assert "budget on social" not in s
    # Robyn's spread reads as a range across models, not an interval.
    assert "robyn 1.30, range 0.76–1.91 across 15 models" in s
    assert "meridian 1.20 (0.77 to 1.83)" in s


def test_basis_and_no_warnings_for_matched_samples(result):
    assert "synergy" in result["basis"] and "left out" in result["basis"]
    # Two warnings: Robyn's interval is a range across models, and Meridian's
    # and Robyn's holdouts are not clean (it leaks inside those engines).
    assert len(result["warnings"]) == 2
    assert "robyn's interval is the range" in result["warnings"][0]
    assert "not a posterior" in result["warnings"][0]
    assert result["warnings"][1] == ("The holdout fit of meridian and robyn is not clean (see "
                                     "the fit caveats), so it looks slightly better against "
                                     "pymc than it is.")
    assert set(result["fit"]["caveats"]) == {"meridian", "robyn"}
    assert "2026-06-01 to 2026-06-29" in result["fit"]["caveats"]["robyn"]  # test half
    # Robyn reports only part of the window, but held out the same one.
    assert result["fit"]["holdout_window"] == {"dates": [["2026-05-04", "2026-06-29"]]}
    assert set(result["fit"]["test"]) == {"meridian", "pymc", "robyn"}
    kinds = {m["model"]: m["uncertainty_kind"] for m in result["models"]}
    assert kinds == {"meridian": "posterior", "pymc": "posterior",
                     "robyn": "model_selection"}
    assert result["ci_level"]["robyn"] == "range across models"


def test_two_models_keep_two_model_wording(samples):
    two = {m: samples[m] for m in ("meridian", "pymc")}
    out = compare_models(two, max_change_pct=0.3)
    assert "disagree on tv's ROI" in out["summary"]
    assert "both models' calibration" in out["summary"]
    # The only warning: Meridian's holdout is not clean.
    assert out["warnings"] == ["The holdout fit of meridian is not clean (see the fit "
                               "caveats), so it looks slightly better against pymc than it is."]
    assert all("pairwise" not in c for c in out["channels"])


def test_synergy_is_excluded(samples):
    """The Meridian sample has a TV x search synergy; compare ignores it."""
    with_syn = compare_models(samples)["optimizer"]["expected_gain"]["meridian"]
    plain = samples["meridian"].without_interactions().optimize_budget()["total_change"]
    assert with_syn == pytest.approx(plain)
    assert samples["meridian"].optimize_budget()["total_change"] != pytest.approx(plain)


# ----------------------------------------------------------------- warnings

def _copy(tmp_path, folder, **info_updates) -> MMMResults:
    dst = tmp_path / folder
    shutil.copytree(DATA / folder, dst)
    info = json.loads((dst / "model_info.json").read_text(encoding="utf-8"))
    health = info_updates.pop("health", None)
    info.update(info_updates)
    if health is not None:
        info["health"].update(health)
    (dst / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    return MMMResults.load(dst)


def test_period_and_currency_mismatch_warn(tmp_path, samples):
    other = _copy(tmp_path, "pymc_sample", period="2025-07-01/2025-12-31", currency="EUR")
    w = compare_models({"meridian": samples["meridian"], "pymc": other})["warnings"]
    assert any("different periods" in x for x in w)
    assert any("different currencies" in x for x in w)


def test_different_holdout_windows_are_not_compared(tmp_path, samples):
    other = _copy(tmp_path, "pymc_sample",
                  health={"holdout_window": {"dates": [["2026-03-02", "2026-04-27"]]}})
    out = compare_models({"meridian": samples["meridian"], "pymc": other})
    assert any("held out different windows" in x for x in out["warnings"])
    assert out["fit"]["test"] == {} and out["fit"]["holdout_window"] is None


def test_needs_two_models(samples):
    with pytest.raises(ValueError, match="at least two"):
        compare_models({"meridian": samples["meridian"]})


def test_compare_tool():
    from meridian_mcp import server

    out = server.compare_models(models=["pymc", "meridian"])
    assert [m["model"] for m in out["models"]] == ["pymc", "meridian"]
