"""A region coded NA is a region, for every reader (issue 109).

pandas reads NA, N/A, null and None as empty cells. PyMC-Marketing's data
then went through xarray, which gives an empty region the last region's
place: NA's rows replaced that region's, and two regions were wrong.
"""

import csv
import io
import json
import re
import shutil
import sys
import types
from pathlib import Path

import pytest

pd = pytest.importorskip("pandas")

from rapid_mmm import arima_benchmark, geo_data, hb_export, placebo_did, regions  # noqa: E402
from rapid_mmm import meridian_export as mx  # noqa: E402
from rapid_mmm import pymc_export as px  # noqa: E402
from rapid_mmm import robyn_export as rx  # noqa: E402
from rapid_mmm.diagnose import checks, diagnose  # noqa: E402
from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.export_common import data_fingerprint, spend_range_fields  # noqa: E402
from rapid_mmm.health_rules import apply_standard  # noqa: E402
from rapid_mmm.methods import common  # noqa: E402
from rapid_mmm.results import MMMResults  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REGIONS = ["NA", "g02", "g03", "g04", "g05"]
SPEND = {"tv_spend": "tv", "search_spend": "search", "social_spend": "social"}


def weekly(path, first="NA", blank_row=None):
    """Five of business C's regions, the first one renamed."""
    with open(DATA / "business_c" / "weekly.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["geo"] in {"g01", *REGIONS[1:]}]
    for r in rows:
        r["geo"] = first if r["geo"] == "g01" else r["geo"]
    if blank_row is not None:
        rows[blank_row]["geo"] = " "
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return rows


def totals(rows, column="revenue"):
    out = {}
    for r in rows:
        out[r["geo"]] = out.get(r["geo"], 0.0) + float(r[column])
    return out


def config(path, **changes):
    return {"csv_path": str(path), "date_column": "date", "target_column": "revenue", "geo_column": "geo",
            "channel_columns": SPEND, "control_columns": ["promo"],
            "model_spec": {"adstock": "geometric", "l_max": 4, "saturation": "logistic"}, **changes}


# --------------------------------------------- what each reader makes of it

def _by_frame(frame, region="geo", value="revenue"):
    return frame.groupby(region)[value].sum().to_dict()


def read_check(path):
    cfg = path.parent / "check.json"
    cfg.write_text(json.dumps(config(path)), encoding="utf-8")
    return _by_frame(checks.load(cfg).df)


def read_pymc(path):
    return _by_frame(px._read_frame(config(path))[0])


def read_hb(path):
    p = hb_export.read_panel({"csv_path": str(path), "date_column": "date", "target_column": "revenue",
                              "geo_column": "geo", "controls": ["promo"], "columns": list(SPEND)})
    return {g: sum(y) for g, y in zip(p["geos"], p["y"])}


def read_geo_panel(path):
    p = geo_data.GeoPanel.load(path, spend_columns={"tv": "tv_spend"})
    return {g: sum(v) for g, v in p.outcome.items()}


SPEC = {"date_column": "date", "geo_column": "geo", "outcome_column": "revenue"}


def read_placebo(path):
    return {g: sum(v) for g, v in placebo_did.load({**SPEC, "csv": str(path)})[1].items()}


def read_methods(path, first=None):
    if first is None:           # the renamed region, as the file spells it
        first = path.read_text(encoding="utf-8").splitlines()[1].split(",")[1]
    frame, _, _ = common.panel({**SPEC, "csv": str(path), "start_date": "2026-04-06", "end_date": "2026-06-22",
                                "pre_weeks": 104, "groups": {"treatment": ["g02"],
                                                             "control": [first, "g03", "g04", "g05"]}})
    return _by_frame(frame, value="level")


def read_meridian(path, geo="geo"):
    """What Meridian's own table loader is handed: a stand-in keeps it and
    answers with its regions."""
    seen = {}

    class Loaded(Exception):
        pass

    def frame_loader(df, coord_to_columns, kpi_type, **mappings):
        seen["df"] = df
        return types.SimpleNamespace(load=lambda: (_ for _ in ()).throw(Loaded()))
    load = types.SimpleNamespace(DataFrameDataLoader=frame_loader, CoordToColumns=lambda **k: k)
    with pytest.MonkeyPatch.context() as mp:
        for name, module in {"meridian": {}, "meridian.data": {"load": load},
                             "meridian.model": {"model": None, "spec": None}}.items():
            mp.setitem(sys.modules, name, types.SimpleNamespace(**module))
        mp.setattr(mx, "require_extra", lambda *a: None)
        coords = {"time": "date", "kpi": "revenue", "controls": ["promo"], **({"geo": geo} if geo else {})}
        with pytest.raises(Loaded):
            mx.build_model({"csv_path": str(path), "coord_to_columns": coords})
    return _by_frame(seen["df"])


READERS = {"data check": read_check, "PyMC-Marketing": read_pymc, "hb": read_hb, "design tool": read_geo_panel,
           "placebo readout": read_placebo, "PyFixest and CausalPy": read_methods, "Meridian": read_meridian,
           "Meridian, no region column named": lambda p: read_meridian(p, geo=None)}


@pytest.fixture(autouse=True)
def pandas_only(monkeypatch):
    monkeypatch.setattr(px, "require_extra", lambda *a: None)     # reading the file needs only pandas


@pytest.mark.parametrize("reader", READERS)
@pytest.mark.parametrize("name", ["NA", "null"])
def test_every_reader_sees_the_same_regions(tmp_path, reader, name):
    rows = weekly(tmp_path / "weekly.csv", name)
    assert READERS[reader](tmp_path / "weekly.csv") == pytest.approx(totals(rows), rel=1e-12)


ONE_REGION_NEEDED = {**READERS, "Robyn": lambda p: rx.read_national(config(p)),
                     "ARIMA benchmark": lambda p: arima_benchmark.read_series(config(p))}


@pytest.mark.parametrize("reader", ONE_REGION_NEEDED)
def test_an_empty_region_is_refused_with_its_row(tmp_path, reader):
    weekly(tmp_path / "weekly.csv", blank_row=5)
    with pytest.raises(UserValueError, match=r"the geo column has an empty region \(row 7, counting the header"):
        ONE_REGION_NEEDED[reader](tmp_path / "weekly.csv")


def test_only_the_region_column_is_read_differently():
    text = "geo,date,tv,flag\n01,2026-01-05,NA,True\nNone,2026-01-05,,False\nb ,2026-01-05,1.5,\n"
    got = regions.read_frame(io.StringIO(text), "geo", parse_dates=["date"])
    assert got["geo"].tolist() == ["01", "None", "b "]
    pd.testing.assert_frame_equal(got.drop(columns="geo"),
                                  pd.read_csv(io.StringIO(text), parse_dates=["date"]).drop(columns="geo"))
    # A media buy that belongs to no region, in the report's media detail.
    buys = "geo,spend\nNA,1\n,2\n"
    assert regions.read_frame(io.StringIO(buys), "geo", allow_empty=True)["geo"].tolist() == ["NA", ""]
    # A national file: nothing to keep, with or without the column named.
    assert regions.read_frame(io.StringIO("date,tv\n2026-01-05,NA\n"), None)["tv"].isna().all()
    assert list(regions.read_frame(io.StringIO("date,tv\n2026-01-05,1\n"), "geo")) == ["date", "tv"]


def test_the_list_of_names_is_pandas_own():
    from pandas._libs.parsers import STR_NA_VALUES
    assert regions.READ_AS_EMPTY == set(STR_NA_VALUES) - {""}


def test_no_other_module_reads_a_csv_with_pandas():
    """A new reader goes through regions.read_frame, or it blanks NA again."""
    calls = {p.relative_to(ROOT / "src").as_posix() for p in (ROOT / "src").rglob("*.py")
             if re.search(r"(?<!`)\b(pd|pandas)\.read_(csv|table)\(", p.read_text(encoding="utf-8"))
             or "CsvDataLoader(" in p.read_text(encoding="utf-8")}
    assert calls == {"rapid_mmm/regions.py"}


# ------------------------------------------------------------------- Robyn

def test_robyn_sums_the_region_and_r_never_reads_one(tmp_path, monkeypatch):
    """R's read.csv takes NA as missing too, but the file it reads is already
    national: dates and numbers, no region column."""
    rows = weekly(tmp_path / "weekly.csv")
    monkeypatch.setattr(rx, "run_robyn", lambda job, rscript: {"job": job})
    raw, job, _ = rx.fit(config(tmp_path / "weekly.csv"), tmp_path / "robyn")
    with open(job["data_csv"], newline="", encoding="utf-8") as f:
        sent = list(csv.DictReader(f))
    assert list(sent[0]) == ["date", "revenue", *SPEND, "promo"]
    for column in ("revenue", *SPEND):
        assert sum(float(r[column]) for r in sent) == pytest.approx(sum(totals(rows, column).values()), rel=1e-9)
    # That is the only data file the R script opens.
    script = (ROOT / "src" / "rapid_mmm" / "robyn" / "rapid_mmm_robyn.R").read_text(encoding="utf-8")
    assert re.findall(r"read\.csv\(([^,]+),", script) == ["job$data_csv"]
    assert not re.search(r"\b(fread|read_csv|read\.table|read\.delim)\(", script)


# ---------------------------------------------------- the fitted model's own

def test_a_real_pymc_marketing_model_holds_every_region(tmp_path):
    """The library's own model, built and not sampled. Read the old way, the
    last region holds NA's revenue."""
    pytest.importorskip("pymc_marketing")
    path = tmp_path / "weekly.csv"
    want = totals(weekly(path))
    cfg = config(path)

    def built(frame):
        mmm = px._build(cfg, list(SPEND.values()), frame)
        mmm.build_model(frame.drop(columns=["revenue"]), frame["revenue"])
        target = mmm.xarray_dataset["_target"].sum("date")
        return mmm, {str(g): float(target.sel(geo=g)) for g in target["geo"].values}
    mmm, held = built(px._read_frame(cfg)[0])
    assert held == pytest.approx(want, rel=1e-9)
    regions.check_fitted(mmm.model.coords["geo"], path, "geo")

    mmm, held = built(pd.read_csv(path, parse_dates=["date"]).rename(columns=SPEND))
    assert sorted(held) == REGIONS[1:] and held["g05"] == pytest.approx(want["NA"], rel=1e-9)   # the fault
    with pytest.raises(UserValueError, match="the data has NA and the model doesn't"):
        regions.check_fitted(mmm.model.coords["geo"], path, "geo")


def test_a_pymc_marketing_fit_stops_before_sampling(tmp_path, monkeypatch):
    pytest.importorskip("pymc_marketing")
    path = tmp_path / "weekly.csv"
    weekly(path)
    monkeypatch.setattr(px, "_read_frame", lambda c: (
        pd.read_csv(path, parse_dates=["date"]).rename(columns=SPEND), list(SPEND.values())))
    monkeypatch.setattr(px, "_sample", lambda *a: pytest.fail("sampled"))
    with pytest.raises(UserValueError, match="the data has NA and the model doesn't"):
        px.fit(config(path))


def test_a_meridian_fit_stops_before_sampling(tmp_path, monkeypatch):
    path = tmp_path / "weekly.csv"
    weekly(path)
    data = types.SimpleNamespace(geo=pd.Series(REGIONS[1:]))
    load = types.SimpleNamespace(CoordToColumns=lambda **k: k, DataFrameDataLoader=lambda **k: (
        types.SimpleNamespace(load=lambda: data)))
    for name, module in {"meridian": {}, "meridian.data": {"load": load},
                         "meridian.model": {"model": None, "spec": None}}.items():
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(**module))
    monkeypatch.setattr(mx, "require_extra", lambda *a: None)
    with pytest.raises(UserValueError, match="the data has NA and the model doesn't"):
        mx.build_model({"csv_path": str(path), "coord_to_columns": {"time": "date", "kpi": "revenue"}})


