"""`rapid-mmm init` lists its four engines in models.json before any is
fitted (issue 146). Those fitted are read, and the others are named, each
with the fit command init printed. Anything else missing still stops."""

import json
import os
import shutil
import sys

import pytest

from rapid_mmm import commands, dashboard, errors, server
from rapid_mmm.cli import doctor, init
from rapid_mmm.models import BUSINESS_C_DIR, ModelSet, fitted, read_models_json

ROLES = {"date": "date", "outcome": "revenue", "geo": "geo", "controls": ["promo"], "population": None,
         "channels": ["tv_spend", "search_spend", "social_spend"]}
CANT = "  (can't run on this computer: rapid-mmm doctor says why)"


@pytest.fixture(autouse=True)
def _this_computer(monkeypatch):
    """No models of the reader's own, and a computer that runs all but Meridian."""
    for name in ("MMM_DATA_DIR", "MMM_MODELS", "MMM_EXPERIMENTS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(errors, "engines_this_python_cant_run", lambda: {"meridian": "why"})
    monkeypatch.setattr("rapid_mmm.models.engines_this_python_cant_run", lambda: {"meridian": "why"})


@pytest.fixture
def folder(tmp_path):
    """What init leaves for business C's file, with hb and PyMC-Marketing
    fitted since: their committed exports, where init's commands write."""
    out = tmp_path / "my models"
    init.create(BUSINESS_C_DIR / "weekly.csv", ROLES, out)
    for engine, export in (("pymc", "pymc_before"), ("hb", "hb_before")):
        shutil.copytree(BUSINESS_C_DIR / export, out / engine)
    return out


def printed(out, outcome="") -> dict[str, str]:
    """Each engine's fit command, as init ends with it."""
    lines = (line.strip().removesuffix(CANT) for line in init.fit_lines(out, outcome))
    return dict(line.split(": ", 1) for line in lines)


def run(capsys, monkeypatch, command, *argv) -> tuple[int, str]:
    monkeypatch.setattr(sys, "argv", ["rapid-mmm", *map(str, argv)])
    try:
        code = getattr(commands, command)() or 0
    except SystemExit as e:
        code = e.code or 0
    got = capsys.readouterr()
    return code, got.out + got.err


def test_the_fitted_engines_load_and_the_others_come_with_inits_own_command(folder):
    models = ModelSet.from_env({"MMM_DATA_DIR": str(folder)})
    assert models.names == ["pymc", "hb"] and models.default == "pymc"
    assert models.unfitted == {e: printed(folder)[e] for e in ("meridian", "robyn")}
    assert f'--out "{folder.resolve() / "robyn"}"' in models.unfitted["robyn"]
    by_file = ModelSet.from_env({"MMM_MODELS": str(folder / "models.json")})
    assert (by_file.names, by_file.unfitted) == (models.names, models.unfitted)


@pytest.mark.parametrize("answer, column, given", [
    ("non-revenue", "revenue", "kpi"), ("revenue", "revenue", ""), (None, "orders", ""), ("revenue", "orders", "revenue"),
    # Before 0.12.4 init wrote revenue for this name by itself, so its config doesn't say that somebody chose it.
    ("revenue", "sign_ups", "")])
def test_the_command_names_the_outcome_as_init_does(tmp_path, answer, column, given):
    """Only when the fit would read something else from the column's name."""
    data, out = tmp_path / "weekly.csv", tmp_path / "models"
    head, rest = (BUSINESS_C_DIR / "weekly.csv").read_text(encoding="utf-8").split("\n", 1)
    data.write_text(f"{head.replace('revenue', column)}\n{rest}", encoding="utf-8")
    init.create(data, {**ROLES, "outcome": column}, out, kpi_type=answer)
    shutil.copytree(BUSINESS_C_DIR / "hb_before", out / "hb")
    left = ModelSet.from_env({"MMM_DATA_DIR": str(out)}).unfitted
    assert left == {e: c for e, c in printed(out, given).items() if e != "hb"}
    assert left["robyn"].partition(" --outcome ")[2] == given and "--outcome" not in left["meridian"]


@pytest.mark.parametrize("damage", ["", "[]", "{", '{"kpi_type": 3}'])
def test_a_meridian_config_that_cant_be_read_only_costs_the_outcome(folder, damage):
    (folder / "configs" / "meridian.json").write_text(damage, encoding="utf-8")
    assert "--outcome" not in ModelSet.from_env({"MMM_DATA_DIR": str(folder)}).unfitted["robyn"]


def test_health_answers_and_names_the_rest(capsys, monkeypatch, folder):
    code, out = run(capsys, monkeypatch, "rapid_mmm", "health", "--models", folder)
    assert code == 0, out
    lines = out.splitlines()
    assert [line.split(":")[0] for line in lines if line.startswith(("pymc: ", "hb: "))] == ["pymc", "hb"]
    assert f"Left out: robyn, not fitted yet. To fit it: {printed(folder)['robyn']}" in lines
    assert f"Left out: meridian, not fitted yet. To fit it: {printed(folder)['meridian']}{CANT}" in lines
    code, out = run(capsys, monkeypatch, "rapid_mmm", "health", "hb", "--models", folder)
    assert code == 0 and "Left out" not in out                     # one model was asked for
    code, out = run(capsys, monkeypatch, "rapid_mmm", "health", "robyn", "--models", folder)
    assert code == 1 and "What happened: 'robyn' isn't fitted yet, so it has no results." in out
    assert printed(folder)["robyn"] in out and "(pymc, hb)" in out


@pytest.mark.parametrize("command, before", [("rapid_mmm", ["dashboard"]), ("dashboard", [])])
def test_the_dashboard_is_built_and_only_the_terminal_names_the_rest(capsys, monkeypatch, folder, tmp_path, command,
                                                                     before):
    site = tmp_path / "site"
    code, out = run(capsys, monkeypatch, command, *before, "--models", folder, "--out", site)
    assert code == 0, out
    assert f"Left out: robyn, not fitted yet. To fit it: {printed(folder)['robyn']}" in out.splitlines()
    page = (site / "index.html").read_text(encoding="utf-8")
    # A page may be sent to anyone: no command, and no folder from this computer.
    assert "rapid-mmm-fit" not in page and "my models" not in page and "not fitted yet" not in page


def test_each_dataset_of_a_page_is_looked_at(folder):
    robyn = f"robyn, not fitted yet. To fit it: {printed(folder)['robyn']}"
    assert robyn in dashboard.left_off([str(BUSINESS_C_DIR), str(folder), str(folder)])
    assert len(dashboard.left_off([str(folder), str(folder)])) == 2
    assert dashboard.left_off([None, str(BUSINESS_C_DIR), f"hb={folder / 'hb'}"]) == []


def test_the_server_answers_and_lists_the_rest(monkeypatch, folder):
    monkeypatch.setenv("MMM_DATA_DIR", str(folder))
    listed = server.list_models()
    assert [m["model"] for m in listed] == ["pymc", "hb"]
    assert listed[0]["not_fitted"] == {e: printed(folder)[e] for e in ("meridian", "robyn")}
    assert "not_fitted" not in listed[1]
    assert server.get_model_health()["model"] == "pymc"
    with pytest.raises(ValueError, match="'robyn' isn't fitted yet"):
        server.get_channel_roi("tv", model="robyn")
    monkeypatch.setenv("MMM_DATA_DIR", str(BUSINESS_C_DIR))
    server.get_models.cache_clear()
    assert "not_fitted" not in server.list_models()[0]


def test_doctor_counts_what_loads_and_notes_the_rest(monkeypatch, folder):
    monkeypatch.setenv("MMM_DATA_DIR", str(folder))
    found = doctor._models()
    assert found["names"] == ["pymc", "hb"] and "problem" not in found
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: {"rscript": None, "fix": "install R"})
    monkeypatch.setattr(doctor, "_import_error", lambda module, timeout: None)
    text, fixes = doctor.render(doctor.gather(lambda line: None))
    assert "2 models load: pymc, hb" in text and "robyn: not fitted yet" in text
    assert f"to fit it: {printed(folder)['robyn']}" in text
    assert not any("fitted" in fix or "models" in fix for fix in fixes)


