"""The modelling knowledge base: schema, links, and each symptom's signal.

Every signal fires on the data or run that showed it and stays silent on a
clean case. Sample A is made-up exports with no weekly data, posterior or
configs, so most signals are not applicable there;
test_no_entry_fires_on_sample_a checks that none fires and that the ones
sample A can feed (health, ROI against its lift test) are applicable.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

import pytest

from rapid_mmm import knowledge
from rapid_mmm.knowledge import signals

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
BC, BD, BE = DATA / "business_c", DATA / "business_d", DATA / "business_e"
LOCAL_PATH = re.compile(r"[A-Za-z]:(\\\\|\\|/)Users(\\\\|\\|/)|/Users/|/home/", re.IGNORECASE)


def _local(path: Path) -> Path:
    """Model binaries and E's raw workbook are git-ignored: skip, don't fail,
    where they aren't (CI, a fresh clone)."""
    if not path.exists():
        pytest.skip(f"{path.relative_to(ROOT).as_posix()} is git-ignored and not in this checkout")
    return path


def _git_ignored(rel: str) -> bool:
    import subprocess

    try:
        # A folder rule (hb_model/) matches a missing folder only through a path inside it.
        return any(subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", r]).returncode == 0
                   for r in (rel, rel + "/x"))
    except OSError:
        return False


def _json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _data_checks(config_path: Path) -> dict:
    """scripts/data_checks.py's checks on a dataset, as the script runs them."""
    pd = pytest.importorskip("pandas")
    sys.path.insert(0, str(ROOT / "scripts"))
    import data_checks

    cfg = _json(config_path)
    csv_path = Path(cfg["csv_path"])
    for base in (ROOT, config_path.parent, config_path.parents[1]):
        if (base / csv_path).exists():
            csv_path = base / csv_path
            break
    else:
        csv_path = config_path.parents[1] / csv_path.name
    cols = cfg["channel_columns"]
    return data_checks.checks(pd.read_csv(csv_path), cfg.get("date_column", "date"),
                              cfg.get("geo_column", "geo"), list(cols), cfg.get("control_columns") or [])


# ------------------------------------------------------------------ schema

def test_every_entry_loads_and_follows_the_schema():
    es = knowledge.entries()
    assert len(es) == 20
    assert len({e["id"] for e in es}) == 20
    assert {e["symptom"]["signal"] for e in es} == set(signals.SIGNALS)
    for e in es:
        assert e["status"] in knowledge.STATUSES
        assert (e["status"] == "validated") == any(f["shown_to_work"] for f in e["fixes"])
        assert knowledge.get(e["id"])["title"] == e["title"]
    # Honest status: no fix has yet been shown to improve recovery against a truth.
    assert {e["status"] for e in es} == {"observed", "hypothesis"}


@pytest.mark.parametrize("change, message", [
    (lambda e: e.pop("diagnosis"), "missing"),
    (lambda e: e.update(status="validated"), "validated exactly when"),
    (lambda e: e["fixes"][0].update(shown_to_work=True), "validated exactly when"),
    (lambda e: e["symptom"].update(signal="no_such_signal"), "unknown signal"),
    (lambda e: e["fixes"].reverse(), "ranked"),
    (lambda e: e.update(engines=["sas"]), "engines"),
    (lambda e: e.update(extra=1), "unknown fields"),
    (lambda e: e["evidence"][0].pop("test"), "evidence needs"),
])
def test_validate_rejects_a_broken_entry(change, message):
    e = json.loads(json.dumps(knowledge.get("stuck-chain-or-competing-modes")))
    knowledge.validate(e)
    change(e)
    with pytest.raises(knowledge.EntryError, match=message):
        knowledge.validate(e)


def _slug(heading: str) -> str:
    """GitHub's anchor for a markdown heading."""
    s = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return s.replace(" ", "-")


def _anchors(path: Path) -> set[str]:
    return {_slug(m.group(1)) for m in re.finditer(r"^#{1,6} (.+)$", path.read_text(encoding="utf-8"), re.M)}