def test_the_regions_a_saved_model_holds():
    xr = pytest.importorskip("xarray")
    fit_data = xr.Dataset(coords={"date": [0, 1], "geo": ["NA", "g02"], "brand": ["x"]})
    mmm = types.SimpleNamespace(idata={"fit_data": types.SimpleNamespace(to_dataset=lambda: fit_data)}, dims=("geo",))
    assert px.fitted_regions(mmm) == px.fitted_regions(mmm, "geo") == ["NA", "g02"]
    assert px.fitted_regions(types.SimpleNamespace(idata=mmm.idata, dims=()), "geo") == []      # a national model
    two = types.SimpleNamespace(idata=mmm.idata, dims=("brand", "geo"))
    assert px.fitted_regions(two) == [] and px.fitted_regions(two, "geo") == ["NA", "g02"]


def test_meridians_own_name_for_the_region_column():
    """Meridian reads a column called geo when the config names none, so its
    spend ranges and its check read that column too."""
    assert regions.column({"coord_to_columns": {"time": "date"}}) == "geo"
    assert regions.column({"coord_to_columns": {"geo": "area"}}) == "area"
    assert regions.column({"geo_column": "region"}) == "region" and regions.column({}) is None


def test_the_spend_ranges_name_the_region_for_such_a_config(tmp_path):
    weekly(tmp_path / "weekly.csv")
    cfg = {"csv_path": str(tmp_path / "weekly.csv"), "coord_to_columns": {"time": "date", "kpi": "revenue"},
           "media_spend_to_channel": SPEND}
    assert sorted(spend_range_fields(cfg)["spend_range_geo"]) == REGIONS


