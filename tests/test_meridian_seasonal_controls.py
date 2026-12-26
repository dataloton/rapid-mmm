"""Yearly Fourier pairs as Meridian controls (`seasonal_controls` in the fit
config, SEASONAL_CONTROLS in the business F notebook), with stand-ins for
Meridian: what its loader is handed, and that nothing changes at 0."""

import csv
import datetime
import json
import math
import sys
import types
from pathlib import Path

import pytest

from rapid_mmm import meridian_export as mx
from test_meridian_notebook import driver, fits  # noqa: F401  (driver is a fixture)

ROOT = Path(__file__).resolve().parents[1]
WEEKLY = ROOT / "data" / "business_f" / "weekly.csv"
NAMES = ["season_sin1", "season_cos1", "season_sin2", "season_cos2"]


class Built(Exception):
    """Raised by the stand-in loader: everything the test needs is known by then."""


@pytest.fixture
def loader(monkeypatch):
    """Meridian's table loader, standing in, and the file its table was read from."""
    seen = {}
    read = mx.regions.read_frame

    def read_frame(csv_path, column, **kwargs):
        with open(csv_path, encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        seen.update(path=Path(csv_path), rows=rows, df=read(csv_path, column, **kwargs))
        return seen["df"]

    def frame_loader(df, coord_to_columns, kpi_type, **mappings):
        assert df is seen["df"] and len(df) == len(seen["rows"]) and list(df) == list(seen["rows"][0])
        seen.update(coords=coord_to_columns)
        return types.SimpleNamespace(load=lambda: (_ for _ in ()).throw(Built()))
    monkeypatch.setattr(mx.regions, "read_frame", read_frame)
    load = types.SimpleNamespace(DataFrameDataLoader=frame_loader, CoordToColumns=lambda **k: k)
    for name, module in {"meridian": {}, "meridian.data": {"load": load},
                         "meridian.model": {"model": None, "spec": None}}.items():
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(**module))
    monkeypatch.setattr(mx, "require_extra", lambda *a: None)
    return seen


def config(**changes) -> dict:
    return {"csv_path": str(WEEKLY),
            "coord_to_columns": {"time": "date", "geo": "geo", "kpi": "revenue", "controls": ["price", "holiday"]},
            **changes}


def build(cfg):
    with pytest.raises(Built):
        mx.build_model(cfg)


def test_the_pairs_reach_meridian_as_controls_on_every_week(loader):
    cfg = config(seasonal_controls=2)
    build(cfg)
    assert loader["coords"]["controls"] == ["price", "holiday", *NAMES]
    with open(WEEKLY, encoding="utf-8", newline="") as fh:
        source = list(csv.DictReader(fh))
    assert [{k: v for k, v in r.items() if k not in NAMES} for r in loader["rows"]] == source
    # By hand: the week counted from the file's first Monday, held-out weeks included.
    start = datetime.date(2023, 1, 2)
    weeks = set()
    for r in loader["rows"]:
        week = (datetime.date.fromisoformat(r["date"]) - start).days / 7
        weeks.add(week)
        angle = 2 * math.pi * week / 52.18
        want = [math.sin(angle), math.cos(angle), math.sin(2 * angle), math.cos(2 * angle)]
        assert [float(r[n]) for n in NAMES] == pytest.approx(want, abs=1e-12)
    assert weeks == set(range(156))


def test_the_config_and_the_data_file_stay_as_they_were(loader):
    """The export's fingerprint and its data note are about csv_path, so the
    pairs go to a copy that is gone once Meridian has read it."""
    cfg, before = config(seasonal_controls=2), WEEKLY.read_bytes()
    build(cfg)
    assert cfg == config(seasonal_controls=2) and WEEKLY.read_bytes() == before
    assert loader["path"] != WEEKLY and not loader["path"].exists()


@pytest.mark.parametrize("asked", [{}, {"seasonal_controls": 0}])
def test_without_pairs_meridian_reads_the_file_itself(loader, asked):
    build(config(**asked))
    assert loader["path"] == WEEKLY and loader["coords"]["controls"] == ["price", "holiday"]


def test_a_missing_week_doesnt_shift_the_season(loader, tmp_path):
    """Nor do rows out of order, or the byte-order mark Excel writes."""
    p = tmp_path / "gap.csv"
    p.write_text("date,geo,revenue\n2023-01-16,a,2\n2023-01-02,a,1\n", encoding="utf-8-sig", newline="\n")
    build({"csv_path": str(p), "coord_to_columns": {"time": "date", "geo": "geo", "kpi": "revenue"},
           "seasonal_controls": 1})
    assert loader["coords"]["controls"] == ["season_sin1", "season_cos1"]
    assert float(loader["rows"][0]["season_sin1"]) == pytest.approx(math.sin(2 * math.pi * 2 / 52.18))
    assert float(loader["rows"][1]["season_sin1"]) == 0