def test_links_evidence_and_tests_resolve():
    here = globals()
    for e in knowledge.entries():
        for link in e["decisions"] + e["learnings"]:
            path, _, anchor = link.partition("#")
            assert (ROOT / path).exists(), (e["id"], link)
            assert anchor in _anchors(ROOT / path), (e["id"], link)
        for ev in e["evidence"]:
            for token in re.findall(r"(?:data|docs)/[\w./*-]+", ev["run"]):
                rel = token.rstrip(".,;")
                # A git-ignored path (model binaries) may be absent, in a folder that is
                # there; a typo may not.
                assert (ROOT / rel).exists() or ((ROOT / rel).parent.is_dir() and _git_ignored(rel)), \
                    (e["id"], token)
            file, _, name = ev["test"].partition("::")
            if file == "tests/test_knowledge.py":
                assert name in here, (e["id"], ev["test"])
            else:
                assert file.startswith("tests/test_") and (ROOT / file).exists(), (e["id"], ev["test"])
                assert re.search(rf"^def {re.escape(name)}\(", (ROOT / file).read_text(encoding="utf-8"),
                                 re.M), (e["id"], ev["test"])
    assert all(d["id"] for d in knowledge.entries() if "DECISIONS" in json.dumps(d["decisions"]))


def test_entries_name_no_clients_and_no_local_paths():
    names_file = ROOT / ".client-names.txt"
    names = [n.strip().lower() for n in names_file.read_text(encoding="utf-8").splitlines()
             if n.strip() and not n.startswith("#")] if names_file.exists() else []
    for p in knowledge.ENTRIES_DIR.glob("*.json"):
        text = p.read_text(encoding="utf-8")
        assert not LOCAL_PATH.search(text), p.name
        assert not [n for n in names if n in text.lower()], p.name


def test_the_docs_list_every_entry_with_its_status():
    rows = re.findall(r"^\| `([a-z0-9-]+)` \| .+? \| (\w+) \| `(\w+)` \|", (ROOT / "docs" / "knowledge.md")
                      .read_text(encoding="utf-8"), re.M)
    listed = {i: (s, sig) for i, s, sig in rows}
    assert listed == {e["id"]: (e["status"], e["symptom"]["signal"]) for e in knowledge.entries()}


def test_entries_ship_inside_the_package():
    from importlib.resources import files

    found = [p.name for p in (files("rapid_mmm.knowledge") / "entries").iterdir()
             if p.name.endswith(".json")]
    assert len(found) == 20


# ---------------------------------------------------- sample A (clean case)

def test_no_entry_fires_on_sample_a(monkeypatch):
    from rapid_mmm.models import ModelSet

    monkeypatch.delenv("MMM_DATA_DIR", raising=False)
    monkeypatch.setenv("MMM_MODELS", str(DATA / "models.json"))
    ms = ModelSet.from_env()
    applicable = set()
    # Sample A's one experiment: search's lift test, given to Meridian and Robyn.
    lift = _json(DATA / "meridian_sample" / "model_info.json")["calibration"]["channels"]["search"][0]
    for name in ("meridian", "pymc", "robyn"):
        info = _json(DATA / f"{name}_sample" / "model_info.json")
        health = ms.model_health(name)
        roi = ms.get(name).channel_roi("search")
        inputs = {
            "go-dark-partial-capture": ((info.get("design") or {},), {}),
            "placebo-draw-dependent": ((info.get("design") or {},), {}),
            "calibration-must-target-the-experiment": ((info.get("calibration_experiments"),), {}),
            "converged-but-wrong": ((health, roi, {"roi": lift["experiment_roi"],
                                                   "standard_error": lift["standard_error"],
                                                   "source": "lift test"}), {}),
            "stuck-chain-or-competing-modes": (({"max_r_hat": info["health"].get("max_r_hat")},), {}),
            "baseline-level-tradeoff": (({"max_r_hat": info["health"].get("max_r_hat")},), {}),
            "experiment-readout-confounded": (({},), {}),
            "indicator-controls-become-region-intercepts": (({},), {"engine": name}),
            "prior-cant-override-confounded-evidence": (({},), {}),
            "collinear-channels-swap-a-brand-effect": (({}, {}), {}),
            "benchmark-prior-pins-carryover": (({},), {}),
            "priors-imply-absurd-media-share": (({},), {}),
            "demand-following-channel-over-credited": (({},), {}),
            "control-is-a-mediator": (({},), {}),
            "vif-passes-but-pairs-are-inseparable": (({},), {}),
            "raw-controls-act-as-a-second-intercept": (({}, {}), {"engine": name}),
            "baseline-speed-differs-across-engines": (({},), {}),
            "flighted-channels-run-in-high-weeks": (({},), {}),
            "low-osa-weeks-flagged-as-anomalies": (({}, {}), {"driver_name": "osa"}),
            # Sample A's exports have no prior ROI draws, so no contraction.
            "posterior-wider-than-prior": (({c: None for c in ms.get(name).channels},), {}),
        }
        assert set(inputs) == {e["id"] for e in knowledge.entries()}
        for eid, (args, kw) in inputs.items():
            res = knowledge.check(eid, *args, **kw)
            assert not res["fired"], (name, eid, res)
            if res["applicable"]:
                applicable.add(eid)
    # Not vacuous: sample A can feed these two, and they stay silent.
    assert {"converged-but-wrong", "stuck-chain-or-competing-modes"} <= applicable