def test_a_model_with_other_regions_is_never_exported(tmp_path):
    path = tmp_path / "weekly.csv"
    weekly(path)
    regions.check_fitted(REGIONS, path, "geo")
    regions.check_fitted(["national"], path, None)                       # national: nothing to compare
    with pytest.raises(UserValueError, match="the model has west and the data doesn't"):
        regions.check_fitted([*REGIONS, "west"], path, "geo")
    one = tmp_path / "one.csv"
    one.write_text("date,geo,revenue\n2026-01-05,Canada,1\n", encoding="utf-8")
    regions.check_fitted(["national_geo"], one, "geo")                   # Meridian's name for a single region
    info = {"engine": "Google Meridian 2.3.0", "regions": ["national_geo"], "spend_range_geo": {"Canada": {}}}
    assert regions.with_check(info) == {}
    # A code read as a number before 0.12.3 is the same region.
    weekly(path, "01")
    regions.check_fitted(["1", *REGIONS[1:]], path, "geo")


@pytest.mark.parametrize("module, engine", [(px, "pymc"), (mx, "meridian")])
def test_a_reexport_of_such_a_model_is_stopped_before_anything_is_written(tmp_path, monkeypatch, module, engine):
    path, out = tmp_path / "weekly.csv", tmp_path / "out"
    weekly(path)
    meridians = {"coord_to_columns": {"time": "date", "geo": "geo"}, "media_spend_to_channel": SPEND}
    cfg = config(path, **(meridians if engine == "meridian" else {}))
    (tmp_path / "fit.json").write_text(json.dumps(cfg), encoding="utf-8")
    model = types.SimpleNamespace(input_data=types.SimpleNamespace(geo=pd.Series(REGIONS[1:])))
    monkeypatch.setattr(module, "load_model", lambda p: model)
    monkeypatch.setattr(module, "_export", lambda *a, **k: pytest.fail("exported"))
    if engine == "pymc":
        monkeypatch.setattr(px, "fitted_regions", lambda m, dim=None: REGIONS[1:])
    with pytest.raises(UserValueError, match="the data has NA and the model doesn't"):
        module.main_export(["--model", str(tmp_path / "m"), "--config", str(tmp_path / "fit.json"),
                            "--out", str(out)])
    assert not out.exists() or not list(out.iterdir())


