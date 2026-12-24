"""Prior sensitivity (0.12.1 item 3, docs/design/prior_sensitivity_threshold.md).

Three refits per hb and PyMC-Marketing fit, each loosening one prior; a
channel whose posterior median switch-off ROI moves by more than 25% of
the original 90% interval width is capped at C, and its data answer names
the prior; a refit that fails the convergence standard, or doesn't run,
is "not assessed" and caps nothing."""

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

pytest.importorskip("pandas")
np = pytest.importorskip("numpy")

from rapid_mmm import grades, grading, priors
from rapid_mmm import prior_sensitivity as ps
from rapid_mmm.errors import UserValueError

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"
if str(ROOT / "scripts") not in sys.path:            # scripts/prior_sensitivity.py, run alone too
    sys.path.insert(0, str(ROOT / "scripts"))
CHANNELS = ["tv", "olv", "search", "social"]


def _config(name):
    return json.loads((F / "configs" / name).read_text(encoding="utf-8"))


# ------------------------------------------------------------- the refits

def test_each_refit_loosens_one_prior_as_approved_and_keeps_everything_else():
    hb, pymc = _config("hb.json"), _config("pymc.json")
    roi = ps.refit_config(hb, "hb", "roi", CHANNELS)
    carry = ps.refit_config(hb, "hb", "carryover", CHANNELS)
    sat = ps.refit_config(hb, "hb", "saturation", CHANNELS)
    assert roi["model_spec"]["roi_prior_sigma"] == 1.8
    assert sat["model_spec"]["half_saturation_sdlog"] == 1.4
    assert carry["model_spec"]["adstock_prior"] == {
        "tv": [2.23, 1.77], "olv": [1.0, 3.0], "search": [1.0, 3.0], "social": [1.0, 3.0]}
    psat = ps.refit_config(pymc, "pymc", "saturation", CHANNELS)
    assert psat["model_spec"]["lam_prior"] == [0.75, 0.25]
    assert ps.refit_config(pymc, "pymc", "roi", CHANNELS)["model_spec"]["roi_prior_sigma"] == 1.8
    for base, refit, key in [(hb, roi, "roi_prior_sigma"), (hb, sat, "half_saturation_sdlog"),
                             (hb, carry, "adstock_prior"), (pymc, psat, "lam_prior")]:
        a, b = copy.deepcopy(base), copy.deepcopy(refit)
        a["model_spec"].pop(key, None), b["model_spec"].pop(key, None)
        # Only the prior and the gate (recorded in prior_check.json, not enforced) differ.
        assert b.pop("prior_gate") is False
        a.pop("prior_gate", None)
        assert a == b
    assert hb == _config("hb.json")                     # the original config isn't changed


def test_a_loosened_carryover_prior_keeps_its_mean_and_never_goes_below_one():
    for a, b in [(5.42, 4.31), (1.0, 8.4), (2.0, 2.0), (8.0, 0.5), (3.0, 30.0)]:
        na, nb = ps.loosened_beta(a, b)
        assert na >= 1 and nb >= 1 and na + nb == pytest.approx(4.0)
        if min(4 * a / (a + b), 4 * b / (a + b)) >= 1:
            assert na / (na + nb) == pytest.approx(a / (a + b), abs=0.005)
    m, s = 3.0, 3.0 ** 0.5                              # Gamma(3, 1)
    k, r = ps.loosened_gamma(3.0, 1.0)
    assert (k / r, (k ** 0.5) / r) == (pytest.approx(m), pytest.approx(2 * s))


def test_hb_reads_the_two_spreads_and_refuses_ones_that_arent_positive_numbers():
    from rapid_mmm.hb_export import HALF_SAT_SDLOG, ROI_PRIOR_SIGMA, parse_hb_config
    assert ROI_PRIOR_SIGMA == priors.ROI_PRIOR[1] and HALF_SAT_SDLOG == 0.7
    base = _config("hb.json")
    spec = parse_hb_config(base, F / "configs")["model_spec"]
    assert (spec["roi_prior_sigma"], spec["half_saturation_sdlog"]) == (0.9, 0.7)
    wide = ps.refit_config(base, "hb", "roi", CHANNELS)
    assert parse_hb_config(wide, F / "configs")["model_spec"]["roi_prior_sigma"] == 1.8
    for bad in (0, -1, True, "1.8", float("nan")):
        c = copy.deepcopy(base)
        c["model_spec"]["roi_prior_sigma"] = bad
        with pytest.raises(UserValueError, match="roi_prior_sigma must be a positive number"):
            parse_hb_config(c, F / "configs")


