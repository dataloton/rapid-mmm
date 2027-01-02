"""diagnose_data (docs/fitting_plans/phase2_diagnosis.md): a clean generated
panel comes out "ready"; business D's and E's planted issues are each caught;
every structure rule fires on a panel broken for it; strict mode refuses
"not ready" data before any sampling; and the checks moved out of the
scripts still write the committed outputs unchanged."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")

from rapid_mmm import diagnose as dg  # noqa: E402
from rapid_mmm.diagnose import checks as ck  # noqa: E402
from rapid_mmm.errors import UserValueError  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BD, BE = ROOT / "data" / "business_d", ROOT / "data" / "business_e"


# ------------------------------------------------------------- the clean panel
# Parameters fixed in the plan ("The clean panel"), before its first run.
SEED = 20261210
GEOS = {"north": 1.0, "south": 0.8, "east": 0.6, "west": 0.4}
BASE = {"tv": 20000.0, "search": 8000.0, "social": 6000.0, "display": 4000.0}
LEVELS = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]


def clean_panel(seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    T = 156
    dates = pd.date_range("2023-01-02", periods=T, freq="7D").strftime("%Y-%m-%d")
    t = np.arange(T)
    flights = {c: np.repeat(rng.random(T // 4) < 0.7, 4) for c in BASE}
    rows = []
    for g, size in GEOS.items():
        spend = {c: np.where(flights[c], BASE[c] * size * rng.choice(LEVELS, T)
                             * np.exp(rng.normal(0, 0.25, T)), 0.0) for c in BASE}
        price = 1 + rng.normal(0, 0.02, T)
        temp = 12 + 10 * np.sin(2 * np.pi * t / 52) + rng.normal(0, 1.5, T)
        holiday = np.isin(t % 52, [46, 50, 51]).astype(float)
        media = np.zeros(T)
        for c, x in spend.items():
            a = np.zeros(T)
            for k in range(T):
                a[k] = x[k] + (0.3 * a[k - 1] if k else 0.0)
            media += 0.03 * (1 - np.exp(-a / (BASE[c] * size)))
        rev = (size * 1e6 * (1 + 0.08 * np.sin(2 * np.pi * t / 52)) * price ** -1.5
               * (1 + 0.05 * holiday) * np.exp(media) * np.exp(rng.normal(0, 0.03, T)))
        rows.append(pd.DataFrame({"date": dates, "geo": g, "revenue": rev,
                                  **{f"{c}_spend": spend[c] for c in BASE},
                                  "price": price, "temperature": temp, "holiday": holiday}))
    return pd.concat(rows, ignore_index=True)


def write(tmp: Path, df: pd.DataFrame, **cfg) -> Path:
    tmp.mkdir(parents=True, exist_ok=True)
    df.to_csv(tmp / "weekly.csv", index=False, lineterminator="\n")
    config = {"csv_path": "weekly.csv", "date_column": "date", "geo_column": "geo",
              "target_column": "revenue", "currency": "USD",
              "channel_columns": {f"{c}_spend": c for c in BASE},
              "control_columns": ["price", "temperature", "holiday"], **cfg}
    config = {k: v for k, v in config.items() if v is not None}
    (tmp / "config.json").write_text(json.dumps(config), encoding="utf-8")
    return tmp / "config.json"


def by_check(res: dict) -> dict:
    return {c["check"]: c for c in res["checks"]}


# The clean panel's readiness questionnaire: every question answered, nothing
# that feeds a warning (added 2026-12-10 with the questionnaire, a test change:
# without it the questionnaire check warns, so "ready" needs an answered file).
CLEAN_READINESS = {"schema_version": 1, "answers": {
    "kpi": {"column": "revenue", "currency": "USD"},
    "decision": "next year's budget split",
    "brand_metrics": "none", "known_drivers": "none", "business_events": "none",
    "media_buying": {"how": "planned quarterly, flights not tied to promotions"},
    "experiments": "none", "seasonality": "a yearly cycle, in the data",
    "competitor_data": "none", "data_quirks": "none"}}


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    config = write(tmp_path_factory.mktemp("clean"), clean_panel())
    (config.parent / "readiness.json").write_text(json.dumps(CLEAN_READINESS), encoding="utf-8")
    return dg.diagnose(config)


def test_clean_panel_without_a_questionnaire_warns_only_about_it(tmp_path):
    res = dg.diagnose(write(tmp_path, clean_panel()))
    flagged = {c["check"] for c in res["checks"] if c["status"] in ("warn", "block")}
    assert flagged == {"readiness.questionnaire"} and res["verdict"] == "ready with caution"
    assert "metrics the marketing aims to move are not declared" in by_check(res)["readiness.questionnaire"]["finding"]


@pytest.fixture(scope="module")
def d_res():
    return by_check(dg.diagnose(BD / "diagnosis" / "config.json"))


@pytest.fixture(scope="module")
def e_res():
    return by_check(dg.diagnose(BE / "diagnosis" / "config.json"))


def test_clean_panel_is_ready(clean):
    flagged = {c["check"]: c["finding"] for c in clean["checks"] if c["status"] in ("warn", "block")}
    assert flagged == {}
    assert clean["verdict"] == "ready"
    assert by_check(clean)["experiments"]["status"] == "not applicable"
    assert clean["summary"][0].startswith("The data are ready")


# ------------------------------------------------------------- business D

def test_business_d_outage_and_spike_are_flagged(d_res):
    a = d_res["anomalies"]
    assert a["status"] == "warn"
    ev = {(e["geo"], e["first_week"], e["last_week"], e["direction"]) for e in a["details"]["events"]}
    assert ("on_southwest", "2024-09-02", "2024-09-16", "low") in ev       # the outage
    assert ("ab_calgary", "2025-07-07", "2025-07-07", "high") in ev        # the spike


def test_business_d_tv_and_olv_are_named_with_options(d_res):
    c = d_res["collinearity.pairs"]
    assert c["status"] == "warn"
    assert any({q["a"], q["b"]} == {"tv", "olv"} and not q["only_after_carryover"]
               for q in c["details"]["pairs"])
    assert "TV and OLV move together" in c["finding"]
    assert ck.OPTIONS in c["finding"]
    assert "collinear-channels-swap-a-brand-effect" in c["entries"]


def test_business_d_search_follows_the_season(d_res):
    c = d_res["confounding.demand_following"]
    assert c["status"] == "warn" and "Search (93% of its spend follows the season)" in c["finding"]
    assert c["details"]["seasonal_share"]["search"] >= ck.SEASONAL_SHARE
    assert c["entries"] == ["demand-following-channel-over-credited"]


def test_business_d_awareness_as_a_mediator(tmp_path):
    """Declared, D's awareness is explained (and doesn't warn)."""
    cfg = json.loads((BD / "diagnosis" / "config.json").read_text(encoding="utf-8"))
    cfg["csv_path"] = str((BD / "weekly.csv").resolve())
    cfg["diagnosis"] = {"mediators": ["awareness"]}
    (tmp_path / "d.json").write_text(json.dumps(cfg), encoding="utf-8")
    c = by_check(dg.diagnose(tmp_path / "d.json"))["confounding.mediators"]
    assert "awareness" in c["details"]["declared"] and "awareness" not in c["details"]["undeclared"]
    assert "Awareness is declared as sitting between media and sales" in c["finding"]
    assert "control-is-a-mediator" in c["entries"]


@pytest.mark.xfail(strict=True, reason=(
    "Known miss, reported 2026-12-10: undeclared, business D's awareness scores R² 0.13 on "
    "media adstocked at 0.5 with lags 0-4, under the 0.3 fixed before it was computed. Long "
    "memories (0.8 and 0.95, lags 0-13) were tried after the miss and failed their guard "
    "(test_long_mediator_memories_fail_their_guard). The route for such metrics is the "
    "readiness questionnaire's brand_metrics answer, which declares them as mediators "
    "(tests/test_questionnaire.py; plan change (e)). Flips only if the clean panel stays "
    "silent and awareness reaches 0.3."))
def test_business_d_awareness_is_found_undeclared(d_res):
    assert "awareness" in d_res["confounding.mediators"]["details"]["undeclared"]


def test_long_mediator_memories_fail_their_guard(tmp_path, monkeypatch):
    """Why the check keeps the short memory (plan, change (a)): with the long
    memories added, the clean panel's temperature is flagged, and business
    D's awareness still isn't. If either changes, revisit the decision."""
    monkeypatch.setattr(ck, "MEDIATOR_MEMORIES", ck.MEDIATOR_MEMORIES + ck.LONG_MEMORIES_REJECTED)
    clean = by_check(dg.diagnose(write(tmp_path, clean_panel())))["confounding.mediators"]
    assert clean["status"] == "warn" and "temperature" in clean["details"]["undeclared"]
    d = by_check(dg.diagnose(BD / "diagnosis" / "config.json"))["confounding.mediators"]["details"]
    assert d["r_squared"]["awareness"] < ck.MEDIATOR_R2
    assert d["best_memory"]["awareness"].startswith("decay 0.95")


# ------------------------------------------------------------- business E

def test_business_e_social_and_search_readouts_are_flagged(e_res):
    for test, kinds in (("e-social-double-quebec", {"driver_moved"}),
                        ("e-search-pause-west", {"driver_moved", "pre_trend"})):
        c = e_res[f"experiments.{test}"]
        assert c["status"] == "warn" and c["entries"] == ["experiment-readout-confounded"]
        assert kinds <= set(c["details"]["found"])
        assert c["details"]["pre_period_source"] == "record"
    # The record's pre-period gives the dataset's own readout figure.
    assert e_res["experiments.e-search-pause-west"]["details"]["pre_gap_drift_pct"] == -2.37
    assert "brand_consideration" in e_res["experiments.e-social-double-quebec"]["details"]["driver_z"]


def test_readout_falls_back_to_the_generic_pre_period(tmp_path):
    """A record without pre_period gets the generic rule, and says so."""
    import shutil

    exp = tmp_path / "experiments"
    shutil.copytree(BE / "experiments", exp)
    for f in exp.glob("*.json"):
        r = json.loads(f.read_text(encoding="utf-8"))
        r.pop("pre_period")
        f.write_text(json.dumps(r), encoding="utf-8")
    c = by_check(dg.diagnose(BE / "diagnosis" / "config.json", experiments=exp))["experiments.e-search-pause-west"]
    assert c["details"]["pre_period_source"].startswith("generic")
    assert "pre_trend" not in c["details"]["found"]                  # -0.01% on the generic pre-period


def test_registry_checks_the_pre_period():
    from rapid_mmm import registry

    rec = json.loads((BE / "experiments" / "e-search-pause-west.json").read_text(encoding="utf-8"))
    bad = dict(rec, pre_period={"start_date": rec["start_date"], "end_date": rec["end_date"]})
    with pytest.raises(ValueError, match="before the test starts"):
        registry.validate(bad)
    assert registry.validate(rec)["pre_period"] == rec["pre_period"]


def test_mediators_flag_business_e_organic_search(e_res):
    c = e_res["confounding.mediators"]
    assert c["status"] == "warn"
    assert "organic_search_clicks" in c["details"]["undeclared"]
    assert ck.MEDIATOR_WORDING in c["finding"]
    assert c["entries"] == ["control-is-a-mediator"]


def test_business_e_video_channels_are_named(e_res):
    pairs = {frozenset((q["a"], q["b"])) for q in e_res["collinearity.pairs"]["details"]["pairs"]}
    assert frozenset(("tv", "olv")) in pairs
    assert "vif-passes-but-pairs-are-inseparable" in e_res["collinearity.pairs"]["entries"]


def test_mediators_never_block():
    for res in (dg.diagnose(BE / "diagnosis" / "config.json"),):
        assert by_check(res)["confounding.mediators"]["status"] != "block"


# ------------------------------------------------------------- structure, one rule at a time

def _status(tmp_path, df, check, **cfg):
    return by_check(dg.diagnose(write(tmp_path, df, **cfg)))[check]


@pytest.mark.parametrize("weeks,status", [(40, "block"), (80, "warn"), (120, "pass")])
def test_history_tiers(tmp_path, weeks, status):
    df = clean_panel()
    keep = sorted(df.date.unique())[:weeks]
    assert _status(tmp_path, df[df.date.isin(keep)], "structure.history")["status"] == status


def test_missing_currency_warns(tmp_path):
    assert _status(tmp_path, clean_panel(), "structure.currency", currency=None)["status"] == "warn"


def test_gap_and_duplicate_block(tmp_path):
    df = clean_panel()
    assert _status(tmp_path / "gap", df.drop(index=5), "structure.gaps")["status"] == "block"
    dup = pd.concat([df, df.iloc[[7]]], ignore_index=True)
    assert _status(tmp_path / "dup", dup, "structure.duplicates")["status"] == "block"


def test_bad_values_block(tmp_path):
    df = clean_panel()
    df.loc[3, "tv_spend"] = -10.0
    res = dg.diagnose(write(tmp_path, df))
    assert by_check(res)["structure.values"]["status"] == "block"
    assert res["verdict"] == "not ready"
    assert by_check(res)["anomalies"]["status"] == "not applicable"


def test_cadence_blocks_on_non_weekly_dates(tmp_path):
    df = clean_panel()
    df["date"] = pd.to_datetime(df.date).dt.strftime("%Y-%m-01")    # monthly-looking dates, duplicated
    df = df.drop_duplicates(["date", "geo"])
    assert _status(tmp_path, df, "structure.cadence")["status"] == "block"


def test_monthly_column_warns_until_declared(tmp_path):
    df = clean_panel()
    df["price"] = df.groupby([df.geo, df.date.str[:7]]).price.transform("first")
    assert _status(tmp_path / "a", df, "structure.monthly_columns")["status"] == "warn"
    assert _status(tmp_path / "b", df, "structure.monthly_columns",
                   diagnosis={"monthly": ["price"]})["status"] == "pass"


def test_zero_spend_runs(tmp_path):
    df = clean_panel()
    dates = sorted(df.date.unique())
    dark = df.date.isin(dates[60:60 + ck.ZERO_RUN_WEEKS])
    df1 = df.copy()
    df1.loc[dark, "display_spend"] = 0.0
    assert _status(tmp_path / "a", df1, "structure.zero_spend")["status"] == "warn"
    df2 = df.copy()
    df2["display_spend"] = 0.0
    assert _status(tmp_path / "b", df2, "structure.zero_spend")["status"] == "block"


# ------------------------------------------------------------- the other checks on broken clean panels

def test_new_identifiability_rules_fire(tmp_path):
    df = clean_panel()
    on = df.display_spend > 0
    df.loc[on, "display_spend"] = 1000.0 * df.loc[on, "geo"].map(GEOS)       # one level, no variation
    res = by_check(dg.diagnose(write(tmp_path / "flat", df)))
    assert res["identifiability.spend_levels"]["status"] == "warn"
    assert res["identifiability.within_region"]["status"] == "warn"
    df = clean_panel()
    dates = sorted(df.date.unique())
    df.loc[~df.date.isin(dates[::12]), "display_spend"] = 0.0                  # on air 1 week in 12
    assert _status(tmp_path / "rare", df, "identifiability.weeks_on_air")["status"] == "warn"


def test_business_d_variation_stays_below_the_printed_limit(d_res):
    finding = d_res["identifiability.within_region"]["finding"]
    assert "OLV (cv 0.097)" in finding and "Display (cv 0.04)" in finding
    assert "(under 0.10)" in finding


@pytest.mark.parametrize("weeks,on,shown", [(156, 15, "9.6%"), (201, 20, "just under 10%")])
def test_weeks_on_air_stay_below_the_printed_limit(tmp_path, weeks, on, shown):
    df = clean_panel().iloc[:weeks].copy()
    df["geo"] = "north"
    df["date"] = pd.date_range("2023-01-02", periods=weeks, freq="7D").strftime("%Y-%m-%d")
    df["display_spend"] = np.where(np.arange(weeks) < on, 1000.0, 0.0)
    check = _status(tmp_path, df, "identifiability.weeks_on_air")
    assert f"Display in {shown} of weeks (under 10%)" in check["finding"]
    assert check["details"]["on_air_share"]["display"] == round(on / weeks, 3)


def test_pair_after_carryover_and_condition_number(tmp_path):
    df = clean_panel()
    df["social_spend"] = df.groupby("geo").tv_spend.shift(1).fillna(0.0) * 0.3   # social follows TV a week later
    res = by_check(dg.diagnose(write(tmp_path / "lag", df)))
    q = [q for q in res["collinearity.pairs"]["details"]["pairs"] if {q["a"], q["b"]} == {"tv", "social"}]
    # Within regions the pair is only seen after carryover (raw r under the bar).
    assert q and abs(q[0]["raw"]["within_geo"]) < ck.PAIR_WITHIN_R <= abs(q[0]["after_carryover"]["within_geo"])
    df = clean_panel()
    df["display_spend"] = df.tv_spend * 0.2 + df.search_spend * 0.5 + 1e-3 * df.social_spend
    res = by_check(dg.diagnose(write(tmp_path / "cond", df)))
    assert res["collinearity.condition_number"]["status"] == "warn"
    assert res["collinearity.vif"]["status"] == "warn" and "display" in res["collinearity.vif"]["finding"].lower()


@pytest.mark.parametrize("sizes, status, says", [
    ([1.049, 1.0], "pass", "Condition number 1.1:"), ([30.004, 1.0], "warn", "over 30)"), ([31.2, 1.0], "warn", "(condition number 31, over 30)")])
def test_the_condition_number_reads_the_same_in_the_text_and_the_details(tmp_path, monkeypatch, sizes, status, says):
    """The wizard's page writes it from the details, so it is rounded once."""
    monkeypatch.setattr(ck.np.linalg, "svd", lambda z, compute_uv: np.array(sizes))
    check = by_check(dg.diagnose(write(tmp_path / "x", clean_panel())))["collinearity.condition_number"]
    assert (check["status"], check["details"]["condition_number"]) == (status, round(sizes[0], 2)) and says in check["finding"]