# ----------------------------------------------------------- experiments

def test_go_dark_partial_capture_fires_on_business_c_grid():
    grid = _json(BC / "tv_carryover_grid.json")["usable"]["cells"]
    cell = {(c["dark_weeks"], c["cooldown_weeks"]): c for c in grid}
    short = knowledge.check("go-dark-partial-capture", cell[(2, 0)])
    assert short["fired"] and short["kind"] == "partial_capture"
    assert short["values"]["adstock_share_measured"] == {"meridian": 0.6094, "pymc-marketing": 0.6957}
    assert cell[(2, 0)]["truth"]["share_captured"] < 0.6
    longest = cell[(5, 6)]
    quiet = knowledge.check("go-dark-partial-capture", longest)
    assert min(v["adstock_share_measured"] for v in longest["by_model"].values()) >= 0.9
    assert quiet["applicable"] and not quiet["fired"]
    server = _json(BD / "server_checks.json")["design_tv_go_dark"]
    res = knowledge.check("go-dark-partial-capture", server)
    assert res["fired"] and res["kind"] == "sustained_reading" and res["values"] == {"weeks": 8}
    scale_up = knowledge.check("go-dark-partial-capture", {**server, "design_type": "scale_up"})
    assert not scale_up["applicable"]


def test_placebo_draw_dependent_fires_on_the_servers_random_draw():
    server = _json(BD / "server_checks.json")["design_tv_go_dark"]
    assert server["reliability"]["strategy"] == "random"
    res = knowledge.check("placebo-draw-dependent", server)
    assert res["fired"] and "random draw of 6 windows" in res["detail"]
    for c in _json(BC / "tv_carryover_grid.json")["usable"]["cells"]:
        quiet = knowledge.check("placebo-draw-dependent", c)
        assert quiet["applicable"] and not quiet["fired"], (c["dark_weeks"], c["cooldown_weeks"])
    cell = _json(BC / "tv_carryover_grid.json")["usable"]["cells"][0]
    unweighted = knowledge.check("placebo-draw-dependent", {**cell, "likelihood_weight": None})
    assert unweighted["fired"] and "counted as independent" in unweighted["detail"]
    noisy = knowledge.check("placebo-draw-dependent", {**cell, "null_sd_relative_difference": 0.3})
    assert noisy["fired"]


def test_calibration_target_fires_on_a_go_dark_record():
    # No fit has been calibrated with a go-dark test (R17): the record has
    # the shape rapid_mmm.calibrate.pull writes into model_info.json.
    record = {"registry": "experiments", "mode": "roi_prior", "notes": [],
              "used": [{"id": "tv-dark-1", "revision": 1, "design_type": "go_dark"}]}
    res = knowledge.check("calibration-must-target-the-experiment", record)
    assert res["fired"] and res["values"]["go_dark_experiments"] == ["tv-dark-1"]
    target = knowledge.check("calibration-must-target-the-experiment",
                             {**record, "target": "experiment_prediction"})
    assert target["applicable"] and not target["fired"]
    lift = {**record, "used": [{"id": "search-up", "revision": 1, "design_type": "scale_up"}]}
    assert not knowledge.check("calibration-must-target-the-experiment", lift)["fired"]
    # The quantities differ: the truth keeps 0.57 of the effect in a 2-week window.
    cell = _json(BC / "tv_carryover_grid.json")["usable"]["cells"][0]
    assert (cell["dark_weeks"], cell["cooldown_weeks"]) == (2, 0)
    assert cell["truth"]["share_captured"] == pytest.approx(0.5675, abs=1e-4)