@pytest.mark.parametrize("module", [px, mx])
@pytest.mark.parametrize("held, said", [(REGIONS, True), (["national_geo"], False)])
def test_a_reexport_without_a_config_says_the_regions_werent_checked(tmp_path, monkeypatch, capsys, module,
                                                                     held, said):
    class Exported(Exception):
        pass

    def export(*a, **k):
        raise Exported
    model = types.SimpleNamespace(input_data=types.SimpleNamespace(geo=pd.Series(held)))
    monkeypatch.setattr(module, "load_model", lambda p: model)
    monkeypatch.setattr(module, "_export", export)
    monkeypatch.setattr(px, "fitted_regions", lambda m, dim=None: held)
    with pytest.raises(Exported):
        module.main_export(["--model", str(tmp_path / "m"), "--out", str(tmp_path / "out")])
    assert ("weren't checked against its data; pass --config" in capsys.readouterr().out) is said


# ------------------------------------------------- exports made before the fix

def old_export(folder, engine="PyMC-Marketing 1.5.0", region="NA", **info):
    shutil.copytree(DATA / "business_f" / "pymc_fit", folder)
    p = folder / "model_info.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    ranges = d["spend_range_geo"]
    ranges[region] = ranges.pop("ab_calgary")
    d.update(engine=engine, **info)
    p.write_text(json.dumps(d), encoding="utf-8")
    return MMMResults.load(folder)


@pytest.mark.parametrize("engine", ["PyMC-Marketing 1.5.0", "Google Meridian 2.2.2"])
def test_an_export_already_made_with_the_fault_is_not_reliable(tmp_path, engine):
    r = old_export(tmp_path / "x", engine)
    said = r.model_health()
    assert said["verdict"] == "Not reliable"
    why, = [w for w in said["warnings"] if w.startswith("Regions")]
    assert "missing a region that is in its data (NA)" in why and "was read as a blank cell" in why
    assert why.endswith("refit the model with 0.12.3 or later.")
    assert apply_standard(r.health)["status"] == "FAIL"                  # as the report and the dashboard read it


def test_the_shared_standard_doesnt_lift_the_failure(tmp_path):
    """An export regraded once keeps its engine's PASS beside the status."""
    info = json.loads((DATA / "business_f" / "pymc_fit" / "model_info.json").read_text(encoding="utf-8"))
    r = old_export(tmp_path / "x", health={**info["health"], "engine_status": "PASS", "engine_summary": "Fine."})
    after = apply_standard(r.health)
    assert after["status"] == "FAIL" and "engine_status" not in after and "refit the model" in after["summary"]


def test_every_place_that_shows_the_failure_says_why_and_to_refit(tmp_path):
    from rapid_mmm import dashboard, grading, i18n
    from rapid_mmm.known_text import known
    from rapid_mmm.report import answers, business
    from rapid_mmm.report.model import texts

    r = old_export(tmp_path / "x")
    message = next(c["message"] for c in r.health["checks"] if c["name"] == "Regions")
    # The dashboard: the check's own message, in the page's language.
    page = dashboard.failed_model("pymc_fit", r, "PyMC-Marketing")
    assert [c["message"] for c in page["checks"]] == [message]
    with i18n.use("fr"):
        assert "réajustez le modèle avec la version 0.12.3" in str(known(message))
        assert dashboard.failed_model("pymc_fit", r, "PyMC-Marketing")["notice"].count("égions") == 1
    # Grades: the failure is the regions', never "refit with more tuning".
    hf = grading.raw_health(r)
    assert hf["status"] == "FAIL" and hf["failed"]
    ok = {"level": "A"}
    said = grading.component_words({"convergence": {"level": "D"}, "identifiability": ok, "prior": ok,
                                    "experiment": ok, "ppc": ok, "agreement": ok, "kb": ok}, hf, stuck=True,
                                   data_lv="A", prior={}, planned=False,
                                   f={"on_air_share": 1.0, "within_geo_cv": 1.0, "pairs": []})["convergence"]
    assert said == ("D", "the model is missing a region that is in its data",
                    "Refit the model with version 0.12.3 or later.")
    assert ("checks", said[1]) in answers.EXACT
    # The report when no other model passes.
    inp = types.SimpleNamespace(run={"client": "Business F"}, left_out={"pymc_fit": "FAIL", "other": "FAIL"},
                                left_out_health={"pymc_fit": {"health": r.health}, "other": {"health": {}}})
    paths = [row["path"] for row in business.no_results(inp)[1].data["questions"]]
    assert "missing from the model: refit it with version 0.12.3" in str(paths[0])
    assert "Refit with more sampling" in str(paths[1])
    assert texts(business.no_results(inp)[1])


