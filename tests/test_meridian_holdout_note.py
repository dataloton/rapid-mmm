"""What the Meridian exporter says about a holdout's KPI scaling: it reads
train_only_scaling.json beside the export (written by
examples/meridian_business_f/fit_meridian_f.py) and checks it against the
model it is exporting. Stand-in Meridian modules, so no Meridian is needed."""

import hashlib
import importlib.util
import json
import re
import sys
import types
from argparse import Namespace
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from rapid_mmm import meridian_export as mx  # noqa: E402
from rapid_mmm.results import MMMResults  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WINDOW = {"dates": [["2025-10-06", "2025-12-22"]]}
TRAIN, ALL_WEEKS = (0.52, 0.1300), (0.5198, 0.1310)      # mean, stdev


@pytest.fixture(autouse=True)
def stand_ins(monkeypatch):
    class Analyzer:
        def __init__(self, **kw):
            pass

    mods = {"meridian": types.ModuleType("meridian"),
            "meridian.analysis": types.ModuleType("meridian.analysis")}
    mods["meridian.analysis"].analyzer = types.SimpleNamespace(Analyzer=Analyzer)
    for k, v in mods.items():
        monkeypatch.setitem(sys.modules, k, v)
    monkeypatch.setattr(mx, "holdout_window_from_model", lambda m: WINDOW)
    monkeypatch.setattr(mx, "masked_geo_weeks_from_model", lambda m: [])


def model(scaling, on_context=True):
    kt = types.SimpleNamespace(population_scaled_mean=np.float32(scaling[0]),
                               population_scaled_stdev=np.float32(scaling[1]))
    context = types.SimpleNamespace(**({"kpi_transformer": kt} if on_context else {}))
    return types.SimpleNamespace(input_data=types.SimpleNamespace(revenue_per_kpi=None),
                                 model_context=context, **({} if on_context else {"kpi_transformer": kt}),
                                 inference_data=types.SimpleNamespace(posterior=None, sample_stats=None))


def scaling_record(**changes):
    checks = {k: {"passed": True} for k in (
        "a_numpy_reproduces_meridian", "b_training_weeks_only", "c_holdout_revenue_ignored",
        "d_forward_and_inverse", "e_same_held_out_weeks_as_meridian")}
    return {"leaky": False, "scaling": {
        "full_data": dict(zip(("mean", "stdev"), ALL_WEEKS)),
        "training_weeks": dict(zip(("mean", "stdev"), TRAIN)), "checks": checks}, **changes}


def health(folder, scaling=TRAIN, record=None, **kw):
    if record is not None:
        text = record if isinstance(record, str) else json.dumps(record)
        (folder / "train_only_scaling.json").write_text(text, encoding="utf-8")
    return mx.extract_health(model(scaling, **kw), out_dir=folder)


def about_scaling(h):
    return [n for n in h.get("notes", []) if "train_only_scaling.json" in n]


@pytest.mark.parametrize("on_context", [True, False])
def test_a_fit_with_the_scaling_fix_says_what_is_fixed_and_what_isnt(tmp_path, on_context):
    h = health(tmp_path, record=scaling_record(), on_context=on_context)
    assert h["holdout_leak"] == ("Train-only KPI scaling applied: no held-out revenue in the KPI scaling. "
                                 "Meridian's total-KPI prior inputs still use every week.")
    assert h["kpi_scaling_train_only"] is True and not about_scaling(h)


@pytest.mark.parametrize("scaling", [TRAIN, ALL_WEEKS])
def test_without_the_file_the_note_stays(tmp_path, scaling):
    h = health(tmp_path, scaling=scaling)
    assert h["holdout_leak"] == mx.HOLDOUT_LEAK and h["holdout_leak"].startswith("Not a clean holdout")
    assert "kpi_scaling_train_only" not in h and not about_scaling(h)


CHECKS = ("a_numpy_reproduces_meridian", "b_training_weeks_only", "c_holdout_revenue_ignored",
          "d_forward_and_inverse", "e_same_held_out_weeks_as_meridian")


def failed_check(name):
    r = scaling_record()
    r["scaling"]["checks"][name] = {"passed": False}
    return r


