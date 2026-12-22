"""Evidence grades wired to the real exports of businesses D and E (Phase 3)."""

import builtins
import json
import pathlib
import sys
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import grading, knowledge
from rapid_mmm.diagnose import diagnose
from rapid_mmm.results import MMMResults

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import grade_businesses as gb  # noqa: E402


@pytest.fixture(scope="module")
def diag_d():
    return diagnose(str(ROOT / "data/business_d/diagnosis/config.json"))


@pytest.fixture(scope="module")
def graded():
    out = {}
    for name in ("business_d", "business_e"):
        res = grading.grade_dataset(ROOT / f"data/{name}/diagnosis/config.json", gb.models_for(name))
        out[name] = res
    return out


def test_grading_never_reads_a_truth_file(monkeypatch):
    real_open, real_read = builtins.open, pathlib.Path.read_text
    seen = []

    def guard(path, *a, **k):
        if "truth" in Path(str(path)).name:
            seen.append(str(path))
            raise AssertionError(f"grading read {path}")
        return real_open(path, *a, **k)

    def guard_read(self, *a, **k):
        if "truth" in self.name:
            seen.append(str(self))
            raise AssertionError(f"grading read {self}")
        return real_read(self, *a, **k)

    monkeypatch.setattr(builtins, "open", guard)
    monkeypatch.setattr(pathlib.Path, "read_text", guard_read)
    res = grading.grade_dataset(ROOT / "data/business_e/diagnosis/config.json", gb.models_for("business_e"))
    assert not seen and res["reads_truth"] is False
    assert res["headline"]["tv"]["roi_grade"]


def test_health_uses_the_repo_standard_not_the_exports_status():
    m11c = grading.raw_health(MMMResults.load(ROOT / "data/business_d/meridian_plan_11c"))
    cal = grading.raw_health(MMMResults.load(ROOT / "data/business_e/meridian_calibrated"))
    assert m11c["status"] == "REVIEW" and not m11c["failed"]     # the export says PASS
    assert cal["status"] == "FAIL" and cal["failed"]             # R-hat 1.057


def test_failing_model_is_d_and_left_out_of_the_headline(graded):
    e = graded["business_e"]
    assert "meridian_calibrated" not in e["healthy_models"]
    assert all(c["roi_grade"] == "D" for c in e["models"]["meridian_calibrated"]["channels"].values())
    assert all("meridian_calibrated" not in h["models"] for h in e["headline"].values())


def test_mediator_shares_are_shapley_and_sum_to_the_r2(diag_d):
    det = grading._check(diag_d, "confounding.mediators")["details"]
    t = det["mediator_shares"]["temperature"]
    assert t["method"] == "exact"
    assert sum(t["share"].values()) == pytest.approx(1, abs=1e-3)
    assert t["r_squared"] == pytest.approx(det["r_squared"]["temperature"], abs=1e-3)


def test_mediator_caps_channels_at_20_percent_only_for_the_models_controls(diag_d):
    caps = grading.mediator_entries(diag_d, ["temperature", "promo_acv"])
    assert {"search", "audio"} <= set(caps)                   # 34% and 28% of temperature
    assert "tv" not in caps                                     # 15.6%
    assert grading.mediator_entries(diag_d, ["price"]) == {}


def test_data_flags_follow_diagnose(diag_d):
    f = grading.data_flags(diag_d)
    assert not f["olv"]["curve_identifiable"] and f["tv"]["curve_identifiable"]
    assert "tv" in f["olv"]["pairs"]
    assert any(e == "demand-following-channel-over-credited" for e, _ in f["search"]["entries"])


def test_a_flagged_consistent_readout_backs_at_b_and_excluded_ones_are_named(graded):
    tv = graded["business_e"]["models"]["hb_fit"]["channels"]["tv"]["components"]["experiment"]
    assert tv["level"] == "B" and tv["value"]["records"][0]["contradicts"] is False
    social = graded["business_e"]["models"]["hb_fit"]["channels"]["social"]["components"]["experiment"]
    assert social["level"] is None and "e-social-double-quebec" in social["reason"]


