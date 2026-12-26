"""The data check on national data: one row per week, no region column.

Until 0.12.3 it refused such a file, though `rapid-mmm init` named the check
as the next step. It now runs every check that means something for one
series, says which one can't run, and never speaks of regions the file
doesn't have. A file whose region column holds one region is the same case.
"""
from __future__ import annotations

import json

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")

from test_diagnose import CLEAN_READINESS, by_check, clean_panel, write  # noqa: E402

from rapid_mmm import cli, errors  # noqa: E402
from rapid_mmm import diagnose as dg  # noqa: E402
from rapid_mmm.diagnose import checks as ck  # noqa: E402


def national() -> pd.DataFrame:
    df = clean_panel()
    return df[df["geo"] == "north"].drop(columns="geo").reset_index(drop=True)


def check(tmp_path, df, **cfg):
    res = dg.diagnose(write(tmp_path, df, **{"geo_column": None, **cfg}))
    return res, by_check(res)


def test_a_national_file_is_checked(tmp_path):
    config = write(tmp_path, national(), geo_column=None)
    before = (tmp_path / "weekly.csv").read_bytes()
    (tmp_path / "readiness.json").write_text(json.dumps(CLEAN_READINESS), encoding="utf-8")
    res = dg.diagnose(config)
    by = by_check(res)
    assert res["verdict"] == "ready with caution"
    assert res["data"]["geos"] == 1 and res["data"]["weeks"] == 156
    for name in ("structure.cadence", "structure.duplicates", "structure.gaps", "structure.values",
                 "identifiability.spend_levels", "readiness.questionnaire"):
        assert by[name]["status"] == "pass", by[name]
    assert by["anomalies"]["status"] == "warn" and "the data are national" in by["anomalies"]["finding"]
    assert (tmp_path / "weekly.csv").read_bytes() == before


def test_no_finding_speaks_of_regions_the_file_doesnt_have(tmp_path):
    df = national()
    df["search_spend"] = df["tv_spend"] * 0.4 + 1        # a pair, high inflation, a poor condition number
    df["social_spend"] = 1000.0                          # flat while on air
    df["temperature"] = df["display_spend"] / 1000       # moves with a channel, and is explained by media
    _, by = check(tmp_path, df)
    for name in ("collinearity.pairs", "collinearity.vif", "collinearity.condition_number",
                 "identifiability.within_region", "confounding.demand_following", "confounding.mediators"):
        assert by[name]["status"] == "warn", by[name]
    for c in by.values():
        for word in ("within region", "geo-week", "nationally", "Every geo", "_national"):
            assert word not in c["finding"], c
    assert "With one series there are no regions" in by["collinearity.pairs"]["finding"]


def test_one_region_named_is_read_like_national_data(tmp_path):
    df = national()
    _, nat = check(tmp_path / "national", df)
    _, one = check(tmp_path / "one", df.assign(geo="north"), geo_column="geo")
    assert {k: v["status"] for k, v in nat.items()} == {k: v["status"] for k, v in one.items()}
    assert nat["confounding.mediators"]["details"] == one["confounding.mediators"]["details"]


def test_a_missing_week_blocks_and_is_named(tmp_path):
    df = national().drop(index=[10, 11]).reset_index(drop=True)
    res, by = check(tmp_path, df)
    assert res["verdict"] == "not ready"
    assert by["structure.gaps"]["status"] == "block"
    assert "2 missing weeks, e.g. 2023-03-13, 2023-03-20" in by["structure.gaps"]["finding"]
    # Dates that aren't weekly at all have no missing weeks to name.
    days = national()
    days.loc[5, "date"] = "2023-02-07"
    assert check(tmp_path / "days", days)[1]["structure.gaps"]["status"] == "not applicable"


def test_a_file_by_region_checked_as_national_says_how_to_name_the_region(tmp_path):
    res, by = check(tmp_path, clean_panel())
    assert res["verdict"] == "not ready"
    assert "468 repeated weeks" in by["structure.duplicates"]["finding"]
    assert "--geo COLUMN" in by["structure.duplicates"]["finding"]


