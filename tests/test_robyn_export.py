"""The Robyn exporter without R: config parsing, the job file, and the export
built from what rapid_mmm_robyn.R wrote in a real Robyn 3.12.1 run (saved in
tests/fixtures/robyn_3_12_1, paths removed)."""

import csv
import json
import math
from pathlib import Path

import pytest

from rapid_mmm import robyn_export as rx
from rapid_mmm.export_common import write_export
from rapid_mmm.results import MMMResults

from fit_data import CHANNELS, WEEKS, config_for, write_weekly_csv

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "robyn_3_12_1"


@pytest.fixture
def config(tmp_path):
    start = write_weekly_csv(tmp_path / "weekly.csv")
    return config_for(tmp_path / "weekly.csv", start)


# ------------------------------------------------------------- config

def test_spec_defaults_and_overrides():
    spec = rx.parse_robyn_spec(None, ["tv_spend", "search_spend"])
    assert spec["adstock"] == "geometric" and spec["iterations"] == 2000 and spec["trials"] == 5
    assert spec["hyperparameters"]["tv_spend_alphas"] == [0.5, 3.0]
    assert spec["hyperparameters"]["search_spend_thetas"] == [0.0, 0.5]
    spec = rx.parse_robyn_spec({"hyperparameters": {"*": {"thetas": [0.1, 0.3]},
                                                    "tv_spend": {"thetas": [0.3, 0.8]}}},
                               ["tv_spend", "search_spend"])
    assert spec["hyperparameters"]["tv_spend_thetas"] == [0.3, 0.8]
    assert spec["hyperparameters"]["search_spend_thetas"] == [0.1, 0.3]
    w = rx.parse_robyn_spec({"adstock": "weibull_cdf"}, ["tv_spend"])
    assert {"tv_spend_shapes", "tv_spend_scales"} <= set(w["hyperparameters"])


@pytest.mark.parametrize("bad", [
    {"adstock": "delayed"},
    {"hyperparameters": {"radio": {"alphas": [1, 2]}}},
    {"hyperparameters": {"tv_spend": {"alphas": [3, 1]}}},
    {"hyperparameters": {"tv_spend": {"shapes": [1, 2]}}},   # not a geometric parameter
    {"iterations": 0},
    {"pareto_fronts": "many"},
])
def test_spec_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        rx.parse_robyn_spec(bad, ["tv_spend"])


def test_holdout_must_be_the_tail():
    dates = [f"2025-{m:02d}-01" for m in range(1, 13)]
    h = rx.parse_robyn_holdout({"dates": [["2025-10-01", "2025-12-01"]]}, dates)
    assert h["train_size"] == pytest.approx(9 / 12) and h["n_holdout"] == 3
    assert rx.parse_robyn_holdout(None, dates) is None
    with pytest.raises(ValueError, match="last date"):
        rx.parse_robyn_holdout({"dates": [["2025-05-01", "2025-06-01"]]}, dates)
    with pytest.raises(ValueError, match="single date"):
        rx.parse_robyn_holdout({"dates": [["2025-10-01", "2025-10-01"],
                                          ["2025-12-01", "2025-12-01"]]}, dates)
    with pytest.raises(ValueError, match="half"):
        rx.parse_robyn_holdout({"dates": [["2025-03-01", "2025-12-01"]]}, dates)


def test_national_rows_sum_geos(config):
    rows, notes = rx.read_national(config)
    assert len(rows) == WEEKS
    with open(config["csv_path"], newline="", encoding="utf-8") as f:
        raw = list(csv.DictReader(f))
    first = [r for r in raw if r["week"] == rows[0]["week"]]
    assert rows[0]["tv_spend"] == pytest.approx(sum(float(r["tv_spend"]) for r in first))
    assert rows[0]["price_index"] == pytest.approx(
        sum(float(r["price_index"]) for r in first) / len(first))
    assert "2 geos" in notes[0]


def test_national_rows_read_a_csv_with_a_byte_order_mark(config, tmp_path):
    """v0.12: Excel saves "CSV UTF-8" with a BOM, which made the first
    column's name "\\ufeffweek" and the date column unreadable. hb already
    reads with utf-8-sig; Robyn does too."""
    plain = rx.read_national(config)
    bom = tmp_path / "weekly_bom.csv"
    bom.write_bytes(b"\xef\xbb\xbf" + Path(config["csv_path"]).read_bytes())
    assert bom.read_bytes()[:3] == b"\xef\xbb\xbf"
    assert rx.read_national({**config, "csv_path": str(bom)}) == plain
    # The export's spend range reads the same file on Robyn's export path.
    from rapid_mmm.export_common import spend_range
    cols = {c: c for c in config["channel_columns"]}
    args = (config["date_column"], cols, config.get("geo_column"))
    assert spend_range(bom, *args) == spend_range(config["csv_path"], *args)