def test_a_model_that_holds_the_region_is_left_alone(tmp_path):
    plain = MMMResults.load(DATA / "business_f" / "pymc_fit").health
    names = json.loads((DATA / "business_f" / "pymc_fit" / "model_info.json").read_text(
        encoding="utf-8"))["spend_range_geo"]
    own = ["NA" if g == "ab_calgary" else g for g in names]
    assert old_export(tmp_path / "a", regions=own).health == plain
    assert old_export(tmp_path / "b", engine="rapid-mmm hb").health == plain     # hb always kept it
    assert old_export(tmp_path / "c", region="north").health == plain
    assert old_export(tmp_path / "e", region="NA ").health == plain              # pandas keeps it, space and all
    # One only the model has: a region that starts in the holdout weeks.
    assert old_export(tmp_path / "f", regions=[*own, "north"]).health == plain
    # From 0.12.3 the export names the model's own regions, whatever they're called.
    assert old_export(tmp_path / "d", region="north", regions=own).model_health()["verdict"] == "Not reliable"


def test_no_committed_export_is_marked():
    folders = [p.parent for p in DATA.rglob("model_info.json")]
    assert len(folders) > 20
    for folder in folders:
        info = json.loads((folder / "model_info.json").read_text(encoding="utf-8"))
        assert regions.with_check(info) == (info.get("health") or {}), folder


# ----------------------------------------- a config that names a region wrong

class Passed(Exception):
    """The config's regions were accepted, and the fit went on."""


def fit_hb(cfg, monkeypatch):
    hb_export.read_panel(hb_export.parse_hb_config(cfg))
    raise Passed


def fit_pymc(cfg, monkeypatch):
    monkeypatch.setattr(px, "add_geo_week_indicators", lambda *a: (_ for _ in ()).throw(Passed()))
    px.fit(cfg)


def fit_robyn(cfg, monkeypatch):
    rx.read_national(cfg)
    raise Passed


def fit_meridian(cfg, monkeypatch):
    def loader(**k):
        raise Passed
    load = types.SimpleNamespace(CoordToColumns=lambda **k: k, DataFrameDataLoader=loader)
    for name, module in {"meridian": {}, "meridian.data": {"load": load},
                         "meridian.model": {"model": None, "spec": None}}.items():
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(**module))
    monkeypatch.setattr(mx, "require_extra", lambda *a: None)
    monkeypatch.setattr(mx, "parse_calibration", lambda tests: tests)      # its entries have other keys
    geo = {"geo": cfg["geo_column"]} if cfg.get("geo_column") else {}
    mx.build_model({**{k: v for k, v in cfg.items() if k not in ("geo_column", "model_spec")},
                    "coord_to_columns": {"time": "date", "kpi": "revenue", **geo}})


ENGINES = {"hb": fit_hb, "PyMC-Marketing": fit_pymc, "Meridian": fit_meridian, "Robyn": fit_robyn}
LIFT = {"channel": "tv", "x": 10, "delta_x": 5, "delta_y": 3, "sigma": 1}
NAMING = {
    "exclude_geo_weeks": lambda g: {"exclude_geo_weeks": [["g02", "2025-01-06"], [g, "2025-01-06"]]},
    "event_geo_weeks": lambda g: {"event_geo_weeks": [[g, "2025-01-06"]]},
    "calibration[1].geo": lambda g: {"calibration": [{**LIFT, "geo": "g02"}, {**LIFT, "geo": g}]},
    "roas_calibration[0].geo": lambda g: {"roas_calibration": [{"channel": "tv", "roas": 1, "sigma": 1, "geo": g}]},
    "synergy_calibration[0].geos": lambda g: {
        "interactions": [["tv", "search"]],
        "synergy_calibration": [{"channels": ["tv", "search"], "geos": ["g02", g], "lift_per_week": 1,
                                 "sigma_per_week": 1, **{k: [{"g02": 1, g: 1}] * 2 for k in ("spend_a", "spend_b")}}]},
    "experiment_calibration[0].delta_x": lambda g: {
        "experiment_calibration": [{"channel": "tv", "start_date": "2025-01-06", "weeks": 2,
                                    "delta_x": {"g02": -1, g: -1}, "lift": -1, "sigma": 1}]},
}