def test_with_nothing_fitted_it_stops_and_says_what_to_run(tmp_path):
    out = tmp_path / "models"
    init.create(BUSINESS_C_DIR / "weekly.csv", ROLES, out)
    with pytest.raises(errors.UserFileNotFoundError) as e:
        ModelSet.from_env({"MMM_DATA_DIR": str(out)})
    assert e.value.what == "none of the models listed in models.json is fitted yet: meridian, pymc, robyn, hb."
    assert e.value.next_step == f"fit at least one of them. For pymc: {printed(out)['pymc']}"   # Meridian can't run here


@pytest.mark.parametrize("listed, said", [
    ({"hb": "hb", "old": "old_fit"}, "model 'old': its folder"),                        # no config of that name
    ({"hb": "hb", "old": "configs"}, "model 'old': .* has no model_info.json"),
    ({"hb": "hb", "robyn": "half"}, "model 'robyn': .* has no channel_summary.csv")])   # part of an export
def test_anything_else_missing_stops_as_before(folder, listed, said):
    (folder / "half").mkdir()
    shutil.copy(BUSINESS_C_DIR / "robyn_before" / "model_info.json", folder / "half")
    (folder / "models.json").write_text(json.dumps(listed), encoding="utf-8")
    with pytest.raises(errors.UserFileNotFoundError, match=said) as e:
        ModelSet.from_env({"MMM_DATA_DIR": str(folder)})
    assert "re-export the model" in e.value.next_step