def test_business_d_flights_run_in_high_weeks(d_res):
    c = d_res["identifiability.flight_timing"]
    assert c["status"] == "warn" and "TV's on-air weeks sell" in c["finding"]
    assert c["entries"] == ["flighted-channels-run-in-high-weeks"]


def test_temperature_following_channel(tmp_path):
    df = clean_panel()
    df["search_spend"] = 8000 * df.geo.map(GEOS) * (1 + 0.04 * df.temperature)
    c = _status(tmp_path, df, "confounding.demand_following")
    assert c["status"] == "warn" and "search" in c["details"]["temperature_r"]


def test_anomaly_explained_by_a_declared_driver(tmp_path):
    df = clean_panel()
    df["osa"] = 0.97 + np.random.default_rng(1).normal(0, 0.005, len(df))
    k = df.index[(df.geo == "south") & (df.date == "2024-06-03")][0]
    df.loc[k, "osa"], df.loc[k, "revenue"] = 0.5, df.loc[k, "revenue"] * 0.6
    cfg = dict(control_columns=["price", "temperature", "holiday"])
    flagged = _status(tmp_path / "a", df, "anomalies", **cfg)
    assert flagged["status"] == "warn"                                  # OSA isn't a driver here
    cfg = dict(control_columns=["price", "temperature", "holiday"],
               diagnosis={"drivers": ["price", "temperature", "holiday", "osa"]})
    c = _status(tmp_path / "b", df, "anomalies", **cfg)
    assert c["status"] == "pass" and c["details"]["events"] == []       # controlled for: not flagged