def test_the_prior_gate_draws_use_the_refits_spreads_and_the_defaults_draw_as_before():
    """Same seed, same draws when the spreads aren't set, so the committed
    prior_check.json files don't move; a doubled sigma widens the ROI draws."""
    rng_data = {"channels": ["a"], "geos": ["g"], "adstock_prior": (np.array([1.0]), np.array([3.0])),
                "saturation": "logistic", "saturation_prior": "half_saturation",
                "x_ref": np.array([1.0]), "effect_prior": "roi", "effect_prior_mu": np.array([0.2]),
                "geo_pooling_sd": 0.2}
    base = priors.hb_prior_draws(rng_data, 4000, 1)
    same = priors.hb_prior_draws(rng_data | {"roi_prior_sigma": 0.9, "half_saturation_sdlog": 0.7}, 4000, 1)
    assert np.array_equal(base["effect_at_ref"], same["effect_at_ref"])
    wide = priors.hb_prior_draws(rng_data | {"roi_prior_sigma": 1.8}, 4000, 1)
    s0, s1 = np.log(base["effect_at_ref"]).std(), np.log(wide["effect_at_ref"]).std()
    assert s1 / s0 == pytest.approx(2.0, rel=0.05)
    assert np.median(wide["effect_at_ref"]) == pytest.approx(np.median(base["effect_at_ref"]), rel=0.1)


def test_pymc_marketing_builds_each_loosened_prior_and_only_that_one():
    pytest.importorskip("pymc_marketing")
    from rapid_mmm import pymc_export as px
    base = _config("pymc.json")
    frame, channels = px._read_frame(base)

    def built(cfg):
        m = px._build(cfg, channels, frame)
        fp = m.saturation.function_priors
        mu = fp["beta"].parameters["mu"]
        alpha = m.adstock.function_priors["alpha"].parameters
        return (fp["lam"].to_dict()["kwargs"], mu.parameters["sigma"],
                [round(float(v), 6) for v in np.ravel(mu.parameters["mu"])],
                [list(np.ravel(alpha["alpha"])), list(np.ravel(alpha["beta"]))])

    lam0, sd0, centre0, alpha0 = built(base)
    assert (lam0, sd0) == ({"alpha": 3, "beta": 1}, 0.9)
    assert alpha0 == [[5.42, 1.0, 1.0, 1.0], [4.31, 8.4, 8.4, 8.4]]
    # Each refit changes its one prior; the ROI prior's centre never moves.
    assert built(ps.refit_config(base, "pymc", "roi", channels)) == (lam0, 1.8, centre0, alpha0)
    assert built(ps.refit_config(base, "pymc", "saturation", channels)) == \
        ({"alpha": 0.75, "beta": 0.25}, 0.9, centre0, alpha0)
    assert built(ps.refit_config(base, "pymc", "carryover", channels)) == \
        (lam0, 0.9, centre0, [[2.23, 1.0, 1.0, 1.0], [1.77, 3.0, 3.0, 3.0]])
    for key, bad in [("roi_prior_sigma", 0), ("roi_prior_sigma", True), ("lam_prior", [3, -1]),
                     ("lam_prior", [3])]:
        c = copy.deepcopy(base)
        c["model_spec"][key] = bad
        with pytest.raises(UserValueError, match=key):
            px._build(c, channels, frame)


def test_the_pymc_gate_draws_lam_from_the_refits_prior_and_as_before_without_one():
    spend = np.random.default_rng(0).uniform(0, 10, size=(1, 2, 30))
    target = np.random.default_rng(1).uniform(50, 60, size=(2, 30))
    kw = dict(mu=[0.2], adstock_ab=([1.0], [3.0]), l_max=4, pooling_sd=0.2, n=300, seed=3)
    base = priors.pymc_prior_check(spend, target, np.ones(30, bool), ["a"], **kw)
    same = priors.pymc_prior_check(spend, target, np.ones(30, bool), ["a"], lam_prior=(3.0, 1.0), **kw)
    wide = priors.pymc_prior_check(spend, target, np.ones(30, bool), ["a"], lam_prior=(0.75, 0.25), **kw)
    assert base["roi_draws"] == same["roi_draws"]
    assert base["roi_draws"] != wide["roi_draws"]


