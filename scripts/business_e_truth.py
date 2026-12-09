"""Business E v6: each channel's direct and switch-off ROI, with business D's definitions.

Runs the v6 generator (our path-fixed copy, data/business_e/generator/03_gen6.py) in
process, rebuilds every planted effect from its own variables, and checks the
rebuild against the generator's EFF (log units) and DRIVE (awareness drive) before
using it. Then, per channel, with everything else as observed and the realised
noise kept:

- direct: revenue minus revenue without the channel's own performance term
  (both message themes for TV and Video (OLV)), / spend;
- switch_off: revenue minus revenue with the channel off in every week and geo:
  its own term, the synergy terms it takes part in, its upper-funnel spend's
  direct brand term, and the brand pathway (awareness -> consideration -> sales)
  from its upper-funnel and brand-story spend, / spend;
- brand_in_window = switch_off - direct - synergy share.

Effects enter sales in log units, so a counterfactual multiplies each cell's
revenue by exp(-delta). Revenue and spend are the cleaned data (Sales_Clean,
Media_Clean): what the models are fitted on. The generator's scaling factors,
B coefficients, reference stocks and means are held at their values in the full
run, so switching one channel off changes nothing else. There is no post-window
period in the generator, so no long-term ROI.

    python scripts/business_e_truth.py WORK_DIR   (WORK_DIR from business_e_generate.py)
"""
from __future__ import annotations

import json
import os
import runpy
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "data" / "business_e" / "generator" / "03_gen6.py"
OUT = ROOT / "data" / "business_e" / "truth.json"
PLANTED = ROOT / "data" / "business_e" / "source" / "truth" / "planted_truth_v6.json"


def run_generator(base: Path) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="business_e_ns_"))
    os.environ["BUSINESS_E_BASE"] = base.resolve().as_posix()
    os.environ["V6_OUT"] = tmp.as_posix() + "/"
    return runpy.run_path(str(GEN), run_name="__business_e_truth__")


def components(g: dict) -> dict:
    """Every planted media effect in log units, (p, r) -> array over weeks, rebuilt
    the way the generator builds it."""
    adstock, hill, NW, weeks = g["adstock"], g["hill"], g["NW"], g["weeks"]
    prods, REG = g["prods"], g["REG"]
    own, own_th, paid_ml, ml_share = g["own"], g["own_th"], g["paid_ml"], g["ml_share"]
    keys = [(p, r) for p in prods for r in REG]

    def feat(series_of, decay, half):
        F = {}
        for k in keys:
            try:
                s = series_of(k).reindex(weeks, fill_value=0).values
            except KeyError:
                s = np.zeros(NW)
            stock = adstock(s, decay)
            ref = stock[s > 0].mean() if (s > 0).any() else 1
            F[k] = hill(stock / ref, half)
        return F

    perf, syn, crm = {}, {}, {}
    for c in g["PAID"]:
        if g["LAYERS"]["messaging"] and c in g["MSG_CH"]:
            tot = {k: np.zeros(NW) for k in keys}
            for th in g["THEMES"]:
                Ft = feat(lambda k: own_th.loc[(c, th, k[0], k[1])], g["MSG_DECAY"][c][th], g["HALF_SAT"][c])
                sh_t = own_th.loc[(c, th)].sum() / paid_ml.sum()
                share = g["ROI"][c] * g["MSG_ROI"][th] * .75 * sh_t / 12.0
                B = share / np.mean([Ft[k].mean() for k in Ft])
                for k in keys:
                    tot[k] = tot[k] + B * Ft[k]
            perf[c] = tot
        else:
            F = g["FEAT"][c]
            share = g["ROI"][c] * .75 * ml_share[c] / 12.0
            B = share / np.mean([F[k].mean() for k in F])
            perf[c] = {k: B * F[k] for k in keys}
    for (a, b_), sh in g["SYNERGY"].items():
        prod = {k: g["FEAT"][a][k] * g["FEAT"][b_][k] for k in keys}
        B = sh / np.mean([prod[k].mean() for k in prod])
        syn[(a, b_)] = {k: B * prod[k] for k in keys}
    for c in g["CRM"]:
        F = {}
        for k in keys:
            v = g["CRM_VOL"][(c, k[0], k[1])]
            stock = adstock(v, g["CRM_DECAY"][c])
            ref = stock[v > 0].mean() if (v > 0).any() else 1
            F[k] = hill(stock / ref, 1.0)
        B = g["CRM_SHARE"][c] / np.mean([F[k].mean() for k in F])
        crm[c] = {k: B * F[k] for k in keys}
    return {"perf": perf, "syn": syn, "crm": crm, "keys": keys}