# ------------------------------------------------------------------ health

def test_converged_but_wrong_fires_on_business_c_meridian_search(monkeypatch):
    from rapid_mmm.models import ModelSet

    monkeypatch.delenv("MMM_DATA_DIR", raising=False)
    monkeypatch.setenv("MMM_MODELS", f"meridian={BC / 'meridian_before'},pymc={BC / 'pymc_before'}")
    ms = ModelSet.from_env()
    truth = {"roi": _json(BC / "truth.json")["roi_switch_off"]["search"], "source": "truth"}
    health = ms.model_health("meridian")
    assert health["status"] != "FAIL"
    res = knowledge.check("converged-but-wrong", health, ms.get("meridian").channel_roi("search"), truth)
    assert res["fired"] and res["values"]["reference"] == pytest.approx(3.6037, abs=1e-4)
    assert res["values"]["roi_ci"][0] > 7
    # PyMC-Marketing's wide interval covers the truth: silent.
    quiet = knowledge.check("converged-but-wrong", ms.model_health("pymc"),
                            ms.get("pymc").channel_roi("search"), truth)
    assert quiet["applicable"] and not quiet["fired"]
    # A failing model isn't this symptom (its failed checks come first).
    failing = knowledge.check("converged-but-wrong", {**health, "status": "FAIL"},
                              ms.get("meridian").channel_roi("search"), truth)
    assert failing["applicable"] and not failing["fired"]


def test_split_chains_tells_stuck_from_modes_on_business_d():
    np = pytest.importorskip("numpy")
    az = pytest.importorskip("arviz")
    pymc_info = _json(BD / "pymc_before" / "model_info.json")["health"]
    lp = az.from_netcdf(_local(BD / "pymc_before" / "pymc_model.nc")).sample_stats["lp"].values
    stuck = knowledge.check("stuck-chain-or-competing-modes",
                            {"max_r_hat": pymc_info["max_r_hat"], **signals.chain_summary(lp[..., None], lp)})
    assert stuck["kind"] == "stuck_chain" and stuck["values"]["stuck_chain"] == 0
    assert 6 < stuck["values"]["lp_gap_sd"][0] < 10

    def hb(folder):
        meta = _json(BD / folder / "hb_model" / "meta.json")["diagnostics"]
        alpha = np.load(_local(BD / folder / "hb_model" / "posterior.npz"))["alpha"]
        return {"max_r_hat": meta["max_r_hat"], **signals.chain_summary(alpha)}

    modes = knowledge.check("stuck-chain-or-competing-modes", hb("hb_fit"))
    assert modes["kind"] == "competing_modes"
    assert set(modes["values"]["split"]) == {"3", "6"}  # olv, tv (hb sorts channels)
    quiet = knowledge.check("stuck-chain-or-competing-modes", hb("hb_before"))
    assert quiet["applicable"] and not quiet["fired"]


