"""The prior predictive check on the sales line (0.12.2): can the priors
produce a sales history like the observed one?

The rule and its thresholds were fixed in docs/DECISIONS.md before any
business was scored (2026-12-23). Its acceptance test failed, so it is a
trial: prior_check.json records it and nothing a user sees reads it.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("pandas")

from engine_commands import saved_pymc
from rapid_mmm import priors, regions

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"
needs_pymc = pytest.mark.skipif(importlib.util.find_spec("pymc") is None, reason="needs PyMC")
needs_pmm = pytest.mark.skipif(importlib.util.find_spec("pymc_marketing") is None,
                               reason="needs pymc-marketing")


# ------------------------------------------------------------------ the rule

def _panel(n=1000, regions=2, weeks=120, sd=10.0, seed=3):
    """Simulated and observed sales from one process: level 100 a region."""
    rng = np.random.default_rng(seed)
    return 100 + sd * rng.standard_normal((n, regions, weeks)), \
        100 + sd * rng.standard_normal((regions, weeks))


def test_the_thresholds_are_the_ones_fixed_in_decisions():
    assert (priors.SALES_DRAWS, priors.SALES_SEED) == (1000, 0)
    assert priors.SALES_REACH == (0.01, 0.99)
    assert (priors.SALES_MAX_BELOW_ZERO, priors.SALES_MAX_TOO_HIGH, priors.SALES_TOO_HIGH) == (0.05, 0.05, 3.0)
    assert priors.SALES_DRIFT_WEEKS == 52


def test_the_four_facts_by_hand():
    line = np.array([[1.0, 2.0, 4.0, 1.0]])
    f = priors.sales_facts(line)
    assert f["swing"][0] == pytest.approx(np.sqrt(1.5))          # mean 2; squares 1, 0, 4, 1
    assert f["week_to_week"][0] == 2.0                             # changes 1, 2, 3
    assert f["peak"][0] == 2.5                                     # 4 less the median 1.5
    assert f["drift"] is None                                      # under 104 weeks
    long = np.concatenate([np.full(52, 1.0), np.full(10, 50.0), np.full(52, 3.0)])[None]
    assert priors.sales_facts(long)["drift"][0] == 2.0             # the last 52 less the first 52
    assert priors.sales_facts(long[:, :103])["drift"] is None
    assert priors.sales_facts(long[:, :104])["drift"] is not None


def test_a_history_from_the_same_process_passes():
    sims, obs = _panel()
    b = priors.sales_check(sims, obs)
    assert b["result"] == "pass" and b["reach"]["passed"] and b["sense"]["passed"]
    assert (b["draws"], b["weeks"], b["regions"]) == (1000, 120, 2)
    assert all(f["observed_is"] == "inside" for f in b["reach"]["facts"].values())


@pytest.mark.parametrize("sd,where", [(40.0, "above"), (1.0, "below")])
def test_swing_and_week_to_week_fail_in_the_right_direction(sd, where):
    sims, _ = _panel()
    _, obs = _panel(sd=sd, seed=4)
    b = priors.sales_check(sims, obs)
    assert b["result"] == "fail"
    for name in ("swing", "week_to_week"):
        f = b["reach"]["facts"][name]
        assert (f["passed"], f["observed_is"]) == (False, where), name


def test_a_single_huge_week_fails_the_peak_only_above():
    sims, obs = _panel()
    obs[:, 60] *= 1.7                                              # one week, both regions
    b = priors.sales_check(sims, obs)
    assert b["reach"]["facts"]["peak"]["observed_is"] == "above"
    assert b["reach"]["facts"]["week_to_week"]["passed"] is True   # a median: one week can't move it


def test_a_trend_the_priors_cant_make_fails_the_drift():
    sims, obs = _panel()
    b = priors.sales_check(sims, obs + np.linspace(-15, 15, 120)[None])
    assert b["reach"]["facts"]["drift"]["observed_is"] == "above"
    b = priors.sales_check(sims, obs - np.linspace(-15, 15, 120)[None])
    assert b["reach"]["facts"]["drift"]["observed_is"] == "below"


def test_a_short_history_leaves_the_drift_out_and_can_still_pass():
    sims, obs = _panel(weeks=80)
    b = priors.sales_check(sims, obs)
    assert b["reach"]["facts"]["drift"]["passed"] is None
    assert "104" in b["reach"]["facts"]["drift"]["reason"]
    assert b["result"] == "pass"


def test_below_zero_counts_region_weeks_and_allows_exactly_five_percent():
    sims, obs = _panel()
    flat = sims.reshape(-1)
    k = int(0.05 * flat.size)
    flat[:k] = -1.0
    b = priors.sales_check(flat.reshape(sims.shape), obs)
    assert b["sense"]["below_zero"] == {"share": 0.05, "limit": 0.05, "passed": True}
    flat[k] = -1.0
    b = priors.sales_check(flat.reshape(sims.shape), obs)
    assert b["sense"]["below_zero"]["passed"] is False and b["result"] == "fail"


def test_a_region_below_zero_counts_even_when_the_nation_is_positive():
    sims, obs = _panel()
    sims[:, 0] = -5.0                                              # the other region still carries the nation
    assert priors.sales_check(sims, obs)["sense"]["below_zero"]["share"] == pytest.approx(0.5)


def test_too_high_counts_histories_averaging_over_three_times():
    sims, obs = _panel()
    sims[:50] *= 3.5
    b = priors.sales_check(sims, obs)
    assert b["sense"]["too_high"] == {"share": 0.05, "limit": 0.05, "times": 3.0, "passed": True}
    sims[50] *= 3.5
    assert priors.sales_check(sims, obs)["sense"]["too_high"]["passed"] is False
    sims, obs = _panel()
    sims[:100] *= 2.9                                              # under three times: possible
    assert priors.sales_check(sims, obs)["sense"]["too_high"]["share"] == 0.0


def test_the_units_of_sales_dont_matter():
    sims, obs = _panel()
    a, b = priors.sales_check(sims, obs), priors.sales_check(sims * 1e4, obs * 1e4)
    for k, f in a["reach"]["facts"].items():
        assert f["observed"] == pytest.approx(b["reach"]["facts"][k]["observed"])
        assert f["simulated"] == pytest.approx(b["reach"]["facts"][k]["simulated"])


def test_excluded_region_weeks_leave_both_sides():
    sims, obs = _panel()
    keep = np.ones(obs.shape, bool)
    keep[0, 60] = False
    clean = priors.sales_check(sims, obs, keep)
    odd = obs.copy()
    odd[0, 60] = 1e6                                               # what was excluded can't matter
    ssims = sims.copy()
    ssims[:, 0, 60] = -1e6
    assert priors.sales_check(ssims, odd, keep) == clean
    assert priors.sales_check(sims, odd)["result"] == "fail"
    keep[:, 61] = False                                            # a week no region keeps isn't a zero week
    assert priors.sales_check(sims, obs, keep)["weeks"] == 119


def test_the_same_draws_scored_twice_are_identical():
    sims, obs = _panel()
    before = sims.copy(), obs.copy()
    first = json.dumps(priors.sales_check(sims, obs))
    assert (sims == before[0]).all() and (obs == before[1]).all()   # scoring changes neither side
    assert json.dumps(priors.sales_check(*before)) == first


@pytest.mark.parametrize("spoil,why", [
    (lambda s, o: s.__setitem__((0, 0, 0), np.inf), "finite"),
    (lambda s, o: o.__setitem__((0, 0), np.nan), "missing"),
    (lambda s, o: o.__setitem__(slice(None), 0.0), "positive"),
])
def test_what_cant_be_scored_is_not_assessed_never_a_pass(spoil, why):
    sims, obs = _panel()
    spoil(sims, obs)
    b = priors.sales_check(sims, obs)
    assert b["result"] == "not assessed" and why in b["reason"]


# ----------------------------------------------- a trial: nothing shows it

def _failing_block() -> dict:
    sims, obs = _panel()
    sims[:, 0] = -5.0
    b = priors.sales_check(sims, obs)
    assert b["result"] == "fail"
    return b


def _copy_f(dst: Path) -> Path:
    """Business F with the two engines that write prior_check.json."""
    out = dst / "business_f"
    out.mkdir(parents=True)
    shutil.copy2(F / "weekly.csv", out / "weekly.csv")
    manifest = json.loads((F / "grading.json").read_text(encoding="utf-8"))
    manifest["models"] = {m: manifest["models"][m] for m in ("hb_fit", "pymc_fit")}
    (out / "grading.json").write_text(json.dumps(manifest), encoding="utf-8")
    for folder in ("diagnosis", "configs", "hb_fit", "pymc_fit"):
        shutil.copytree(F / folder, out / folder)
    return out


SENTINEL = "trial-only-7f3a"


def _put_trial(f: Path) -> None:
    """A trial block in both exports' prior_check.json, marked: failing in
    one, passing in the other."""
    for m, block in (("hb_fit", _failing_block()), ("pymc_fit", priors.sales_check(*_panel()))):
        assert block["result"] == ("fail" if m == "hb_fit" else "pass")
        p = f / m / "prior_check.json"
        report = json.loads(p.read_text(encoding="utf-8"))
        report["prior_predictive_trial"] = block | {"marker": SENTINEL}
        p.write_text(json.dumps(report), encoding="utf-8")


def _shown(f: Path, out: Path, capsys, monkeypatch) -> dict[str, str]:
    """The places the note used to be: the grade and health answers, the
    files grading writes, the health command and the dashboard page. (The
    client report isn't built here; the scan below covers its code.)"""
    from rapid_mmm import cli, grading
    from rapid_mmm.dashboard import build
    from rapid_mmm.models import ModelSet
    (f / "models.json").write_text('{"hb_fit": "hb_fit", "pymc_fit": "pymc_fit"}', encoding="utf-8")
    monkeypatch.setenv("MMM_DATA_DIR", str(f))
    monkeypatch.setattr(grading, "utc_now", lambda: "2026-12-23T00:00:00Z")   # graded_at (0.12.2): the time differs
    shutil.rmtree(out, ignore_errors=True)
    got = {"grade_models": json.dumps(grading.grade_models(dataset=str(f), out_dir=str(out / "g")), sort_keys=True)}
    got |= {p.name: p.read_text(encoding="utf-8") for p in sorted((out / "g").iterdir())}
    assert {"grades.json", "grades_summary.md"} <= set(got)
    models = ModelSet.from_env({"MMM_DATA_DIR": str(f)})
    capsys.readouterr()
    for m in ("hb_fit", "pymc_fit"):
        got[f"get_model_health {m}"] = json.dumps(models.model_health(m), sort_keys=True)
        assert cli.main(["health", m]) == 0
        got[f"rapid-mmm health {m}"] = capsys.readouterr().out
    build(str(f), out / "page")
    pages = [p for p in (out / "page").rglob("*") if p.suffix in (".html", ".js", ".json")]
    assert pages
    got |= {f"dashboard {p.name}": p.read_text(encoding="utf-8") for p in pages}
    return got


def test_nothing_a_user_sees_reads_the_trial(tmp_path, capsys, monkeypatch):
    """The same folder with and without the trial blocks: every answer, file
    and page is the same, letter for letter."""
    f = _copy_f(tmp_path)
    before = _shown(f, tmp_path / "out", capsys, monkeypatch)
    _put_trial(f)
    after = _shown(f, tmp_path / "out", capsys, monkeypatch)
    assert sorted(before) == sorted(after)
    for what, text in after.items():
        assert SENTINEL not in text and priors.SALES_KEY not in text, what
        assert text == before[what], what


def test_the_key_is_written_in_one_function_and_read_nowhere():
    """In the package's code (comments and docstrings aside) the key is
    named only where priors.record_trial assigns it, and only the two
    exporters' commands call that."""
    import ast
    src = ROOT / "src" / "rapid_mmm"
    named, callers = [], set()
    for p in src.rglob("*.py"):
        name = p.relative_to(src).as_posix()
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Name) and node.id == "SALES_KEY") or \
                    (isinstance(node, ast.Attribute) and node.attr == "SALES_KEY") or \
                    (isinstance(node, ast.alias) and node.name == "SALES_KEY") or \
                    (isinstance(node, ast.Constant) and node.value == "prior_predictive_trial"):
                named.append((name, node.lineno))
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "record_trial":
                callers.add(name)
    lines = (src / "priors.py").read_text(encoding="utf-8").splitlines()
    assert {n for n, _ in named} == {"priors.py"}, named
    assert sorted({lines[i - 1].strip().split(" = ")[0] for _, i in named}) == ["SALES_KEY", "report[SALES_KEY]"]
    assert callers == {"hb_export.py", "pymc_export.py"}
    for p in src.rglob("*"):
        if p.suffix in (".js", ".html", ".css", ".json", ".md") and "sample_data" not in p.parts:
            assert "prior_predictive_trial" not in p.read_text(encoding="utf-8"), p.name
    documented = [ROOT / "docs" / "tool_responses.md", ROOT / "scripts" / "tool_response_fields.py",
                  *(ROOT / "docs" / "schemas").glob("*.json")]
    for p in documented:
        text = p.read_text(encoding="utf-8")
        assert "prior_predictive_trial" not in text and "starting_assumptions" not in text, p.name