def test_models_named_one_by_one_are_expected_to_be_there(folder):
    """MMM_MODELS=name=folder pairs, or --models: no models.json, so no configs beside it."""
    with pytest.raises(errors.UserFileNotFoundError, match="model 'robyn'"):
        ModelSet.from_env({"MMM_MODELS": f"hb={folder / 'hb'},robyn={folder / 'robyn'}"})


def test_a_config_under_a_name_of_its_own_counts_too(folder):
    """Two hb fits side by side: rapid-mmm can't tell which engine the second is for."""
    shutil.copy(folder / "configs" / "hb.json", folder / "configs" / "hb_no_tests.json")
    listed = json.loads((folder / "models.json").read_text(encoding="utf-8"))
    (folder / "models.json").write_text(json.dumps({**listed, "hb_no_tests": "second"}), encoding="utf-8")
    left = ModelSet.from_env({"MMM_DATA_DIR": str(folder)}).unfitted
    assert left["hb_no_tests"] == (f'its engine\'s fit command, with --config '
                                   f'"{folder.resolve() / "configs" / "hb_no_tests.json"}" '
                                   f'--out "{folder.resolve() / "second"}"')


# ---------------------------------------------------------------- what the setup wizard's last screen asks

def test_an_engine_is_to_be_fitted_again_once_its_setup_is_written_again(folder):
    """An export older than its config was made with an earlier setup."""
    config = folder / "configs" / "hb.json"
    written = config.stat().st_mtime_ns
    for engine, when in (("pymc", written + 10**9), ("hb", written)):
        os.utime(folder / engine / "model_info.json", ns=(when, when))
    os.utime(folder / "configs" / "pymc.json", ns=(written, written))
    assert init.to_fit(folder) == ["meridian", "robyn"]
    os.utime(config, ns=(written + 10**9, written + 10**9))
    assert init.to_fit(folder) == ["meridian", "robyn", "hb"]
    config.unlink()                                    # an engine without a config has no command
    assert init.to_fit(folder) == ["meridian", "robyn"]


def test_a_fit_that_cant_be_read_counts_as_one(folder):
    """Loading it says why. Left out, nobody would hear of it."""
    listed = read_models_json(folder / "models.json")
    assert fitted(listed) == ["pymc", "hb"]
    for text in ("{", '{"kind": "something else"}'):
        (folder / "robyn").mkdir(exist_ok=True)
        (folder / "robyn" / "model_info.json").write_text(text, encoding="utf-8")
        assert fitted(listed) == ["pymc", "robyn", "hb"]
    (folder / "hb" / "model_info.json").write_text('{"kind": "benchmark"}', encoding="utf-8")
    assert fitted(listed) == ["pymc", "robyn"]


def test_the_roles_can_be_read_back(folder):
    assert init.roles_kept(folder) == ROLES | {"channels": init.parse_channels(ROLES["channels"])}
    for text in ("", "{", "[]", '{"channel_columns": {}}',
                 '{"channel_columns": ["tv"], "date_column": "a", "target_column": "b"}'):
        init.hb_config(folder).write_text(text, encoding="utf-8")
        assert init.roles_kept(folder) is None
    assert init.roles_kept(folder / "nowhere") is None