def without(key, part="checks"):
    r = scaling_record()
    del (r["scaling"][part] if part else r["scaling"])[key]
    return r


def test_the_exporter_asks_for_the_checks_the_driver_writes():
    source = (ROOT / "examples" / "meridian_business_f" / "fit_meridian_f.py").read_text(encoding="utf-8")
    assert set(mx.TRAIN_ONLY_CHECKS) == set(re.findall(r'checks\["(\w+)"\] = ', source)) == set(CHECKS)
    assert '"training_weeks": {"mean": ' in source and '"stdev": found["train"][1]' in source


@pytest.mark.parametrize("record, says", [
    *[(failed_check(name), name) for name in (*CHECKS, "f_a_later_check")],
    *[(without(name), name) for name in CHECKS],
    (without("training_weeks", part=None), "can't be compared"),
    (without("stdev", part="training_weeks"), "can't be compared"),
    (scaling_record(leaky=None), "doesn't say whether"),
    (scaling_record(scaling="Meridian's own KPI scaling"), "no checks"),
    ("{not json", "can't be read"),
    ("[]", "can't be read"),
])
def test_a_file_that_doesnt_show_the_fix_keeps_the_note_and_says_why(tmp_path, record, says):
    h = health(tmp_path, record=record)
    assert h["holdout_leak"] == mx.HOLDOUT_LEAK and "kpi_scaling_train_only" not in h
    assert len(about_scaling(h)) == 1 and says in about_scaling(h)[0]


def test_a_deliberately_leaky_fit_keeps_the_note_and_nothing_more(tmp_path):
    h = health(tmp_path, record=scaling_record(leaky=True))
    assert h["holdout_leak"] == mx.HOLDOUT_LEAK
    assert "kpi_scaling_train_only" not in h and not about_scaling(h)


@pytest.mark.parametrize("scaling", [ALL_WEEKS, (ALL_WEEKS[0], TRAIN[1]), (TRAIN[0], ALL_WEEKS[1])])
def test_a_file_left_by_another_fit_doesnt_describe_a_leaky_one(tmp_path, scaling):
    """The model's mean or stdev isn't the training weeks' in the file."""
    h = health(tmp_path, scaling=scaling, record=scaling_record())
    assert h["holdout_leak"] == mx.HOLDOUT_LEAK and "kpi_scaling_train_only" not in h
    assert "this model's KPI scaling isn't" in about_scaling(h)[0]


def test_a_check_that_crashes_leaves_the_note(tmp_path, monkeypatch):
    def crash(*a):
        raise RuntimeError("backend")
    monkeypatch.setattr(mx, "train_only_scaling", crash)
    h = health(tmp_path, record=scaling_record())
    assert h["holdout_window"] == WINDOW and h["holdout_leak"] == mx.HOLDOUT_LEAK
    assert "kpi_scaling_train_only" not in h


def test_the_export_command_reads_the_file_in_its_own_folder(tmp_path, monkeypatch):
    """_export -> extract -> extract_health: the folder has to reach the last."""
    reached = {}

    class Reached(Exception):
        pass

    def stop(mmm, seed=0, out_dir=None):
        reached["out_dir"] = out_dir
        raise Reached
    data = types.SimpleNamespace(
        get_all_paid_channels=lambda: ["tv"], revenue_per_kpi=1, get_total_spend=lambda: [[10.0]],
        get_total_outcome=lambda: 100.0,
        kpi=types.SimpleNamespace(coords={"time": types.SimpleNamespace(values=["2025-01-06"])}))
    monkeypatch.setattr(sys.modules["meridian.analysis"].analyzer, "Analyzer", lambda mmm: types.SimpleNamespace(
        incremental_outcome=lambda **kw: np.ones((4, 1)) * kw["scaling_factor1"]))
    for name in ("calibration_from_model", "meridian_carryover", "meridian_chains", "prior_roi"):
        monkeypatch.setattr(mx, name, lambda *a: {})
    monkeypatch.setattr(mx, "extract_health", stop)
    args = Namespace(draws=4, multipliers=(0.5, 1.0), ci_level=0.9, currency="", model_name="m",
                     interactions=None, out=str(tmp_path))
    with pytest.raises(Reached):
        mx._export(types.SimpleNamespace(input_data=data), args)
    assert reached["out_dir"] == str(tmp_path)