def test_no_experiment_and_shared_blind_spot_caps_reach_the_grade(graded):
    s = graded["business_d"]["models"]["hb_plan"]["channels"]["search"]
    assert s["shared_blind_spot"] and s["roi_grade"] in ("C", "D")
    # Round 1 had social at B, set by the no-experiment cap. Round 2's R2 makes
    # its inconclusive agreement C, which now sets it; the B cap no longer binds.
    # v0.12 (2026-12-13): the predictive check not assessed caps at C too, so
    # it sets the grade beside agreement; the B cap is listed as secondary.
    social = graded["business_d"]["models"]["hb_plan"]["channels"]["social"]
    assert social["components"]["experiment"]["level"] is None
    assert social["components"]["agreement"]["level"] == "C"
    assert social["roi_grade"] == "C" and social["set_by"] == [
        "agreement", "predictive check not assessed: the export has no holdout"]
    assert social["also_limited_by"] == ["no experiment backing"]


def test_curve_grade_is_lower_for_channels_without_spend_levels(graded):
    olv = graded["business_d"]["models"]["hb_plan"]["channels"]["olv"]
    assert olv["curve_grade"] == {"A": "B", "B": "C", "C": "D", "D": "D"}[olv["roi_grade"]]


MERIDIAN = {"business_d": {"meridian_plan_11c"}, "business_e": {"meridian_fit", "meridian_calibrated"}}


def test_contraction_needs_1000_draws(graded):
    """Round 2 R4: every graded export now carries 1,000 prior and posterior
    draws (Meridian's since the cloud re-export, 2026-12-10), so contraction
    is assessed everywhere. Meridian's prior width comes from its roi_m sigma."""
    for name, res in graded.items():
        assert res["not_assessed"]["prior_contraction"] == []
        for m, v in res["models"].items():
            for ch, c in v["channels"].items():
                part = c["components"]["identifiability"]["value"]["prior_part"]
                assert part["level"] in "ABCD", (name, m, ch)
                assert part["posterior_draws"] == part["prior_draws"] == 1000
                assert part["prior_width_from"] == ("the LogNormal prior's sigma" if m in MERIDIAN[name]
                                                    else "1000 prior draws"), (m, ch)


def test_contraction_is_not_assessed_under_1000_posterior_draws():
    """The rule Meridian waited on: an export with only its own 200 draws
    (the block's posterior removed) is not assessed, with the reason, and a
    sigma prior needs no prior draws."""
    d = ROOT / "data/business_d/meridian_plan_11c"
    info = json.loads((d / "model_info.json").read_text(encoding="utf-8"))
    assert grading.prior_part(MMMResults.load(d), info, "social")["level"] in "ABCD"
    del info["prior_roi"]["posterior"]
    part = grading.prior_part(MMMResults.load(d), info, "social")
    assert part["level"] is None and part["posterior_draws"] == 200
    assert "200 posterior draws" in part["reason"]
    assert "prior draws" not in part["reason"]          # the width comes from sigma: no prior draws needed


def test_meridian_crm_is_wider_than_its_prior_in_both_fits(graded):
    """R5 after the re-export: the note fires on E's Meridian CRM (-0.45 and
    -0.48 from 1,000 draws) and nowhere else."""
    fired = sorted((m, ch) for m, v in graded["business_e"]["models"].items()
                   for ch, c in v["channels"].items()
                   if c["components"]["identifiability"]["value"]["prior_part"].get("wider_than_prior"))
    assert fired == [("meridian_calibrated", "crm"), ("meridian_fit", "crm")]
    assert not any(c["components"]["identifiability"]["value"]["prior_part"].get("wider_than_prior")
                   for v in graded["business_d"]["models"].values() for c in v["channels"].values())


