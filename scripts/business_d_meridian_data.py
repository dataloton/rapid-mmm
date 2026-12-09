"""Write business D's Meridian input: weekly.csv plus population and the
anomaly indicators.

    python scripts/business_d_meridian_data.py   # writes data/business_d/meridian_weekly.csv

Meridian's CSV loader reads population from a column, so the file adds each
geo's population from ``geos.csv``. The fitting plan (point 1) handles the
anomalies found by the stated rule (``anomaly_check.json``, written by
``scripts/business_d_anomalies.py``), not the data card:

- each flagged geo-week of a **low** event gets its own indicator control
  (Meridian can't leave a geo-week out of its likelihood);
- each flagged geo-week of a **high** event gets one indicator control.

An indicator column is 1 in its geo-week and 0 everywhere else. The plan
proposed building them in memory in the exporter (a code change); writing
them into this derived file instead needs no change to the exporter and
leaves ``weekly.csv`` untouched. Every other column is copied as it is,
except ``awareness``, which is dropped (a mediator, never a control).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data" / "business_d"
OUT = D / "meridian_weekly.csv"
# Awareness is a mediator (data card): left out so no config can use it as a control.
DROPPED = ("awareness",)


def indicator_name(geo: str, date: str) -> str:
    return f"anomaly_{geo}_{date.replace('-', '')}"


def indicators(anomaly_check: dict) -> list[dict]:
    """One {name, geo, date, direction} per flagged geo-week, in the rule's order."""
    return [{"name": indicator_name(w["geo"], w["date"]), "geo": w["geo"], "date": w["date"],
             "direction": e["direction"]}
            for e in anomaly_check["events"] for w in e["weeks"]]


def build() -> tuple[list[str], list[dict]]:
    with open(D / "geos.csv", newline="", encoding="utf-8") as f:
        population = {r["geo"]: r["population"] for r in csv.DictReader(f)}
    ind = indicators(json.loads((D / "anomaly_check.json").read_text(encoding="utf-8")))
    with open(D / "weekly.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        kept = [c for c in reader.fieldnames if c not in DROPPED]
        fields = kept + ["population"] + [i["name"] for i in ind]
        rows = []
        for r in reader:
            r = {c: r[c] for c in kept}
            r["population"] = population[r["geo"]]
            for i in ind:
                r[i["name"]] = "1" if (r["geo"], r["date"]) == (i["geo"], i["date"]) else "0"
            rows.append(r)
    return fields, rows


def main() -> None:
    fields, rows = build()
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT} ({len(rows)} rows, {len(fields)} columns)")


if __name__ == "__main__":
    main()