def test_a_review_refit_is_rerun_once_with_more_tuning_and_the_same_seed():
    cfg = ps.refit_config(_config("hb.json"), "hb", "roi", CHANNELS)
    again = ps.retune(cfg)
    assert again["sampling"] == {**cfg["sampling"], "tune": 3000, "target_accept": 0.99}
    assert again["sampling"]["seed"] == cfg["sampling"]["seed"] == 1
    assert {k: v for k, v in again.items() if k != "sampling"} == \
        {k: v for k, v in cfg.items() if k != "sampling"}


def test_the_summary_judges_the_rerun_and_never_a_review_refit(tmp_path, monkeypatch):
    import prior_sensitivity as script                  # scripts/prior_sensitivity.py
    business = tmp_path / "b"
    orig = {"olv": _draws(2.0, 1.0)}
    exports = {"hb_fit": orig, "prior_sensitivity/hb_roi": orig,
               "prior_sensitivity/hb_roi_retuned": {"olv": [x + 0.5 for x in orig["olv"]]},
               "prior_sensitivity/hb_carryover": {"olv": [x + 0.5 for x in orig["olv"]]}}
    exports["prior_sensitivity/hb_saturation"] = orig
    exports["prior_sensitivity/hb_saturation_retuned"] = orig
    health = {"hb_roi": "REVIEW", "hb_roi_retuned": "PASS", "hb_carryover": "REVIEW",
              "hb_saturation": "REVIEW", "hb_saturation_retuned": "REVIEW"}
    for rel in exports:
        (business / rel).mkdir(parents=True)
        (business / rel / "model_info.json").write_text("{}", encoding="utf-8")
    (business / "configs").mkdir()
    shutil.copy(F / "configs" / "hb.json", business / "configs" / "hb.json")
    (business / "weekly.csv").write_text("", encoding="utf-8")
    cfgs = business / "prior_sensitivity" / "configs"
    cfgs.mkdir()
    for p in ps.PRIORS:
        cfg = script.refit_cfg(business, "hb", p)
        (cfgs / f"hb_{p}.json").write_text(json.dumps(cfg), encoding="utf-8")
        (cfgs / f"hb_{p}_retuned.json").write_text(json.dumps(ps.retune(cfg)), encoding="utf-8")
    monkeypatch.setattr(ps, "roi_draws", lambda d: exports[Path(d).relative_to(business).as_posix()])
    monkeypatch.setattr(script, "_health_detail",
                        lambda d: {"status": health[Path(d).name], "max_r_hat": 1.0162})
    s = json.loads(script.summarise(business, "hb").read_text(encoding="utf-8"))["refits"]
    assert s["roi"]["assessed"] and s["roi"]["channels"]["olv"]["fired"]
    assert (s["roi"]["first_run_health"], s["roi"]["export"]) == ("REVIEW", "../prior_sensitivity/hb_roi_retuned")
    assert [r["status"] for r in s["roi"]["runs"]] == ["REVIEW", "PASS"]
    assert s["carryover"]["assessed"] is False and "rerun with more tuning" in s["carryover"]["reason"]
    assert s["saturation"]["assessed"] is False
    assert s["saturation"]["reason"] == ("the refit loosening the saturation prior stayed at REVIEW "
                                         "after a rerun with more tuning (R-hat 1.016)")
    # A refit left from an earlier config isn't judged: the ROI refit's
    # config now asks for another sigma.
    (cfgs / "hb_roi.json").write_text(json.dumps({"stale": True}), encoding="utf-8")
    health["hb_saturation_retuned"] = "FAIL"
    monkeypatch.setattr(script, "_health_detail",
                        lambda d: {"status": health[Path(d).name], "max_r_hat": None})
    s = json.loads(script.summarise(business, "hb").read_text(encoding="utf-8"))["refits"]
    assert s["roi"] == {"assessed": False, "reason": "the refit loosening the ROI prior wasn't run "
                                                     "from the current config; rerun it"}
    assert s["saturation"]["reason"] == ("the refit loosening the saturation prior fell to FAIL "
                                         "after a rerun with more tuning")


# ----------------------------------------------------------------- the rule

def _draws(median, width, n=1000, seed=0):
    """Normal draws whose 90% interval is ``width`` wide."""
    return list(np.random.default_rng(seed).normal(median, width / 3.29, n))