def test_contraction_matches_an_independent_calculation():
    import numpy as np

    d = ROOT / "data/business_d/hb_plan"
    info = json.loads((d / "model_info.json").read_text(encoding="utf-8"))
    res = MMMResults.load(d)
    part = grading.prior_part(res, info, "social")

    def width(xs):
        logs = np.log([x for x in xs if x > 0])
        return np.quantile(logs, 0.95) - np.quantile(logs, 0.05)

    block = info["prior_roi"]
    expected = 1 - width(block["posterior"]["social"]) / width(block["channels"]["social"])
    assert part["contraction"] == pytest.approx(expected, abs=1e-4)
    assert part["prior_width_from"] == "1000 prior draws"
    assert part["level"] == ("A" if expected >= 0.5 else "B" if expected >= 0.2
                             else "C" if expected >= 0.05 else "D")


def test_prior_part_uses_a_lognormal_sigma_and_notes_a_shift():
    import numpy as np

    rng = np.random.default_rng(0)
    post = list(np.exp(rng.normal(3.0, 0.1, 4000)))     # log width 0.33; far above the prior

    class Res:
        def roi_draws(self, ch):
            return post

    info = {"prior_roi": {"channels": {"tv": [1.0, 2.0]},
                          "roi_prior": {"tv": {"distribution": "LogNormal", "mu": 0.0, "sigma": 0.5}}}}
    part = grading.prior_part(Res(), info, "tv")
    assert part["prior_width_from"] == "the LogNormal prior's sigma"
    assert part["contraction"] == pytest.approx(1 - 0.329 / (2 * 1.645 * 0.5), abs=0.01)
    assert part["level"] == "A" and "disagree" in part["note"]
    assert grading.prior_part(Res(), {}, "tv")["level"] is None
    assert grading.prior_part(Res(), info, "tv", robyn=True)["level"] is None


def test_identifiability_is_the_lower_of_the_data_and_prior_parts(graded):
    from rapid_mmm import grades

    for res in graded.values():
        for v in res["models"].values():
            for c in v["channels"].values():
                comp = c["components"]["identifiability"]
                parts = [comp["value"]["data_part"], comp["value"]["prior_part"]["level"]]
                assert comp["level"] == grades.worst([p for p in parts if p])


@pytest.mark.parametrize("eid,cap,shared", [
    ("demand-following-channel-over-credited", "C", True),
    ("collinear-channels-swap-a-brand-effect", "C", True),
    ("control-is-a-mediator", "C", True),
    ("stuck-chain-or-competing-modes", "D", False),
    ("converged-but-wrong", "D", False),
    ("experiment-readout-confounded", "C", False),
    ("vif-passes-but-pairs-are-inseparable", "B", False),
    ("baseline-level-tradeoff", None, False)])
def test_kb_entries_carry_the_approved_caps(eid, cap, shared):
    e = knowledge.get(eid)
    assert (e["grade_cap"], e["shared_blind_spot"]) == (cap, shared)


def test_kb_schema_rejects_a_shared_blind_spot_not_at_c():
    e = dict(knowledge.get("control-is-a-mediator"), grade_cap="D")
    with pytest.raises(knowledge.EntryError):
        knowledge.validate(e)


@pytest.mark.parametrize("name", ["business_d", "business_e"])
def test_committed_grades_match_a_fresh_grading(graded, name):
    committed = json.loads((ROOT / f"data/{name}/grades.json").read_text(encoding="utf-8"))
    fresh = json.loads(json.dumps(graded[name], default=float))
    fresh["dataset"] = f"data/{name}"
    for m in fresh["models"].values():
        m["export"] = str(Path(m["export"]).resolve().relative_to(ROOT)).replace("\\", "/")
    # v0.12 (approved 2026-12-13): D's Meridian 11C is left out of agreement,
    # and checks that can't be done cap grades. The records stay as written;
    # no grade changes, and the rest differs only as tests/grade_changes.py says.
    from grade_changes import check
    check(name, fresh, committed)


# --- Round 2 wiring (phase3_evidence.md, "Round 2") -----------------------