def test_calibration_maps_to_robyns_lift(config):
    rows, _ = rx.read_national(config)
    column_of = {v: k for k, v in config["channel_columns"].items()}
    tests, notes = rx.parse_robyn_calibration(config["calibration"], rows, "week", column_of)
    t = tests[0]
    window = sum(r["search_spend"] for r in rows if "2025-06-02" <= r["week"] <= "2025-07-13")
    assert t["experiment_roi"] == pytest.approx(2.4)
    assert t["robyn"]["spend"] == pytest.approx(window)
    assert t["robyn"]["liftAbs"] == pytest.approx(2.4 * window)
    # delta_y / sigma = 8: near certain, but capped below 1.
    assert t["robyn"]["confidence"] == 0.9999
    # The test moved 1,000, not the window's spend, and ran in one geo: both said.
    assert any("overstates" in n for n in notes) and any("geo 'east'" in n for n in notes)
    one = dict(config["calibration"][0], sigma=2400 / 1.6448536, geo=None)
    conf = rx.parse_robyn_calibration([one], rows, "week", column_of)[0][0]["robyn"]["confidence"]
    assert conf == pytest.approx(0.9, abs=1e-4)


@pytest.mark.parametrize("change, match", [
    ({"channel": "radio"}, "radio"),
    ({"delta_x": 0}, "delta_x"),
    ({"sigma": -1}, "positive"),
    ({"roi": 2.0}, "not both"),
    ({"start_date": "2030-01-01", "end_date": "2030-02-01"}, "no spend"),
    ({"confidence": 1.2}, "confidence"),
])
def test_calibration_rejects_bad_input(config, change, match):
    rows, _ = rx.read_national(config)
    column_of = {v: k for k, v in config["channel_columns"].items()}
    with pytest.raises(ValueError, match=match):
        rx.parse_robyn_calibration([{**config["calibration"][0], **change}], rows, "week",
                                   column_of)


def test_job_file(config, tmp_path):
    rows, _ = rx.read_national(config)
    job, extras = rx.build_job(config, rows, tmp_path, (0.5, 1.0, 2.0), "revenue")
    assert job["media"] == ["tv_spend", "search_spend", "social_spend"]
    assert job["context_vars"] == ["price_index"]
    assert job["dep_var_type"] == "revenue"
    assert job["ts_validation"] is True
    assert job["hyperparameters"]["train_size"] == [44 / 52, 44 / 52]
    assert job["multipliers"] == [0.5, 1.0, 1.01, 2.0]   # 1.01 for mROI
    assert job["calibration"][0]["channel"] == "search_spend"
    assert job["window_start"] == rows[0]["week"] and job["window_end"] == rows[-1]["week"]
    json.dumps(job)  # it is written as JSON for R


# ------------------------------------------------------ R not available

def test_missing_rscript_is_a_clear_error(monkeypatch):
    monkeypatch.setenv("RSCRIPT", "")
    monkeypatch.setattr(rx.shutil, "which", lambda _: None)
    monkeypatch.setattr(rx.glob, "glob", lambda _: [])
    with pytest.raises(rx.RobynNotAvailable, match="install.packages\\('Robyn'\\)"):
        rx.find_rscript()


def test_r_errors_become_clear_errors(monkeypatch, tmp_path):
    class Done:
        returncode, stdout = 3, ""
        stderr = "RAPID_MMM_ERROR: the R package 'Robyn' is not installed.\n"
    monkeypatch.setattr(rx, "find_rscript", lambda _=None: "Rscript")
    monkeypatch.setattr(rx.subprocess, "run", lambda *a, **k: Done())
    job = {"model_dir": str(tmp_path), "out_json": str(tmp_path / "x.json")}
    with pytest.raises(rx.RobynNotAvailable, match="not installed"):
        rx.run_robyn(job)
    Done.returncode, Done.stderr = 1, "Error in robyn_run: something broke\n"
    with pytest.raises(RuntimeError, match="something broke"):
        rx.run_robyn(job)