def test_readout_confounded_fires_on_business_e_social():
    """Business E's readout checks (data only). Social's revision 1 had the
    wrong window; its current record still shows consideration moving in
    Quebec. TV fires too although its readout matches the truth
    (test_truth.json): the signal is a screen."""
    checks = _json(ROOT / "data" / "business_e" / "readout_checks.json")["tests"]

    def check(eid, window_key):
        c = checks[eid]
        return knowledge.check("experiment-readout-confounded",
                               {**c, "window": {"readout": c["window"]["readout"],
                                                "record": c["window"][window_key]}})

    first = check("e-social-double-quebec", "record_revision_1")
    assert first["kind"] == "window_mismatch" and first["values"]["window"] == {"readout": 9, "record": 7}
    now = check("e-social-double-quebec", "record_now")
    assert now["kind"] == "driver_moved" and "brand_consideration" in now["values"]["drivers_moved"]
    assert check("e-tv-go-dark-atlantic", "record_now")["fired"]   # a false alarm, recorded
    truth = _json(ROOT / "data" / "business_e" / "test_truth.json")["tests"]["e-tv-go-dark-atlantic"]
    assert truth["true_lift_readout_window_cad"] == pytest.approx(truth["readout"]["lift_cad"], rel=0.02)
    quiet = knowledge.check("experiment-readout-confounded", {
        "window": {"readout": 9, "record": 9}, "lift_pct": 4.4, "pre_gap_drift_pct": 0.5,
        "driver_z": {"brand_consideration": 0.3, "tv_spend": -0.8}})
    assert quiet["applicable"] and not quiet["fired"]
    assert not knowledge.check("experiment-readout-confounded", {})["applicable"]


def test_prior_overridden_fires_on_business_e_calibrated_meridian():
    """Business E's converted TV prior (median exp(1.409) = 4.09) left TV's
    ROI at 8.24 from 8.12: moved away from the prior. A posterior that
    follows the prior halfway stays silent."""
    import math

    def roi(folder):
        rows = csv.DictReader(open(ROOT / "data" / "business_e" / folder / "channel_summary.csv",
                                   encoding="utf-8"))
        return {r["channel"]: float(r["roi"]) for r in rows}

    before, after = roi("meridian_fit"), roi("meridian_calibrated")
    info = _json(ROOT / "data" / "business_e" / "meridian_calibrated" / "model_info.json")
    prior = info["calibration_experiments"]["converted"][0]["prior"]
    s = {"tv": {"before": before["tv"], "after": after["tv"], "prior_median": math.exp(prior["mu"])}}
    res = knowledge.check("prior-cant-override-confounded-evidence", s)
    assert res["fired"] and res["values"]["move_share"]["tv"] < 0
    half = {"tv": dict(s["tv"], after=(s["tv"]["before"] + s["tv"]["prior_median"]) / 2)}
    assert not knowledge.check("prior-cant-override-confounded-evidence", half)["fired"]


def test_indicator_controls_fire_on_business_d_meridian_plan():
    """The plan refit's four anomaly indicators (one region-week each) fire;
    point 11C's config, which masks those weeks instead, is silent."""
    rows = list(csv.DictReader(open(BD / "meridian_weekly.csv", encoding="utf-8")))

    def run(name, engine="meridian"):
        controls = _json(BD / "configs" / name)["coord_to_columns"]["controls"]
        return knowledge.check("indicator-controls-become-region-intercepts",
                               signals.control_support(rows, controls, geo="geo"), engine=engine)

    plan = run("meridian_plan.json")
    assert plan["kind"] == "indicator_as_intercept" and len(plan["values"]["controls"]) == 4
    assert set(plan["values"]["controls"].values()) == {1}
    fixed = run("meridian_plan_11c.json")
    assert fixed["applicable"] and not fixed["fired"]
    assert not run("meridian_plan.json", engine="hb")["applicable"]


def test_level_tradeoff_fires_on_business_d_meridian_plan():
    """Business D's Meridian plan refit, as read per chain from the saved
    model (off this laptop): mu_t's level by chain, and mu_t + mean tau_g,
    whose four values lie in -0.87 to -0.80 (the ends are what the signal
    reads). R-hat comes from the committed export."""
    rhat = _json(BD / "meridian_plan" / "model_info.json")["health"]["max_r_hat"]
    seen = knowledge.check("baseline-level-tradeoff", {
        "max_r_hat": rhat, "national": [-1.16, -0.75, -1.20, -1.03], "combined": [-0.80, -0.87]})
    assert seen["kind"] == "level_tradeoff"
    assert seen["values"] == {"national_gap": 0.45, "combined_spread": 0.07}

    # A control trading with the baseline moves the combined level with it.
    control = knowledge.check("baseline-level-tradeoff", {
        "max_r_hat": rhat, "national": [-1.16, -0.75, -1.20, -1.03], "combined": [-0.95, -0.55, -1.0, -0.85]})
    assert control["applicable"] and not control["fired"]
    converged = knowledge.check("baseline-level-tradeoff", {
        "max_r_hat": 1.01, "national": [-1.16, -0.75], "combined": [-0.80, -0.87]})
    assert converged["applicable"] and not converged["fired"]
    assert not knowledge.check("baseline-level-tradeoff", {"national": [-1.0]})["applicable"]


