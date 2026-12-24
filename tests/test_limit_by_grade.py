"""The optimiser's default change limit follows each channel's grade
(0.12.1; decision 2026-12-21).

With no max_change_pct, each channel stays within its grade's buying limit
(A 30%, B 15%, C 5%, D 0% by default, or buying_limits.json beside
models.json) of its share of the budget at today's mix, with the same floor
as the flat default. max_change_pct still sets one limit for every channel.
A channel with no grade (no grades.json) keeps the flat 30%, and the answer
says so. Business F grades every channel B.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rapid_mmm import grade_limits, server
from rapid_mmm.results import MMMResults

ROOT = Path(__file__).resolve().parent.parent
F = ROOT / "data" / "business_f"
SAMPLE_A = ROOT / "data"
SENTENCE = ("Each channel's spend stays within its grade's limit of its current share of the budget "
            "(A 30%, B 15%, C 5%, D 0%; max_change_pct to change it).")
NO_GRADES = ("No grades file was found, so each channel's spend stays within 30% of its current share "
             "of the budget (max_change_pct to change it).")
TOL = 1e-6


def moves(plan: dict) -> dict[str, float]:
    return {r["channel"]: r["scenario_spend"] / r["current_spend"] - 1 for r in plan["channels"]}


@pytest.fixture
def on(monkeypatch):
    """Load the server on a models folder, with nothing else set."""
    def load(folder: Path):
        for v in ("MMM_MODELS", "MMM_EXPERIMENTS", "MMM_RUNS"):
            monkeypatch.delenv(v, raising=False)
        monkeypatch.setenv("MMM_DATA_DIR", str(folder))
        server.get_models.cache_clear()
    yield load
    server.get_models.cache_clear()


# F's grades with Meridian in (2026-12-23): the models disagree on search, so it is C.
F_LIMITS = {"tv": ("B", 15), "olv": ("B", 15), "search": ("C", 5), "social": ("B", 15)}


@pytest.mark.parametrize("model", ["hb_fit", "pymc_fit", "meridian_fit"])
def test_on_business_f_every_channel_stays_within_its_own_grades_limit(on, model):
    on(F)
    plan = server.optimize_budget(model=model)
    opt = plan["optimizer"]
    assert set(moves(plan)) == set(F_LIMITS)
    assert all(abs(m) <= F_LIMITS[c][1] / 100 + TOL for c, m in moves(plan).items()), moves(plan)
    assert opt["max_change"]["default"] is True
    assert opt["max_change"]["by_channel"] == {c: {"grade": g, "limit_pct": pct}
                                               for c, (g, pct) in F_LIMITS.items()}
    assert opt["limit_note"].startswith(SENTENCE)
    for c, how in opt["max_change"]["at_limit"].items():      # held channels, each with its own limit
        g, pct = F_LIMITS[c]
        assert f"{c} ({'cut' if how == 'cut' else 'raised'} {pct}%, grade {g})" in opt["limit_note"]


def test_business_f_has_a_channel_held_at_its_limit(on):
    """So the naming above is exercised, not vacuous."""
    on(F)
    assert any(server.optimize_budget(model=m)["optimizer"]["max_change"]["at_limit"]
               for m in ("hb_fit", "pymc_fit", "meridian_fit"))


def test_an_explicit_limit_still_sets_one_limit_for_every_channel(on):
    on(F)
    opt = server.optimize_budget(model="hb_fit", max_change_pct=30)["optimizer"]
    assert opt["max_change"]["default"] is False and "by_channel" not in opt["max_change"]
    assert opt["limit_note"].startswith("Each channel's spend stays within 30% of its current share")


def test_without_a_grades_file_the_limit_is_30_percent_and_the_answer_says_so(on):
    on(SAMPLE_A)
    assert not (SAMPLE_A / "grades.json").exists()
    plan = server.optimize_budget()
    assert all(abs(m) <= 0.30 + TOL for m in moves(plan).values())
    assert plan["optimizer"]["limit_note"].startswith(NO_GRADES)
    assert plan["optimizer"]["max_change"]["by_channel"] == {c: {"grade": None, "limit_pct": 30} for c in moves(plan)}


def test_compare_models_uses_each_channels_grade_limit(on):
    on(F)
    opt = server.compare_models()["optimizer"]
    assert opt["note"].startswith(SENTENCE)
    assert opt["max_change"]["by_channel"]["tv"] == {"grade": "B", "limit_pct": 15}
    for row in opt["channels"]:
        assert all(abs(p) <= 0.15 + 1e-4 for p in row["spend_change_pct"].values()), row


def write_grades(folder: Path, by_channel: dict[str, str], limits: dict | None = None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "grades.json").write_text(json.dumps(
        {"headline": {c: {"roi_grade": g, "curve_grade": g} for c, g in by_channel.items()}}), encoding="utf-8")
    if limits is not None:
        (folder / "buying_limits.json").write_text(json.dumps(limits), encoding="utf-8")


def test_each_grade_gets_its_own_limit_from_buying_limits_json(tmp_path):
    """Mixed grades (asymmetric, so a mix-up of channels shows), limits from
    the file, and one channel with no grade."""
    write_grades(tmp_path, {"tv": "A", "olv": "C", "search": "D"}, {"A": 40, "B": 20, "C": 10, "D": 0})
    lim = grade_limits.read(tmp_path)
    assert lim["by_channel"] == {"tv": {"grade": "A", "limit_pct": 40}, "olv": {"grade": "C", "limit_pct": 10},
                                 "search": {"grade": "D", "limit_pct": 0}}
    assert lim["limits"] == {"A": 40, "B": 20, "C": 10, "D": 0} and lim["limits_from"] == "buying_limits.json"

    r = MMMResults.load(F / "hb_fit")
    plan = r.optimize_budget(channel_limits=lim)
    m, opt = moves(plan), plan["optimizer"]
    assert abs(m["tv"]) <= 0.40 + TOL and abs(m["olv"]) <= 0.10 + TOL
    assert abs(m["search"]) <= TOL                       # D: held at today's share of the budget
    assert abs(m["social"]) <= 0.30 + TOL                # no grade: the flat 30%
    assert opt["max_change"]["by_channel"]["social"] == {"grade": None, "limit_pct": 30}
    assert opt["limit_note"].startswith(
        "Each channel's spend stays within its grade's limit of its current share of the budget "
        "(A 40%, B 20%, C 10%, D 0%; max_change_pct to change it).")
    assert "social has no grade, so it stays within 30%." in opt["limit_note"]
    assert "search (held at today's share, grade D)" in opt["limit_note"]
    # The bounds themselves, channel by channel: a mix-up of channels or limits shows here.
    for c, s in {"tv": 0.40, "olv": 0.10, "search": 0.0, "social": 0.30}.items():
        now = r.channels[c].spend
        lo, hi = opt["bounds"][c]
        assert lo == pytest.approx(min(now * (1 - s), r.channels[c].max_curve_spend), abs=0.01), c
        assert hi == pytest.approx(min(now * (1 + s), r.channels[c].max_curve_spend), abs=0.01), c


def test_a_channel_listed_without_a_grade_gets_the_lowest_grades_limit(tmp_path):
    """No model passed health for tv: a check that couldn't be done mustn't
    give it more room (30%) than a graded channel."""
    (tmp_path / "grades.json").write_text(json.dumps({"headline": {
        "tv": {"roi_grade": None, "curve_grade": None, "note": "Not graded: no model passes health"},
        "olv": {"roi_grade": "B"}}}), encoding="utf-8")
    lim = grade_limits.read(tmp_path)
    assert lim["by_channel"]["tv"]["limit_pct"] == 0 and lim["by_channel"]["tv"]["grade"] is None
    plan = MMMResults.load(F / "hb_fit").optimize_budget(channel_limits=lim)
    assert abs(moves(plan)["tv"]) <= TOL
    assert ("tv isn't graded (no model passes health), so it gets the lowest grade's limit of 0%."
            in plan["optimizer"]["limit_note"])


def test_a_malformed_grades_file_is_refused_with_a_reason(tmp_path):
    from rapid_mmm.errors import UserValueError
    (tmp_path / "grades.json").write_text(json.dumps({"headline": ["tv", "B"]}), encoding="utf-8")
    with pytest.raises(UserValueError, match="headline that isn't one entry per channel"):
        grade_limits.read(tmp_path)
    (tmp_path / "grades.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(UserValueError, match="isn't valid JSON"):
        grade_limits.read(tmp_path)


def test_the_grades_grade_models_last_wrote_come_first(tmp_path):
    """grade_models writes to grades_output by default: the optimiser reads
    those, before the folder's own grades.json."""
    write_grades(tmp_path, {"tv": "D"})
    write_grades(tmp_path / "grades_output", {"tv": "A"})
    lim = grade_limits.for_models_folder(tmp_path)
    assert lim["by_channel"]["tv"]["grade"] == "A" and lim["grades_file"] == "grades_output/grades.json"
    (tmp_path / "grades_output" / "grades.json").unlink()
    assert grade_limits.for_models_folder(tmp_path)["by_channel"]["tv"]["grade"] == "D"