def test_the_r_script_checks_robyns_api():
    script = rx.R_SCRIPT.read_text(encoding="utf-8")
    assert "formals(" in script and "compareVersion" in script
    assert rx.R_SCRIPT.parent.name == "robyn"


# ----------------------------------------- export from a real Robyn run

@pytest.fixture(scope="module")
def saved():
    return rx.load_saved(FIXTURE)


def test_export_round_trip(saved, tmp_path):
    raw, job, extras = saved
    export = rx.extract(raw, job, extras, currency="USD", model_name="robyn-fixture")
    out = write_export(export, tmp_path / "export")
    r = MMMResults.load(out)
    assert r.list_channels() == sorted(CHANNELS)
    assert r.engine == "Robyn 3.12.1 (R 4.6.2)"
    assert r.uncertainty_kind == "model_selection" and r.interpolation == "pchip"
    assert r.n_draws == len(raw["cluster"]["models"])
    assert r.period == "2025-01-06/2025-12-29"
    # Robyn's own response function at current spend, over the window's weeks.
    for col, name in extras["channel_names"].items():
        assert r.channels[name].incremental_outcome == pytest.approx(
            raw["robyn_total_at_current"][col] * raw["window"]["n"])
        assert r.channels[name].spend == pytest.approx(raw["spend"][col])
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    assert "decomposition" in info["notes"]["response_function"].lower()
    assert "ci_level" not in info


def test_export_health_from_robyns_diagnostics(saved):
    raw, job, extras = saved
    h = rx.extract(raw, job, extras)["model_info"]["health"]
    checks = {c["name"]: c for c in h["checks"]}
    # 300 iterations is far too few: Robyn says it didn't converge.
    assert checks["Convergence"]["status"] == "REVIEW"
    assert "NOT converged" in checks["Convergence"]["message"]
    assert "validation" in checks["Goodness of fit"]["message"]
    assert checks["Model-selection spread"]["status"] == "REVIEW"   # only 2 models
    assert "Calibration" in checks and "Decomposition (DECOMP.RSSD)" in checks
    # Only Robyn's test half counts as the holdout, and it is labelled not clean.
    assert h["configured_holdout"] == {"dates": [["2025-11-10", "2025-12-29"]]}
    assert h["holdout_window"] == {"dates": [["2025-12-08", "2025-12-29"]]}
    assert {"all", "train", "validation", "test"} <= set(h["fit"]["national"])
    assert h["holdout_leak"].startswith(rx.HOLDOUT_LEAK)
    assert "Not a clean holdout" in checks["Goodness of fit"]["message"]
    assert checks["Goodness of fit"]["status"] in {"REVIEW", "FAIL"}
    assert h["robyn"]["select_model"] == raw["select_model"]


def test_the_holdout_message_says_which_weeks_chose_the_model(saved):
    """Robyn 3.12.1's error_score uses nrmse_test when ts_validation is on, so
    a model picked by that score was picked on the weeks reported as the test."""
    raw, job, extras = saved

    def said(raw):
        """The check's message, and the caveat every other screen prints."""
        h = rx.extract(raw, job, extras)["model_info"]["health"]
        return (next(c["message"] for c in h["checks"] if c["name"] == "Goodness of fit"),
                h["holdout_leak"])
    message, caveat = said(raw)
    assert "on the 4 test weeks (2025-12-08 to 2025-12-29)" in message
    assert ("Robyn's search used the first 4 held-out weeks (validation), so only the last 4 are "
            "reported. Not a clean holdout") in message
    for text in (message, caveat):
        assert text.endswith(
            "The final model was also picked by Robyn's error_score, which in Robyn 3.12.1 uses the "
            "error on the weeks reported as the test, so none of the held-out weeks is unseen.")
    assert caveat.startswith("Not a clean holdout: Robyn fits its Prophet trend")
    for text in said({**raw, "selection_rule": "named in the config"}):
        assert "error_score" not in text and text.endswith(rx.HOLDOUT_LEAK)


def test_the_final_model_is_picked_on_the_test_weeks(saved):
    """Today's documented behaviour, not the wanted one. The follow-up
    "Selecting Robyn's model without its test weeks" in docs/DECISIONS.md
    will make this fail: then change it, PICKED_ON_TEST and picked_by_score
    together. (That error_score uses those weeks is checked on the installed
    Robyn by test_robyn_fit.py, pytest -m robyn.)"""
    script = rx.R_SCRIPT.read_text(encoding="utf-8")
    assert "select_model <- as.character(tops$solID[which.min(tops$error_score)])" in script
    # The two rules it writes are the two picked_by_score tells apart.
    rule = saved[0]["selection_rule"]
    assert f'rule <- "{rule}"' in script and 'rule <- "named in the config"' in script
    assert rx.picked_by_score({"selection_rule": rule})
    assert not rx.picked_by_score({"selection_rule": "named in the config"})