def test_the_fit_gate_ignores_a_failing_trial():
    priors.enforce({"gate": {"passed": True}, "prior_predictive_trial": _failing_block()})      # doesn't raise
    with pytest.raises(priors.PriorGateFailed):
        priors.enforce({"gate": {"passed": False, "media_share": {"ci": [0.4, 0.9]}},
                        "prior_predictive_trial": priors.sales_check(*_panel())})


def _f_model(path):
    """Business F's saved PyMC-Marketing model, as a re-export reads it."""
    return saved_pymc(json.loads((F / "configs" / "pymc.json").read_text(encoding="utf-8")))


def _f_regions(mmm, dim=None) -> list[str]:
    """Business F's regions, which a saved model of it holds."""
    return regions.in_file(F / "weekly.csv", "geo")


def _small_export(export: Path) -> None:
    from rapid_mmm.export_common import write_export
    info = json.loads((F / "hb_fit" / "model_info.json").read_text(encoding="utf-8"))
    info.pop("fit_identity", None)
    row = {"channel": "tv", "spend": 1.0, "incremental_outcome": 1.0, "roi": 1.0, "mroi": 1.0}
    write_export({"model_info": info, "channel_summary": [row],
                  "response_curves": [{"channel": "tv", "spend": s, "incremental_outcome": s} for s in (0.0, 1.0)]},
                 export)