def test_an_explicit_limit_of_zero_reads_as_before():
    """Only the grade path calls a channel "held"; max_change_pct=0 keeps
    0.12's cut labels and wording."""
    opt = MMMResults.load(F / "hb_fit").optimize_budget(max_change_pct=0)["optimizer"]
    assert set(opt["max_change"]["at_limit"].values()) == {"cut"}
    assert "held" not in opt["limit_note"].removeprefix("Each") and "raised" not in opt["limit_note"]


def test_at_a_bigger_budget_a_d_channel_can_move_up_to_its_share(tmp_path):
    """Limit 0 at 1.5x the budget: bounds are [today's spend, its share of
    the budget], so a channel isn't "held at today's share"; the cautious
    search keeps to the same bounds."""
    r = MMMResults.load(F / "hb_fit")
    write_grades(tmp_path, {c: "D" for c in r.list_channels()})
    lim = grade_limits.read(tmp_path)
    total = 1.5 * sum(c.spend for c in r.channels.values())
    for obj in ("mean", "p10"):
        plan = r.optimize_budget(total_budget=total, channel_limits=lim, objective=obj)
        for row in plan["channels"]:
            assert row["current_spend"] - 0.01 <= row["scenario_spend"] <= 1.5 * row["current_spend"] + 0.01, row
        assert "held at today's share" not in plan["optimizer"]["limit_note"]