@pytest.mark.parametrize("text, says", [
    ("week,revenue\n2023-01-02,1\n", "has no date column"),
    ("date,revenue\n01/02/2023,1\n", "has a date that isn't YYYY-MM-DD: '01/02/2023'")])
def test_dates_the_pairs_cant_be_counted_from_are_refused(loader, tmp_path, text, says):
    p = tmp_path / "dates.csv"
    p.write_text(text, encoding="utf-8", newline="\n")
    with pytest.raises(mx.UserValueError, match=says):
        mx.build_model({"csv_path": str(p), "coord_to_columns": {"time": "date", "kpi": "revenue"},
                        "seasonal_controls": 1})


@pytest.mark.parametrize("value", [-1, 1.5, "2", True, 27])
def test_an_impossible_number_of_pairs_is_refused(loader, value):
    with pytest.raises(mx.UserValueError, match="seasonal_controls must be a whole number from 0 to 26"):
        mx.build_model(config(seasonal_controls=value))
    assert loader == {}


def test_a_column_with_a_pairs_name_is_refused(loader, tmp_path):
    p = tmp_path / "taken.csv"
    p.write_text("date,revenue,season_cos1\n2023-01-02,1,5\n", encoding="utf-8", newline="\n")
    with pytest.raises(mx.UserValueError, match="already has a season_cos1 column"):
        mx.build_model({"csv_path": str(p), "coord_to_columns": {"time": "date", "kpi": "revenue"},
                        "seasonal_controls": 1})


# ---------------------------------------------------------------- the notebook and its driver

def test_the_default_run_adds_no_pairs(monkeypatch, tmp_path):
    assert all("--seasonal-controls" not in args for args, _ in fits(monkeypatch, tmp_path))


def test_the_setting_reaches_every_fit(monkeypatch, tmp_path):
    started = fits(monkeypatch, tmp_path, SEASONAL_CONTROLS=2, RUN_LEAKY_2_3=True, RUN_KNOTS_26=True)
    assert len(started) == 4
    assert all(args[args.index("--seasonal-controls") + 1] == "2" for args, _ in started)


def test_the_summary_says_how_many_pairs_each_fit_had():
    nb = json.loads((ROOT / "examples/meridian_business_f/meridian_business_f.ipynb").read_text(encoding="utf-8"))
    code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    assert any('"seasonal_controls"' in s and "yearly Fourier pairs {s.get('seasonal_controls')}" in s for s in code)


def asked(driver, monkeypatch, *argv) -> dict:  # noqa: F811
    seen = {}
    monkeypatch.setattr(driver, "run", lambda args: seen.update(args=args) or 0)
    assert driver.main(["--label", "trial", *argv]) == 0
    cfg = driver.load_config()
    driver.set_seasonal_controls(cfg, seen["args"])
    return cfg


def test_the_driver_sets_the_config(driver, monkeypatch):  # noqa: F811
    assert driver.load_config()["seasonal_controls"] == 0
    assert asked(driver, monkeypatch) == driver.load_config()
    assert asked(driver, monkeypatch, "--seasonal-controls", "2") == {**driver.load_config(), "seasonal_controls": 2}


@pytest.mark.parametrize("argv, says", [
    (["--seasonal-controls", "-1"], "must be from 0 to 26"),
    (["--seasonal-controls", "2", "--export-only", "model.binpb"], "--export-only doesn't fit")])
def test_the_driver_refuses_pairs_it_cant_use(driver, monkeypatch, capsys, argv, says):  # noqa: F811
    with pytest.raises(SystemExit):
        asked(driver, monkeypatch, *argv)
    assert says in capsys.readouterr().err


@pytest.mark.parametrize("pairs", [0, 2])
def test_the_data_note_says_what_meridian_read(driver, tmp_path, pairs):  # noqa: F811
    driver.derivation_note(tmp_path, WEEKLY, pairs)
    note = json.loads(next(tmp_path.glob("data_derivation_*.json")).read_text(encoding="utf-8"))
    assert ("2 yearly Fourier pairs" in note["about"]) is (pairs == 2)
    assert note["step"] == driver.POPULATION


def test_hb_and_pymc_marketing_use_two_pairs_on_business_f():
    """The number the notebook and README recommend."""
    for name in ("hb", "pymc"):
        cfg = json.loads((ROOT / f"data/business_f/configs/{name}.json").read_text(encoding="utf-8"))
        assert cfg["model_spec"]["yearly_seasonality"] == 2