def test_wider_than_prior_fires_on_business_e_meridian_crm():
    """Round 2 R5. From the exports' 200 posterior draws and the roi_m
    sigma (the grader needs 1,000 draws, so it reads this after the cloud
    re-export): CRM fires in both Meridian fits; hb's CRM is silent."""
    from rapid_mmm import grades
    from rapid_mmm.results import MMMResults

    e = knowledge.get("posterior-wider-than-prior")
    assert e["symptom"]["thresholds"]["max_contraction"] == grades.WIDER_THAN_PRIOR
    for folder, expected in (("meridian_fit", -0.44), ("meridian_calibrated", -0.37)):
        d = ROOT / "data" / "business_e" / folder
        sigma = json.loads((d / "model_info.json").read_text(encoding="utf-8"))["prior_roi"]["roi_prior"]["crm"]["sigma"]
        c = grades.log_contraction(MMMResults.load(d).roi_draws("crm"), prior_log_sigma=sigma)
        assert c == pytest.approx(expected, abs=0.005)
        res = knowledge.check(e, {"crm": c})
        assert res["fired"] and res["values"]["contraction"] == {"crm": c}
    hb = json.loads((ROOT / "data/business_e/hb_fit/model_info.json").read_text(encoding="utf-8"))["prior_roi"]
    c = grades.log_contraction(hb["posterior"]["crm"], prior=hb["channels"]["crm"])
    assert c > 0 and not knowledge.check(e, {"crm": c})["fired"]
    assert not knowledge.check(e, {"social": -0.04})["fired"]          # noise doesn't fire
    assert not knowledge.check(e, {"crm": None})["applicable"]


def test_carryover_swap_fires_on_business_d_hb_fit():
    np = pytest.importorskip("numpy")
    checks = _data_checks(BD / "configs" / "hb_plan.json")
    chans = sorted(_json(BD / "configs" / "hb_plan.json")["channel_columns"].values())

    def means(folder):
        a = np.load(_local(BD / folder / "hb_model" / "posterior.npz"))["alpha"].mean(axis=1)
        return {c: a[:, i].tolist() for i, c in enumerate(chans)}

    res = knowledge.check("collinear-channels-swap-a-brand-effect", means("hb_fit"), checks)
    assert res["fired"]
    [swap] = res["values"]["swaps"]
    assert swap["pair"] == ["olv", "tv"] and swap["within_geo"] == pytest.approx(0.569, abs=0.005)
    quiet = knowledge.check("collinear-channels-swap-a-brand-effect", means("hb_before"), checks)
    assert quiet["applicable"] and not quiet["fired"]
    # The swap alone isn't enough: below the correlation threshold it's silent.
    loose = knowledge.check("collinear-channels-swap-a-brand-effect", means("hb_fit"), checks,
                            min_correlation=0.6)
    assert not loose["fired"]


def test_prior_edge_fires_on_constructed_draws():
    # A hypothesis: no fit with the plan's carryover priors has run yet.
    np = pytest.importorskip("numpy")
    from rapid_mmm import priors

    rng = np.random.default_rng(0)
    prior = rng.beta(1.0, 8.4, 20000)  # digital carryover prior: 95th percentile 0.30
    pinned = priors.prior_vs_posterior({"ctv": prior}, {"ctv": rng.uniform(0.24, 0.31, 4000)})
    res = knowledge.check("benchmark-prior-pins-carryover", pinned)
    assert res["fired"] and res["values"]["pinned"] == {"ctv": "upper"}
    inside = priors.prior_vs_posterior({"ctv": prior}, {"ctv": rng.uniform(0.05, 0.12, 4000)})
    assert not knowledge.check("benchmark-prior-pins-carryover", inside)["fired"]
    unmoved = priors.prior_vs_posterior({"ctv": prior}, {"ctv": rng.beta(1.0, 8.4, 4000)})
    assert not knowledge.check("benchmark-prior-pins-carryover", unmoved)["fired"]