def test_only_a_low_event_at_a_declared_drivers_low_is_explained(tmp_path, monkeypatch):
    df = clean_panel()
    df["osa"] = 0.97 + np.random.default_rng(1).normal(0, 0.005, len(df))
    df.loc[(df.geo == "south") & (df.date == "2024-06-03"), "osa"] = 0.5
    ev = lambda geo, date, d: {"geo": geo, "first_week": date, "last_week": date, "direction": d,
                               "weeks": [{"geo": geo, "date": date, "z": -6.0, "residual_pct": -30.0}]}
    events = [ev("south", "2024-06-03", "low"), ev("north", "2024-06-03", "low"),
              ev("south", "2024-06-03", "high")]
    monkeypatch.setattr(ck.anomalies, "detect", lambda *a, **k: {
        "rule": "", "events": events, "largest_unflagged_abs_z": []})
    c = _status(tmp_path, df, "anomalies", control_columns=["price", "temperature", "holiday"],
                diagnosis={"drivers": ["price", "osa"]})
    assert [(e["geo"], e["direction"]) for e in c["details"]["explained"]] == [("south", "low")]
    assert c["details"]["explained"][0]["explained_by"] == ["osa"]
    assert len(c["details"]["events"]) == 2 and c["status"] == "warn"
    assert c["entries"] == ["low-osa-weeks-flagged-as-anomalies"]