def _with_model(folder, values):
    """The fixture's saved fit plus a selected model with these values."""
    import shutil
    shutil.copytree(FIXTURE, folder)
    sel = json.loads((folder / "robyn_raw.json").read_text(encoding="utf-8"))["select_model"]
    (folder / f"RobynModel-{sel}.json").write_text(json.dumps(
        {"InputCollect": {"adstock": ["geometric"]}, "ExportedModel": {"hyper_values": values}}), encoding="utf-8")
    return folder


def test_values_near_an_end_of_their_range_are_listed(tmp_path):
    """Within 10% of the range's width, at either end, by the channel's name.
    The ranges are 0.5-3 (alpha), 0.3-1 (gamma) and 0-0.5 (theta)."""
    model = _with_model(tmp_path / "m", {
        "tv_spend_alphas": [1.7], "tv_spend_gammas": [0.996], "tv_spend_thetas": [0.449],
        "search_spend_alphas": [0.74], "search_spend_gammas": [0.38], "search_spend_thetas": [0.46],
        "social_spend_alphas": 2.7, "lambda": [5.0], "train_size": [0.846]})
    raw, job, extras = rx.load_saved(model)
    notes = rx.limit_notes(model, raw["select_model"], job, extras["channel_names"])
    assert [n.split(" is at")[0] for n in notes] == [
        "tv: gamma 0.996", "search: alpha 0.74", "search: theta 0.46"]
    assert notes[0] == ("tv: gamma 0.996 is at or near 1, an end of its search range (0.3 to 1), "
                        "so the range may be setting it, not the data.")
    assert "at or near 0.5, an end of its search range (0.5 to 3)" in notes[1]
    # A value fixed in the config has no range to be at the end of.
    fixed = {**job, "hyperparameters": {**job["hyperparameters"], "tv_spend_gammas": [0.996, 0.996]}}
    assert not any(n.startswith("tv:") for n in rx.limit_notes(
        model, raw["select_model"], fixed, extras["channel_names"]))
    assert rx.limit_notes(FIXTURE, raw["select_model"], job, extras["channel_names"]) == []


def test_limit_notes_read_the_selected_model_and_each_columns_own_values(tmp_path):
    """One column's name can start another's, a folder can hold several saved
    models, and a Weibull adstock has a shape and a scale instead of a theta."""
    names = {"tv": "TV", "tv_brand": "TV brand"}
    job = {"hyperparameters": {
        "tv_gammas": [0.3, 1.0], "tv_brand_gammas": [0.3, 1.0],
        "tv_shapes": [0.0, 2.0], "tv_brand_scales": [0.0, 0.1]}}
    for model, brand in (("1_1_1", 0.999), ("2_2_2", 0.6)):
        (tmp_path / f"RobynModel-{model}.json").write_text(json.dumps({"ExportedModel": {"hyper_values": {
            "tv_gammas": 0.6, "tv_brand_gammas": brand, "tv_shapes": 1.95, "tv_brand_scales": 0.001}}}),
            encoding="utf-8")

    def listed(model):
        return [n.split(" is at")[0] for n in rx.limit_notes(tmp_path, model, job, names)]
    assert listed("1_1_1") == ["TV: shape 1.95", "TV brand: gamma 0.999", "TV brand: scale 0.001"]
    assert listed("2_2_2") == ["TV: shape 1.95", "TV brand: scale 0.001"]
    assert listed(None) == []


def test_a_fit_lists_them_too(tmp_path, monkeypatch):
    model = _with_model(tmp_path / "m", {"tv_spend_gammas": [0.996]})
    data = tmp_path / "weekly.csv"
    data.write_text("date,geo,revenue,tv_spend\n2025-01-06,on,1,1\n", encoding="utf-8")
    config = tmp_path / "fit.json"
    config.write_text(json.dumps({"csv_path": str(data)}), encoding="utf-8")
    monkeypatch.setattr("rapid_mmm.checkout.require_checkout", lambda *a: None)
    monkeypatch.setattr(rx, "pull_for_fit", lambda engine, config, *a: (config, {"notes": []}))
    monkeypatch.setattr(rx, "read_data", lambda config: None)
    monkeypatch.setattr(rx, "fit", lambda *a: rx.load_saved(model))
    for name in ("stamp", "stamp_spend_range", "write_profile", "record_run"):
        monkeypatch.setattr(rx, name, lambda *a, **k: None)
    rx.main_fit(["--config", str(config), "--out", str(tmp_path / "out"), "--model-dir", str(model)])
    notes = MMMResults.load(tmp_path / "out").model_health()["notes"]
    assert len(notes) == 1 and notes[0].startswith("tv: gamma 0.996 is at or near 1")