def test_every_inconclusive_agreement_is_c(graded):
    """R2: an inconclusive agreement with an interval wider than its ROI is
    C, with the widths shown. Since Amendment B (2026-12-15) a partial
    overlap is inconclusive too, and with every width at most 1 it is B."""
    wide = narrow = 0
    for res in graded.values():
        for v in res["models"].values():
            for c in v["channels"].values():
                a = c["components"]["agreement"]
                if (a.get("value") or {}).get("verdict") == "inconclusive":
                    widths = [w for w in a["value"]["relative_widths"].values() if w is not None]
                    if any(w == "inf" or w > 1 for w in widths):
                        wide += 1
                        assert a["level"] == "C"
                    else:
                        narrow += 1
                        assert a["level"] == "B", a
    assert wide > 0


def test_a_pair_is_flagged_by_correlation_and_regions_or_by_a_swap():
    q = {"a": "tv", "b": "olv", "after_carryover": {"within_geo": 0.75}, "regions_cannot_separate": True}
    assert "0.75" in grading.flagged_pair(q, {})
    assert grading.flagged_pair({**q, "regions_cannot_separate": False}, {}) is None
    assert grading.flagged_pair({**q, "after_carryover": {"within_geo": -0.69}}, {}) is None
    assert grading.flagged_pair({**q, "after_carryover": {"within_geo": -0.71}}, {}) is not None
    swap = {frozenset(("olv", "tv")): ["hb_plan"]}
    assert "hb_plan" in grading.flagged_pair({**q, "regions_cannot_separate": False}, swap)


def test_the_collinear_cap_reaches_only_channels_in_a_flagged_pair(graded):
    """R3: the shared-blind-spot entry fires only for flagged pairs; other
    correlated partners are notes with no cap."""
    for res in graded.values():
        flagged = {c for p in res["flagged_pairs"] for c in p[:2]}
        for v in res["models"].values():
            for ch, c in v["channels"].items():
                kb = c["components"]["kb"]["value"]
                fires = any(e["id"] == "collinear-channels-swap-a-brand-effect" for e in kb["entries"])
                assert fires == (ch in flagged), ch
                assert all(n["grade_cap"] is None for n in kb["notes"])


def test_swap_pairs_find_business_d_hb_plans_chains_or_none(diag_d):
    infos = {m: json.loads((ROOT / "data/business_d" / m / "model_info.json").read_text(encoding="utf-8"))
             for m in ("hb_plan", "pymc_plan", "meridian_plan_11c")}
    swaps = grading.swap_pairs(diag_d, infos)
    corr = grading.pair_correlations(diag_d)
    for pair, models in swaps.items():                      # each swap is on a correlated pair
        a, b = sorted(pair)
        assert corr[a][b] >= 0.5 and models


def test_stability_is_reported_where_contraction_is(graded):
    from rapid_mmm import grades

    for res in graded.values():
        for m, v in res["models"].items():
            for ch, c in v["channels"].items():
                part = c["components"]["identifiability"]["value"]["prior_part"]
                assert ("stability" in c) == (part["level"] is not None), (m, ch)
                if "stability" in c:
                    st = c["stability"]["roi_grade"]
                    assert st["resamples"] == grades.BOOTSTRAP_RESAMPLES
                    assert ("label" in st) == (st["holds"] < grades.STABLE_SHARE)
                    assert sum(part["bootstrap"]["levels"].values()) == grades.BOOTSTRAP_RESAMPLES
        for ch, h in res["headline"].items():
            units = [res["models"][m]["channels"][ch] for m in h["models"]]
            if all(u.get("stability", {}).get("roi_grade", {}).get("holds", 1.0) == 1.0 for u in units):
                assert h.get("stability", {}).get("roi_grade", {}).get("holds", 1.0) == 1.0