def test_prior_gate_fires_on_business_d_old_prior():
    pytest.importorskip("pymc")
    from rapid_mmm import hb_export as hb
    from rapid_mmm import priors

    def check(name, **spec):
        cfg = _json(BD / "configs" / name)
        cfg["model_spec"].update(spec)
        s = hb.parse_hb_config(cfg, BD / "configs")
        return priors.hb_prior_check(hb.prepare(s, hb.read_panel(s)), n=400, seed=1)

    old = knowledge.check("priors-imply-absurd-media-share", check("hb.json"))
    assert old["fired"] and old["values"]["media_share_ci"][1] > 0.3
    new = knowledge.check("priors-imply-absurd-media-share", check("hb.json", effect_prior="roi"))
    assert new["applicable"] and not new["fired"]


# -------------------------------------------------------------------- data

def test_demand_following_fires_on_business_d_search():
    d = knowledge.check("demand-following-channel-over-credited", _data_checks(BD / "configs" / "hb_plan.json"))
    assert d["fired"] and list(d["values"]["seasonal_share"]) == ["search_spend"]
    assert d["values"]["seasonal_share"]["search_spend"] == pytest.approx(0.928, abs=0.005)
    e_main = knowledge.check("demand-following-channel-over-credited", _json(BE / "checks.json")["main"])
    assert e_main["applicable"] and not e_main["fired"]
    b = knowledge.check("demand-following-channel-over-credited", _data_checks(DATA / "hb" / "hb_config.json"))
    assert b["applicable"] and not b["fired"]
    # A known miss, recorded in the entry: business C's search (0.45) is
    # over-credited through each geo's own season and stays silent.
    c = knowledge.check("demand-following-channel-over-credited", _data_checks(BC / "configs" / "hb_before.json"))
    assert not c["fired"]


def test_vif_misses_pairs_fires_on_business_e():
    e = _json(BE / "checks.json")
    full = knowledge.check("vif-passes-but-pairs-are-inseparable", e["full_split"])
    assert full["fired"] and ["ctv_spend", "programmatic_video_spend", 0.877] in full["values"]["pairs"]
    main = knowledge.check("vif-passes-but-pairs-are-inseparable", e["main"])
    assert main["fired"] and max(p[2] for p in main["values"]["pairs"]) == pytest.approx(0.809)
    for cfg in (BC / "configs" / "hb_before.json", DATA / "hb" / "hb_config.json"):
        quiet = knowledge.check("vif-passes-but-pairs-are-inseparable", _data_checks(cfg))
        assert quiet["applicable"] and not quiet["fired"], cfg