def test_an_export_never_keeps_another_fits_check(tmp_path):
    """write_export clears it; the hb and PyMC-Marketing exporters write
    their own afterwards, where the check covers the model."""
    from rapid_mmm import grading
    export = _copy_f(tmp_path) / "hb_fit"
    assert grading.prior_check(export) is not None                 # the old fit's media share, read by grading
    _small_export(export)
    assert not (export / "prior_check.json").exists()
    assert grading.prior_check(export) is None


IDENT = {"config_sha256": "a" * 64, "data_fingerprint": {"sha256": "d" * 64, "file": "weekly.csv"}}


OTHER_CONFIG = {**IDENT, "config_sha256": "b" * 64}
OTHER_DATA = {**IDENT, "data_fingerprint": {"sha256": "e" * 64, "file": "weekly.csv"}}


@pytest.mark.parametrize("record,inside,kept", [
    (IDENT, IDENT, True), (IDENT, OTHER_CONFIG, False), (IDENT, OTHER_DATA, False), (None, IDENT, False),
    (IDENT, None, False)])           # the last: a file 0.12.1 left, beside a model_info.json that matches
def test_a_reexport_without_config_keeps_only_the_same_fits_check(tmp_path, monkeypatch, capsys, record, inside, kept):
    """A PyMC-Marketing re-export without --config: losing the same fit's
    check could lift its D cap; keeping another fit's could set one."""
    from rapid_mmm import pymc_export as px
    monkeypatch.setenv("MMM_RUNS", "off")
    export = tmp_path / "models" / "pymc"
    shutil.copytree(F / "pymc_fit", export, ignore=shutil.ignore_patterns("*.nc"))
    report = json.loads((export / "prior_check.json").read_text(encoding="utf-8"))
    old = json.dumps(report | ({"fit_identity": inside} if inside else {}))
    (export / "prior_check.json").write_text(old, encoding="utf-8")
    info = json.loads((export / "model_info.json").read_text(encoding="utf-8")) | {"fit_identity": IDENT}
    (export / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    if record:
        (tmp_path / "m.nc.fit_identity.json").write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setattr(px, "load_model", _f_model)
    monkeypatch.setattr(px, "fitted_regions", _f_regions)
    monkeypatch.setattr(px, "_export", lambda mmm, args, fit_seed=None: _small_export(Path(args.out)))
    px.main_export(["--model", str(tmp_path / "m.nc"), "--out", str(export)])
    path, said = export / "prior_check.json", capsys.readouterr().out
    assert path.exists() is kept
    if kept:
        assert path.read_text(encoding="utf-8") == old and "Kept prior_check.json" in said
    else:
        assert "prior_check.json not written" in said and "The one in this folder is removed" in said


@pytest.mark.parametrize("fails_in", ["_export", "_save_prior_check"])
def test_a_reexport_that_fails_part_way_leaves_the_fits_own_check(tmp_path, monkeypatch, fails_in):
    """write_export has cleared the file by then (a table open in Excel,
    Ctrl-C), and only the fit could write its record again: the retry must
    still find it."""
    from rapid_mmm import pymc_export as px
    monkeypatch.setenv("MMM_RUNS", "off")
    export = tmp_path / "pymc"
    shutil.copytree(F / "pymc_fit", export, ignore=shutil.ignore_patterns("*.nc"))
    check = export / "prior_check.json"
    old = json.dumps(json.loads(check.read_text(encoding="utf-8")) | {"fit_identity": IDENT})
    check.write_text(old, encoding="utf-8")
    (tmp_path / "m.nc.fit_identity.json").write_text(json.dumps(IDENT), encoding="utf-8")

    def broken(*a):
        assert not check.exists()                                  # the export did clear it
        raise FileNotFoundError("no such file")

    def exports(mmm, args, fit_seed=None):
        _small_export(Path(args.out))
        if fails_in == "_export":
            broken()
    monkeypatch.setattr(px, "load_model", _f_model)
    monkeypatch.setattr(px, "fitted_regions", _f_regions)
    monkeypatch.setattr(px, "_export", exports)
    monkeypatch.setattr(px, "_read_frame", lambda config: (None, []))
    monkeypatch.setattr(px, "_is_its_config", lambda *a: True)
    monkeypatch.setattr(px, "prior_check_report", lambda *a: {})
    monkeypatch.setattr(px, "_save_prior_check", broken)
    config = ["--config", str(F / "configs" / "pymc.json")] if fails_in == "_save_prior_check" else []
    with pytest.raises(FileNotFoundError):
        px.main_export([*config, "--model", str(tmp_path / "m.nc"), "--out", str(export)])
    assert check.read_text(encoding="utf-8") == old


def test_a_fit_writes_its_record_into_its_check(tmp_path):
    from rapid_mmm import export_common
    (tmp_path / "model_info.json").write_text(json.dumps({"data_fingerprint": IDENT["data_fingerprint"]}),
                                              encoding="utf-8")
    (tmp_path / "prior_check.json").write_text('{"gate": {"passed": true}}', encoding="utf-8")
    ident = export_common.record_fit_identity(tmp_path, tmp_path / "m.nc", {"a": 1})
    got = json.loads((tmp_path / "prior_check.json").read_text(encoding="utf-8"))
    assert ident and got == {"gate": {"passed": True}, "fit_identity": ident}
    assert export_common.same_fit_prior_check(tmp_path, tmp_path / "m.nc") is not None


@pytest.mark.parametrize("engine,command", [("hb", "fit"), ("hb", "export"), ("pymc", "fit"), ("pymc", "export")])
def test_every_command_records_the_trial_last(tmp_path, monkeypatch, engine, command):
    from rapid_mmm import checkout, export_common, hb_export, pymc_export
    mod = {"hb": hb_export, "pymc": pymc_export}[engine]
    done = []

    def note(name, value=None):
        return lambda *a, **k: (done.append(name), value)[1]
    monkeypatch.setattr(checkout, "require_checkout", note("checkout"))
    monkeypatch.setattr(mod, "pull_for_fit", lambda engine, config, *a: (config, {"notes": []}))
    for where, name, value in ((export_common, "carry_forward", ([], "")), (export_common, "register_export", ""),
                               (export_common, "record_fit_identity", None), (mod, "_export", None),
                               (mod, "fit", None), (mod, "record_run", None)):
        monkeypatch.setattr(where, name, note(name, value))
    trials = []

    def record_trial(out, compute):
        done.append("record_trial")
        trials.append(compute())                                   # what the command simulates from
    monkeypatch.setattr(priors, "record_trial", record_trial)
    if engine == "hb":
        monkeypatch.setattr(mod, "require_extra", note("require_extra"))
        monkeypatch.setattr(mod, "load_saved", lambda path: ("the fit's data", "posterior", "meta", "spec"))
        monkeypatch.setattr(mod, "prior_sales", lambda data: data)
    else:
        monkeypatch.setattr(mod, "_read_frame", lambda config: ("the file's data", "channels"))
        monkeypatch.setattr(mod, "_rows", lambda config, mmm=None: (
            "the file's data" if mmm is None else "the fit's data", "channels"))
        monkeypatch.setattr(mod, "prior_sales", lambda df, config, channels: df)
        for name in ("write_prior_check", "prior_check_report", "stamp", "stamp_fingerprint",
                     "stamp_spend_range", "save_model", "record_fit_identity"):
            monkeypatch.setattr(mod, name, note(name))
        monkeypatch.setattr(mod, "load_model", _f_model)
        monkeypatch.setattr(mod, "_is_its_config", lambda *a: True)
        monkeypatch.setattr(mod, "fitted_regions", _f_regions)
        monkeypatch.setattr(mod, "register_export", note("register_export", ""))
    config = ["--config", str(F / "configs" / f"{engine}.json")] if (engine, command) != ("hb", "export") else []
    model = ["--model", str(tmp_path / "m")] if command == "export" else []
    getattr(mod, f"main_{command}")([*config, *model, "--out", str(tmp_path / "out")])
    assert done.count("record_trial") == 1 and done[-1] == "record_trial", done
    # A PyMC-Marketing fit reads the file it was just fitted on; an export, the data kept with the model.
    assert trials == ["the file's data" if (engine, command) == ("pymc", "fit") else "the fit's data"]
    if command == "fit":                                           # the check is on disk before the fit's record goes in it
        assert done.index("write_prior_check" if engine == "pymc" else "_export") < done.index("record_fit_identity")
    assert {"_export", "register_export"} <= set(done)


def test_a_trial_that_fails_leaves_the_media_share_check(tmp_path, monkeypatch):
    """Reading the config's data again can fail too, and so can replacing
    the file: neither may stop a finished fit."""
    import os
    f = tmp_path / "prior_check.json"
    f.write_text('{"gate": {"passed": true}}', encoding="utf-8")

    def broken(*a, **k):
        raise PermissionError("locked")
    with monkeypatch.context() as m:
        m.setattr(os, "replace", broken)
        priors.record_trial(tmp_path, lambda: {"result": "pass"})
        assert f.read_text(encoding="utf-8") == '{"gate": {"passed": true}}' and list(tmp_path.iterdir()) == [f]
    with monkeypatch.context() as m:                               # and the leftover can't be removed either
        m.setattr(os, "replace", broken)
        m.setattr(Path, "unlink", broken)
        priors.record_trial(tmp_path, lambda: {"result": "pass"})
        assert f.read_text(encoding="utf-8") == '{"gate": {"passed": true}}'
    priors.record_trial(tmp_path, broken)
    got = json.loads(f.read_text(encoding="utf-8"))
    assert got["gate"] == {"passed": True} and got["prior_predictive_trial"]["result"] == "not assessed"
    assert "locked" in got["prior_predictive_trial"]["reason"] and list(tmp_path.iterdir()) == [f]


def test_the_trial_runs_after_the_pymc_fit_is_saved(tmp_path, monkeypatch):
    """Stopping the slow simulation (Ctrl-C) loses neither the fit nor the
    media-share check."""
    from rapid_mmm import checkout, export_common
    from rapid_mmm import pymc_export as px
    done = []

    def note(name, value=None):
        return lambda *a, **k: (done.append(name), value)[1]
    monkeypatch.setattr(checkout, "require_checkout", note("checkout"))
    monkeypatch.setattr(px, "pull_for_fit", lambda engine, config, *a: (config, {"notes": []}))
    monkeypatch.setattr(px, "write_prior_check", lambda config, out, mmm: Path(out, "prior_check.json").write_text(
        '{"gate": {"passed": true}}', encoding="utf-8"))
    for name in ("fit", "_export", "stamp", "stamp_fingerprint", "stamp_spend_range", "save_model",
                 "record_fit_identity", "record_run"):
        monkeypatch.setattr(px, name, note(name))
    monkeypatch.setattr(px, "register_export", note("register_export", ""))
    assert export_common.read_info(tmp_path) is None

    def stopped(*a):
        done.append("trial")
        raise KeyboardInterrupt
    monkeypatch.setattr(px, "_trial_block", stopped)
    cfg = json.loads((F / "configs" / "pymc.json").read_text(encoding="utf-8")) | {"csv_path": str(F / "weekly.csv")}
    (tmp_path / "c.json").write_text(json.dumps(cfg), encoding="utf-8")
    with pytest.raises(KeyboardInterrupt):
        px.main_fit(["--config", str(tmp_path / "c.json"), "--out", str(tmp_path)])
    assert done[-1] == "trial" and {"save_model", "record_fit_identity", "register_export"} <= set(done)
    assert json.loads((tmp_path / "prior_check.json").read_text(encoding="utf-8")) == {"gate": {"passed": True}}


# --------------------------------------------------------------- the engines

def _outlier_config(tmp_path: Path, engine: str) -> tuple:
    """Business F with one region-week a hundred times its size, a config
    that excludes it, and the rows without it."""
    import pandas as pd
    df = pd.read_csv(F / "weekly.csv", dtype={"date": str})
    cell = (df["geo"] == "on_toronto") & (df["date"] == "2023-06-05")
    assert cell.sum() == 1
    df.loc[cell, "revenue"] *= 100
    df.to_csv(tmp_path / "w.csv", index=False)
    cfg = json.loads((F / "configs" / f"{engine}.json").read_text(encoding="utf-8"))
    cfg |= {"csv_path": str(tmp_path / "w.csv"), "exclude_geo_weeks": [["on_toronto", "2023-06-05"]]}
    return cfg, df[~cell]


def _assert_left_out(sales: dict, rows) -> None:
    assert sales["result"] in ("pass", "fail"), sales
    week = rows.groupby("date")["revenue"].sum()
    assert sales["weeks"] == len(week)
    assert sales["observed_mean_week"] == pytest.approx(week.mean(), rel=1e-6)
    assert sales["reach"]["facts"]["peak"]["observed"] == pytest.approx(
        (week.max() - week.median()) / week.mean(), rel=1e-6)


@needs_pymc
def test_the_hb_exporter_leaves_excluded_region_weeks_out(tmp_path, monkeypatch):
    from rapid_mmm import hb_export as hb
    monkeypatch.setattr(priors, "SALES_DRAWS", 40)                 # the observed side is what's checked
    cfg, rows = _outlier_config(tmp_path, "hb")
    spec = hb.parse_hb_config(cfg, tmp_path)
    data = hb.prepare(spec, hb.read_panel(spec))
    days = sorted(rows["date"].unique())
    train = [d for d, t in zip(days, data["train"]) if t]
    _assert_left_out(hb.prior_sales(data), rows[rows["date"].isin(train)])


@needs_pmm
def test_the_pymc_exporter_leaves_excluded_region_weeks_out(tmp_path, monkeypatch):
    from rapid_mmm import pymc_export as px
    monkeypatch.setattr(priors, "SALES_DRAWS", 40)
    cfg, rows = _outlier_config(tmp_path, "pymc")
    df, ch = px._read_frame(cfg)
    _assert_left_out(px.prior_sales(df, cfg, ch), rows)


def _hb_file(hb, data, spec, out: Path) -> dict:
    """prior_check.json as the hb commands leave it."""
    hb.write_prior_check(data, spec, out)
    before = json.loads((out / "prior_check.json").read_text(encoding="utf-8"))
    priors.record_trial(out, lambda: hb.prior_sales(data))
    after = json.loads((out / "prior_check.json").read_text(encoding="utf-8"))
    assert {k: v for k, v in after.items() if k != "prior_predictive_trial"} == before    # the gate is untouched
    return after


def test_no_file_no_trial(tmp_path):
    priors.record_trial(tmp_path, lambda: pytest.fail("simulated for an export with no prior_check.json"))
    assert list(tmp_path.iterdir()) == []


def test_a_score_that_breaks_never_stops_the_hb_export(hb_f_data, tmp_path, monkeypatch):
    hb, spec, data = hb_f_data

    def broken(*a, **k):
        raise MemoryError("no room")
    monkeypatch.setattr(hb, "prior_params", lambda *a: {})
    monkeypatch.setattr(hb, "simulate_sales", lambda *a: None)
    monkeypatch.setattr(priors, "sales_check", broken)
    trial = _hb_file(hb, data, spec, tmp_path)["prior_predictive_trial"]
    assert trial["result"] == "not assessed" and "no room" in trial["reason"]


@pytest.fixture(scope="module")
def hb_f():
    """Business F's hb model: prepared data and draws from its priors."""
    from rapid_mmm import hb_export as hb
    cfg = json.loads((F / "configs" / "hb.json").read_text(encoding="utf-8"))
    spec = hb.parse_hb_config(cfg, F / "configs")
    data = hb.prepare(spec, hb.read_panel(spec))
    return hb, spec, data, hb.prior_params(data, priors.SALES_DRAWS, priors.SALES_SEED)


def _hb_block(hb, data, params):
    return priors.sales_check(hb.simulate_sales(data, params, priors.SALES_SEED), data["y"][:, data["train"]],
                              data["obs_mask"][:, data["train"]])


@needs_pymc
def test_hbs_simulated_sales_are_its_mean_plus_its_noise(hb_f):
    hb, _, data, p = hb_f
    sims = hb.simulate_sales(data, p, 0)
    G, T = data["y"].shape
    assert sims.shape == (1000, G, int(data["train"].sum())) and data["train"].sum() < T   # no held-out week
    i = 7
    one = {k: v[i] for k, v in p.items()}
    mean = hb._predict(np, data, one)[:, data["train"]]
    z = (sims[i] - mean) / (one["sigma"] * data["ymean"])[:, None]
    assert abs(z.mean()) < 0.1 and z.std() == pytest.approx(1, abs=0.05)


@needs_pymc
def test_hb_halving_the_noise_moves_the_week_to_week_fact(hb_f):
    hb, _, data, p = hb_f
    full = _hb_block(hb, data, p)["reach"]["facts"]["week_to_week"]["simulated"][1]
    half = _hb_block(hb, data, {**p, "sigma": p["sigma"] / 2})["reach"]["facts"]["week_to_week"]["simulated"][1]
    assert half < 0.95 * full


@needs_pymc
def test_hb_without_its_baseline_fails(hb_f):
    hb, _, data, p = hb_f
    assert _hb_block(hb, data, {**p, "intercept": 0 * p["intercept"]})["result"] == "fail"


@needs_pymc
def test_the_hb_exporter_writes_the_sales_block(hb_f, tmp_path):
    hb, spec, data, p = hb_f
    rep = _hb_file(hb, data, spec, tmp_path)
    assert rep["gate"]["passed"] is True
    want, got = json.loads(json.dumps(_hb_block(hb, data, p))), rep["prior_predictive_trial"]
    assert got["result"] == want["result"]
    assert got["reach"]["facts"]["peak"]["observed"] == pytest.approx(want["reach"]["facts"]["peak"]["observed"])
    assert got["sense"]["below_zero"]["share"] == pytest.approx(want["sense"]["below_zero"]["share"])


def test_without_pymc_the_hb_block_says_so(hb_f_data, tmp_path, monkeypatch):
    hb, spec, data = hb_f_data

    def gone():
        raise hb.PyMCNotAvailable(extra="hb", what="PyMC isn't installed.", why="w", next_step="n")
    monkeypatch.setattr(hb, "check_pymc", gone)
    rep = _hb_file(hb, data, spec, tmp_path)
    assert rep["gate"]["passed"] is True
    trial = rep["prior_predictive_trial"]
    assert trial["result"] == "not assessed" and "PyMC isn't installed" in trial["reason"]


@pytest.fixture(scope="module")
def hb_f_data():
    from rapid_mmm import hb_export as hb
    spec = hb.parse_hb_config(json.loads((F / "configs" / "hb.json").read_text(encoding="utf-8")), F / "configs")
    return hb, spec, hb.prepare(spec, hb.read_panel(spec))


@needs_pmm
def test_pymc_marketings_simulated_sales_are_its_parts_plus_noise(tmp_path):
    """On a made-up panel: the simulated line less the model's own parts is
    its noise, in currency, region by region (a region or unit mix-up would
    show here); halving the noise moves the week-to-week fact."""
    import pandas as pd
    import pymc as pm
    from rapid_mmm import pymc_export as px
    rng = np.random.default_rng(5)
    rows = [{"date": d, "geo": g, "a_s": rng.gamma(2, 50) * k, "revenue": 1000 * k + rng.normal(0, 40)}
            for g, k in (("west", 1), ("east", 9)) for d in pd.date_range("2023-01-02", periods=60, freq="7D")]
    pd.DataFrame(rows).to_csv(tmp_path / "p.csv", index=False)
    cfg = {"csv_path": str(tmp_path / "p.csv"), "target_column": "revenue", "geo_column": "geo",
           "channel_columns": {"a_s": "a"}, "model_spec": {"l_max": 4, "geo_pooling": {"sd": 0.2}, "effect_prior": "roi"}}
    df, ch = px._read_frame(cfg)
    mmm = px.prior_model(df, cfg, ch)
    sims, observed, geos = px.simulate_sales(mmm, df, cfg, ch, 400, 0)
    assert geos == ["east", "west"] and sims.shape == (400, 2, 60)
    assert observed.mean(axis=1) == pytest.approx([9000, 1000], rel=0.05)
    with mmm.model:
        s = pm.sample_prior_predictive(draws=400, var_names=["y", "mu", "y_sigma"], random_seed=0)
    z = ((s.prior_predictive["y"] - s.prior["mu"]) / s.prior["y_sigma"]).values
    assert abs(z.mean()) < 0.05 and z.std() == pytest.approx(1, abs=0.05)
    # In currency, each region at its own size: the interquartile range of
    # simulated sales is about nine times wider in the region nine times bigger.
    iqr = [np.subtract(*np.quantile(sims[:, g], [0.75, 0.25])) for g in (0, 1)]
    assert iqr[0] / iqr[1] == pytest.approx(9, rel=0.35)
    scale = mmm.get_scales_as_xarray()["target_scale"].sel(geo=geos).values[None, :, None]
    y = s.prior_predictive["y"].isel(chain=0).transpose("draw", "geo", "date").values * scale
    mu = s.prior["mu"].isel(chain=0).transpose("draw", "geo", "date").values * scale
    w2w = [priors.sales_check(v, observed)["reach"]["facts"]["week_to_week"]["simulated"][1]
           for v in (y, mu + (y - mu) / 2)]
    assert w2w[1] < 0.95 * w2w[0]


@needs_pmm
def test_the_pymc_exporter_writes_the_sales_block(tmp_path, monkeypatch):
    from rapid_mmm import pymc_export as px
    monkeypatch.chdir(ROOT)                  # PyMC-Marketing resolves csv_path against the working folder
    cfg = json.loads((F / "configs" / "pymc.json").read_text(encoding="utf-8"))
    px.write_prior_check(cfg, tmp_path)
    px._record_trial(cfg, tmp_path)
    rep = json.loads((tmp_path / "prior_check.json").read_text(encoding="utf-8"))
    assert rep["gate"]["passed"] is True
    s = rep["prior_predictive_trial"]
    assert (s["draws"], s["seed"], s["weeks"], s["regions"]) == (1000, 0, 156, 12)
    assert s["result"] == "fail"                                   # as recorded in docs/DECISIONS.md
    assert s["sense"]["below_zero"]["share"] == pytest.approx(0.49, abs=0.03)


@needs_pmm
def test_a_simulation_that_breaks_never_stops_the_export(tmp_path, monkeypatch):
    from rapid_mmm import pymc_export as px
    monkeypatch.chdir(ROOT)

    def broken(*a, **k):
        raise RuntimeError("no graph")
    monkeypatch.setattr(px, "prior_model", broken)
    cfg = json.loads((F / "configs" / "pymc.json").read_text(encoding="utf-8"))
    px.write_prior_check(cfg, tmp_path)
    px._record_trial(cfg, tmp_path)
    rep = json.loads((tmp_path / "prior_check.json").read_text(encoding="utf-8"))
    assert rep["gate"]["passed"] is True
    trial = rep["prior_predictive_trial"]
    assert trial["result"] == "not assessed" and "no graph" in trial["reason"]