def test_a_posterior_wider_than_its_prior_is_a_note_on_identifiability():
    import numpy as np

    rng = np.random.default_rng(0)
    post = list(np.exp(rng.normal(0.0, 1.2, 1000)))     # log width 3.9 against the prior's 2.96

    class Res:
        def roi_draws(self, ch):
            return post

    info = {"prior_roi": {"channels": {"crm": []},
                          "roi_prior": {"crm": {"distribution": "LogNormal", "mu": 0.2, "sigma": 0.9}}}}
    part = grading.prior_part(Res(), info, "crm")
    assert part["contraction"] < -0.2 and part["level"] == "D"
    assert part["wider_than_prior"]["id"] == "posterior-wider-than-prior"
    narrow = list(np.exp(rng.normal(0.0, 0.85, 1000)))
    Res.roi_draws = lambda self, ch: narrow
    assert "wider_than_prior" not in grading.prior_part(Res(), info, "crm")


def test_raise_grade_is_the_headlines_weakest_answers_ranked_by_spend(graded):
    """raise_grade and next_step come from the same answers, so they can't
    name different steps (0.12.1: business E's online video did)."""
    from rapid_mmm import grades

    for res in graded.values():
        ranking = res["raise_ranking"]
        assert [r["channel"] for r in ranking] == sorted(
            (r["channel"] for r in ranking), key=lambda c: -next(x["spend_share"] for x in ranking if x["channel"] == c))
        assert {r["channel"] for r in ranking} == set(res["headline"])
        assert sum(r["spend_share"] for r in ranking) == pytest.approx(1.0, abs=1e-3)
        for ch, h in res["headline"].items():
            assert h["raise_grade"] == grades.raise_grade(h["questions"])
            action = h["raise_grade"]["action"]
            assert (action is None) == (h["next_step"] == grades.FIX_NONE), (ch, h["next_step"])
            assert action is None or action == h["next_step"], (ch, action, h["next_step"])
            assert next(r for r in ranking if r["channel"] == ch)["action"] == h["raise_grade"]["action"]