def brand_parts(g: dict, off) -> tuple[dict, dict]:
    """(direct brand term by (p, r), awareness drive by region) with the channel(s)
    `off` removed from every group sum and from brand-story spend; B, ref and sref held."""
    off = set() if off is None else {off} if isinstance(off, str) else set(off)
    adstock, hill, NW, weeks, REG, prods = g["adstock"], g["hill"], g["NW"], g["weeks"], g["REG"], g["prods"]
    UPS, ups_region, POPSH = g["UPS"], g["ups_region"], g["POPSH"]
    BD = g["BRAND_DECAY"]
    direct = {(p, r): np.zeros(NW) for p in prods for r in REG}
    drive = {r: np.zeros(NW) for r in REG}
    for gname, chl in g["GROUPS"].items():
        x = sum(UPS[c] for c in chl)
        stock = adstock(x, .5)
        ref = stock[x > 0].mean()
        B = g["DIRECT_BRAND_SHARE"][gname] / hill(stock / ref, 1.0).mean()
        st2 = adstock(x, BD) * (1 - BD)
        ref2 = st2[st2 > 0].mean()
        keep = [c for c in chl if c not in off]
        for r in REG:
            xr = sum(ups_region(c, r) for c in keep) if keep else np.zeros(NW)
            fr = hill(adstock(xr, .5) / ref, 1.0)
            for p in prods:
                direct[(p, r)] = direct[(p, r)] + B * fr
            sr = adstock(xr, BD) * (1 - BD)
            drive[r] = drive[r] + g["W_BRAND"][gname] * 2 * hill(sr / ref2, 1.0, 1.0)
    if g["LAYERS"]["messaging"]:
        th = g["own_th"].xs("Brand story", level="message_theme")
        story = {}
        for r in REG:
            s = th[th.index.get_level_values("region") == r]
            if off:
                s = s[~s.index.get_level_values("channel").isin(off)]
            story[r] = s.groupby(level="week_start").sum().reindex(weeks, fill_value=0).values / POPSH[r]
        full = {r: g["STORY"][r] for r in REG}
        sref = np.mean([adstock(full[r], BD)[full[r] > 0].mean() for r in REG])
        for r in REG:
            drive[r] = drive[r] + g["W_STORY"] * 2 * hill(adstock(story[r], BD) / sref, 1.0, 1.0)
    return direct, drive


