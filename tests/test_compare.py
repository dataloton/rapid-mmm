"""compare_models: agreement rules, ranking, optimiser directions, warnings."""

import json
import shutil
from pathlib import Path

import pytest

from rapid_mmm.compare import (
    channel_verdict,
    compare_models,
    direction,
    is_inconclusive,
    overlap_share,
)
from rapid_mmm.models import ModelSet
from rapid_mmm.results import MMMResults

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def samples():
    # Sample A's three models (v0.12: no longer the default sample).
    return ModelSet.from_env({"MMM_DATA_DIR": str(DATA)}).models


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
    assert v["verdict"] == "inconclusive"      # overlap under half (Amendment B, 2026-12-15)
    none = {"a": {"roi": 2.0, "roi_ci": [1.6, 2.2]}, "b": {"roi": 2.6, "roi_ci": [2.3, 3.0]}}
    assert channel_verdict(none)["verdict"] == "disagree"


def test_the_summary_gives_each_inconclusive_channels_own_reason():
    """The summary said every inconclusive channel's ranges "overlap by less
    than half, or one is wider than its ROI" (business F's slide F2): it names
    the one that applies, and the overlap it measured."""
    from rapid_mmm.compare import _summary
    rows = {"tv": {"a": {"roi": 2.0, "roi_ci": [1.6, 2.4]}, "b": {"roi": 2.6, "roi_ci": [2.3, 3.0]}},
            "social": {"a": {"roi": 1.0, "roi_ci": [0.2, 1.9]}, "b": {"roi": 1.1, "roi_ci": [0.6, 1.5]}},
            "search": {"a": {"roi": 0.5, "roi_ci": [0.1, 1.2]}, "b": {"roi": 0.6, "roi_ci": [0.1, 1.3]}}}
    channels = [{"channel": ch, "models": r, **channel_verdict(r)} for ch, r in rows.items()]
    assert [c["verdict"] for c in channels] == ["inconclusive"] * 3
    rank = {"same_order": True, "by_roi": {}}
    s = _summary({"a": None, "b": None}, channels, rank, {"channels": []})
    assert "or one is wider" not in s
    assert ("tv is inconclusive: the models' ROI ranges overlap by 14% of the narrower one, "
            "less than 50%.") in s
    assert ("social and search are inconclusive: an ROI range is wider than the ROI itself "
            "(social in a; search in a and b).") in s
    one = _summary({"a": None, "b": None}, channels[1:2], rank, {"channels": []})
    assert "social is inconclusive: its ROI range in a is wider than the ROI itself." in one
    both = _summary({"a": None, "b": None}, channels[2:3], rank, {"channels": []})
    assert "search is inconclusive: its ROI ranges in a and b are each wider than the ROI itself." in both
    # An overlap just under the bar doesn't print as the bar.
    near = {"a": {"roi": 2.0, "roi_ci": [1.0, 2.0]}, "b": {"roi": 2.4, "roi_ci": [1.504, 3.0]}}
    c = {"channel": "display", "models": near, **channel_verdict(near)}
    assert c["verdict"] == "inconclusive" and 0.495 <= c["roi_overlap"] < 0.5, c
    s = _summary({"a": None, "b": None}, [c], rank, {"channels": []})
    assert "overlap by just under 50% of the narrower one, less than 50%." in s
    assert c["reason"] == "ROI intervals overlap by just under 50% of the narrower one (less than 50%)."
    # Both reasons hold (wide in a, overlap under half): the width is the one
    # channel_verdict gives, so the summary gives it too.
    both_ways = {"a": {"roi": 1.0, "roi_ci": [0.1, 1.4]}, "b": {"roi": 2.0, "roi_ci": [1.3, 2.6]}}
    c = {"channel": "radio", "models": both_ways, **channel_verdict(both_ways)}
    assert c["roi_overlap"] < 0.5 and "too uncertain in a" in c["reason"], c
    s = _summary({"a": None, "b": None}, [c], rank, {"channels": []})
    assert "radio is inconclusive: its ROI range in a is wider than the ROI itself." in s
    assert "overlap by" not in s
    # Three models: the smallest overlap is between two of them.
    three = {**rows["tv"], "c": {"roi": 2.2, "roi_ci": [1.9, 2.5]}}
    c = {"channel": "tv", "models": three, **channel_verdict(three)}
    assert c["verdict"] == "inconclusive", c
    s = _summary({"a": None, "b": None, "c": None}, [c], rank, {"channels": []})
    assert "tv is inconclusive: two of the models' ROI ranges overlap by 14%" in s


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
        plan = r.optimize_budget(  # each model as loaded, synergy included (v0.9)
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
    # Switch-off ROI (v0.9): Meridian's own 1.20 plus its supplied synergy.
    assert "meridian 1.35 (0.92 to 1.98)" in s


def test_basis_and_no_warnings_for_matched_samples(result):
    assert result["basis"].startswith("Switch-off ROI for every model")
    assert "synergy included" in result["basis"]
    # Three warnings: Robyn's interval is a range across models, Meridian's
    # synergy is supplied, and Meridian's and Robyn's holdouts are not clean
    # (it leaks inside those engines). v0.12 (approved): a fourth, first,
    # says these are generated sample models with no data fingerprint.
    generated, *warnings = result["warnings"]
    assert "None of these models recorded a data fingerprint" in generated
    assert "generated sample models" in generated
    assert len(warnings) == 3
    assert "robyn's interval is the range" in warnings[0]
    assert "not a posterior" in warnings[0]
    assert "meridian's switch-off ROI" in warnings[1]
    assert "supplied with the model" in warnings[1]
    assert warnings[2] == ("The holdout fit of meridian and robyn is not clean (see "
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
    # Meridian's holdout is not clean; since v0.9 a second warning says its
    # synergy is supplied, so check membership rather than position.
    assert ("The holdout fit of meridian is not clean (see the fit caveats), so it looks "
            "slightly better against pymc than it is.") in out["warnings"]
    assert ("meridian's switch-off ROI for the channels in tv x search includes a synergy "
            "supplied with the model (from an experiment or another model), not one it "
            "estimated.") in out["warnings"]
    # v0.12 (approved): plus the no-fingerprint, generated-sample warning.
    assert any("generated sample models" in w for w in out["warnings"])
    assert len(out["warnings"]) == 3
    assert all("pairwise" not in c for c in out["channels"])


def test_synergy_is_included_and_curves_only_is_a_labelled_extra(samples):
    """The Meridian sample has a supplied TV x search synergy. Since v0.9
    compare uses each model as loaded, synergy included, for ROI rows and the
    optimiser alike; channel curves alone are an optional, labelled view."""
    out = compare_models(samples)
    with_syn = out["optimizer"]["expected_gain"]["meridian"]
    plain = samples["meridian"].without_interactions().optimize_budget()["total_change"]
    assert with_syn == pytest.approx(samples["meridian"].optimize_budget()["total_change"])
    assert with_syn != pytest.approx(plain)
    assert out["synergy"]["meridian"] == [
        {"channels": ["tv", "search"], "source": "input", "lift": 30000.0}]
    assert out["synergy"]["pymc"] is None and out["synergy"]["robyn"] is None
    assert "curves_only" not in out
    view = compare_models(samples, curves_only=True)["curves_only"]
    assert view["label"].startswith("Secondary view, not the verdict")
    tv = next(c for c in view["channels"] if c["channel"] == "tv")
    assert tv["models"]["meridian"]["roi"] == pytest.approx(1.2)
    assert {r["roi_definition"] for r in tv["models"].values()} == {"curves_only"}
    assert view["optimizer"]["expected_gain"]["meridian"] == pytest.approx(plain)


def test_compare_never_mixes_roi_definitions(samples, monkeypatch):
    out = compare_models(samples)
    for c in out["channels"]:
        assert {r["roi_definition"] for r in c["models"].values()} == {"switch_off"}
        for m, r in c["models"].items():
            assert r["roi"] == pytest.approx(samples[m].channel_roi(c["channel"])["roi"])
    # The ranking reads the same ROIs as the rows.
    for m, order in out["ranking"]["by_roi"].items():
        rois = [samples[m].channel_roi(ch)["roi"] for ch in order]
        assert rois == sorted(rois, reverse=True)
    # A model reporting another definition is refused, not compared.
    orig = MMMResults.channel_roi

    def own(self, name):
        out = orig(self, name)
        return {**out, "roi_definition": "own_effect"} if self is samples["pymc"] else out
    monkeypatch.setattr(MMMResults, "channel_roi", own)
    with pytest.raises(ValueError, match="different definitions"):
        compare_models(samples)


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
    from rapid_mmm import server

    out = server.compare_models(models=["pymc_fit", "hb_fit"])        # the default sample, business F
    assert [m["model"] for m in out["models"]] == ["pymc_fit", "hb_fit"]
