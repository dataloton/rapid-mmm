"""Convert the cleaned business E v6 workbook to rapid-mmm's weekly region-level format.

Reads data/business_e/source/data/clean/Canadian_FMCG_MMM_Clean_2024-2026_v6.xlsx (git-ignored;
scripts/business_e_generate.py rebuilds it) and writes, in data/business_e/:

- weekly.csv: one row per region and week. revenue = units x revenue per unit (net
  sales) summed over the 8 products. Media at channel level: every funnel stage of a
  channel in one spend column (national upper-funnel flights shared by population, as
  the generator plans them), CRM by its cost with its delivered volume. Controls:
  price, promotions, OSA, distribution and the external factors. Organic search and
  referral clicks, and brand health, are kept as columns but stay out of the configs
  unless a plan point says otherwise (brand health never: it is the outcome of the
  brand pathway, as awareness is in business D).
- media_detail.csv: the vendor, funnel and message-theme detail behind each channel
  column, per region and week (national flights kept as region "Canada").
- geos.csv: the four regions and their populations.

    python scripts/business_e_data.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "business_e"
CLEAN = D / "source" / "data" / "clean" / "Canadian_FMCG_MMM_Clean_2024-2026_v6.xlsx"

POP = {"Ontario": 16_200_000, "Quebec": 9_100_000, "West": 13_350_000, "Atlantic": 2_670_000}
GEO = {"Ontario": "ontario", "Quebec": "quebec", "West": "west", "Atlantic": "atlantic"}
CHANNELS = {  # source channel -> column prefix
    "TV": "tv", "Connected TV": "ctv", "Video (OLV)": "olv", "Programmatic Video": "programmatic_video",
    "Paid Social": "social", "Paid Search": "search", "P-Max": "pmax", "Display": "display",
    "Programmatic": "programmatic", "Radio": "radio", "Print": "print", "Out of Home": "ooh",
    "Digital Out of Home": "dooh",
    "CRM - Email": "crm_email", "CRM - Push Notification": "crm_push", "CRM - SMS": "crm_sms",
    "CRM - In-App Message": "crm_inapp",
}
CRM = [c for c in CHANNELS if c.startswith("CRM")]
MESSAGE = {"TV": "tv", "Video (OLV)": "olv"}
THEME = {"Brand story": "brand_story", "Offer-led": "offer_led"}
UNPAID = ["Organic Search", "Referrals"]
# The main model's inputs (docs/fitting_plans/business_e.md, point 1): source channels per input.
MAIN_GROUPS = {
    "tv": ["TV"], "olv": ["Video (OLV)"], "streaming_video": ["Connected TV", "Programmatic Video"],
    "social": ["Paid Social"], "search": ["Paid Search"], "pmax": ["P-Max"],
    "display_programmatic": ["Display", "Programmatic"], "radio_print": ["Radio", "Print"],
    "ooh_dooh": ["Out of Home", "Digital Out of Home"], "crm": CRM,
}
VIDEO_VIEW = ["TV", "Video (OLV)"]   # reported alongside the split (plan change 3), never a model input


def regionalise(m: pd.DataFrame) -> pd.DataFrame:
    """National ("Canada") rows shared across the regions by population."""
    nat = m[m.region == "Canada"]
    tot = sum(POP.values())
    parts = [m[m.region != "Canada"]]
    for r, p in POP.items():
        x = nat.copy()
        x["region"] = r
        for c in ("spend_cad", "impressions", "clicks"):
            x[c] = x[c] * p / tot
        parts.append(x)
    return pd.concat(parts, ignore_index=True)


def build(clean: Path = CLEAN) -> dict[str, pd.DataFrame]:
    M = pd.read_excel(clean, "Media_Clean")
    S = pd.read_excel(clean, "Sales_Clean")
    E = pd.read_excel(clean, "External_Factors")
    weeks = sorted(S.week_start.unique())
    idx = pd.MultiIndex.from_product([list(POP), weeks], names=["region", "week_start"])

    # Sales: revenue = units x revenue per unit (net sales), summed over products.
    S = S.assign(on_promo=(S.promotion_depth_pct > 0).astype(float),
                 base=S.groupby("product_id").list_price.transform("mean"))
    g = S.groupby(["region", "week_start"])
    w = S.net_sales_cad
    out = pd.DataFrame(index=idx)
    out["revenue"] = g.net_sales_cad.sum()
    out["units"] = g.units_sold.sum()
    wavg = lambda col: (S[col] * w).groupby([S.region, S.week_start]).sum() / g.net_sales_cad.sum()
    S["price_index"] = S.list_price / S.base
    out["price"] = wavg("price_index")                  # list price against each product's average, sales-weighted
    out["discount"] = wavg("promotion_depth_pct")       # average promotion depth, % of list
    out["promo_share"] = g.on_promo.mean()              # share of the 8 products on promotion
    out["feature_share"] = g.feature_flag.mean()
    out["display_share"] = g.display_flag.mean()
    out["osa"] = wavg("osa_rate")
    out["distribution"] = g.distribution_points.sum()

    # Media at channel level, every funnel stage together.
    paid = regionalise(M[M.channel.isin(CHANNELS)])
    gm = paid.groupby(["region", "week_start", "channel"])
    spend = gm.spend_cad.sum().unstack().reindex(idx).fillna(0)
    imp = gm.impressions.sum().unstack().reindex(idx).fillna(0)
    for c, k in CHANNELS.items():
        out[f"{k}_spend"] = spend.get(c, 0.0)
        if c in CRM:
            out[f"{k}_volume"] = imp.get(c, 0.0)       # messages delivered
    # TV and online video split by message theme (performance) and upper funnel, for the labelled sensitivity.
    for c, k in MESSAGE.items():
        x = paid[paid.channel == c]
        perf = x[x.funnel != "Upper"]
        for th, t in THEME.items():
            out[f"{k}_{t}_spend"] = (perf[perf.message_theme == th].groupby(["region", "week_start"]).spend_cad.sum()
                                     .reindex(idx).fillna(0))
        out[f"{k}_upper_spend"] = x[x.funnel == "Upper"].groupby(["region", "week_start"]).spend_cad.sum().reindex(idx).fillna(0)
        out[f"{k}_other_spend"] = (out[f"{k}_spend"] - out[f"{k}_brand_story_spend"] - out[f"{k}_offer_led_spend"]
                                   - out[f"{k}_upper_spend"])

    # Main-model groups that combine source channels.
    for k, members in MAIN_GROUPS.items():
        if len(members) > 1:
            out[f"{k}_spend"] = sum(out[f"{CHANNELS[c]}_spend"] for c in members)

    # Unpaid: organic search (demand control for search) and referrals.
    u = M[M.channel.isin(UNPAID) & (M.region != "Canada")].groupby(["region", "week_start", "channel"]).clicks.sum().unstack()
    out["organic_search_clicks"] = u["Organic Search"].reindex(idx).fillna(0)
    out["referral_clicks"] = u["Referrals"].reindex(idx).fillna(0)

    # External factors.
    e = E.set_index(["region", "week_start"]).reindex(idx)
    out["competitor_spend"] = e.competitor_media_spend_cad
    out["competitor_promo"] = e.competitor_promo_intensity_pct
    out["temperature"] = e.weather_temperature_avg_c
    out["inflation"] = e.inflation_yoy_pct
    out["unemployment"] = e.unemployment_rate_pct
    out["holiday"] = e.holiday_week_flag.astype(int)

    # App adoption (behind in-app messaging) from the published model-ready file, region-level.
    mr = pd.read_csv(D / "source" / "data" / "model_ready" / "mmm_model_data.csv",
                     usecols=["time", "region", "app_penetration_pct"]).drop_duplicates(["time", "region"])
    mr["week_start"] = pd.to_datetime(mr.time)
    out["app_penetration"] = mr.set_index(["region", "week_start"]).app_penetration_pct.reindex(idx)
    out["population"] = [POP[r] for r in idx.get_level_values("region")]

    # Brand health: kept, never modelled.
    try:
        B = pd.read_excel(clean, "Brand_Health").set_index(["region", "week_start"]).reindex(idx)
        for c in ("brand_awareness_pct", "brand_consideration_pct", "branded_search_volume"):
            out[c.replace("_pct", "")] = B[c]
    except ValueError:
        pass

    out = out.reset_index()
    out.insert(0, "date", out.pop("week_start").dt.strftime("%Y-%m-%d"))
    out.insert(1, "geo", out.pop("region").map(GEO))
    out = out.sort_values(["date", "geo"]).reset_index(drop=True)
    num = out.select_dtypes("number").columns
    out[num] = out[num].round(4)

    detail = (M[M.channel.isin(CHANNELS)]
              .assign(message_theme=lambda x: x.message_theme.fillna(""),
                      geo=lambda x: x.region.map(GEO).fillna("canada"),
                      channel_column=lambda x: x.channel.map(CHANNELS) + "_spend")
              .groupby(["week_start", "geo", "channel", "channel_column", "vendor", "funnel", "message_theme"])
              .agg(spend=("spend_cad", "sum"), impressions=("impressions", "sum")).reset_index())
    detail.insert(0, "date", detail.pop("week_start").dt.strftime("%Y-%m-%d"))
    detail["spend"] = detail.spend.round(2)
    geos = pd.DataFrame({"geo": [GEO[r] for r in POP], "name": list(POP), "population": list(POP.values())})
    return {"weekly": out, "media_detail": detail, "geos": geos, "_media_total": M[M.channel.isin(CHANNELS)]
            .groupby("channel").spend_cad.sum(), "_sales_total": S.net_sales_cad.sum()}


def main() -> None:
    res = build()
    wk = res["weekly"]
    # Totals must survive the conversion.
    for c, k in CHANNELS.items():
        a, b = wk[f"{k}_spend"].sum(), res["_media_total"][c]
        assert abs(a - b) < 0.01 * max(1.0, b) / 100, (c, a, b)
    assert abs(wk.revenue.sum() - res["_sales_total"]) < 1.0
    for k in MESSAGE.values():
        assert wk[f"{k}_other_spend"].abs().max() < 0.05, (k, wk[f"{k}_other_spend"].abs().max())
        wk = wk.drop(columns=[f"{k}_other_spend"])
    assert len(wk) == 4 * 156 and not wk.isna().any().any()
    wk.to_csv(D / "weekly.csv", index=False, lineterminator="\n")
    res["media_detail"].to_csv(D / "media_detail.csv", index=False, lineterminator="\n")
    res["geos"].to_csv(D / "geos.csv", index=False, lineterminator="\n")
    print(wk.shape, res["media_detail"].shape)


if __name__ == "__main__":
    main()