def main(base: Path, extra_groups: dict | None = None) -> dict:
    g = run_generator(base)
    comp = components(g)
    keys, REG, weeks = comp["keys"], g["REG"], g["weeks"]
    bd_full, drive_full = brand_parts(g, None)

    # The rebuild must equal the generator's own EFF and DRIVE before it is used.
    rebuilt = {k: sum(comp["perf"][c][k] for c in comp["perf"]) + sum(comp["syn"][s][k] for s in comp["syn"])
               + sum(comp["crm"][c][k] for c in comp["crm"]) + bd_full[k] for k in keys}
    eff_err = max(float(np.abs(rebuilt[k] - g["EFF"][k]).max()) for k in keys)
    drive_err = max(float(np.abs(drive_full[r] - g["DRIVE"][r]).max()) for r in REG)
    story_err = 0.0
    if g["LAYERS"]["messaging"]:
        th = g["own_th"].xs("Brand story", level="message_theme")
        for r in REG:
            s = th[th.index.get_level_values("region") == r].groupby(level="week_start").sum()
            x = s.reindex(weeks, fill_value=0).values / g["POPSH"][r]   # spend per head: compare relative to its size
            story_err = max(story_err, float(np.abs(x - g["STORY"][r]).max() / np.abs(g["STORY"][r]).max()))
    if max(eff_err, drive_err, story_err) > 1e-9:
        sys.exit(f"rebuild doesn't match the generator: EFF {eff_err:.2e}, DRIVE {drive_err:.2e}, STORY {story_err:.2e}")

    Sc = pd.read_pickle(base / "mmm" / "out" / "Sc.pkl")
    Mc = pd.read_pickle(base / "mmm" / "out" / "Mc.pkl")
    tix = {w: i for i, w in enumerate(weeks)}
    Sc = Sc.assign(t=Sc.week_start.map(tix))
    assert Sc.t.notna().all()
    net = Sc.net_sales_cad.to_numpy(float)
    pr = list(zip(Sc.product_id, Sc.region))
    tt = Sc.t.to_numpy(int)
    total = float(net.sum())

    def lift(delta: dict) -> float:
        d = np.array([delta[k][t] for k, t in zip(pr, tt)])
        return float((net * (1 - np.exp(-d))).sum())

    k_cons = g["SALES_ON_CONS"] * g["CONS_ON_AW"]
    sens = g["SENS"]
    spend = Mc.groupby("channel").spend_cad.sum()
    perf_spend = Mc[Mc.funnel != "Upper"].groupby("channel").spend_cad.sum()
    up_spend = Mc[Mc.funnel == "Upper"].groupby("channel").spend_cad.sum()
    planted = json.load(open(PLANTED, encoding="utf-8"))

    def split(members: list[str]) -> dict:
        """Incremental revenue with every member off together (never a sum of
        single switch-offs: the synergy and the shared brand sums aren't additive)."""
        own_term = {k: sum((comp["crm"][c] if c in g["CRM"] else comp["perf"][c])[k] for c in members) for k in keys}
        direct_rev = lift(own_term)
        syn_terms = [s for s in comp["syn"] if set(s) & set(members)]
        bd_off, drive_off = brand_parts(g, [c for c in members if c not in g["CRM"]])
        delta = {}
        for k in keys:
            d = own_term[k] + sum(comp["syn"][s][k] for s in syn_terms) + (bd_full[k] - bd_off[k])
            delta[k] = d + k_cons * sens[k[1]] * (drive_full[k[1]] - drive_off[k[1]])
        so_rev = lift(delta)
        syn_rev = lift({k: own_term[k] + sum(comp["syn"][s][k] for s in syn_terms) for k in keys}) - direct_rev
        sp = float(sum(spend.get(c, 0.0) for c in members))
        return {"spend_cad": sp, "incremental_direct_cad": direct_rev, "incremental_switch_off_cad": so_rev,
                "direct": direct_rev / sp, "switch_off": so_rev / sp, "synergy_in_switch_off": syn_rev / sp,
                "brand_in_window": (so_rev - direct_rev - syn_rev) / sp, "direct_share_of_sales": direct_rev / total}

    out = {}
    for c in g["PAID"] + g["CRM"]:
        is_crm = c in g["CRM"]
        s = split([c])
        direct_rev, so_rev = s["incremental_direct_cad"], s["incremental_switch_off_cad"]
        syn_rev = s["synergy_in_switch_off"] * s["spend_cad"]
        sp, psp = float(spend.get(c, 0.0)), float(perf_spend.get(c, 0.0))
        row = {
            "spend_cad": sp, "performance_spend_cad": psp, "upper_funnel_spend_cad": float(up_spend.get(c, 0.0)),
            "incremental_direct_cad": direct_rev, "incremental_switch_off_cad": so_rev,
            "direct": direct_rev / sp, "switch_off": so_rev / sp,
            "synergy_in_switch_off": syn_rev / sp,
            "brand_in_window": (so_rev - direct_rev - syn_rev) / sp,
            "direct_per_performance_spend": direct_rev / psp if psp else None,
            "direct_share_of_sales": direct_rev / total,
        }
        if not is_crm:
            p = planted["channels"][c]
            row["planted_roi"] = p.get("planted_roi", p.get("base_planted_roi"))
            row["planted_target_share_of_sales"] = p.get("target_share_of_sales") or sum(
                v["target_share_of_sales"] for v in p.get("by_message_theme", {}).values())
            row["planted_implied_roi_check"] = p.get("implied_roi_check")
            row["realised_vs_planted_direct"] = row["direct_per_performance_spend"] / row["planted_roi"] - 1
            row["realised_vs_implied_check"] = (row["direct_per_performance_spend"] / p["implied_roi_check"] - 1
                                                if p.get("implied_roi_check") else None)
        else:
            row["planted_target_share_of_sales"] = g["CRM_SHARE"][c]
        out[c] = row
    groups = {k: split(v) | {"members": v} for k, v in (extra_groups or {}).items()}
    return {"total_net_sales_cad": total, "check": {"eff_max_abs_error": eff_err, "drive_max_abs_error": drive_err,
                                                    "story_max_abs_error": story_err}, "channels": out,
            "groups": groups}


