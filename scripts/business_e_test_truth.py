"""Business E: the generator's true lift for each regional test, for the
exact test (region, weeks, spend change), to check a readout against; and
what else moved in the test region between the readout's pre and post weeks.

Usage: python scripts/business_e_test_truth.py WORK_DIR   (WORK_DIR from business_e_generate.py)

Runs the v6 generator in process (as business_e_truth.py does) and rebuilds
the tested channel's planted terms in the test region with the test undone
in the test weeks:

- a scale test: observed spend ÷ the test's multiplier;
- a pause (go-dark): the spend the pause removed is unknown, so it is
  estimated as the records estimate it: per product (and message theme),
  the region's share of the other regions' spend over the 26 weeks before,
  times their spend in each test week.

Rebuilt: the channel's own term (per message theme for TV, with each theme's
decay), the synergy terms it takes part in, and for TV the brand-story
pathway (regional brand-story spend -> awareness -> consideration -> sales).
Everything the generator scales by (B, reference stocks, half-saturation,
decay) is held at the full run's values. Effects enter sales in log units,
so the lift is net sales × (1 − exp(−Δ)) over the region's products.

The readout (generator/05_did_experiments.py) compares the post weeks (test
+ 2) with 8 earlier weeks; ``drivers`` gives, in log points, how much each
planted term moved in the test region against the controls between those
weeks (difference in differences of the term's mean over products).
Spend changes are in the cleaned data's units (Mc), which the models see.

Writes data/business_e/test_truth.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
OUT = ROOT / "data" / "business_e" / "test_truth.json"
EXP = ROOT / "data" / "business_e" / "experiments"
EXTRA_WEEKS = 2          # the readout's post-period: test weeks + 2 (05_did_experiments.py)
PRE_WEEKS = 26           # the records' pre-period for a pause's counterfactual
# id, generator channel, region, how the test changed spend (a multiplier, or "pause").
TESTS = [("e-social-double-quebec", "Paid Social", "Quebec", 2.0),
         ("e-tv-go-dark-atlantic", "TV", "Atlantic", "pause"),
         ("e-search-pause-west", "Paid Search", "West", "pause")]


def _series(s, weeks) -> np.ndarray:
    return s.reindex(weeks, fill_value=0).values.astype(float)


def counterfactual(region_s: np.ndarray, others_s: np.ndarray, start: int, weeks: int, how) -> np.ndarray:
    out = region_s.copy()
    w = slice(start, start + weeks)
    if how == "pause":
        assert region_s[w].sum() == 0, "a paused region should have no spend in the test weeks"
        pre = slice(start - PRE_WEEKS, start)
        ratio = region_s[pre].sum() / others_s[pre].sum() if others_s[pre].sum() > 0 else 0.0
        out[w] = ratio * others_s[w]
    else:
        out[w] = region_s[w] / how
    return out


def test_delta(g: dict, comp: dict, channel: str, region: str, start: int, weeks: int, how) -> tuple[dict, float]:
    """Log-unit effect of the test on each product in the region, and the
    generator-unit spend change (observed minus counterfactual)."""
    adstock, hill, NW, W, REG = g["adstock"], g["hill"], g["NW"], g["weeks"], g["REG"]
    others = [r for r in REG if r != region]
    msg = g["LAYERS"]["messaging"] and channel in g["MSG_CH"]
    themes = g["THEMES"] if msg else [None]

    def own(p, r, th):
        try:
            return _series(g["own_th"].loc[(channel, th, p, r)] if th else g["own"].loc[(channel, p, r)], W)
        except KeyError:
            return np.zeros(NW)

    delta, change, story_change = {}, 0.0, np.zeros(NW)
    for p in g["prods"]:
        k = (p, region)
        full = {th: own(p, region, th) for th in themes}
        cf = {th: counterfactual(full[th], sum(own(p, r, th) for r in others), start, weeks, how)
              for th in themes}
        tot_full, tot_cf = sum(full.values()), sum(cf.values())
        change += float((tot_full - tot_cf).sum())
        d = np.zeros(NW)
        if msg:
            for th in themes:
                ft_all = {}
                for q in g["prods"]:
                    for r in REG:
                        s = own(q, r, th)
                        st = adstock(s, g["MSG_DECAY"][channel][th])
                        ref = st[s > 0].mean() if (s > 0).any() else 1
                        ft_all[(q, r)] = (hill(st / ref, g["HALF_SAT"][channel]), ref)
                sh_t = g["own_th"].loc[(channel, th)].sum() / g["paid_ml"].sum()
                share = g["ROI"][channel] * g["MSG_ROI"][th] * .75 * sh_t / 12.0
                B = share / np.mean([f.mean() for f, _ in ft_all.values()])
                f_full, ref = ft_all[k]
                f_cf = hill(adstock(cf[th], g["MSG_DECAY"][channel][th]) / ref, g["HALF_SAT"][channel])
                d += B * (f_full - f_cf)
                if th == "Brand story":
                    story_change += (full[th] - cf[th]) / g["POPSH"][region]
        else:
            f_full = g["FEAT"][channel][k]
            stock = adstock(tot_full, g["DECAY"][channel])
            ref = stock[tot_full > 0].mean()
            f_cf = hill(adstock(tot_cf, g["DECAY"][channel]) / ref, g["HALF_SAT"][channel])
            if f_full.mean() > 0:                       # a product with no spend has no term
                d += comp["perf"][channel][k].mean() / f_full.mean() * (f_full - f_cf)
        # Synergy: built on the channel's total own spend (FEAT), whatever its themes.
        f_full = g["FEAT"][channel][k]
        stock = adstock(tot_full, g["DECAY"][channel])
        ref = stock[tot_full > 0].mean() if (tot_full > 0).any() else 1
        assert np.allclose(f_full, hill(stock / ref, g["HALF_SAT"][channel]))
        f_cf = hill(adstock(tot_cf, g["DECAY"][channel]) / ref, g["HALF_SAT"][channel])
        for (a, b_) in g["SYNERGY"]:
            if channel in (a, b_):
                other = g["FEAT"][b_ if a == channel else a][k]
                if (f_full * other).mean() == 0:
                    continue
                Bs = comp["syn"][(a, b_)][k].mean() / (f_full * other).mean()
                d += Bs * (f_full - f_cf) * other
        delta[k] = d
    if story_change.any():
        BD = g["BRAND_DECAY"]
        sref = np.mean([adstock(g["STORY"][r], BD)[g["STORY"][r] > 0].mean() for r in REG])
        full = g["STORY"][region]
        drive = lambda x: g["W_STORY"] * 2 * hill(adstock(x, BD) / sref, 1.0, 1.0)
        brand = (g["SALES_ON_CONS"] * g["CONS_ON_AW"] * g["SENS"][region]
                 * (drive(full) - drive(full - story_change)))
        for k in delta:
            delta[k] = delta[k] + brand
    return delta, change


def readout_weeks(g: dict, start: int, weeks: int) -> tuple[list[int], list[int]]:
    """05_did_experiments.py's pre and post weeks for a test."""
    busy = lambda e: set(range(e["start"], e["start"] + e["weeks"] + EXTRA_WEEKS))
    other = set().union(*[busy(e) for e in g["EXPERIMENTS"] if e["start"] != start])
    post = list(range(start, start + weeks + EXTRA_WEEKS))
    pre = [t for t in range(start - 40, start) if 1 < t % 52 < 43 and t not in other][-8:]
    return pre, post