def test_a_re_export_lists_them_in_the_health_notes_only(tmp_path):
    quiet = _with_model(tmp_path / "quiet", {"tv_spend_gammas": [0.6]})
    loud = _with_model(tmp_path / "loud", {"tv_spend_gammas": [0.996]})
    health = {}
    for model in (quiet, loud):
        out = tmp_path / "exports" / model.name
        for _ in range(2):                       # a second export doesn't list them twice
            rx.main_export(["--model", str(model), "--out", str(out), "--currency", "USD"])
        health[model.name] = MMMResults.load(out).model_health()
    assert "notes" not in health["quiet"]
    assert len(health["loud"]["notes"]) == 1 and health["loud"]["notes"][0].startswith("tv: gamma 0.996")
    assert {k: v for k, v in health["loud"].items() if k != "notes"} == health["quiet"]


def test_robyn_split_matches_robyns_own_nrmse(saved):
    """The validation/test cut reproduces Robyn's nrmse_val and nrmse_test."""
    import math
    raw, _, extras = saved
    f = raw["fitted"]
    tr, va = rx.robyn_split(len(f["ds"]), extras["holdout"]["train_size"])
    assert (tr, va) == (44, 48)
    for a, b, key in ((tr, va, "nrmse_val"), (va, len(f["ds"]), "nrmse_test")):
        y, p = f["actual"][a:b], f["predicted"][a:b]
        nrmse = math.sqrt(sum((u - v) ** 2 for u, v in zip(y, p)) / len(y)) / (max(y) - min(y))
        assert nrmse == pytest.approx(raw["metrics"][key], rel=1e-9)


def test_export_calibration_record(saved, tmp_path):
    raw, job, extras = saved
    out = write_export(rx.extract(raw, job, extras), tmp_path / "e")
    r = MMMResults.load(out)
    cal = r.channel_roi("search")["calibration"]
    assert cal["calibrated"] is True and "third objective" in cal["note"]
    assert cal["experiments"][0]["model_lift"] == pytest.approx(
        raw["calibration"][0]["decompAbsScaled"])
    assert r.channel_roi("tv")["calibration"]["calibrated"] is False


def test_fit_stats_without_numpy():
    s = rx.fit_stats([1.0, 2.0, 3.0, 4.0], [1.1, 1.9, 3.2, 3.8])
    assert s["r_squared"] == pytest.approx(1 - 0.1 / 5)
    assert s["mape"] == pytest.approx((0.1 + 0.05 + 0.2 / 3 + 0.05) / 4)
    assert s["wmape"] == pytest.approx(0.6 / 10)
    assert math.isfinite(s["r_squared"])


def test_export_cli_from_saved_model(tmp_path, capsys):
    rx.main_export(["--model", str(FIXTURE), "--out", str(tmp_path / "out"),
                    "--currency", "USD"])
    assert (tmp_path / "out" / "response_curve_draws.csv").exists()
    assert "Wrote" in capsys.readouterr().out
    with pytest.raises(FileNotFoundError, match="rapid-mmm-fit-robyn"):
        rx.load_saved(tmp_path)


def test_robyn_missing_diagnostics_are_not_assessed_never_pass(saved):
    """v0.12 sweep: no convergence messages used to read "converged on every
    objective", and a lift row without MAPE.LIFT a 0% miss."""
    import copy
    raw, job, extras = saved
    bare = copy.deepcopy(raw)
    bare["convergence"] = []
    for row in bare.get("calibration") or []:
        row.pop("mape_lift", None)
    assert raw.get("calibration"), "the fixture needs lift rows"
    checks = {c["name"]: c for c in rx.extract(bare, job, extras)["model_info"]["health"]["checks"]}
    for name in ("Convergence", "Calibration"):
        assert (checks[name]["status"], checks[name].get("assessed")) == ("REVIEW", False), name
        assert "not assessed" in checks[name]["message"]