def test_the_model_health_answer_never_calls_a_fixed_fit_clean(tmp_path):
    """Tools read holdout_clean: the scaling fix doesn't make it true, and
    kpi_scaling_train_only says what was fixed."""
    r = MMMResults.load(ROOT / "data" / "business_f" / "hb_fit")
    assert "kpi_scaling_train_only" not in r.model_health()
    fixed = health(tmp_path, record=scaling_record())
    r.health.update({k: fixed[k] for k in ("holdout_leak", "kpi_scaling_train_only")})
    out = r.model_health()
    assert out["holdout_clean"] is False and out["kpi_scaling_train_only"] is True
    assert out["holdout_caveat"].startswith("Train-only KPI scaling applied")


def test_a_comparison_says_a_fixed_fit_isnt_clean():
    """The sentence reads as good news on its own, and the comparison's
    warning only comes when another model's holdout is clean."""
    from rapid_mmm import compare

    def fit(leak, **more):
        return types.SimpleNamespace(health={
            "holdout_window": WINDOW, "holdout_leak": leak, "fit": {"national": {
                "train": {"r_squared": 0.9}, "test": {"r_squared": 0.8}}}, **more})
    models = {"meridian": fit(mx.TRAIN_ONLY_HOLDOUT, kpi_scaling_train_only=True),
              "robyn": fit("Not a clean holdout: Robyn's reason.")}
    out, _ = compare._fit_comparison(models)
    assert out["caveats"]["meridian"] == "Not a clean holdout. " + mx.TRAIN_ONLY_HOLDOUT
    assert out["caveats"]["robyn"] == "Not a clean holdout: Robyn's reason."


@pytest.fixture
def driver(tmp_path, monkeypatch):
    """The business F driver with nothing that needs Meridian, writing to tmp_path."""
    path = ROOT / "examples" / "meridian_business_f" / "fit_meridian_f.py"
    spec = importlib.util.spec_from_file_location("fit_meridian_f", path)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    monkeypatch.chdir(tmp_path)                          # run() moves to the checkout; put it back
    monkeypatch.setattr(driver, "OUTPUTS", tmp_path)
    monkeypatch.setattr(driver, "environment", dict)
    monkeypatch.setattr(driver, "check_fix", lambda *a: scaling_record()["scaling"])
    monkeypatch.setattr(driver, "roi_parity", lambda *a: {})
    monkeypatch.setattr(driver, "baseline_in_holdout", lambda *a: {})
    monkeypatch.setattr("rapid_mmm.checkout.require_checkout", lambda *a: None)
    monkeypatch.setattr(mx, "pull_for_fit", lambda e, config, *a: (config, {"notes": []}))
    monkeypatch.setattr(mx, "fit", lambda config: None)
    monkeypatch.setattr(mx, "load_model", lambda path: None)
    monkeypatch.setattr(mx, "data_fingerprint", lambda path: {"sha256": "the same data"})
    monkeypatch.setattr(mx, "carry_forward", lambda *a, **k: ([], ""))
    monkeypatch.setattr(mx, "_export", lambda *a, **k: None)

    def save(mmm, out):
        (Path(out) / "model.binpb").write_bytes(b"this fit\r\n")
        return Path(out) / "model.binpb"
    monkeypatch.setattr(mx, "save_model", save)
    for name in ("stamp", "stamp_fingerprint", "stamp_spend_range", "record_fit_identity", "record_run"):
        monkeypatch.setattr(mx, name, lambda *a, **k: None)
    return driver


@pytest.mark.parametrize("folder", ["trial", "elsewhere/deeper/trial"])
def test_the_data_note_names_the_source_from_the_repositorys_root(tmp_path, driver, folder):
    """Never relative to the output folder: that raises when the two are on
    different drives, as on GitHub's Windows runners (repository on D:, temp on C:)."""
    out = tmp_path / folder
    out.mkdir(parents=True)
    driver.derivation_note(out, ROOT / "data" / "business_f" / "weekly.csv")
    note = json.loads(next(out.glob("data_derivation_*.json")).read_text(encoding="utf-8"))
    assert note["derived_from"]["path"] == "data/business_f/weekly.csv"


