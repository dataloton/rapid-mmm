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
    expected = {"duplicate_dates": "repeated geo-week", "missing_weeks": "4 weeks missing from every region (",
                "short_history": "12 weeks of history"}[name]
    assert expected in text


@pytest.mark.parametrize("problem", ["short", "burst"])
def test_a_report_on_models_fitted_past_the_problem_is_built(tmp_path, problem):
    """--skip-check promises that the report shows the reason. With the weekly
    data in the run file, the report refused to build."""
    import pandas as pd

    from rapid_mmm import data_check
    from rapid_mmm.report import build_report

    df = pd.read_csv(C / "weekly.csv")
    if problem == "short":
        df = df[df["date"].isin(sorted(df["date"].unique())[-40:])].reset_index(drop=True)
    else:
        df.loc[5, "tv_spend"] = 9e9
    csv = tmp_path / "weekly.csv"
    df.to_csv(csv, index=False, lineterminator="\n")
    folder = tmp_path / "run"
    folder.mkdir()
    run = a_run(folder, csv, {k: csv for k in MODELS})
    config = {**json.loads((folder / "pymc_before.json").read_text(encoding="utf-8")), "csv_path": str(csv)}
    (folder / "pymc_before.json").write_text(json.dumps(config), encoding="utf-8")
    record = data_check.before_fit(folder / "pymc_before.json", config, extra="pymc", command="a fit", skip="a new brand")
    data_check.stamp(folder / "pymc_before", record)
    with pytest.raises(UserValueError, match="fails the data check"):        # one model says nothing about it
        rdata.load(run)
    data_check.stamp(folder / "robyn_before", record)
    (a17,) = [s for s in build_report(run).slides if s.kicker.startswith("A17")]
    said = [n for n in a17.footnotes if 'Reason given: "a new brand"' in n]
    assert len(said) == 2 and all(("40 weeks" if problem == "short" else "TV spend in G06, where") in n for n in said)
    df.loc[7, "revenue"] = 0.0                              # another problem still stops it
    df.to_csv(csv, index=False, lineterminator="\n")
    folder = tmp_path / "zero"
    folder.mkdir()
    run = a_run(folder, csv, {k: csv for k in MODELS})
    for k in MODELS:
        data_check.stamp(folder / k, record)
    with pytest.raises(UserValueError, match="revenue of zero in 1 row"):
        rdata.load(run)


def stops(past=(), channels=None, creatives=None, **changed) -> str:
    """What stops the report on two regions of 120 weeks, "" when nothing
    does. ``past``: the problems each model was fitted past. ``creatives``:
    the config's ``creatives.spend_columns``. ``changed``: a column's values
    by week, in region A or, as ``tv__B``, in region B."""
    import pandas as pd
    parts = []
    for g in ("A", "B"):
        d = pd.DataFrame({"date": pd.date_range("2023-01-02", periods=120, freq="7D"), "geo": g, "revenue": 500_000.0,
                          "tv": 1000.0, "ooh": 1000.0, "tv_test": 10.0, "temp": 5.0})
        for key, weeks in changed.items():
            column, _, there = key.partition("__")
            if (there or "A") == g:
                d.loc[list(weeks), column] = list(weeks.values())
        parts.append(d)
    weekly = pd.concat(parts, ignore_index=True)
    before = weekly.copy()
    config = {"date_column": "date", "geo_column": "geo", "target_column": "revenue", "control_columns": ["temp"],
              "channel_columns": channels or {"tv": "tv", "ooh": "ooh"},
              **({"creatives": {"spend_columns": creatives}} if creatives else {})}
    try:
        rdata.check_weekly_data("weekly.csv", weekly, config, skipped=[p and {"reason": "x", "problems": p} for p in past])
        said = ""
    except UserValueError as e:
        said = e.what
    pd.testing.assert_frame_equal(weekly, before)           # the report goes on with the file's own figures
    return said


def spike(*series) -> dict:
    return {"code": "spend_spike", "channels": [c for c, _ in series], "series": [list(s) for s in series]}