@pytest.mark.parametrize("name", ["business_d", "business_e"])
def test_the_summary_file_is_the_summary_of_grades_json(name):
    """grades_summary.md is summary_markdown of the committed grades.json:
    the file and the grades tool can't disagree."""
    from rapid_mmm.grades import summary_markdown

    g = json.loads((ROOT / f"data/{name}/grades.json").read_text(encoding="utf-8"))
    text = (ROOT / f"data/{name}/grades_summary.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert text == summary_markdown(g)
    for r in g["raise_ranking"]:
        assert f"**{r['channel']}**" in text
    for m in set(g["models"]) - set(g["healthy_models"]):
        assert g["models"][m]["health"]["summary"] in text


def test_coverage_criterion_is_judged_only_from_8_ab_units():
    import validate_grades as vg

    unit = lambda g, cov: {"grade": g, "covers": cov, "rel_error": 0.1}
    crit, disc = vg.coverage_criterion([unit("B", True)] * 3 + [unit("C", False)] * 4)
    assert crit["judged"] is False and crit["passed"] is None and "not judged" in crit["status"]
    assert disc["coverage_cd"] == 0.0
    crit, _ = vg.coverage_criterion([unit("A", True)] * 7 + [unit("B", False)] * 1)
    assert crit["judged"] and crit["coverage_ab"] == 0.875 and crit["passed"] is True
    crit, _ = vg.coverage_criterion([unit("A", True)] * 6 + [unit("B", False)] * 2)
    assert crit["coverage_ab"] == 0.75 and crit["passed"] is False


def test_coverage_is_also_reported_against_switch_off_without_changing_the_criterion():
    import validate_grades as vg

    unit = lambda g, cov, so: {"grade": g, "covers": cov, "covers_switch_off": so, "rel_error": 0.1}
    units = [unit("C", False, True)] * 3 + [unit("D", True, True)] + [unit("B", False, True)] * 8
    crit, disc = vg.coverage_criterion(units)
    assert disc["coverage_cd"] == 0.25 and disc["coverage_cd_switch_off"] == 1.0
    assert disc["coverage_ab_switch_off"] == 1.0
    # criterion 2 still reads direct coverage only
    assert crit["coverage_ab"] == 0.0 and crit["passed"] is False
    # without switch-off fields (older units) nothing new is reported
    _, disc = vg.coverage_criterion([{"grade": "C", "covers": True, "rel_error": 0.1}])
    assert "coverage_cd_switch_off" not in disc


@pytest.mark.parametrize("name", ["business_d", "business_e"])
def test_committed_validation_covers_switch_off_from_truth(name):
    """The latest validation record's switch-off coverage matches a count
    from the committed grades and truth, computed here independently. Round
    1 (grades_validation.json) describes the grades before business E's
    regrade on 2026-12-12 and is kept as it was; the dated record is the one
    the current grades must match."""
    import validate_grades as vg

    v = json.loads((ROOT / f"data/{name}/grades_validation_2026-12-12.json").read_text(encoding="utf-8"))
    assert "pymc_likelihood" in v["regrade"]["reason"]
    rows = []
    for b in ("business_d", "business_e"):
        g = json.loads((ROOT / f"data/{b}/grades.json").read_text(encoding="utf-8"))
        so = vg.truth_roi(b, "switch_off")
        for m in g["healthy_models"]:
            for ch, c in g["models"][m]["channels"].items():
                if c["roi_grade"] in ("C", "D"):
                    lo, hi = c["roi_ci"]
                    rows.append(lo <= so[ch] <= hi)
    assert v["criteria"]["discrimination"]["coverage_cd_switch_off"] == pytest.approx(sum(rows) / len(rows), rel=1e-9)
    assert all("true_switch_off" in r for r in v["table"])


def test_swap_pairs_reads_each_models_chains_on_correlated_pairs():
    diag = {"checks": [{"check": "collinearity.pairs", "details": {"pairs": [
        {"a": "tv", "b": "olv", "raw": {"within_geo": 0.57, "national": 0.58}},
        {"a": "tv", "b": "search", "raw": None}]}}]}
    swapped = {"chains": {"carryover": {"mean": {"tv": [0.97, 0.22, 0.22], "olv": [0.42, 0.91, 0.91],
                                                 "search": [0.5, 0.5, 0.5]}}}}
    agree = {"chains": {"carryover": {"mean": {"tv": [0.3, 0.31, 0.3], "olv": [0.6, 0.6, 0.61],
                                               "search": [0.5, 0.5, 0.5]}}}}
    assert grading.swap_pairs(diag, {"hb_fit": swapped, "pymc": agree}) == {frozenset(("olv", "tv")): ["hb_fit"]}
    assert grading.swap_pairs(diag, {"pymc": agree}) == {}
    weak = {"checks": [{"check": "collinearity.pairs", "details": {"pairs": [
        {"a": "tv", "b": "olv", "raw": {"within_geo": 0.45, "national": 0.62}}]}}]}
    assert grading.swap_pairs(weak, {"hb_fit": swapped}) == {}          # below the signal's 0.5


def test_an_export_from_before_the_per_chain_block_is_not_assessed_not_a_crash():
    """Business C's exports (v0.9) have no `chains`: the swap check read the
    whole model_info as per-chain means and grade_models stopped on a TypeError."""
    diag = {"checks": [{"check": "collinearity.pairs", "details": {"pairs": [
        {"a": "tv", "b": "search", "raw": {"within_geo": 0.8, "national": 0.8}}]}}]}
    old = {"model_name": "pymc-before", "engine": "PyMC-Marketing 1.5.0", "channels": ["tv", "search"],
           "health": {"status": "REVIEW"}, "period": "2024-07-01/2026-06-22"}
    assert grading.swap_pairs(diag, {"pymc": old}) == {}
    res = knowledge.signals.carryover_swap(old, {"correlation": {"within_geo": {"tv_spend": {"search_spend": 0.8}}}})
    assert not res.get("fired")