def test_a_move_over_a_quarter_of_the_range_fires_and_one_under_doesnt():
    orig = {"olv": _draws(2.0, 1.0), "tv": _draws(1.0, 1.0)}
    refit = {"olv": [x + 0.40 for x in orig["olv"]], "tv": [x + 0.15 for x in orig["tv"]]}
    r = ps.judge(orig, refit, "PASS", "roi")
    w_olv = r["channels"]["olv"]["original"]["ci"][1] - r["channels"]["olv"]["original"]["ci"][0]
    assert r["channels"]["olv"]["fired"] and r["channels"]["olv"]["move"] == pytest.approx(0.40)
    assert r["channels"]["olv"]["share_of_range"] == pytest.approx(0.40 / w_olv)
    assert not r["channels"]["tv"]["fired"]
    assert ps.reason("roi", r["channels"]["olv"]).startswith("the return moves 0.40, ")
    assert ps.reason("roi", r["channels"]["olv"]).endswith("of its range, when the ROI prior is loosened")


def test_the_move_is_in_medians_and_the_range_is_the_original_fits():
    """A refit that is skewed and wider: the share must use the medians
    (not means) and the original fit's 5-95% width (not the refit's)."""
    rng = np.random.default_rng(4)
    o = np.exp(rng.normal(0.5, 0.6, 4000))
    w = o * 1.5 + 0.2
    r = ps.judge({"olv": list(o)}, {"olv": list(w)}, "PASS", "roi")["channels"]["olv"]
    width = np.quantile(o, 0.95) - np.quantile(o, 0.05)
    move = np.median(w) - np.median(o)
    assert r["move"] == pytest.approx(move, rel=1e-12)
    assert r["share_of_range"] == pytest.approx(move / width, rel=1e-12)
    assert abs(np.mean(w) - np.mean(o) - move) > 0.05          # a mean would give another move
    assert abs((np.quantile(w, 0.95) - np.quantile(w, 0.05)) - width) > 0.5


def test_draws_with_no_finite_median_or_range_are_not_a_pass():
    orig = {"olv": _draws(2.0, 1.0), "tv": [1.0] * 50}
    r = ps.judge(orig, {"olv": [float("nan")] * 50, "tv": [1.0] * 50}, "PASS", "roi")
    assert r["channels"]["olv"]["assessed"] is False and r["channels"]["tv"]["assessed"] is False
    v = ps.channel_verdict({"refits": {"roi": r}}, "olv")
    assert v["status"] == "not assessed" and "no finite median or range" in v["reason"]


def test_a_refit_that_would_loosen_nothing_is_refused():
    """Business C's hb configs set neither the ROI-scaled effect prior nor
    a carryover prior (hb's default Beta(2, 2) is already a + b = 4), so
    those refits would be the original fit again."""
    c = json.loads((ROOT / "data/business_c/configs/hb_tuned.json").read_text(encoding="utf-8"))
    ch = list(c["channel_columns"].values()) if isinstance(c["channel_columns"], dict) else c["channel_columns"]
    with pytest.raises(UserValueError, match="the ROI refit wouldn't loosen anything"):
        ps.refit_config(c, "hb", "roi", ch)
    with pytest.raises(UserValueError, match="the carryover refit wouldn't loosen"):
        ps.refit_config(c, "hb", "carryover", ch)
    assert ps.refit_config(c, "hb", "saturation", ch)["model_spec"]["half_saturation_sdlog"] == 1.4
    lam = copy.deepcopy(_config("hb.json"))
    lam["model_spec"]["saturation_prior"] = "lam"
    lam["model_spec"].pop("effect_prior")
    with pytest.raises(UserValueError, match="the saturation refit wouldn't loosen anything"):
        ps.refit_config(lam, "hb", "saturation", CHANNELS)
    wide = copy.deepcopy(_config("pymc.json"))
    wide["model_spec"]["adstock_prior"]["olv"] = [1.0, 3.0]
    with pytest.raises(UserValueError, match="olv's prior"):
        ps.refit_config(wide, "pymc", "carryover", CHANNELS)