def write(res: dict) -> dict:
    sys.path.insert(0, str(ROOT / "scripts"))
    from business_e_data import CHANNELS, MAIN_GROUPS, VIDEO_VIEW
    planted = json.load(open(PLANTED, encoding="utf-8"))
    r = lambda x: None if x is None else round(float(x), 6)
    keep = ("spend_cad", "direct", "brand_in_window", "synergy_in_switch_off", "switch_off", "direct_share_of_sales")
    split = lambda row: {k: r(row[k]) for k in keep}
    chans = {CHANNELS[c]: split(v) | {"source_channel": c} for c, v in res["channels"].items()}
    design = {}
    for c, v in res["channels"].items():
        if c in planted["channels"]:
            p = planted["channels"][c]
            design[CHANNELS[c]] = {
                "planted_roi_per_performance_dollar": v["planted_roi"],
                "realised_direct_per_performance_dollar": r(v["direct_per_performance_spend"]),
                "realised_vs_planted": r(v["realised_vs_planted_direct"]),
                "planted_implied_roi_check": v["planted_implied_roi_check"],
                "realised_vs_implied_check": r(v["realised_vs_implied_check"]),
                "adstock_decay": p.get("adstock_decay") or {t: x["adstock_decay"] for t, x in p["by_message_theme"].items()},
                "hill_half_saturation": p.get("hill_half_saturation") or p["by_message_theme"]["Brand story"]["hill_half_saturation"],
                "hill_shape": p.get("hill_shape") or p["by_message_theme"]["Brand story"]["hill_shape"],
            }
    groups = {k: split(v) | {"members": [CHANNELS[c] for c in v["members"]]} for k, v in res["groups"].items()}
    out = {
        "note": "Business E v6 (synthetic Canadian FMCG, data/business_e/source). Computed by scripts/business_e_truth.py from "
                "a generator re-run that reproduces v6 exactly (scripts/business_e_compare.py). Not a real advertiser.",
        "generator": {"script": "data/business_e/generator/03_gen6.py (path-fixed copy of source/generator/03_gen6.py)",
                      "seeds": planted["meta"]["random_seeds"],
                      "rebuild_check": {k: r(v) for k, v in res["check"].items()}},
        "roi_definitions": {
            "direct": "revenue minus revenue without the channel's own performance term (both message themes for TV "
                      "and Video (OLV)), everything else as observed and the realised noise kept, / the channel's total "
                      "spend (every funnel stage). Effects enter sales in log units, so a counterfactual multiplies "
                      "each product-region-week's revenue by exp(-delta). Revenue and spend are the cleaned data.",
            "switch_off": "revenue minus revenue with the channel off in every week and region: its own term, the "
                          "synergy terms it takes part in, the direct brand term of its upper-funnel spend and the "
                          "brand pathway (awareness -> consideration -> sales) of its upper-funnel and brand-story spend, "
                          "/ total spend: what every engine's ROI means (docs/learnings/engines.md).",
            "brand_in_window": "switch_off - direct - synergy_in_switch_off: the brand pathway's share.",
            "synergy_in_switch_off": "the TV x Paid Search and Video (OLV) x Paid Search terms, counted in full in each "
                                     "partner's switch-off (switch-off outcomes are never summed across channels).",
            "groups": "a group's figures switch every member off together; never the sum of members' figures.",
            "long_term": "not available: the generator has no weeks after the 156, so brand effects after the window "
                         "can't be computed.",
            "recovery_target": "direct, with switch_off as the upper reference (as business D).",
        },
        "total_net_sales_cad": r(res["total_net_sales_cad"]),
        "roi_split": {"channels": chans, "main_model_inputs": {k: v for k, v in groups.items() if k in MAIN_GROUPS},
                      "video_view": groups.get("video")},
        "design_vs_realised": {
            "note": "The answer key's planted ROI is a design value per performance dollar (target share of sales x "
                    "sales / performance spend). Realised direct ROI per performance dollar differs: by 0-3% for "
                    "always-on channels (Paid Search -0.5%, Paid Social +1.3% against the key's own implied check) "
                    "and by up to 56% for flighted ones (Programmatic Video), because flights run in high-sales "
                    "weeks: a log-scale effect removes more revenue in those weeks than share x average sales. The "
                    "README's 5-10% holds for the always-on channels only. Recovery is judged against the realised "
                    "figures above, never the design values.",
            "by_channel": design},
        "brand_pathway": "planted_truth_v6.json brand_pathway (source/truth); upper-funnel spend works through it",
        "experiments": "source/truth/experiments.json and experiment_results.json (measured readouts, difference in "
                       "differences); crm_holdouts.json (reported CRM holdouts)",
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.path.insert(0, str(ROOT / "scripts"))
    from business_e_data import MAIN_GROUPS, VIDEO_VIEW
    res = main(Path(sys.argv[1]), extra_groups={**MAIN_GROUPS, "video": VIDEO_VIEW})
    out = write(res)
    print(json.dumps({k: {"direct": v["direct"], "switch_off": v["switch_off"]} for k, v in
                      {**out["roi_split"]["main_model_inputs"], "video": out["roi_split"]["video_view"]}.items()}, indent=0))
