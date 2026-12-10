"""Sample business D matches its spec, and truth.json is internally consistent.

Business D (scripts/generate_business_d.py, docs/datasets/business_d.md) is
the flagship simulated dataset: 18 Canadian regions, 156 weeks, seven
channels, controls, a brand-awareness pathway and two anomalies. These
tests check that the committed files are what the generator writes, that
the data has the designed properties (calendars, budgets, which curves can
and can't be identified, anomalies), and that truth.json's ROIs mean what
the exporters' ROIs mean: switch-off over the same weeks and geos.
"""

from __future__ import annotations

import csv
import datetime
import json
import sys
from collections import defaultdict
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data" / "business_d"
sys.path.insert(0, str(ROOT / "scripts"))
import generate_business_d as gd  # noqa: E402

TRUTH = json.loads((D / "truth.json").read_text(encoding="utf-8"))
SPEND_COLS = [f"{c}_spend" for c in gd.CHANNELS]


def _rows():
    with open(D / "weekly.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


ROWS = _rows()


def _grid(col: str) -> np.ndarray:
    """(geo, week) array of a column, geos in generator order."""
    weeks = sorted({r["date"] for r in ROWS})
    out = np.zeros((len(gd.GEO_CODES), len(weeks)))
    for r in ROWS:
        out[gd.GEO_CODES.index(r["geo"]), weeks.index(r["date"])] = float(r[col])
    return out


@pytest.fixture(scope="module")
def roi():
    return gd.roi_truth()


# ---------------------------------------------------------- committed files

def test_committed_files_are_what_the_generator_writes(tmp_path):
    sim = gd.simulate()
    gd.write_csv(tmp_path / "w.csv", sim)
    gd.write_geos(tmp_path / "g.csv")
    for new, old in ((tmp_path / "w.csv", D / "weekly.csv"), (tmp_path / "g.csv", D / "geos.csv")):
        assert new.read_bytes().replace(b"\r\n", b"\n") == old.read_bytes().replace(b"\r\n", b"\n")
    _same_truth(json.loads(json.dumps(gd.truth(sim))), TRUTH)


def _same_truth(new, old, path="truth"):
    """truth.json as the generator writes it now: same keys, lengths,
    strings and ints exactly; floats to rel 1e-9 (abs 1e-12), since their
    last digits move across numpy/pandas versions (finite-difference mROIs
    by about 1e-12). Fails naming the path that differs."""
    if isinstance(old, dict):
        assert isinstance(new, dict) and sorted(new) == sorted(old), (path, sorted(set(new) ^ set(old)))
        for k in old:
            _same_truth(new[k], old[k], f"{path}.{k}")
    elif isinstance(old, list):
        assert isinstance(new, list) and len(new) == len(old), (path, "length")
        for i, (a, b) in enumerate(zip(new, old)):
            _same_truth(a, b, f"{path}[{i}]")
    elif isinstance(old, float) or isinstance(new, float):
        assert not isinstance(old, bool) and not isinstance(new, bool), path
        assert new == pytest.approx(old, rel=1e-9, abs=1e-12), (path, new, old)
    else:
        assert type(new) is type(old) and new == old, (path, new, old)


def test_seed_is_the_one_the_docs_state():
    card = (ROOT / "docs" / "datasets" / "business_d.md").read_text(encoding="utf-8")
    assert gd.SEED == TRUTH["seed"] == 9201
    assert "9201" in card


# ---------------------------------------------------------------- the panel

def test_panel_is_156_consecutive_mondays_by_18_geos():
    weeks = sorted({r["date"] for r in ROWS})
    assert len(weeks) == 156 and weeks[0] == "2023-01-02"
    days = [datetime.date.fromisoformat(w) for w in weeks]
    assert all(d.weekday() == 0 for d in days)
    assert all((b - a).days == 7 for a, b in zip(days, days[1:]))
    cells = {(r["geo"], r["date"]) for r in ROWS}
    assert len(cells) == len(ROWS) == 156 * 18
    assert {r["geo"] for r in ROWS} == set(gd.GEO_CODES)
    assert list(ROWS[0]) == ["date", "geo", "revenue", *SPEND_COLS, "price", "promo_acv",
                             "distribution_acv", "holiday", "temperature", "awareness"]


def test_geos_have_populations_and_cover_every_province():
    with open(D / "geos.csv", newline="", encoding="utf-8") as f:
        geos = list(csv.DictReader(f))
    assert [g["geo"] for g in geos] == list(gd.GEO_CODES)
    pop = sum(int(g["population"]) for g in geos)
    assert 35e6 < pop < 40e6
    provs = {p for g in geos for p in g["province"].split("/")}
    assert provs == {"ON", "QC", "BC", "AB", "MB", "SK", "NS", "NB", "NL", "PE"}


def test_every_year_spends_its_annual_budget():
    for c in gd.CHANNELS:
        s = _grid(f"{c}_spend")
        assert (s >= 0).all()
        for y in range(3):
            assert s[:, 52 * y:52 * (y + 1)].sum() == pytest.approx(gd.ANNUAL_BUDGET[c], abs=10.0)


def test_flighted_channels_are_on_air_exactly_in_their_planned_weeks():
    provinces = [g[2] for g in gd.GEOS]
    for c, flights in (("tv", gd.TV_FLIGHTS), ("olv", gd.olv_flights()),
                       ("audio", gd.AUDIO_FLIGHTS), ("influencer", gd.INFLUENCER_BURSTS)):
        planned = np.zeros((18, 156), dtype=bool)
        for year, wk, n, weight, regional in flights:
            k = 52 * (year - 2023) + wk
            for gi, p in enumerate(provinces):
                if weight * regional.get(p, 1.0) > 0:
                    planned[gi, k:k + n] = True
        assert ((_grid(f"{c}_spend") > 0) == planned).all(), c
        cal = TRUTH["calendars"][c]
        assert [(r["week"], r["weeks"], r["weight"]) for r in cal] == \
               [(52 * (y - 2023) + w, n, wt) for y, w, n, wt, _ in flights]
    # The Atlantic provinces sit out one TV flight: a planned regional dark period.
    tv = _grid("tv_spend")
    atlantic = [i for i, g in enumerate(gd.GEOS) if g[2] in ("NS", "NB", "NL/PE")]
    k = 52 * 2 + 34
    assert (tv[atlantic, k:k + 3] == 0).all() and (tv[0, k:k + 3] > 0).all()


def test_social_runs_at_its_four_planned_quarterly_levels():
    nat = _grid("social_spend").sum(axis=0)
    for y, levels in gd.SOCIAL_LEVELS.items():
        q = [nat[52 * (y - 2023) + 13 * i: 52 * (y - 2023) + 13 * (i + 1)].mean() for i in range(4)]
        ratio = np.array(q) / np.mean(q)
        assert np.allclose(ratio, np.array(levels) / np.mean(levels), rtol=0.12), (y, ratio)


# ------------------------------------------------------- designed identification

def test_identification_is_as_designed():
    """The properties docs/datasets/business_d.md promises, from the data."""
    ident = TRUTH["identification"]
    for c in gd.CHANNELS:
        assert ident[c] == pytest.approx(gd.identification_stats()[c])
        assert ident[c]["designed"] == gd.IDENTIFICATION[c]["designed"]
    # Identifiable: on-air spend levels span at least 2x (the repo's spend-level rule).
    for c in ("tv", "social"):
        assert ident[c]["national_on_air_p90_over_p10"] >= 2.0, c
    # Not identifiable: display's weekly spend barely moves.
    assert ident["display"]["national_on_air_p90_over_p10"] < 1.15
    assert ident["display"]["national_on_air_cv"] < 0.05
    # Confounded: search spend moves with baseline demand.
    assert ident["search"]["corr_with_baseline_sales"] > 0.8
    # Social's levels don't follow the season.
    assert abs(ident["social"]["corr_with_baseline_sales"]) < 0.3
    # Not measurable: influencer is under 2% of the budget, in a few bursts.
    assert ident["influencer"]["share_of_budget"] < 0.02
    assert ident["influencer"]["on_air_weeks"] <= 20
    # Online video mostly runs with TV, with some solo weeks.
    assert 0.4 < ident["olv"]["corr_with_tv"] < 0.9 and ident["olv"]["solo_weeks"] >= 10


# ------------------------------------------------------------------- controls

def test_controls_are_plausible_and_the_holiday_column_matches_the_calendar():
    price, promo, dist = _grid("price"), _grid("promo_acv"), _grid("distribution_acv")
    assert (price > 2).all() and (price < 4.5).all()
    assert (promo >= 0).all() and (promo <= 95).all()
    assert 0.15 < (promo > 0).mean() < 0.45
    assert (dist > 50).all() and (dist <= 100).all()
    temp = _grid("temperature")
    assert -35 < temp.min() and temp.max() < 35
    winter = [k for k, d in enumerate(sorted({r["date"] for r in ROWS})) if d[5:7] in ("01", "02")]
    summer = [k for k, d in enumerate(sorted({r["date"] for r in ROWS})) if d[5:7] in ("07",)]
    assert temp[:, winter].mean() < 0 < 15 < temp[:, summer].mean()
    expected = np.zeros((18, 156), dtype=int)
    for h in TRUTH["holidays"]:
        for gi, g in enumerate(gd.GEOS):
            if h["provinces"] == "all" or g[2] in h["provinces"]:
                expected[gi, h["week"]] = 1
    assert (_grid("holiday").astype(int) == expected).all()
    names = defaultdict(list)
    for h in TRUTH["holidays"]:
        names[h["name"]].append(h["date"])
    assert names["victoria_day"] == ["2023-05-22", "2024-05-20", "2025-05-19"]
    assert names["good_friday"] == ["2023-04-07", "2024-03-29", "2025-04-18"]
    assert names["thanksgiving"] == ["2023-10-09", "2024-10-14", "2025-10-13"]


def test_promotions_lower_the_shelf_price():
    price, promo = _grid("price"), _grid("promo_acv")
    for gi in range(18):
        on, off = promo[gi] > 0, promo[gi] == 0
        assert price[gi, on].mean() < price[gi, off].mean()


def test_observed_awareness_tracks_the_true_awareness():
    obs = _grid("awareness")
    true = gd._structure()["awareness"][:, :156]
    assert ((obs >= 0) & (obs <= 1)).all()
    assert abs(obs.mean() - true.mean()) < 0.02
    big = [gd.GEO_CODES.index(g) for g in ("on_toronto", "qc_montreal", "bc_vancouver")]
    for gi in big:
        assert np.corrcoef(obs[gi, 3:], true[gi, 3:])[0, 1] > 0.5


def test_the_anomalies_are_in_the_data():
    rev = _grid("revenue")
    weeks = sorted({r["date"] for r in ROWS})
    out = TRUTH["anomalies"][0]
    gi = gd.GEO_CODES.index(out["geo"])
    ks = [weeks.index(d) for d in out["weeks"]]
    around = rev[gi, [ks[0] - 2, ks[0] - 1, ks[-1] + 1, ks[-1] + 2]].mean()
    assert rev[gi, ks].mean() / around < 0.7
    spike = TRUTH["anomalies"][1]
    gi, k = gd.GEO_CODES.index(spike["geo"]), weeks.index(spike["week"])
    assert rev[gi, k] / rev[gi, [k - 2, k - 1, k + 1, k + 2]].mean() > 1.3


# --------------------------------------------------------------- truth.json

def test_direct_roi_hits_its_target_exactly_without_noise(roi):
    for c in gd.CHANNELS:
        assert roi["direct_noise_free"][c] == pytest.approx(gd.ROI_DIRECT_TARGET[c], rel=1e-12)
        assert TRUTH["roi_direct_target"][c] == gd.ROI_DIRECT_TARGET[c]


def test_truth_json_rois_are_switch_off_over_all_weeks_and_geos(roi):
    assert roi["weeks"] == TRUTH["history"]["weeks"] == 156
    for key in ("direct", "switch_off", "brand_in_window", "long_term", "mroi_direct",
                "mroi_switch_off"):
        for c in gd.CHANNELS:
            assert TRUTH[f"roi_{key}" if not key.startswith("mroi") else key][c] == \
                pytest.approx(roi[key][c], rel=1e-9), (key, c)   # mROIs are finite differences
    for c in gd.CHANNELS:
        assert TRUTH["spend_history"][c] == pytest.approx(_grid(f"{c}_spend").sum(), rel=1e-12)
    assert TRUTH["revenue_history"] == pytest.approx(_grid("revenue").sum(), rel=1e-8)


def test_switch_off_is_the_direct_effect_plus_the_brand_effect(roi):
    """Channels that build no brand lose only their direct term when switched
    off; brand channels lose more, and more again over the long term."""
    for c in gd.CHANNELS:
        if c in gd.BRAND_CHANNELS:
            assert roi["brand_in_window"][c] > 0.2 * roi["direct"][c], c
            assert roi["long_term"][c] > roi["switch_off"][c], c
        else:
            assert roi["switch_off"][c] == pytest.approx(roi["direct"][c], rel=1e-10), c
            # Only the direct carryover past week 156 is added.
            assert roi["long_term"][c] == pytest.approx(roi["switch_off"][c], rel=0.01), c


def test_switch_off_losses_add_up_to_switching_all_media_off():
    """No synergy and a linear brand pathway: each channel's switch-off loss
    sums exactly to the all-media loss, and the decomposition adds to 1."""
    full = gd.simulate()["revenue"].sum()
    lost_all = full - gd.simulate(off_all=gd.CHANNELS)["revenue"].sum()
    lost_each = sum(full - gd.simulate(off_all=(c,))["revenue"].sum() for c in gd.CHANNELS)
    assert lost_each == pytest.approx(lost_all, rel=1e-9)
    in_truth = sum(TRUTH["roi_switch_off"][c] * TRUTH["spend_history"][c] for c in gd.CHANNELS)
    assert in_truth == pytest.approx(lost_all, rel=1e-9)
    dec = TRUTH["decomposition_history"]
    assert dec["all_media_switch_off"] == pytest.approx(
        sum(dec["direct"].values()) + dec["brand_from_media"], rel=1e-12)


def test_adstock_convention_is_stated_and_holds():
    for c in gd.CHANNELS:
        a = TRUTH["adstock"][c]
        alpha, L = gd.ADSTOCK[c]
        w = np.array(a["weights"])
        assert len(w) == a["n_weights"] == L == a["pymc_marketing"]["l_max"]
        assert a["meridian"]["max_lag"] == L - 1
        assert w.sum() == pytest.approx(1.0, rel=1e-12)
        assert np.allclose(w[1:] / w[:-1], alpha)
        impulse = np.zeros((1, 30))
        impulse[0, 5] = 1.0
        assert np.allclose(gd._adstock(impulse, c)[0, 5:5 + L], w)
        assert gd._adstock(impulse, c)[0, 5 + L:].sum() == 0


def test_curves_pass_through_the_switch_off_roi_at_today_s_spend():
    for c in gd.CHANNELS:
        rows = {r["multiplier"]: r for r in TRUTH["curves"][c]}
        assert rows[1.0]["incremental_total"] / rows[1.0]["spend"] == pytest.approx(
            TRUTH["roi_switch_off"][c], rel=1e-9)
        inc = [rows[m]["incremental_total"] for m in sorted(rows)]
        assert all(b > a for a, b in zip(inc, inc[1:])), c


def test_brand_pathway_reaches_its_designed_steady_state():
    s = gd._structure()
    bp = TRUTH["brand_pathway"]
    lift = np.array(list(bp["a0_by_geo"].values())) - np.array(list(bp["floor_by_geo"].values()))
    assert np.average(lift, weights=s["share"]) == pytest.approx(gd.AWARENESS_LIFT, rel=0.15)
    assert bp["theta"] * gd.AWARENESS_LIFT == pytest.approx(gd.BRAND_SALES, rel=1e-12)
    assert bp["half_life_weeks"] == pytest.approx(19.5, abs=0.2)


def test_every_planned_window_has_its_lift_in_truth():
    """Each regional TV flight and each social level change is listed, with
    geos and weeks from the calendars and lift in the spend change's direction."""
    wins = {w["id"]: w for w in TRUTH["planned_windows"]}
    regional = [f for f in gd.TV_FLIGHTS if f[4]]
    assert sum(w["channel"] == "tv" for w in wins.values()) == len(regional) == 3
    assert sum(w["channel"] == "social" for w in wins.values()) == 11
    for year, wk, n, _, reg in regional:
        k = 52 * (year - 2023) + wk
        w = next(w for w in wins.values() if w["channel"] == "tv"
                 and w["changed_weeks"]["panel_weeks"][0] == k)
        assert w["changed_weeks"]["n"] == n
        assert set(w["geos"]) == {g[0] for g in gd.GEOS if g[2] in reg}
        assert w["kind"] == ("go_dark" if set(reg.values()) == {0.0} else "spend_change")
    for w in wins.values():
        assert w["measured_weeks"]["n"] == w["changed_weeks"]["n"] + gd.ADSTOCK[w["channel"]][1] - 1
        assert np.sign(w["lift"]) == np.sign(w["spend_change"]) != 0, w["id"]
    dark = next(w for w in wins.values() if w["kind"] == "go_dark")
    assert dark["spend_actual"] == 0 and dark["spend_change"] < 0


def test_a_window_s_lift_recomputes_from_the_generator():
    """The Atlantic TV go-dark, rebuilt by hand: the treated geo-weeks get
    the flight's weight times the same split, jitter and year scale; the
    noise-free lift over the dark weeks plus 12 cool-down weeks matches."""
    w = next(w for w in TRUTH["planned_windows"] if w["kind"] == "go_dark")
    s = gd._structure()
    parts = s["parts"]["tv"]
    year, wk, n, weight, _ = next(f for f in gd.TV_FLIGHTS if 0.0 in f[4].values())
    k0 = 52 * (year - 2023) + wk
    geos = [gd.GEO_CODES.index(g) for g in w["geos"]]
    cf = s["spend"]["tv"].copy()
    for gi in geos:
        for k in range(k0, k0 + n):
            cf[gi, k] = round(weight * parts["split"][gi] * parts["jitter"][gi, k]
                              * parts["year_scale"][year - 2023], 2)
    T = gd.N_HIST + gd.N_TAIL
    a = gd.simulate(observed=False, weeks=T)["revenue"]
    b = gd.simulate(observed=False, weeks=T, spend_override={"tv": cf})["revenue"]
    end = k0 + n + 12
    assert float((a[geos, k0:end] - b[geos, k0:end]).sum()) == pytest.approx(w["lift"], rel=1e-12)
    assert float(-cf[geos, k0:k0 + n].sum()) == pytest.approx(w["spend_change"], rel=1e-12)
    # Not ROI x spend: the window's own lift differs from either ROI times its spend change.
    for key in ("roi_switch_off", "roi_direct"):
        assert abs(w["lift"] - TRUTH[key]["tv"] * w["spend_change"]) > 0.05 * abs(w["lift"])


# ------------------------------------------------------- workspace and configs

def test_workspace_and_fit_configs_load():
    from rapid_mmm.geo_data import load_workspace_panel
    panel = load_workspace_panel(D)
    assert panel.n_weeks == 156 and len(panel.geos) == 18
    assert set(panel.spend) == set(gd.CHANNELS)
    configs = sorted((D / "configs").glob("*.json"))
    assert {p.stem for p in configs} >= {"hb", "pymc", "meridian"}
    for p in configs:
        cfg = json.loads(p.read_text(encoding="utf-8"))
        if "coord_to_columns" in cfg:  # Meridian: checked in its own test
            continue
        assert "awareness" not in cfg["control_columns"], p.name  # a mediator, not a control
        assert "analysis_period" not in cfg and "holdout" not in cfg, p.name
        assert set(cfg["channel_columns"].values()) == set(gd.CHANNELS), p.name
        assert cfg["model_spec"]["l_max"] == max(L for _, L in gd.ADSTOCK.values()), p.name
    from rapid_mmm.hb_export import parse_hb_config, read_panel
    spec = parse_hb_config(json.loads((D / "configs" / "hb.json").read_text(encoding="utf-8")),
                           D / "configs")
    assert len(read_panel(spec)["dates"]) == 156


# ------------------------------------------------------- recovery scoring

def test_recovery_judges_by_the_convergence_standard_not_the_engine_label():
    import business_d_recovery as rec
    # An older engine labelled R-hat 3.80 "Usable with caution"; the standard fails it.
    health = {"verdict": "Usable with caution", "status": "REVIEW",
              "checks": [{"name": "Convergence", "status": "FAIL"},
                         {"name": "Divergences", "status": "PASS"}]}
    judged, why = rec.judged_by_standard(health)
    assert not judged and why == ["Convergence: FAIL"]
    ok = {"verdict": "Reliable", "status": "PASS",
          "checks": [{"name": c, "status": "PASS"} for c in rec.SAMPLING_CHECKS]}
    assert rec.judged_by_standard(ok) == (True, [])


def test_recovery_scores_p1_p2_against_direct_roi_with_switch_off_as_reference():
    import business_d_recovery as rec
    split = TRUTH["roi_split"]
    # Intervals that hold each channel's direct ROI but not its switch-off ROI
    # (every brand channel has switch-off well above direct).
    rows = {}
    for c in gd.CHANNELS:
        d, so = split[c]["direct"], split[c]["switch_off"]
        lo, hi = 0.9 * d, 1.05 * d
        rows[c] = {"covers_direct": lo <= d <= hi, "covers_switch_off": lo <= so <= hi}
    direct, ref = rec._coverage(rows, "covers_direct"), rec._coverage(rows, "covers_switch_off")
    assert direct["P1_tv_and_social_covered"] and direct["P2_at_least_5_of_7_covered"]
    assert ref["P1_tv_and_social_covered"] is False and set(ref["covered"]) == {"search", "display"}
    plan = json.loads((D / "fit_plan.json").read_text(encoding="utf-8"))
    assert "direct" in plan["criteria_revisions"][-1]["pass_criteria_as_revised"]["P1"]

    # On a saved export: coverage is computed against each channel's direct
    # ROI, the switch-off check sits under the reference block.
    out = rec.recovery(D / "hb_fit")
    for c, r in out["channels"].items():
        lo, hi = r["roi_ci"]
        assert r["true_direct"] == split[c]["direct"]
        assert r["covers_direct"] == (lo <= split[c]["direct"] <= hi), c
        assert r["covers_switch_off"] == (lo <= split[c]["switch_off"] <= hi), c
    assert out["pass_criteria"]["covered"] == [c for c, r in out["channels"].items()
                                               if r["covers_direct"]]
    assert out["switch_off_reference"]["covered"] == [c for c, r in out["channels"].items()
                                                      if r["covers_switch_off"]]
    # hb on business D failed convergence (R-hat 1.53, ESS 7): reported, not judged.
    assert out["pass_criteria"]["judged"] is False


# ------------------------------------------------------- Meridian (fitted off this laptop)

def test_meridian_config_follows_the_fitting_plan():
    """configs/meridian.json: the plan's point 7 and R23 condition 2."""
    import business_d_meridian_data as md
    cfg = json.loads((D / "configs" / "meridian.json").read_text(encoding="utf-8"))
    cols = cfg["coord_to_columns"]
    hb = json.loads((D / "configs" / "hb.json").read_text(encoding="utf-8"))
    # Same channels and controls as the other engines, plus the anomaly indicators.
    assert set(cfg["media_to_channel"].values()) == set(gd.CHANNELS)
    assert cols["media"] == cols["media_spend"] == list(cfg["media_to_channel"])
    ind = md.indicators(json.loads((D / "anomaly_check.json").read_text(encoding="utf-8")))
    assert cols["controls"] == hb["control_columns"] + [i["name"] for i in ind]
    assert "awareness" not in cols["controls"]  # a mediator, not a control
    # One quarter: 13 adstock weights (max_lag + 1), as hb and PyMC-Marketing's l_max.
    assert cfg["model_spec"]["max_lag"] + 1 == hb["model_spec"]["l_max"] == 13
    # Baseline speed: one quarter between knots, as hb and PyMC-Marketing (R23 cond. 2).
    # Meridian 2.2.2 places integer knots with linspace over both end weeks.
    knots = cfg["model_spec"]["knots"]
    assert knots == 13 and abs((gd.N_HIST - 1) / (knots - 1) - 13) < 0.5
    assert cfg["model_spec"]["media_prior_type"] == "roi"  # Meridian's default ROI prior
    assert "prior" not in cfg["model_spec"]  # no truth-derived prior (ground rule 1)
    assert cfg["sampling"]["seed"] == 1 and cfg["experiments"] is False
    assert cfg["csv_path"] == "data/business_d/meridian_weekly.csv"


def test_meridian_csv_is_weekly_plus_population_and_indicators():
    import business_d_meridian_data as md
    fields, rows = md.build()
    with open(D / "meridian_weekly.csv", newline="", encoding="utf-8") as f:
        committed = list(csv.DictReader(f))
    assert committed == rows and list(committed[0]) == fields  # the script's output
    assert "awareness" not in fields
    pops = {r["geo"]: r["population"] for r in csv.DictReader(
        open(D / "geos.csv", newline="", encoding="utf-8"))}
    ind = md.indicators(json.loads((D / "anomaly_check.json").read_text(encoding="utf-8")))
    assert len(ind) == 4 and {i["direction"] for i in ind} == {"low", "high"}
    for src, r in zip(ROWS, committed):
        assert {k: src[k] for k in src if k != "awareness"} == {k: r[k] for k in src
                                                                 if k != "awareness"}
        assert r["population"] == pops[r["geo"]]
        for i in ind:
            assert r[i["name"]] == ("1" if (r["geo"], r["date"]) == (i["geo"], i["date"])
                                    else "0")


def test_meridian_fit_script_check_passes_without_meridian():
    import business_d_meridian as bdm
    out = bdm.check()
    assert (out["geos"], out["weeks"], out["channels"]) == (18, 156, 7)
    assert out["adstock_weights"] == 13 and out["knots"] == 13
    assert out["knot_spacing_weeks"] == 12.9