def _differences(got, want, path="", rel=1e-9):
    """Every place two JSON trees differ, as 'path: got != want'. Numbers
    count as equal within rel (Windows and Linux maths libraries differ in
    the last digits); keys, lengths, strings and anything bigger are exact.
    Each difference names its own path, so two lists' items are never read
    side by side, as pytest's diff of a whole dict lines them up."""
    if isinstance(want, dict) and isinstance(got, dict):
        if set(got) != set(want):
            return [f"{path}: keys {sorted(got)} != {sorted(want)}"]
        return [d for k in want for d in _differences(got[k], want[k], f"{path}.{k}", rel)]
    if isinstance(want, list) and isinstance(got, list):
        if len(got) != len(want):
            return [f"{path}: length {len(got)} != {len(want)}"]
        return [d for i, (g, w) in enumerate(zip(got, want)) for d in _differences(g, w, f"{path}[{i}]", rel)]
    numbers = (int, float)
    if isinstance(want, numbers) and isinstance(got, numbers) and not isinstance(want, bool) \
            and not isinstance(got, bool):
        return [] if got == pytest.approx(want, rel=rel, abs=0) else [f"{path}: {got!r} != {want!r}"]
    return [] if got == want else [f"{path}: {got!r} != {want!r}"]


def test_differences_names_each_place_and_ignores_only_last_digit_noise():
    want = {"roi_draws": {"olv": [0.7437302940516091, 1.0], "social": [2.6270154349315993]}, "n": 2}
    noisy = {"roi_draws": {"olv": [0.7437302940516092, 1.0], "social": [2.6270154349315996]}, "n": 2}
    assert _differences(noisy, want) == []
    moved = copy.deepcopy(want)
    moved["roi_draws"]["olv"][0] = 2.6270154349315993
    assert _differences(moved, want) == [".roi_draws.olv[0]: 2.6270154349315993 != 0.7437302940516091"]
    assert _differences({**want, "n": 3}, want) == [".n: 3 != 2"]
    assert _differences({"roi_draws": {"olv": [1.0]}, "n": 2}, want)[0].startswith(".roi_draws: keys")


def test_the_committed_prior_checks_rebuild_with_this_code():
    """Draw order unchanged: business F's committed prior_check.json files
    are what the code gives for their configs, to the last digits the
    platform's maths library may change."""
    from rapid_mmm import hb_export as hx
    cfg = _config("hb.json")
    spec = hx.parse_hb_config(cfg, F / "configs")
    data = hx.prepare(spec, hx.read_panel(spec))
    got = json.loads(json.dumps(priors.hb_prior_check(data, seed=int(spec["sampling"]["seed"]))))
    want = json.loads((F / "hb_fit" / "prior_check.json").read_text(encoding="utf-8"))
    assert _differences(got, want) == []
    pytest.importorskip("pymc_marketing")
    from rapid_mmm import pymc_export as px
    p = _config("pymc.json")
    frame, channels = px._read_frame(p)
    got = json.loads(json.dumps(px.pymc_prior_check_for(frame, p, channels)))
    want = json.loads((F / "pymc_fit" / "prior_check.json").read_text(encoding="utf-8"))
    assert _differences(got, want) == []


@pytest.mark.parametrize("health", ["REVIEW", "FAIL", None])
def test_a_refit_that_didnt_converge_or_run_is_not_assessed(health):
    orig = {"olv": _draws(2.0, 1.0)}
    r = ps.judge(orig, {"olv": [x + 5 for x in orig["olv"]]} if health else None, health, "carryover")
    assert r["assessed"] is False and "the carryover prior" in r["reason"]
    v = ps.channel_verdict({"refits": {"carryover": r}}, "olv")
    assert v["status"] == "not assessed" and v["reason"].startswith("prior sensitivity not assessed: ")


def test_one_refit_that_fires_caps_even_when_another_couldnt_be_judged():
    orig = {"olv": _draws(2.0, 1.0)}
    summary = {"refits": {"roi": ps.judge(orig, {"olv": [x + 0.5 for x in orig["olv"]]}, "PASS", "roi"),
                          "carryover": ps.judge(orig, None, "FAIL", "carryover"),
                          "saturation": ps.judge(orig, orig, "PASS", "saturation")}}
    v = ps.channel_verdict(summary, "olv")
    assert v["status"] == "capped" and "the ROI prior is loosened" in v["reason"]
    only_sat = ps.channel_verdict({"refits": {"saturation": summary["refits"]["saturation"]}}, "olv")
    assert only_sat["status"] == "passed"
    # "each" only when every refit was judged; otherwise the judged ones are named.
    assert only_sat["reason"].startswith("prior sensitivity: the return holds when the saturation "
                                         "prior is loosened; not assessed: ")
    two = ps.channel_verdict({"refits": {p: summary["refits"]["saturation"] for p in ("roi", "saturation")}},
                             "olv")
    assert two["reason"].startswith("prior sensitivity: the return holds when the ROI and saturation "
                                    "priors are loosened; not assessed: the refit loosening the carryover")
    every = ps.channel_verdict({"refits": {p: summary["refits"]["saturation"] for p in ps.PRIORS}}, "olv")
    assert every == {"status": "passed", "not_assessed": [],
                     "reason": "prior sensitivity: the return holds when each prior is loosened"}
    assert ps.channel_verdict(None, "olv") == {"status": "not run", "reason": "prior sensitivity not run"}