# ------------------------------------------------------------- verdict, strict mode, the tool

def test_verdict_rules():
    st = lambda *s: [{"status": x} for x in s]
    assert dg.verdict(st("pass", "not applicable")) == "ready"
    assert dg.verdict(st("pass", "warn")) == "ready with caution"
    assert dg.verdict(st("warn", "block")) == "not ready"


def test_strict_hb_fit_refuses_data_that_is_not_ready(tmp_path, monkeypatch):
    from rapid_mmm import hb_export

    df = clean_panel()
    df.loc[3, "tv_spend"] = -10.0
    cfg = write(tmp_path / "data", df)
    monkeypatch.setattr(hb_export, "fit", lambda *a, **k: pytest.fail("sampled data that is not ready"))
    with pytest.raises(UserValueError, match="the tv_spend column has negative spend: -10.0 .row 5"):
        hb_export.main_fit(["--config", str(cfg), "--out", str(tmp_path / "out"), "--strict-data"])
    saved = json.loads((tmp_path / "out" / "diagnosis.json").read_text(encoding="utf-8"))
    assert saved["verdict"] == "not ready"


def test_strict_fit_runs_on_ready_data(tmp_path, monkeypatch):
    from rapid_mmm import hb_export

    cfg = write(tmp_path / "data", clean_panel())
    ran = []
    monkeypatch.setattr(hb_export, "fit", lambda *a, **k: ran.append(1) or (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        hb_export.main_fit(["--config", str(cfg), "--out", str(tmp_path / "out"), "--strict-data"])
    assert ran == [1]


def test_the_server_tool(monkeypatch):
    from rapid_mmm import server

    res = server.diagnose_data(str(BE / "diagnosis" / "config.json"), strict=True)
    assert res["verdict"] in dg.VERDICTS and res["strict"] == {"fit_allowed": res["verdict"] != "not ready"}
    assert res["data"]["config"] == "data/business_e/diagnosis/config.json"     # no local paths


# ------------------------------------------------------------- the move changed nothing

def test_moved_checks_still_write_the_committed_outputs(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import business_d_anomalies
    import business_e_readout_checks
    import data_checks

    business_e_readout_checks.main(tmp_path / "rc.json")
    assert (tmp_path / "rc.json").read_bytes() == (BE / "readout_checks.json").read_bytes()
    out = business_d_anomalies.detect(pd.read_csv(BD / "weekly.csv"))
    out["data"], out["written_by"] = "data/business_d/weekly.csv", "scripts/business_d_anomalies.py"
    committed = (BD / "anomaly_check.json").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert json.dumps(out, indent=1) + "\n" == committed
    import os
    cwd = os.getcwd()
    try:
        os.chdir(ROOT)
        data_checks.main(["data/business_e/configs/hb.json", str(tmp_path / "ec.json"), "--extra", "revenue"])
    finally:
        os.chdir(cwd)
    assert json.loads((tmp_path / "ec.json").read_text(encoding="utf-8")) == \
        json.loads((BE / "checks.json").read_text(encoding="utf-8"))["main"]


# ------------------------------------------------------------- design_experiment and anomalies

def test_design_warns_when_d_outage_falls_in_what_it_leans_on():
    """Business D's outage (Southwest Ontario, 2024-09-02 to 09-16): with a
    70-week matching pre-period it falls inside it; with the default 26 it
    doesn't, and only the Calgary spike (2025-07-07) does."""
    from rapid_mmm.design import design_experiment
    from rapid_mmm.geo_data import load_workspace_panel
    from rapid_mmm.results import MMMResults

    panel = load_workspace_panel(BD)
    models = {"hb": MMMResults.load(BD / "hb_plan")}
    events = dg.anomaly_events(BD / "diagnosis" / "config.json")
    assert {(e["geo"], e["first_week"]) for e in events} == {("on_southwest", "2024-09-02"),
                                                              ("ab_calgary", "2025-07-07")}
    kw = dict(design="go_dark", channel="tv", weeks=8, n_sims=300, suggest=False, seed=0, anomalies=events)
    long = design_experiment(models, panel, pre_weeks=70, **kw)
    hit = {a["geo"]: a for a in long["anomalies_in_design"]}
    assert "the matching pre-period" in hit["on_southwest"]["in"]
    assert any("on_southwest" in w and "2024-09-02 to 2024-09-16" in w for w in long["warnings"])
    short = design_experiment(models, panel, **kw)
    pre = {a["geo"] for a in short["anomalies_in_design"] if "the matching pre-period" in a["in"]}
    assert pre == {"ab_calgary"}
    none = design_experiment(models, panel, **{**kw, "anomalies": None})
    assert none["anomalies_in_design"] == []


# ------------------------------------------------------------- wording (0.12.2)
BC = ROOT / "data" / "business_c"


def test_business_cs_findings_name_no_other_business():
    """A finding on business C said "business D's awareness" (the readiness
    check's reason, written from D's miss): a reader's own data check names
    no other sample."""
    res = dg.diagnose(BC / "diagnosis" / "config.json")
    readiness = [c for c in res["checks"] if c["check"] == "readiness.questionnaire"]
    assert readiness and ck.NO_QUESTIONNAIRE in readiness[0]["finding"]   # the text that named D
    named = [(c["check"], m) for c in res["checks"]
             for m in re.findall(r"\b[Bb]usiness [A-Z]\b|\bsample [A-Z]\b", c["finding"])
             if not m.endswith(" C")]
    assert named == []


def warn(n: int) -> list[dict]:
    return [{"status": "warn", "finding": f"warning {i}."} for i in range(n)]


def block(n: int) -> list[dict]:
    return [{"status": "block", "finding": f"block {i}."} for i in range(n)]


def test_the_summary_counts_findings_in_the_singular_and_plural():
    assert dg.summary("ready with caution", warn(1))[0] == \
        "The data can be modelled with caution: 1 finding to weigh, none blocking."
    assert dg.summary("ready with caution", warn(4))[0] == \
        "The data can be modelled with caution: 4 findings to weigh, none blocking."
    assert dg.summary("not ready", block(1))[0] == "The data are not ready to model: 1 blocking finding to fix first."
    assert dg.summary("not ready", block(2) + warn(1))[0] == \
        "The data are not ready to model: 2 blocking findings to fix first, and 1 to weigh."


def test_no_data_check_text_writes_a_plural_as_s_in_brackets():
    """"4 finding(s)": every count in the data check's text takes its own
    singular or plural (diagnose.count). Only string literals are read, f-string
    parts included, so code such as len(s) isn't counted."""
    import ast
    found = []
    for p in sorted((ROOT / "src" / "rapid_mmm" / "diagnose").glob("*.py")):
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and re.search(r"[a-z]\(s\)", node.value):
                found.append((p.name, node.lineno, node.value[:60]))
    assert found == []
    assert re.search(r"[a-z]\(s\)", "4 finding(s) to weigh"), "the pattern is broken"


def test_count_says_one_and_many():
    assert ck.count(1, "event") == "1 event" and ck.count(3, "event") == "3 events"
    assert ck.count(1, "geo-week row") == "1 geo-week row" and ck.count(0, "geo") == "0 geos"