@pytest.mark.parametrize("leaky", [False, True])
def test_the_business_f_driver_writes_the_file_before_it_exports(tmp_path, monkeypatch, driver, leaky):
    """The exporter can only read the file if it is there by then, and an
    earlier fit's file in the same folder must be replaced by then."""
    out = tmp_path / "trial"
    out.mkdir()
    (out / "train_only_scaling.json").write_text('{"leaky": "an earlier fit"}', encoding="utf-8")
    seen = {}

    def export(mmm, args, **kw):
        seen.update(json.loads((Path(args.out) / "train_only_scaling.json").read_text(encoding="utf-8")))
    monkeypatch.setattr(mx, "_export", export)
    assert driver.run(Namespace(label="trial", leaky=leaky, knots=None, export_only=None,
                                target_accept=0.95, tune=None, seasonal_controls=2)) == 0
    assert seen["leaky"] is leaky and "scaling" in seen and seen["seasonal_controls"] == 2
    assert seen["sampling"] == {**driver.load_config()["sampling"], "target_accept": 0.95}
    final = json.loads((out / "train_only_scaling.json").read_text(encoding="utf-8"))
    assert final["export"] == "written" and final["scaling"] == seen["scaling"]
    assert final["model_sha256"] == seen["model_sha256"] == hashlib.sha256(b"this fit\r\n").hexdigest()


def test_the_business_f_driver_writes_and_keeps_the_data_profile(tmp_path, monkeypatch, driver):
    """It runs the fit command's steps itself, so a step added there is easy
    to miss here (0.12.2: data_profile.json)."""
    done = []
    monkeypatch.setattr(mx, "record_fit_identity", lambda *a: done.append("identity"))
    monkeypatch.setattr(mx, "fit", lambda config: done.append("fit"))
    monkeypatch.setattr(mx, "read_data", lambda config: (done.append("read"), b"the data")[1])
    monkeypatch.setattr(mx, "write_profile", lambda out, config, raw: done.append((Path(out), raw)))
    run = Namespace(label="trial", leaky=False, knots=None, export_only=None, target_accept=None, tune=None,
                    seasonal_controls=None)
    out = tmp_path / "trial"
    assert driver.run(run) == 0
    assert done == ["read", "fit", "identity", (out, b"the data")]

    run.export_only = str(out / "model.binpb")
    ident = {"config_sha256": "a", "data_fingerprint": {"sha256": "b"}}
    (out / "model.binpb.fit_identity.json").write_text(json.dumps(ident), encoding="utf-8")
    mine = json.dumps({"fit_identity": ident})
    (out / "data_profile.json").write_text(mine, encoding="utf-8")
    monkeypatch.setattr(mx, "_export", lambda *a, **k: (out / "data_profile.json").unlink())   # as write_export does
    kept = []
    monkeypatch.setattr(mx, "carry_forward", lambda *a, **k: (kept.append(k["profile"]), ([], ""))[1])
    assert driver.run(run) == 0 and kept == [mine]


@pytest.mark.parametrize("case", ["another model", "a file with no model recorded"])
def test_a_re_export_of_a_model_the_file_isnt_about_is_refused(tmp_path, monkeypatch, driver, case):
    """The driver patches the scaling before it loads a model, so on a
    re-export every model scales like the file, a leaky one included: only
    the model's fingerprint tells whose file it is."""
    run = Namespace(label="trial", leaky=False, knots=None, export_only=None, target_accept=None, tune=None,
                    seasonal_controls=None)
    assert driver.run(run) == 0
    file, model_path = tmp_path / "trial" / "train_only_scaling.json", tmp_path / "trial" / "model.binpb"
    exported = []
    monkeypatch.setattr(mx, "_export", lambda *a, **k: exported.append(1))
    run.export_only = str(model_path)
    assert driver.run(run) == 0 and exported == [1]              # its own model is fine
    if case == "another model":
        run.export_only = str(tmp_path / "leaky.binpb")
        Path(run.export_only).write_bytes(b"another fit")
    else:
        record = json.loads(file.read_text(encoding="utf-8"))
        del record["model_sha256"]
        file.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(SystemExit, match="isn't known to be the model"):
        driver.run(run)
    assert exported == [1]