def test_the_report_goes_past_only_what_every_model_was_fitted_past():
    tv, both, burst = [spike(("tv", "A"))], [spike(("tv", "A"), ("ooh", "B"))], {30: 9e6}
    assert stops([tv, tv], tv=burst) == stops([both, both], tv=burst, ooh__B=burst) == stops([both, both], tv=burst) == ""
    assert "The tv column has 9,000,000" in stops([], tv=burst)                     # no model says anything about it
    assert "The tv column has 9,000,000" in stops([tv, None], tv=burst)
    assert "geo 'B'" in stops([tv, tv], tv=burst, ooh__B=burst)                     # another channel
    assert "geo 'B'" in stops([tv, tv], tv=burst, tv__B=burst)                      # another region
    assert "geo 'B'" in stops([tv, [spike(("ooh", "B"))]], tv=burst, ooh__B=burst)  # each past one of the two
    zero = [{"code": "zero_outcome", "outcome": "revenue", "rows": 1}]
    assert stops([zero, zero], revenue={3: 0.0}) == ""
    assert "empty values in Temp" in stops([zero, zero], revenue={3: 0.0}, temp={5: float("nan")})
    assert "negative spend in Tv" in stops([zero, zero], revenue={3: 0.0}, tv={5: -1.0}).replace("TV", "Tv")
    assert "negative revenue in 1 row" in stops([zero, zero], revenue={3: 0.0, 5: -1.0})
    assert "revenue of zero" in stops([zero, [{**zero[0], "outcome": "orders"}]], revenue={3: 0.0})
    never, off = [{"code": "no_spend", "channels": ["tv"]}], dict.fromkeys(range(120), 0.0)
    assert stops([never, never], tv=off, tv__B=off) == ""
    assert "never spend" in stops([never, never], tv=off, tv__B=off, ooh=off, ooh__B=off)


@pytest.mark.parametrize("total", ["television", "tv"])     # a channel can have the name of one of its columns
def test_the_report_reads_a_channels_columns_together_as_the_data_check_does(total):
    channels = {"tv": total, "tv_test": total}
    assert stops(channels=channels, tv_test={30: 40_000.0}) == ""       # over its own other weeks (1,190), a third of the channel's
    off = dict.fromkeys(range(120), 0.0)
    assert stops(channels=channels, tv_test=off, tv_test__B=off) == ""  # an unused column in a channel that did spend
    assert "never spends" in stops(channels=channels, tv_test=off, tv_test__B=off, tv=off, tv__B=off)
    assert (f"The {total} channel's spend adds up to 5,146,330 (5,145,330 of it in tv_test) in geo 'A' on 2023-07-31 (row 32), "
            "more than all its other weeks there put together.") in stops(channels=channels, tv_test={30: 5_145_330.0})


def test_the_report_checks_creative_columns_too():      # 0.12.3 left them out
    run = {"channels": {"ooh": "ooh"}, "creatives": {"tv": ["television", "A"], "tv_test": ["television", "B"]}}
    off = dict.fromkeys(range(120), 0.0)
    assert stops(**run) == stops(**run, tv_test=off, tv_test__B=off) == ""      # one of the two never ran
    assert "never spends" in stops(**run, tv_test=off, tv_test__B=off, tv=off, tv__B=off)
    assert "geo 'A' on 2023-07-31 (row 32)" in stops(**run, tv_test={30: 5_145_330.0})


@pytest.mark.parametrize("total", ["television", "tv"])
def test_the_report_stops_on_a_negative_figure_that_the_channels_total_hides(total):
    two, name = {"tv": total, "tv_test": total}, {"television": "Television", "tv": "TV"}[total]
    assert f"negative spend in {name} (1 row in column tv_test)." in stops(channels=two, tv_test={5: -1.0})     # 1,000 - 1 is above zero
    assert f"negative spend in {name} (1 row in column tv)." in stops(channels=two, tv={5: -1.0})               # 10 - 1 too
    assert (f"negative spend in {name} (2 rows in column tv, 2 in column tv_test)."
            in stops(channels=two, tv={5: -1.0, 9: -1.0}, tv_test={5: -1.0}, tv_test__B={7: -1.0}))             # one row has both
    creatives = {"tv": [total, "A"], "tv_test": [total, "B"]}
    assert f"negative spend in {name} (1 row in column tv_test)." in stops(channels={"ooh": "ooh"}, creatives=creatives, tv_test__B={5: -1.0})
    zero = [{"code": "zero_outcome", "outcome": "revenue", "rows": 1}]
    assert "negative spend" in stops([zero, zero], channels=two, revenue={3: 0.0}, tv_test={5: -1.0})           # no reason gets past it
    assert "negative spend in OOH (1 row)." in stops(channels={**two, "ooh": "ooh"}, ooh={5: -1.0})             # a channel with one column
    assert (f"Bad values: negative spend in {name} (1 row in column tv_test), OOH (2 rows); negative revenue in 1 row."
            in stops(channels={**two, "ooh": "ooh"}, tv_test={5: -1.0}, ooh={5: -1.0, 6: -1.0}, revenue={9: -1.0}))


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