def noise(channels: int = 6, weeks: int = 104, seed: int = 0) -> pd.DataFrame:
    """Media and controls drawn apart from each other: nothing for the
    mediator rule to find."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2023-01-02", periods=weeks, freq="7D").strftime("%Y-%m-%d")
    return pd.DataFrame({"date": dates, "revenue": 1e6 * np.exp(rng.normal(0, 0.05, weeks)),
                         **{f"m{i}_spend": rng.uniform(100, 1000, weeks) for i in range(channels)},
                         **{f"k{i}": rng.normal(0, 1, weeks) for i in range(10)}})


def test_chance_alone_doesnt_make_a_control_a_mediator(tmp_path):
    """Six channels with five lags each explain about 30% of anything over
    104 weeks. The rule's 0.3 stays; national data is judged on the adjusted
    R², which allows for the number of inputs. These controls have no memory;
    ones that drift are still flagged by chance now and then
    (scripts/mediator_chance.py)."""
    df = noise()
    cfg = {"channel_columns": {c: c for c in df if c.endswith("_spend")},
           "control_columns": [c for c in df if c.startswith("k")]}
    c = check(tmp_path, df, **cfg)[1]["confounding.mediators"]
    raw = next(iter(c["details"]["r_squared_unadjusted"].values()))
    assert sum(v >= ck.MEDIATOR_R2 for v in raw.values()) >= 3      # the unadjusted rule would have fired
    assert c["status"] == "pass" and c["details"]["undeclared"] == []
    # A control media do drive is still found.
    df["k0"] = df["m0_spend"] / 300 + df["m1_spend"].shift(1).fillna(500) / 300 + df["k0"] / 2
    c = check(tmp_path / "driven", df, **cfg)[1]["confounding.mediators"]
    assert c["status"] == "warn" and c["details"]["undeclared"] == ["k0"]
    assert "can also look this way by chance" in c["finding"]


def test_data_by_region_is_judged_as_before(tmp_path):
    """The plain R², which the Shapley shares work out for themselves."""
    c = check(tmp_path, clean_panel(), geo_column="geo",
              diagnosis={"mediators": ["price"]})[1]["confounding.mediators"]["details"]
    assert "r_squared_unadjusted" not in c and "not_judged" not in c
    assert c["r_squared"]["price"] == pytest.approx(c["mediator_shares"]["price"]["r_squared"], abs=6e-4)


def test_too_few_weeks_for_the_channels_isnt_a_pass(tmp_path):
    """52 weeks and 10 channels: 48 usable rows for 50 inputs."""
    df = noise(channels=10, weeks=52)
    c = check(tmp_path, df, channel_columns={c: c for c in df if c.endswith("_spend")},
              control_columns=["k0"])[1]["confounding.mediators"]
    assert c["status"] == "warn" and "Too few weeks for this many channels" in c["finding"]
    assert c["details"]["not_judged"] == ["k0"] and c["details"]["undeclared"] == []


def test_a_copied_or_flat_channel_isnt_counted_as_five_more_inputs(tmp_path):
    df = noise(channels=3)
    names = [c for c in df if c.endswith("_spend")]
    plain = check(tmp_path / "a", df, channel_columns={c: c for c in names}, control_columns=["k0"])[1]
    df["copy_spend"] = df["m0_spend"] * 2
    copied = check(tmp_path / "b", df, channel_columns={c: c for c in [*names, "copy_spend"]},
                   control_columns=["k0"])[1]
    assert (plain["confounding.mediators"]["details"]["r_squared"]["k0"]
            == pytest.approx(copied["confounding.mediators"]["details"]["r_squared"]["k0"], abs=1e-3))


def test_the_same_spend_every_week_doesnt_break_the_condition_number(tmp_path):
    df = national()
    df["social_spend"] = 1000.0
    c = check(tmp_path, df)[1]["collinearity.condition_number"]
    assert c["status"] == "pass" and 1 <= c["details"]["condition_number"] < 10


@pytest.mark.parametrize("geo", [None, "geo"])
def test_a_header_with_no_rows_is_not_ready_never_a_crash(tmp_path, geo):
    df = clean_panel() if geo else national()
    res, _ = check(tmp_path, df.iloc[:0], geo_column=geo)
    assert res["verdict"] == "not ready"


@pytest.mark.parametrize("value, says", [("", "is empty"), ("16/01/2023", '"16/01/2023"')])
def test_a_date_that_cant_be_read_is_refused_with_its_row(tmp_path, value, says):
    for name, df, geo in (("n", national(), None), ("r", clean_panel(), "geo")):
        df.loc[2, "date"] = value
        with pytest.raises(errors.UserValueError) as e:
            check(tmp_path / name, df, geo_column=geo)
        assert says in e.value.message and "row 4" in e.value.message and "YYYY-MM-DD" in e.value.message


def test_a_scheduled_refresh_stops_at_national_data_that_isnt_ready(tmp_path):
    """It skipped the check on national data and went on to the fit."""
    from rapid_mmm.cli import refresh
    said, go = refresh.data_check(write(tmp_path, national().drop(index=[10]), geo_column=None))
    assert not go and "1 missing week, e.g. 2023-03-13" in said
    assert refresh.data_check(write(tmp_path, national(), geo_column=None))[1] is True


@pytest.mark.parametrize("rows, inputs, expected", [(100, 30, 1 - 0.6 * 99 / 69), (60, 30, 1 - 0.6 * 59 / 29),
                                                    (59, 30, None), (20, 30, None)])
def test_the_adjustment(rows, inputs, expected):
    got = ck._adjusted(0.4, rows, inputs)
    assert got == expected if expected is None else got == pytest.approx(expected)


def test_a_control_written_as_text_is_refused_with_its_column(tmp_path):
    """It stopped the check with a TypeError, by region and nationally."""
    for name, df, geo in (("n", national(), None), ("r", clean_panel(), "geo")):
        df["event"] = ["na", "promo"] * (len(df) // 2)
        with pytest.raises(errors.UserValueError) as e:
            check(tmp_path / name, df, geo_column=geo, control_columns=["price", "event"])
        assert "the event column" in e.value.message and "1 and 0" in e.value.message
    out = tmp_path / "models"
    with pytest.raises(errors.UserValueError, match="the event column"):
        cli.main(["init", str(tmp_path / "n" / "weekly.csv"), "--date", "date", "--outcome", "revenue",
                  "--channels", "tv_spend", "--controls", "event", "--out", str(out)])
    assert not out.exists()                              # refused before anything is written
