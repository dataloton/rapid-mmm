"""Run business D's anomaly rule, unchanged, on the raw business E data, and score it
against the 14 planted data-issue types.

The rule (scripts/business_d_anomalies.py, written before its first run): least
squares of log revenue on week fixed effects, geo fixed effects and trends, and the
controls; per-geo robust z; flag |z| > 5. Nothing about it is tuned here. Business E's
controls stand in for business D's five: price, discount (promotion depth),
distribution, holiday, temperature.

It runs on the raw workbook's Sales_Internal at two levels:
- region-week, the level the models are fitted at (4 geos);
- product x region-week, the level the planted rows live at (32 geos).
and on two outcomes: net sales (revenue) and units (the KPI Meridian takes, with
revenue per unit). A row whose outcome is zero or negative can't be logged; the rule
as written has no answer for it, so those rows are reported apart, not flagged.

The rule reads sales only. The media issues (DQ001-DQ007) and the structural ones
(DQ012-DQ014) are outside what it can see; they are listed as missed by design.

    python scripts/business_e_anomalies.py   # writes data/business_e/anomaly_check.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import business_d_anomalies as rule  # noqa: E402

D = ROOT / "data" / "business_e"
RAW = D / "source" / "data" / "raw" / "Canadian_FMCG_MMM_Synthetic_Dataset_2024-2026_v6.xlsx"
ISSUES = D / "source" / "truth" / "planted_issue_rows.json"
PLANTED = D / "source" / "truth" / "planted_truth_v6.json"
CONTROLS = ["price", "discount", "distribution", "holiday", "temperature"]


def tables(raw: Path = RAW) -> dict[str, pd.DataFrame]:
    S = pd.read_excel(raw, "Sales_Internal")
    E = pd.read_excel(raw, "External_Factors")
    S["base"] = S.groupby("product_id").average_selling_price_cad.transform("median")
    S["list_price"] = S.gross_sales_cad / S.units_sold.where(S.units_sold > 0)
    e = E[["week_start", "region", "holiday_week_flag", "weather_temperature_avg_c"]].rename(
        columns={"holiday_week_flag": "holiday", "weather_temperature_avg_c": "temperature"})
    S = S.merge(e, on=["week_start", "region"], how="left")
    S["date"] = S.week_start.dt.strftime("%Y-%m-%d")
    prod = S.assign(geo=S.product_id + "_" + S.region, revenue=S.net_sales_cad, units=S.units_sold,
                    price=S.average_selling_price_cad / S.base, discount=S.promotion_depth_pct,
                    distribution=S.distribution_points)
    prod["price"] = prod.price.fillna(1.0)
    g = S.groupby(["region", "date"])
    reg = pd.DataFrame({
        "revenue": g.net_sales_cad.sum(), "units": g.units_sold.sum(),
        "price": (S.average_selling_price_cad / S.base * S.net_sales_cad).groupby([S.region, S.date]).sum()
                 / g.net_sales_cad.sum(),
        "discount": g.promotion_depth_pct.mean(), "distribution": g.distribution_points.sum(),
        "holiday": g.holiday.first(), "temperature": g.temperature.first()}).reset_index()
    reg["geo"] = reg.region.str.lower()
    cols = ["date", "geo", "revenue", "units"] + CONTROLS
    return {"region": reg[cols + ["region"]], "product_region": prod[cols + ["region", "product_id"]]}


def run(df: pd.DataFrame, outcome: str) -> tuple[dict, pd.DataFrame]:
    bad = df[outcome] <= 0
    d = df[~bad].copy()
    d["revenue"] = d[outcome]
    # A geo needs every week for the panel; drop nothing else (the rule is unchanged).
    rule.CONTROLS = CONTROLS
    res = rule.detect(d[["date", "geo", "revenue"] + CONTROLS].reset_index(drop=True))
    return res, df[bad]


def score(res: dict, not_logged: pd.DataFrame, level: str, issues: list[dict]) -> dict:
    flagged = {(w["geo"], w["date"]) for e in res["events"] for w in e["weeks"]}
    nl = set(zip(not_logged.geo, not_logged.date))
    by = {}
    for x in issues:
        geo = (x["product_id"] + "_" + x["region"]) if level == "product_region" else x["region"].lower()
        key = (geo, x["week_start"][:10])
        b = by.setdefault(x["data_quality_flag"], {"rows": 0, "flagged": 0, "not_logged": 0})
        b["rows"] += 1
        b["flagged"] += key in flagged
        b["not_logged"] += key in nl
    issue_keys = {((x["product_id"] + "_" + x["region"]) if level == "product_region" else x["region"].lower(),
                   x["week_start"][:10]) for x in issues}
    return {"by_issue": by, "flags_not_on_a_planted_row": sorted(f"{g} {d}" for g, d in flagged - issue_keys)}


def main() -> dict:
    t = tables()
    issues = json.load(open(ISSUES, encoding="utf-8"))
    sales_issues = issues["sales"]
    out = {"rule": "scripts/business_d_anomalies.py detect(), threshold 5, unchanged; controls " + ", ".join(CONTROLS),
           "data": "data/business_e/source/data/raw (Sales_Internal, External_Factors)", "runs": {}}
    for level, df in t.items():
        for outcome in ("revenue", "units"):
            res, nl = run(df, outcome)
            sc = score(res, nl, level, sales_issues)
            out["runs"][f"{level}/{outcome}"] = {
                "geo_weeks": res["geo_weeks"], "flagged_geo_weeks": res["flagged_geo_weeks"],
                "events": [{k: e[k] for k in ("geo", "first_week", "last_week", "direction")} | {"weeks": len(e["weeks"])}
                           for e in res["events"]],
                "not_logged_rows": int(len(nl)), "largest_unflagged_abs_z": res["largest_unflagged_abs_z"],
                "geo_weeks_above_4": res["geo_weeks_above_4"], **sc}
    planted = json.load(open(PLANTED, encoding="utf-8"))["planted_data_issues"]["issues"]
    media_flags = {x["data_quality_flag"] for x in issues["media"]}
    out["planted_issue_types"] = [{"id": p["issue_id"], "table": p["table"], "challenge": p["challenge"],
                                   "how_planted": p["how_planted"],
                                   "in_scope": p["table"] == "Sales_Internal"} for p in planted]
    out["media_issue_flags_out_of_scope"] = sorted(f for f in media_flags if f)
    return out


if __name__ == "__main__":
    res = main()
    (D / "anomaly_check.json").write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")
    for k, v in res["runs"].items():
        print(k, v["flagged_geo_weeks"], "flagged;", v["not_logged_rows"], "not logged;", json.dumps(v["by_issue"]),
              "| other flags:", len(v["flags_not_on_a_planted_row"]))
