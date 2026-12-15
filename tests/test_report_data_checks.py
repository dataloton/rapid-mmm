"""The report runs the data check and the same-data check (v0.12).

On business C's weekly data with duplicate dates or missing weeks, the
report's figures shifted without a word (spend 634k against 630k, "revenue
fell 1%" against "flat", "52 weeks" over 54 calendar weeks), and it kept
the model cross-check where compare_models refuses. It now refuses, saying
what is wrong, when:

- its weekly data isn't the data the models were fitted on;
- the models were fitted on different data (as compare_models and grading);
- the weekly data fail a blocking data check (as diagnose_data).
"""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.export_common import data_fingerprint  # noqa: E402
from rapid_mmm.report import data as rdata  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
C = ROOT / "data" / "business_c"
BLOCKING = ("duplicate_dates", "missing_weeks", "short_history")
MODELS = {"pymc_before": "pymc", "robyn_before": "robyn"}


@pytest.fixture(scope="module")
def messy(tmp_path_factory) -> Path:
    spec = importlib.util.spec_from_file_location("make_messy_data", ROOT / "scripts" / "make_messy_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = tmp_path_factory.mktemp("messy")
    module.make(out)
    return out


def a_run(folder: Path, weekly: Path, fitted_on: dict[str, Path]) -> Path:
    """A run file in ``folder`` with copies of business C's exports, each
    recorded as fitted on the file ``fitted_on`` gives it."""
    for key, csv in fitted_on.items():
        shutil.copytree(C / key, folder / key)
        info = json.loads((folder / key / "model_info.json").read_text(encoding="utf-8"))
        info["data_fingerprint"] = data_fingerprint(csv)
        (folder / key / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    shutil.copy2(weekly, folder / "weekly.csv")
    shutil.copy2(C / "configs" / "pymc_before.json", folder / "pymc_before.json")
    run = {"client": "Business C", "margin": 0.4,
           "models": {k: {"export": k, "engine": MODELS[k]} for k in fitted_on},
           "weekly_data": "weekly.csv", "config": "pymc_before.json"}
    (folder / "report.json").write_text(json.dumps(run), encoding="utf-8")
    return folder / "report.json"


def three_parts(e: UserValueError) -> str:
    """Every refusal says what happened, why, and what to do (errors.py):
    three labelled lines, each with a sentence that ends in a full stop."""
    lines = e.value.message.split("\n")
    labels = ("What happened: ", "Why: ", "What to do: ")
    assert [line.split(": ", 1)[0] + ": " for line in lines] == list(labels), lines
    for line, label in zip(lines, labels):
        text = line[len(label):]
        assert len(text) > 20 and text.endswith("."), line
    return e.value.message


def test_the_fixture_loads_on_clean_data(tmp_path):
    clean = C / "weekly.csv"
    inp = rdata.load(a_run(tmp_path, clean, {k: clean for k in MODELS}))
    assert sorted(inp.models) == sorted(MODELS)


@pytest.mark.parametrize("name", ("duplicate_dates", "missing_weeks"))
def test_weekly_data_other_than_the_models_data_is_refused(messy, name):
    with pytest.raises(UserValueError) as e:
        rdata.load(C / "report_2026-12-14.json", overrides={"weekly_data": str(messy / f"{name}.csv")})
    assert "isn't the data the models were fitted on" in three_parts(e)
    assert f"{name}.csv" in e.value.message and "weekly.csv" in e.value.message


@pytest.mark.parametrize("name", BLOCKING)
def test_weekly_data_the_data_check_blocks_are_refused_with_the_findings(messy, tmp_path, name):
    csv = messy / f"{name}.csv"
    with pytest.raises(UserValueError) as e:
        rdata.load(a_run(tmp_path, csv, {k: csv for k in MODELS}))
    text = three_parts(e)
    assert "fails the data check" in text
    expected = {"duplicate_dates": "repeated geo-week", "missing_weeks": "Dates are not weekly",
                "short_history": "12 weeks of history"}[name]
    assert expected in text


def test_models_fitted_on_different_data_are_refused(messy, tmp_path):
    clean = C / "weekly.csv"
    with pytest.raises(UserValueError) as e:
        rdata.load(a_run(tmp_path, clean, {"pymc_before": clean, "robyn_before": messy / "unsorted_dates.csv"}))
    assert "fitted on different data" in three_parts(e)
    assert "unsorted_dates.csv" in e.value.message


def test_weekly_data_a_derived_model_read_is_its_data(tmp_path, monkeypatch):
    """A model fitted on a checked derivation counts as fitted on its source
    for the same-data check, but the file it read is its data too."""
    from rapid_mmm import compare

    clean = C / "weekly.csv"
    source = {"file": "source.csv", "sha256": "0" * 64}
    monkeypatch.setattr(compare, "same_data_fingerprint",
                        lambda r: source if r.engine and "pymc" in r.engine.lower() else r.data_fingerprint)
    monkeypatch.setattr(compare, "data_files", lambda pooled: None)
    assert rdata.load(a_run(tmp_path, clean, {k: clean for k in MODELS})).models


def test_weekly_data_without_the_configs_columns_is_refused(tmp_path):
    import pandas as pd

    cfg = json.loads((C / "configs" / "pymc_before.json").read_text(encoding="utf-8"))
    csv = tmp_path / "renamed.csv"
    pd.read_csv(C / "weekly.csv").rename(columns={cfg["target_column"]: "sales"}).to_csv(
        csv, index=False, lineterminator="\n")
    folder = tmp_path / "run"
    folder.mkdir()
    with pytest.raises(UserValueError) as e:
        rdata.load(a_run(folder, csv, {k: csv for k in MODELS}))
    assert f"has no '{cfg['target_column']}' column" in three_parts(e)


D_RUN = ROOT / "data" / "business_d" / "report.json"
D_11C = {"meridian_plan_11c": {"export": "meridian_plan_11c", "engine": "meridian"}}


def test_a_run_of_a_preprocessed_fit_is_told_to_pass_the_preprocessed_file():
    """Business D's Meridian 11C read a checked preprocessing of D's weekly
    file. Alone in a run naming that file, the report refuses (it can't yet
    take figures from the file an input was prepared from: 0.12.1), and the
    refusal names the preprocessed file to pass instead. Passing it, with the
    config that describes it, builds."""
    with pytest.raises(UserValueError) as e:
        rdata.load(D_RUN, overrides={"models": D_11C, "grades": None})
    text = three_parts(e)
    assert ("What to do: pass the preprocessed weekly file the models were fitted on (meridian_weekly.csv) "
            "as weekly_data in the run file, with the config that describes it.") in text
    assert "meridian_plan_11c read a preprocessed version of weekly.csv" in text
    inp = rdata.load(D_RUN, overrides={"models": D_11C, "grades": None, "weekly_data": "meridian_weekly.csv",
                                       "config": "configs/meridian_plan_11c.json"})
    assert list(inp.models) == ["meridian_plan_11c"]


@pytest.mark.parametrize("run", ("data/business_c/report_2026-12-14.json", "data/business_d/report.json",
                                 "data/business_e/report.json", "data/report.json"))
def test_the_committed_runs_pass_both_checks(run):
    assert rdata.load(ROOT / run).models