def test_a_tighter_grade_limit_changes_the_plan(tmp_path):
    """The grades decide the bounds: B's 15% and D's 0% give different plans."""
    r = MMMResults.load(F / "hb_fit")
    write_grades(tmp_path / "b", {c: "B" for c in r.list_channels()})
    write_grades(tmp_path / "d", {c: "D" for c in r.list_channels()})
    b = moves(r.optimize_budget(channel_limits=grade_limits.read(tmp_path / "b")))
    d = moves(r.optimize_budget(channel_limits=grade_limits.read(tmp_path / "d")))
    assert max(abs(v) for v in b.values()) > 0.01
    assert max(abs(v) for v in d.values()) <= TOL


def test_the_dashboard_planner_opens_on_the_grade_limits():
    from rapid_mmm.dashboard import build_payload, load_run
    run = load_run(F / "report_2026-12-23.json")
    data = build_payload(run.models, run.labels, run)
    assert data["default_optimizer_limit"] == "grade" and "grade" in data["optimizer_limits"]
    assert len(data["per_model"]) == 3
    label = {"TV": "tv", "Online video": "olv", "Paid search": "search", "Paid social": "social"}
    for m, pm in data["per_model"].items():
        plan = pm["optimizer"]["grade"]["mean"]
        shown = {label.get(c, c): v for c, v in moves(plan).items()}
        assert set(shown) == set(F_LIMITS)
        assert all(abs(v) <= F_LIMITS[c][1] / 100 + TOL for c, v in shown.items()), (m, shown)
        assert plan["optimizer"]["limit_note"].startswith(SENTENCE)
        assert data["takeaways"]["optimizer"][m]["grade"].startswith("Within each channel's grade limit")


def test_a_dashboard_without_grades_has_no_grade_tab():
    from rapid_mmm.dashboard import build_payload
    from rapid_mmm.models import ModelSet
    data = build_payload(ModelSet.from_env({"MMM_DATA_DIR": str(F)}))
    assert "grade" not in data["optimizer_limits"] and data["default_optimizer_limit"] == "0.3"


def test_a_dashboard_from_a_models_folder_reads_its_grades_as_the_tools_do(on):
    """Built from F's folder (no run file), the page finds F's grades as the
    server does, so its default plans and comparison are the tools'."""
    from rapid_mmm.dashboard import build_payload, source_folders
    from rapid_mmm.models import ModelSet
    on(F)
    data = build_payload(ModelSet.from_env({"MMM_DATA_DIR": str(F)}), source=source_folders(str(F)))
    assert data["default_optimizer_limit"] == "grade"
    assert data["compare"]["optimizer"]["note"] == server.compare_models()["optimizer"]["note"]