# ------------------------------------------------------------ through grading

@pytest.fixture(scope="module")
def business_f_copy(tmp_path_factory):
    """Business F without its answer key, so grading reads only what it may."""
    d = tmp_path_factory.mktemp("f") / "business_f"
    shutil.copytree(F, d, ignore=shutil.ignore_patterns("truth*", "prior_sensitivity*"))
    return d


def _grade(folder):
    cfg, models = grading.load_manifest(folder)
    return json.loads(json.dumps(grading.grade_dataset(cfg, models), default=float))


def _plant(folder, refits):
    (folder / "hb_fit" / ps.FILE).write_text(json.dumps({"rule": ps.RULE, "refits": refits}),
                                             encoding="utf-8")


def _plant_olv_move(folder):
    orig = ps.roi_draws(folder / "hb_fit")
    width = np.subtract(*np.quantile(orig["olv"], [0.95, 0.05]))
    moved = {ch: [x + (0.4 * width if ch == "olv" else 0.0) for x in d] for ch, d in orig.items()}
    _plant(folder, {"roi": ps.judge(orig, moved, "PASS", "roi"),
                    "carryover": ps.judge(orig, orig, "PASS", "carryover"),
                    "saturation": ps.judge(orig, None, None, "saturation")})


def test_shipped_as_a_note_a_move_is_listed_and_caps_nothing(business_f_copy):
    """Business F's acceptance check failed (2026-12-21), so 0.12.1 ships the
    check as a note: the same planted move is flagged, and no grade moves."""
    assert ps.CAPS_GRADE is False
    before = _grade(business_f_copy)
    _plant_olv_move(business_f_copy)
    try:
        after = _grade(business_f_copy)
    finally:
        (business_f_copy / "hb_fit" / ps.FILE).unlink()
    olv = after["models"]["hb_fit"]["channels"]["olv"]
    b = before["models"]["hb_fit"]["channels"]["olv"]
    assert (olv["roi_grade"], olv["curve_grade"]) == (b["roi_grade"], b["curve_grade"])
    assert olv["questions"]["data"] == b["questions"]["data"]
    sens = olv["components"]["identifiability"]["value"]["prior_sensitivity"]
    assert sens["status"] == "flagged" and sens["note"] == ps.NOTE_ONLY
    assert "when the ROI prior is loosened" in olv["components"]["identifiability"]["reason"]
    assert after["headline"] == before["headline"]


def test_a_channel_whose_return_moves_with_a_prior_is_capped_at_c_and_its_answer_names_the_prior(
        business_f_copy, monkeypatch):
    """The rule as built, for when the check passes its acceptance test."""
    monkeypatch.setattr(ps, "CAPS_GRADE", True)
    before = _grade(business_f_copy)
    _plant_olv_move(business_f_copy)
    try:
        after = _grade(business_f_copy)
    finally:
        (business_f_copy / "hb_fit" / ps.FILE).unlink()
    olv = after["models"]["hb_fit"]["channels"]["olv"]
    ident = olv["components"]["identifiability"]
    assert ident["level"] == "C" and ident["value"]["prior_sensitivity"]["status"] == "capped"
    assert "capped at C: the return moves" in ident["reason"]
    data = olv["questions"]["data"]
    assert (data["letter"], data["answer"]) == ("C", "Blurred")
    assert "when the ROI prior is loosened" in data["reason"]
    assert grades.FIX_PRIOR.format(channel="olv") in data["fix"]
    assert grades.worst([olv["roi_grade"], "C"]) == olv["roi_grade"]   # the grade is C or lower
    # The bootstrap resamples carry the cap too, so the grade isn't "borderline".
    st = olv["stability"]["roi_grade"]
    assert st["holds"] == 1.0 and "label" not in st
    for ch in ("tv", "search", "social"):                 # unmoved channels keep their grade
        assert after["models"]["hb_fit"]["channels"][ch]["roi_grade"] == \
            before["models"]["hb_fit"]["channels"][ch]["roi_grade"]
        assert after["models"]["hb_fit"]["channels"][ch]["components"]["identifiability"]["value"][
            "prior_sensitivity"]["status"] == "passed"
    assert after["not_assessed"]["prior_sensitivity"] == (
        "hb_fit: the refit loosening the saturation prior didn't run; pymc_fit: not run; "
        "meridian_fit: not run")