@pytest.mark.parametrize("field", NAMING)
@pytest.mark.parametrize("engine", ENGINES)
def test_a_config_naming_a_region_the_file_doesnt_have_stops(tmp_path, monkeypatch, engine, field):
    """The file says 01 and the config 1: it stops and says how the file
    spells it. Spelled as the file does, it goes on."""
    path = tmp_path / "weekly.csv"
    weekly(path, first="01")
    with pytest.raises(UserValueError) as e:
        ENGINES[engine](config(path, **NAMING[field]("1")), monkeypatch)
    assert e.value.what.startswith(f"{field} names a region not in the data")
    assert '"1" (the file spells it "01")' in e.value.what and "g02" not in e.value.what
    assert "01, g02, g03, g04, g05" in e.value.why
    with pytest.raises(Passed):
        ENGINES[engine](config(path, **NAMING[field]("01")), monkeypatch)


def test_the_hint_is_given_only_for_another_spelling():
    known = ["01", "West", "g02"]
    assert regions.unknown_words(["1", "west ", 2, "north"], known) == (
        '"1" (the file spells it "01"), "west " (the file spells it "West"), "2", "north"')
    # A number in the config is the text in the file: 10 is region 10.
    regions.check_config({"exclude_geo_weeks": [[10, "2025-01-06"]], "roas_calibration": [{"geo": 10}]},
                         "weekly.csv", ["10", "11"])
    # Entries of the wrong shape are left to the field's own check.
    regions.check_config({"exclude_geo_weeks": ["g02", 3], "event_geo_weeks": 4, "calibration": [None, "x"],
                          "roas_calibration": {"geo": "z"}}, "weekly.csv", known)


def test_a_roas_test_naming_the_region_by_number_matches_the_files_text():
    frame = px._roas_frame([{"channel": "tv", "roas": 1, "sigma": 1, "geo": 10}], {"geo_column": "geo"})
    assert frame["geo"].tolist() == ["10"]