@pytest.fixture
def f_elsewhere(tmp_path, monkeypatch):
    """F's two fits loaded from a models folder of their own, so grades can
    be put in its grades_output without touching the repository."""
    folder = tmp_path / "models"
    folder.mkdir()
    (folder / "models.json").write_text(json.dumps({m: str(F / m) for m in ("hb_fit", "pymc_fit")}),
                                        encoding="utf-8")
    for v in ("MMM_DATA_DIR", "MMM_EXPERIMENTS", "MMM_RUNS"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("MMM_MODELS", str(folder / "models.json"))
    server.get_models.cache_clear()
    yield folder
    server.get_models.cache_clear()


def test_grades_for_other_models_are_ignored(f_elsewhere):
    """Grade business C, load business F: C grades tv D (0%), so F's tv
    must not be held; every F channel keeps 30%, and the note says why."""
    from rapid_mmm.grading import grade_models
    grade_models(dataset=str(ROOT / "data" / "business_c"), out_dir=str(f_elsewhere / "grades_output"))
    c = json.loads((f_elsewhere / "grades_output" / "grades.json").read_text(encoding="utf-8"))
    assert c["headline"]["tv"]["roi_grade"] == "D"           # so applying C's grades would show
    opt = server.optimize_budget(model="hb_fit")["optimizer"]
    assert opt["max_change"]["grades_mismatch"] == \
        "they grade hb, meridian, pymc, robyn in business_c, not hb_fit, pymc_fit"
    assert opt["max_change"]["by_channel"]["tv"] == {"grade": None, "limit_pct": 30}
    assert opt["limit_note"].startswith(
        "Grades on file (grades_output/grades.json) are for other models (they grade hb, meridian, pymc, robyn "
        "in business_c, not hb_fit, pymc_fit); using 30%")
    # The page built from the same folder agrees: no grade tab, 30% by default.
    from rapid_mmm.dashboard import build_payload, source_folders
    from rapid_mmm.models import ModelSet
    src = str(f_elsewhere / "models.json")
    data = build_payload(ModelSet.from_env({"MMM_MODELS": src}), source=source_folders(src))
    assert "grade" not in data["optimizer_limits"] and data["default_optimizer_limit"] == "0.3"


def test_grades_for_these_models_are_used_from_grades_output(f_elsewhere):
    """F graded into the same place: the grades match F's fits and are used."""
    from rapid_mmm.grading import grade_models
    grade_models(dataset=str(F), out_dir=str(f_elsewhere / "grades_output"))
    opt = server.optimize_budget(model="hb_fit")["optimizer"]
    assert "grades_mismatch" not in opt["max_change"]
    assert opt["max_change"]["by_channel"]["tv"] == {"grade": "B", "limit_pct": 15}
    assert opt["limit_note"].startswith(SENTENCE)


def test_grades_without_fingerprints_cant_be_confirmed(f_elsewhere):
    """A grades file written before 0.12.1 (no fingerprints): F's own
    grades, but nothing to confirm it by, so 30% and the note says so."""
    from rapid_mmm.grading import grade_models
    out = f_elsewhere / "grades_output" / "grades.json"
    grade_models(dataset=str(F), out_dir=str(out.parent))
    g = json.loads(out.read_text(encoding="utf-8"))
    for v in g["models"].values():
        v.pop("data_fingerprint")
    out.write_text(json.dumps(g), encoding="utf-8")
    opt = server.optimize_budget(model="hb_fit")["optimizer"]
    assert opt["max_change"]["grades_unconfirmed"] is True
    assert opt["max_change"]["by_channel"]["tv"] == {"grade": None, "limit_pct": 30}
    assert opt["limit_note"].startswith(
        "Grades on file (grades_output/grades.json) can't be confirmed for these models (they don't record "
        "the data each model was fitted on (written before 0.12.1; grade the models again)); using 30%")


def test_grades_of_a_fit_on_other_data_are_ignored(f_elsewhere):
    """The same exports refitted on other data since grading (a different
    fingerprint): not these models' grades."""
    from rapid_mmm.grading import grade_models
    out = f_elsewhere / "grades_output" / "grades.json"
    grade_models(dataset=str(F), out_dir=str(out.parent))
    g = json.loads(out.read_text(encoding="utf-8"))
    for v in g["models"].values():
        v["data_fingerprint"] = {"sha256": "0" * 64, "file": "weekly.csv"}
    out.write_text(json.dumps(g), encoding="utf-8")
    mc = server.optimize_budget(model="hb_fit")["optimizer"]["max_change"]
    assert mc["grades_mismatch"] == "hb_fit, pymc_fit were graded on other data"
    assert "grades_unconfirmed" not in mc


def test_a_stale_grades_output_doesnt_hide_the_folders_own_grades(f_elsewhere):
    """grades_output holds another business's grades; the models folder's
    own grades.json is F's: those are used. And a subset of the graded
    models (one of F's two) is still these grades' models."""
    from rapid_mmm.grading import grade_models
    grade_models(dataset=str(F), out_dir=str(f_elsewhere))                 # the folder's own: F's
    grade_models(dataset=str(ROOT / "data" / "business_c"), out_dir=str(f_elsewhere / "grades_output"))
    mc = server.optimize_budget(model="hb_fit")["optimizer"]["max_change"]
    assert "grades_mismatch" not in mc and mc["grades_file"] == "grades.json"
    assert mc["by_channel"]["tv"] == {"grade": "B", "limit_pct": 15}
    r = MMMResults.load(F / "hb_fit")
    only_hb = grade_limits.loaded_models({"hb_fit": r}, {"hb_fit": F / "hb_fit"})
    assert grade_limits.for_models_folder(f_elsewhere, only_hb)["by_channel"]["tv"]["grade"] == "B"


def _f_grades(r, **entry) -> dict:
    return {"dataset": "business_f", "models": {"hb_fit": {
        "export": "hb_fit", "engine": r.engine, "data_fingerprint": r.data_fingerprint, **entry}}}


def test_grades_of_another_folder_with_the_same_names_are_ignored(tmp_path):
    """Another business whose folder and exports have F's names, engines
    and data: export paths are resolved from the graded folder, so its
    hb_fit isn't F's (resolved from the grades file, the label hb_fit
    would have been F's own folder)."""
    r = MMMResults.load(F / "hb_fit")
    other = tmp_path / "business_f"
    (other / "hb_fit").mkdir(parents=True)
    (other / "models.json").write_text(json.dumps({"hb_fit": "hb_fit"}), encoding="utf-8")
    loaded = grade_limits.loaded_models({"hb_fit": r}, {"hb_fit": F / "hb_fit"})
    assert grade_limits.grades_mismatch(_f_grades(r), other / "grades_output" / "grades.json", loaded) == \
        "they grade hb_fit in business_f, not hb_fit"
    # The same grades for F's own folder match.
    assert grade_limits.grades_mismatch(_f_grades(r), F / "grades_output" / "grades.json", loaded) is None


def test_without_the_graded_folder_name_engine_and_fingerprint_decide(tmp_path):
    """The bundled sample's grades live in the user folder, where the
    graded folder can't be found: export name and engine say which graded
    export it is, and the fingerprints must agree."""
    r = MMMResults.load(F / "hb_fit")
    loaded = grade_limits.loaded_models({"hb_fit": r}, {"hb_fit": F / "hb_fit"})
    at = tmp_path / "grades.json"
    assert grade_limits.grades_check(_f_grades(r), at, loaded) is None
    assert grade_limits.grades_check(_f_grades(r, engine="Robyn 3.12.1"), at, loaded)[0] == "other_models"
    assert grade_limits.grades_check(_f_grades(r, export="pymc_fit"), at, loaded)[0] == "other_models"
    assert grade_limits.grades_check(_f_grades(r, data_fingerprint={"sha256": "1" * 64}), at, loaded) == \
        ("other_models", "hb_fit was graded on other data")
    assert grade_limits.grades_check(_f_grades(r, data_fingerprint=None), at, loaded)[0] == "unconfirmed"
    no_fp = grade_limits.loaded_models({"hb_fit": r}, {"hb_fit": F / "hb_fit"})
    no_fp["hb_fit"]["sha256"] = None                  # an export that records no fingerprint
    assert grade_limits.grades_check(_f_grades(r), at, no_fp) == \
        ("unconfirmed", "no data fingerprint to compare for hb_fit")
    assert grade_limits.grades_mismatch({"models": {"hb": "hb_fit"}}, at, loaded) == \
        "they don't name the models they grade"


def _refit_with_other_priors(r) -> dict:
    """The fit record a refit of ``r`` on the same data with other priors
    would carry: the same data fingerprint, another config's hash."""
    from rapid_mmm.export_common import config_sha256
    config = json.loads((F / "configs" / "hb.json").read_text(encoding="utf-8"))
    config["priors"] = {"roi": {"median": 2.5, "sd": 0.4}}
    other = {"config_sha256": config_sha256(config), "data_fingerprint": r.fit_identity["data_fingerprint"]}
    assert other["config_sha256"] != r.fit_identity["config_sha256"]
    return other


def test_grades_of_a_refit_with_other_priors_are_ignored(f_elsewhere):
    """Same exports, same data, but the grades are of a fit with other
    priors (fit_identity's config hash differs): not these models' grades,
    though the data fingerprints agree (0.12.1)."""
    from rapid_mmm.grading import grade_models
    out = f_elsewhere / "grades_output" / "grades.json"
    grade_models(dataset=str(F), out_dir=str(out.parent))
    g = json.loads(out.read_text(encoding="utf-8"))
    r = MMMResults.load(F / "hb_fit")
    assert g["models"]["hb_fit"]["fit_identity"] == r.fit_identity      # recorded beside the fingerprint
    g["models"]["hb_fit"]["fit_identity"] = _refit_with_other_priors(r)
    out.write_text(json.dumps(g), encoding="utf-8")
    mc = server.optimize_budget(model="hb_fit")["optimizer"]["max_change"]
    assert mc["grades_mismatch"] == "hb_fit was refitted with other settings since it was graded"
    assert mc["by_channel"]["tv"] == {"grade": None, "limit_pct": 30}
    loaded = grade_limits.loaded_models({"hb_fit": r}, {"hb_fit": F / "hb_fit"})
    at = f_elsewhere / "elsewhere" / "grades.json"
    assert grade_limits.grades_check(_f_grades(r, fit_identity=_refit_with_other_priors(r)), at, loaded) == \
        ("other_models", "hb_fit was refitted with other settings since it was graded")


def test_without_a_fit_identity_the_data_fingerprint_decides(f_elsewhere):
    """Grades or exports from before fit_identity (business C, D and E's
    exports record none): the data fingerprint alone decides, as in 0.12.1's
    first version, so these grades are still used, and other data still
    refused."""
    from rapid_mmm.grading import grade_models
    out = f_elsewhere / "grades_output" / "grades.json"
    grade_models(dataset=str(F), out_dir=str(out.parent))
    g = json.loads(out.read_text(encoding="utf-8"))
    for v in g["models"].values():
        v.pop("fit_identity", None)
    out.write_text(json.dumps(g), encoding="utf-8")
    mc = server.optimize_budget(model="hb_fit")["optimizer"]["max_change"]
    assert "grades_mismatch" not in mc and "grades_unconfirmed" not in mc
    assert mc["by_channel"]["tv"] == {"grade": "B", "limit_pct": 15}
    r = MMMResults.load(F / "hb_fit")
    at = f_elsewhere / "elsewhere" / "grades.json"
    other = _refit_with_other_priors(r)
    loaded = grade_limits.loaded_models({"hb_fit": r}, {"hb_fit": F / "hb_fit"})
    no_ident = {n: {**m, "fit_identity": None} for n, m in loaded.items()}     # an export from before v0.12
    assert grade_limits.grades_check(_f_grades(r, fit_identity=other), at, no_ident) is None
    assert grade_limits.grades_check(_f_grades(r), at, loaded) is None          # grades with none recorded
    assert grade_limits.grades_check(_f_grades(r, data_fingerprint={"sha256": "1" * 64}), at, no_ident) == \
        ("other_models", "hb_fit was graded on other data")


def test_another_businesss_unreadable_grades_dont_stop_the_optimiser(f_elsewhere):
    """Checked for the models before their content: a file for other models
    with a bad headline is ignored, not refused."""
    (f_elsewhere / "grades_output").mkdir()
    (f_elsewhere / "grades_output" / "grades.json").write_text(json.dumps(
        {"dataset": "business_c", "models": {"hb": {"export": "hb", "engine": "x",
                                                    "data_fingerprint": {"sha256": "2" * 64}}},
         "headline": ["tv"]}), encoding="utf-8")
    opt = server.optimize_budget(model="hb_fit")["optimizer"]
    assert opt["max_change"]["grades_mismatch"] == "they grade hb in business_c, not hb_fit, pymc_fit"