def drivers(g: dict, comp: dict, region: str, pre: list[int], post: list[int], delta: dict,
            channel: str) -> dict:
    """How much each planted term moved in the test region against the
    controls between the readout's pre and post weeks (log points)."""
    REG, prods = g["REG"], g["prods"]

    def did(term) -> float:
        q = np.mean([term[(p, region)][post].mean() - term[(p, region)][pre].mean() for p in prods])
        o = np.mean([term[(p, r)][post].mean() - term[(p, r)][pre].mean()
                     for p in prods for r in REG if r != region])
        return round(float(q - o) * 100, 2)

    pen = np.mean([(g["APP_USERS"][r] / g["POP"][r]).mean() for r in REG])
    zero = {(p, r): np.zeros(g["NW"]) for p in prods for r in REG}
    test = {**zero, **delta}
    own_terms = {k: comp["perf"][channel][k] + sum(comp["syn"][s][k] for s in comp["syn"] if channel in s)
                 for k in comp["keys"]}
    return {
        "the test's own effect": did(test),
        "consideration (brand), all": did({(p, r): g["SALES_ON_CONS"] * g["CONS"][r] for p in prods for r in REG}),
        "app adoption": did({(p, r): g["APP_EL"] * (g["APP_USERS"][r] / g["POP"][r] - pen)
                             for p in prods for r in REG}),
        "other media (not the tested channel)": did({k: g["EFF"][k] - own_terms[k] for k in comp["keys"]}),
        "the tested channel outside the test": did({k: own_terms[k] - test[k] for k in comp["keys"]}),
    }


