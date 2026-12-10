"""Evidence grades wired to the real exports of businesses D and E (Phase 3)."""

import builtins
import json
import math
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
    social = graded["business_d"]["models"]["hb_plan"]["channels"]["social"]
    assert social["roi_grade"] == "B" and "no experiment backing" in social["set_by"]


def test_curve_grade_is_lower_for_channels_without_spend_levels(graded):
    olv = graded["business_d"]["models"]["hb_plan"]["channels"]["olv"]
    assert olv["curve_grade"] == {"A": "B", "B": "C", "C": "D", "D": "D"}[olv["roi_grade"]]


MERIDIAN = {"business_d": {"meridian_plan_11c"}, "business_e": {"meridian_fit", "meridian_calibrated"}}


def test_contraction_is_assessed_for_every_graded_model(graded):
    """Every graded export carries prior draws (Meridian's re-exported in the
    cloud), so nothing is listed as not assessed; Meridian's prior width comes
    from its LogNormal roi_m sigma, the others' from their prior draws."""
    for name, res in graded.items():
        assert res["not_assessed"]["prior_contraction"] == []
        for m, v in res["models"].items():
            for ch, c in v["channels"].items():
                part = c["components"]["identifiability"]["value"]["prior_part"]
                assert part["level"] in "ABCD", (name, m, ch)
                assert (part["prior_width_from"] == "the LogNormal prior's sigma") == (m in MERIDIAN[name])


def test_meridian_contraction_uses_the_roi_m_sigma():
    import numpy as np

    d = ROOT / "data/business_d/meridian_plan_11c"
    info = json.loads((d / "model_info.json").read_text(encoding="utf-8"))
    res = MMMResults.load(d)
    sigma = info["prior_roi"]["roi_prior"]["social"]["sigma"]
    logs = np.log(res.roi_draws("social"))
    expected = 1 - (np.quantile(logs, 0.95) - np.quantile(logs, 0.05)) / (2 * 1.6448536269514722 * sigma)
    assert grading.prior_part(res, info, "social")["contraction"] == pytest.approx(expected, abs=1e-4)


def test_contraction_matches_an_independent_calculation():
    import numpy as np

    d = ROOT / "data/business_d/hb_plan"
    info = json.loads((d / "model_info.json").read_text(encoding="utf-8"))
    res = MMMResults.load(d)
    part = grading.prior_part(res, info, "social")

    def width(xs):
        logs = np.log([x for x in xs if x > 0])
        return np.quantile(logs, 0.95) - np.quantile(logs, 0.05)

    expected = 1 - width(res.roi_draws("social")) / width(info["prior_roi"]["channels"]["social"])
    assert part["contraction"] == pytest.approx(expected, abs=1e-4)
    assert part["prior_width_from"] == "200 prior draws"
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


def _same(a, b, path="$"):
    if isinstance(a, dict):
        assert set(a) == set(b), path
        for k in a:
            _same(a[k], b[k], f"{path}.{k}")
    elif isinstance(a, list):
        assert len(a) == len(b), path
        for i, (x, y) in enumerate(zip(a, b)):
            _same(x, y, f"{path}[{i}]")
    elif isinstance(a, float) or isinstance(b, float):
        if a is None or b is None or (isinstance(a, float) and math.isnan(a)):
            assert a == b or (a != a and b != b), path
        else:
            assert a == pytest.approx(b, rel=1e-9, abs=1e-12), path
    else:
        assert a == b, path


@pytest.mark.parametrize("name", ["business_d", "business_e"])
def test_committed_grades_match_a_fresh_grading(graded, name):
    committed = json.loads((ROOT / f"data/{name}/grades.json").read_text(encoding="utf-8"))
    fresh = json.loads(json.dumps(graded[name], default=float))
    fresh["dataset"] = f"data/{name}"
    for m in fresh["models"].values():
        m["export"] = str(Path(m["export"]).resolve().relative_to(ROOT)).replace("\\", "/")
    _same(fresh, committed)