def test_refits_that_fail_to_converge_leave_every_channel_uncapped_and_say_not_assessed(business_f_copy):
    before = _grade(business_f_copy)
    orig = ps.roi_draws(business_f_copy / "hb_fit")
    far = {ch: [x + 100 for x in d] for ch, d in orig.items()}   # would fire, if judged
    _plant(business_f_copy, {p: ps.judge(orig, far, "FAIL", p) for p in ps.PRIORS})
    try:
        after = _grade(business_f_copy)
    finally:
        (business_f_copy / "hb_fit" / ps.FILE).unlink()
    for ch, u in after["models"]["hb_fit"]["channels"].items():
        b = before["models"]["hb_fit"]["channels"][ch]
        assert (u["roi_grade"], u["curve_grade"]) == (b["roi_grade"], b["curve_grade"]), ch
        assert u["components"]["identifiability"]["level"] == b["components"]["identifiability"]["level"]
        sens = u["components"]["identifiability"]["value"]["prior_sensitivity"]
        assert sens["status"] == "not assessed" and "didn't converge (health FAIL)" in sens["reason"]
        assert "prior sensitivity not assessed" in u["components"]["identifiability"]["reason"]


def test_business_f_s_six_refits_are_judged_as_recorded_and_move_no_grade():
    """The committed summaries: hb's ROI and carryover refits stayed at
    REVIEW after their rerun (not assessed), hb's saturation refit passed on
    its rerun, PyMC-Marketing's three passed; no channel moved more than 7%
    of its range, so online video isn't flagged and the acceptance check
    failed (2026-12-21). Every grade equals the one before the refits, in
    the two models' own grades (grades.json has had Meridian in it since
    2026-12-23, which moved search to C)."""
    hb, pymc = ps.read(F / "hb_fit"), ps.read(F / "pymc_fit")
    assert [hb["refits"][p]["assessed"] for p in ps.PRIORS] == [False, False, True]
    assert [r["status"] for r in hb["refits"]["roi"]["runs"]] == ["REVIEW", "REVIEW"]
    assert [r["status"] for r in hb["refits"]["saturation"]["runs"]] == ["REVIEW", "PASS"]
    assert all(pymc["refits"][p]["assessed"] and pymc["refits"][p]["health"] == "PASS" for p in ps.PRIORS)
    shares = [row["share_of_range"] for s in (hb, pymc) for r in s["refits"].values() if r["assessed"]
              for row in r["channels"].values()]
    assert len(shares) == 16 and max(shares) < 0.08
    for s in (hb, pymc):
        assert {ps.channel_verdict(s, ch)["status"] for ch in CHANNELS} == {"passed"}
    g = json.loads((F / "grades_2026-12-19" / "grades.json").read_text(encoding="utf-8"))
    before = json.loads((ROOT / "tests/fixtures/grades_before_questions.json").read_text(encoding="utf-8"))
    assert {m: {c: [u["roi_grade"], u["curve_grade"]] for c, u in v["channels"].items()}
            for m, v in g["models"].items()} == before["business_f"]["models"]
    for m in ("hb_fit", "pymc_fit"):
        for ch, u in g["models"][m]["channels"].items():
            assert u["components"]["identifiability"]["value"]["prior_sensitivity"]["status"] == "passed", (m, ch)


def test_without_refits_the_grades_read_as_before(business_f_copy):
    g = _grade(business_f_copy)
    committed = json.loads((F / "grades.json").read_text(encoding="utf-8"))
    assert g["not_assessed"]["prior_sensitivity"] == "not run"
    for m, v in g["models"].items():
        for ch, u in v["channels"].items():
            assert "prior_sensitivity" not in u["components"]["identifiability"]["value"]
            assert u["components"]["identifiability"]["reason"].endswith("; prior sensitivity not run")
            assert u["roi_grade"] == committed["models"][m]["channels"][ch]["roi_grade"]