def one_region(path, column=True):
    """Region g02 alone, with or without its region column."""
    rows = [r for r in weekly(path) if r["geo"] == "g02"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, [c for c in rows[0] if column or c != "geo"], lineterminator="\n",
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


@pytest.mark.parametrize("engine", ENGINES)
def test_a_region_named_on_national_data_stops(tmp_path, monkeypatch, engine):
    """PyMC-Marketing used the lift row on the national curve and said
    nothing. Robyn takes a lift test's region, with a note."""
    path = tmp_path / "weekly.csv"
    one_region(path, column=False)
    cfg = config(path)
    del cfg["geo_column"]
    for field in ("exclude_geo_weeks", "calibration[1].geo"):
        noted = engine == "Robyn" and field.startswith("calibration")
        with pytest.raises(Passed if noted else UserValueError) as e:
            ENGINES[engine]({**cfg, **NAMING[field]("g03")}, monkeypatch)
        assert noted or "reads this file as national data" in e.value.why
    # These two are left to the engine: PyMC-Marketing adds up an in-model
    # test's regions, and hb's own check refuses them.
    for field in ("experiment_calibration[0].delta_x", "synergy_calibration[0].geos"):
        with pytest.raises(Passed):
            ENGINES[engine]({**cfg, **NAMING[field]("g03")}, monkeypatch)


def test_hbs_own_name_for_national_data_is_accepted(tmp_path):
    """hb calls the one series national; no other name masks its weeks."""
    path = tmp_path / "weekly.csv"
    one_region(path, column=False)
    cfg = config(path, exclude_geo_weeks=[["national", "2025-01-06"]])
    del cfg["geo_column"]
    spec = hb_export.parse_hb_config(cfg)
    panel = hb_export.read_panel(spec)
    mask = hb_export.prepare(spec, panel)["obs_mask"]
    assert (~mask).sum() == 1 and not mask[0, panel["dates"].index("2025-01-06")]


def the_check(path, cfg) -> str:
    """What the data check says of the regions a config names (issue 116)."""
    at = path.parent / "check.json"
    at.write_text(json.dumps(cfg), encoding="utf-8")
    found = checks.region_names(checks.load(at, readiness=False))
    assert [c["status"] for c in found] in ([], ["block"])
    return found[0]["finding"] if found else ""


def for_meridian(cfg):
    geo = {"geo": cfg["geo_column"]} if cfg.get("geo_column") else {}
    return {**{k: v for k, v in cfg.items() if not k.endswith(("_column", "_columns"))},
            "coord_to_columns": {"time": "date", "kpi": "revenue", "media_spend": list(SPEND), **geo}}


@pytest.mark.parametrize("field", NAMING)
@pytest.mark.parametrize("shape", [dict, for_meridian])
def test_the_data_check_names_the_region_before_a_fit_does(tmp_path, shape, field):
    path = tmp_path / "weekly.csv"
    weekly(path, first="01")
    assert the_check(path, shape(config(path, **NAMING[field]("1")))) == (
        f'In the config, {field} names a region not in the data: "1" (the file spells it "01"). '
        "Spell each region exactly as the file does, zeros and capitals included, or remove it.")
    assert the_check(path, shape(config(path, **NAMING[field]("01")))) == ""


def test_the_data_check_takes_the_names_the_engines_use_for_national_data(tmp_path):
    path = tmp_path / "weekly.csv"
    weeks = {name: {"exclude_geo_weeks": [[name, "2025-01-06"]]} for name in ("national", "national_geo", "g02", "g03")}
    one_region(path)                            # one region, named: Meridian calls it national_geo
    for shape, own in ((dict, {"g02"}), (for_meridian, {"g02", "national_geo"})):
        assert {n for n, w in weeks.items() if not the_check(path, shape(config(path, **w)))} == own
    one_region(path, column=False)
    for shape, own in ((dict, {"national"}), (for_meridian, {"national_geo"})):
        cfg = {k: v for k, v in config(path).items() if k != "geo_column"}
        assert {n for n, w in weeks.items() if not the_check(path, shape({**cfg, **w}))} == own
        assert "The config reads this file as national data" in the_check(path, shape({**cfg, **weeks["g03"]}))
        # Robyn takes a lift test that names its region, and its config looks like hb's.
        lift = {**cfg, **NAMING["calibration[1].geo"]("g03")}
        assert bool(the_check(path, shape(lift))) is (shape is for_meridian)
    weekly(path)                                # several regions: neither name stands for any of them
    for shape, name in ((dict, "national"), (for_meridian, "national_geo")):
        assert f'names a region not in the data: "{name}".' in the_check(path, shape(config(path, **weeks[name])))


def test_a_gap_in_the_data_doesnt_hide_a_misspelled_region(tmp_path):
    path = tmp_path / "weekly.csv"
    weekly(path, first="01")
    head, _, rest = path.read_text(encoding="utf-8").split("\n", 2)              # without the first row
    path.write_text(f"{head}\n{rest}", encoding="utf-8")
    (tmp_path / "config.json").write_text(json.dumps(config(path, **NAMING["exclude_geo_weeks"]("1"))), encoding="utf-8")
    found = diagnose(tmp_path / "config.json")["checks"]
    assert [c["check"] for c in found if c["status"] == "block"] == ["structure.gaps", "structure.region_names"]


def test_rapid_mmm_check_stops_on_a_region_the_file_doesnt_have(tmp_path):
    """Issue 116's own example: the check called this config's data usable."""
    cfg = json.loads((DATA / "business_c" / "configs" / "hb_before.json").read_text(encoding="utf-8"))
    cfg |= {"csv_path": str(DATA / "business_c" / "weekly.csv")}
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    before = diagnose(tmp_path / "config.json")
    cfg |= {"exclude_geo_weeks": [["no_such_region", "2024-01-01"]], "calibration": [{**LIFT, "geo": "no_such_region"}]}
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    res = diagnose(tmp_path / "config.json")
    assert (before["verdict"], res["verdict"]) == ("ready with caution", "not ready")
    (named,) = [c for c in res["checks"] if c["status"] == "block"]
    said = 'names a region not in the data: "no_such_region"'
    assert f"exclude_geo_weeks {said}; calibration[0].geo {said}." in named["finding"] == res["summary"][1]
    assert [c for c in res["checks"] if c is not named] == before["checks"]       # the data are checked as before
    # A fit still stops with its engine's own message, which names the regions there are.
    with pytest.raises(UserValueError, match="exclude_geo_weeks names a region not in the data") as e:
        hb_export.read_panel(hb_export.parse_hb_config({k: v for k, v in cfg.items() if k != "calibration"}))
    assert "the data's regions are g01, " in e.value.why


@pytest.mark.parametrize("name", ["g02", "national_geo"])
def test_meridian_masks_one_region_by_either_name(tmp_path, monkeypatch, name):
    """Meridian renames a file's only region national_geo."""
    path = tmp_path / "weekly.csv"
    one_region(path)
    data = types.SimpleNamespace(geo=pd.Series(["national_geo"]))
    load = types.SimpleNamespace(CoordToColumns=lambda **k: k, DataFrameDataLoader=lambda **k: (
        types.SimpleNamespace(load=lambda: data)))
    for module, holds in {"meridian": {}, "meridian.data": {"load": load},
                          "meridian.model": {"model": None, "spec": None}}.items():
        monkeypatch.setitem(sys.modules, module, types.SimpleNamespace(**holds))
    monkeypatch.setattr(mx, "require_extra", lambda *a: None)
    seen = []

    def masked(groups):
        seen.append(groups)
        raise Passed
    monkeypatch.setattr(mx, "_mask_spec", masked)
    with pytest.raises(Passed):
        mx.build_model({"csv_path": str(path), "coord_to_columns": {"time": "date", "kpi": "revenue", "geo": "geo"},
                        "exclude_geo_weeks": [[name, "2025-01-06"]]})
    assert seen == [{"national_geo": ["2025-01-06"]}]


def test_the_run_file_and_the_questionnaire_give_the_hint_too():
    from rapid_mmm.diagnose import questionnaire
    from rapid_mmm.report import scenarios

    with pytest.raises(scenarios.ScenarioConfigError, match='"1" .the file spells it "01".'):
        scenarios.parse_constraints({"region_totals": {"1": [0, 1]}}, ["tv"], region_shares={"tv": {"01": 1.0}})
    r = questionnaire.Readiness()
    questionnaire._dated(r, "data_quirks", [{"what": "outage", "geos": ["1"], "first_week": "2025-01-06"}],
                         {"2025-01-06"}, {"01"}, "quirk")
    assert r.problems == ['data_quirks[0] (outage): geo "1" (the file spells it "01") not in the data']


def test_a_registered_test_left_out_for_its_regions_names_them():
    from rapid_mmm import registry

    record = {"id": "t1", "revision": 1, "design_type": "go_dark", "channel": "tv", "lift": {},
              "start_date": "2025-01-06", "end_date": "2025-02-03",
              "geos": {"treatment": ["1"], "control": ["g02"]}}
    found, notes = registry.matching([record], ["tv"], ("2024-01-01", "2026-01-01"), ["01", "g02"])
    assert not found and notes == ['experiment t1 (revision 1) uses geos the model doesn\'t have: '
                                   '"1" (the file spells it "01"); not used.']


@pytest.mark.parametrize("reader", ["report", "dashboard"])
def test_a_label_for_a_region_the_run_doesnt_have_stops(tmp_path, reader):
    from rapid_mmm import dashboard
    from rapid_mmm.report.data import load

    shutil.copytree(DATA / "business_e", tmp_path / "business_e", ignore=shutil.ignore_patterns("*.xlsx"))
    p = tmp_path / "business_e" / "report.json"
    read = {"report": load, "dashboard": dashboard.load_run}[reader]
    run = json.loads(p.read_text(encoding="utf-8"))
    read(p)                                     # as committed, every label has its region
    run["region_labels"] = {**run["region_labels"], "Quebec": "Québec"}
    p.write_text(json.dumps(run), encoding="utf-8")
    said = '"Quebec" .the file spells it "quebec".'
    with pytest.raises(UserValueError, match=said):
        read(p)
    # Without hb no model has regional results: the record of regional spend names the regions.
    run["models"] = {k: m for k, m in run["models"].items() if m["engine"] != "hb"}
    for key in ("grades", "weekly_data"):
        run.pop(key)
    p.write_text(json.dumps(run), encoding="utf-8")
    with pytest.raises(UserValueError, match=said):
        read(p)
    regions.check_labels({"Quebec": "Québec"}, [])      # nothing to check on national results


# ---------------------------------------------------- readouts and the report

def test_a_region_the_file_doesnt_have_stops_a_readout(tmp_path):
    """A control used to be left out without a word."""
    weekly(tmp_path / "weekly.csv", first="g01")
    with pytest.raises(UserValueError, match="the geo data has no rows for NA"):
        read_methods(tmp_path / "weekly.csv", "NA")


def test_the_report_is_the_same_whatever_the_region_is_called(tmp_path):
    """Business F with Calgary's code changed to NA everywhere. Both sort
    first, so nothing but the name may differ."""
    pytest.importorskip("fontTools")
    from rapid_mmm.report import business
    from rapid_mmm.report.data import load
    from rapid_mmm.report.model import texts

    src = DATA / "business_f"
    names = ["weekly.csv", "report_2026-12-19.json", "configs/pymc.json",
             *(p.relative_to(src).as_posix() for d in ("hb_fit", "pymc_fit", "grades_2026-12-19")
               for p in (src / d).iterdir())]
    old = data_fingerprint(src / "weekly.csv")["sha256"]

    def built(region):
        root = tmp_path / region / "data" / "business_f"        # the grades name data/business_f
        for name in names:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            text = (src / name).read_text(encoding="utf-8").replace("ab_calgary", region)
            if name == "weekly.csv":
                (root / name).write_bytes(text.encode())
                new = data_fingerprint(root / name)["sha256"]
            (root / name).write_bytes(text.replace(old, new).encode())
        run = root / "report_2026-12-19.json"
        if region == "NA":      # as exported before 0.12.3, the PyMC-Marketing model isn't used
            unmarked = load(run)
            assert list(unmarked.models) == ["hb_fit"]
            page = next(s for s in business.build(unmarked)[0] if "A17" in str(s.kicker))
            assert any("read as a blank cell" in n and "refitted with 0.12.3" in n for n in map(str, page.footnotes))
        p = root / "pymc_fit" / "model_info.json"
        info = json.loads(p.read_text(encoding="utf-8"))
        info["regions"] = list(info["spend_range_geo"])          # as a 0.12.3 export records them
        p.write_text(json.dumps(info), encoding="utf-8")
        inp = load(run)
        assert list(inp.models) == ["hb_fit", "pymc_fit"]
        slides, _ = business.build(inp)
        return inp, [(s.kind, re.findall(r"\d[\d.,]*", " ".join(map(str, texts(s))))) for s in slides]
    inp, got = built("NA")
    _, want = built("ab_calgary")
    assert sorted(inp.weekly["geo"].unique())[0] == "NA" and inp.weekly["geo"].nunique() == 12
    assert [k for k, _ in got] == [k for k, _ in want] and len(want) > 30
    assert got == want