def main(base: Path) -> dict:
    from business_e_truth import components, run_generator

    g = run_generator(base)
    comp = components(g)
    Sc = pd.read_pickle(base / "mmm" / "out" / "Sc.pkl")
    Mc = pd.read_pickle(base / "mmm" / "out" / "Mc.pkl")
    tix = {w: i for i, w in enumerate(g["weeks"])}
    start_of = {e["channel"]: (e["start"], e["weeks"]) for e in g["EXPERIMENTS"]}
    out = {"note": "The generator's true lift for each regional test and what else moved in the test region "
                   "(scripts/business_e_test_truth.py). Compare with the readouts in "
                   "data/business_e/experiments/.", "tests": {}}
    for exp_id, channel, region, how in TESTS:
        start, weeks = start_of[channel]
        delta, gen_change = test_delta(g, comp, channel, region, start, weeks, how)
        rows = Sc[Sc.region == region].assign(t=lambda x: x.week_start.map(tix))
        t = rows.t.to_numpy().astype(int)
        net = rows.net_sales_cad.to_numpy(float)
        d = np.array([delta[(p, region)][i] for p, i in zip(rows.product_id, t)])
        lift = net * (1 - np.exp(-d))
        # Generator spend -> clean units: the channel's lower-funnel totals.
        # The same change in the cleaned data's units (what the models see):
        # the region's lower-funnel spend with the same counterfactual.
        m = Mc[(Mc.channel == channel) & (Mc.funnel != "Upper")]
        reg = lambda r: _series(m[m.region == r].groupby("week_start").spend_cad.sum(), g["weeks"])
        clean = reg(region)
        clean_cf = counterfactual(clean, sum(reg(r) for r in g["REG"] if r != region), start, weeks, how)
        change = float((clean - clean_cf).sum())
        rec = json.loads((EXP / f"{exp_id}.json").read_text(encoding="utf-8"))
        rec_change = sum(rec["spend"]["delta_x"].values()) * rec["weeks"]
        res = {"region": region, "test_weeks": [start, start + weeks - 1],
               "spend_change_cad": round(change, 2), "record_spend_change_cad": round(rec_change, 2)}
        for name, (a, b) in {"test_weeks": (start, start + weeks - 1),
                             "readout_window": (start, start + weeks - 1 + EXTRA_WEEKS),
                             "to_end_of_data": (start, g["NW"] - 1)}.items():
            span = (t >= a) & (t <= b)
            res[f"true_lift_{name}_cad"] = round(float(lift[span].sum()), 2)
            res[f"per_dollar_{name}"] = round(float(lift[span].sum()) / change, 3)
        res["sales_readout_window_cad"] = round(float(net[(t >= start) & (t <= start + weeks + EXTRA_WEEKS - 1)].sum()), 2)
        res["spend_change_generator_units"] = round(gen_change, 2)
        # The readout's sales are the raw table less flagged rows, so they
        # match the clean sales over the same weeks only roughly.
        res["window_weeks"] = {"record": rec["weeks"], "record_measured": rec.get("measured_weeks"),
                               "readout": weeks + EXTRA_WEEKS}
        pre, post = readout_weeks(g, start, weeks)
        res["readout_weeks"] = {"pre": pre, "post": post}
        res["drivers_log_points"] = drivers(g, comp, region, pre, post, delta, channel)
        res["readout"] = {"lift_cad": rec["lift"]["estimate"], "ci90": rec["lift"]["ci"],
                          "lift_pct": rec["lift"]["pct"]["estimate"],
                          "test_sales_cad": rec["lift"]["pct"]["test_sales"],
                          "per_dollar": round(rec["lift"]["estimate"] / rec_change, 3)}
        out["tests"][exp_id] = res
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(json.dumps(main(Path(sys.argv[1])), indent=1))