def _within_geo_cv(rows, geo, col):
    by: dict = {}
    for r in rows:
        by.setdefault(r[geo], []).append(float(r[col]))
    cvs = []
    for v in by.values():
        m = sum(v) / len(v)
        sd = (sum((x - m) ** 2 for x in v) / (len(v) - 1)) ** 0.5
        cvs.append(sd / abs(m) if m else float("inf"))
    cvs.sort()
    n = len(cvs)
    return cvs[n // 2] if n % 2 else (cvs[n // 2 - 1] + cvs[n // 2]) / 2


def test_raw_controls_fires_on_business_d_before_config():
    rows = list(csv.DictReader(open(BD / "weekly.csv", encoding="utf-8")))
    before = _json(BD / "configs" / "pymc_before.json")
    cv = {c: _within_geo_cv(rows, before["geo_column"], c) for c in before["control_columns"]}
    res = knowledge.check("raw-controls-act-as-a-second-intercept", before, cv, engine="pymc")
    assert res["fired"] and list(res["values"]["within_geo_cv"]) == ["distribution_acv"]
    assert res["values"]["within_geo_cv"]["distribution_acv"] == pytest.approx(0.0216, abs=0.0005)
    plan = knowledge.check("raw-controls-act-as-a-second-intercept",
                           _json(BD / "configs" / "pymc_plan.json"), cv, engine="pymc")
    assert plan["applicable"] and not plan["fired"]
    hb_cfg = knowledge.check("raw-controls-act-as-a-second-intercept",
                             _json(BD / "configs" / "hb_before.json"), cv, engine="hb")
    assert not hb_cfg["applicable"]


def test_baseline_speed_fires_on_business_d_before_configs():
    pytest.importorskip("scipy")
    cfg = {n: _json(BD / "configs" / f"{n}.json") for n in
           ("hb_before", "pymc_before", "meridian", "hb_plan", "pymc_plan", "meridian_plan")}
    n_weeks = 156
    before = {e: signals.baseline_timescale(e, cfg[c], n_weeks)
              for e, c in (("hb", "hb_before"), ("pymc", "pymc_before"), ("meridian", "meridian"))}
    res = knowledge.check("baseline-speed-differs-across-engines", before)
    assert res["fired"] and "hb, pymc without a smooth baseline" in res["detail"]
    plan = {e: signals.baseline_timescale(e, cfg[c], n_weeks)
            for e, c in (("hb", "hb_plan"), ("pymc", "pymc_plan"), ("meridian", "meridian_plan"))}
    assert plan["hb"]["spacing_weeks"] == pytest.approx(155 / 12)
    assert plan["pymc"]["q05"] == pytest.approx(12.9, abs=0.1) and plan["pymc"]["q95"] == pytest.approx(52, abs=0.5)
    quiet = knowledge.check("baseline-speed-differs-across-engines", plan)
    assert quiet["applicable"] and not quiet["fired"]
    # PyMC-Marketing's default lengthscale prior (90% about 1.2-13.7 weeks) would be too fast.
    default = {**plan, "pymc": signals.baseline_timescale(
        "pymc", {"model_spec": {"time_varying_intercept": True}}, n_weeks)}
    assert knowledge.check("baseline-speed-differs-across-engines", default)["fired"]


def _flights(path: Path) -> dict:
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    date = "date" if "date" in rows[0] else "week"
    return signals.flighting_stats(rows, date=date, outcome="revenue",
                                   spend_columns=[c for c in rows[0] if c.endswith("_spend")])


def test_flight_timing_fires_on_business_e():
    res = knowledge.check("flighted-channels-run-in-high-weeks", _flights(BE / "weekly.csv"))
    hit = res["values"]["outcome_ratio"]
    assert res["fired"] and hit["programmatic_video_spend"] == pytest.approx(1.334, abs=0.005)
    assert "search_spend" not in hit and "ooh_spend" not in hit  # always on; 1.05
    realised = _json(BE / "truth.json")["design_vs_realised"]["note"]
    assert "56%" in realised
    quiet = knowledge.check("flighted-channels-run-in-high-weeks", _flights(DATA / "hb" / "weekly.csv"))
    assert quiet["applicable"] and not quiet["fired"]


def test_low_driver_anomalies_fire_on_business_e():
    pd = pytest.importorskip("pandas")
    pytest.importorskip("openpyxl")
    raw = BE / "source" / "data" / "raw" / "Canadian_FMCG_MMM_Synthetic_Dataset_2024-2026_v6.xlsx"
    s = pd.read_excel(_local(raw), "Sales_Internal", usecols=["week_start", "product_id", "region", "osa_rate"])
    s = s.dropna(subset=["osa_rate"])
    osa = {(f"{p}_{r}", pd.Timestamp(w).strftime("%Y-%m-%d")): float(v)
           for w, p, r, v in s[["week_start", "product_id", "region", "osa_rate"]].itertuples(index=False)}
    runs = _json(BE / "anomaly_check.json")["runs"]
    res = knowledge.check("low-osa-weeks-flagged-as-anomalies", runs["product_region/revenue"], osa,
                          driver_name="OSA")
    assert res["fired"] and res["values"]["low_flags"] == 4 and res["values"]["at_low_driver"] == 4
    assert res["values"]["driver_cut"] == pytest.approx(0.68, abs=0.01)
    quiet = knowledge.check("low-osa-weeks-flagged-as-anomalies", runs["region/revenue"], osa,
                            driver_name="OSA")
    assert quiet["applicable"] and not quiet["fired"]
