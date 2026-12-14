"""Combined views of several channels, from any engine's export (plan
change C: TV + online video "video", reported beside the split, never
instead of it).

Every engine here adds channel contributions (hb on its scaled outcome,
PyMC-Marketing on its max-scaled target, Meridian and Robyn on the KPI),
with hb's declared synergies as separate terms. So for a group:

- direct: per posterior draw, the members' own incremental outcomes at
  current spend summed, over the members' combined spend;
- switch-off: direct plus, per draw, every synergy that involves any member,
  each counted once: what turning every member off together removes in the
  engine's own model. Never the sum of the members' switch-off figures,
  which would count a synergy between two members twice.

Read from the export files (channel_summary.csv, response_curve_draws.csv,
interaction_draws.csv), so it works on an export made off this laptop
(Meridian) as well. Standard library only.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from .errors import InternalError, UserValueError
from .textfiles import write_text

VIEWS_FILE = "views.json"


def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _national(r: dict) -> bool:
    return not (r.get("geo") or "").strip()


def own_draws(export_dir: str | Path) -> tuple[dict[str, float], dict[str, list[float]]]:
    """(spend, per-draw incremental outcome at current spend) per channel,
    national. Current spend is the curve point whose spend equals the
    channel summary's."""
    d = Path(export_dir)
    spend = {r["channel"]: float(r["spend"]) for r in _rows(d / "channel_summary.csv")
             if _national(r)}
    draws: dict[str, dict[int, float]] = defaultdict(dict)
    for r in _rows(d / "response_curve_draws.csv"):
        if not _national(r) or r["channel"] not in spend:
            continue
        s = spend[r["channel"]]
        if abs(float(r["spend"]) - s) <= 1e-6 * max(abs(s), 1.0):
            draws[r["channel"]][int(r["draw"])] = float(r["incremental_outcome"])
    return spend, {c: [v[k] for k in sorted(v)] for c, v in draws.items()}


def _summary(x: Sequence[float], level: float = 0.9) -> dict:
    s = sorted(x)
    n = len(s)

    def q(p):
        i = p * (n - 1)
        lo, hi = int(i), min(int(i) + 1, n - 1)
        return s[lo] + (s[hi] - s[lo]) * (i - lo)
    t = (1 - level) / 2
    return {"mean": sum(s) / n, "median": q(0.5), "ci": [q(t), q(1 - t)]}


def combined_view(export_dir: str | Path, members: Sequence[str], name: str = "video") -> dict:
    d = Path(export_dir)
    spend, draws = own_draws(d)
    missing = [m for m in members if m not in draws]
    if missing:
        raise UserValueError(
            what=f"{name}: no current-spend draws for {', '.join(missing)} in {d}.",
            why=(f"a combined view sums its members' draws, so every member must be a channel "
                 f"with draws in the export; it has: {', '.join(sorted(draws)) or 'none'}."),
            next_step=(f"fix the channel names in --view {name}=..., joined with +, e.g. "
                       "video=tv+olv, or use an export folder with posterior draws."))
    n = {len(draws[m]) for m in members}
    if len(n) != 1:
        raise InternalError(f"{name}: members have different numbers of draws")
    n_draws = n.pop()
    own = [sum(draws[m][i] for m in members) for i in range(n_draws)]
    syn = [0.0] * n_draws
    pairs = set()
    for r in _rows(d / "interaction_draws.csv"):
        if not _national(r) or not ({r["channel_a"], r["channel_b"]} & set(members)):
            continue
        pairs.add((r["channel_a"], r["channel_b"]))
        syn[int(r["draw"])] += float(r["lift"])
    total = sum(spend[m] for m in members)
    direct = [v / total for v in own]
    switch = [(v + s) / total for v, s in zip(own, syn)]
    return {
        "view": name, "members": list(members), "spend": total, "draws": n_draws,
        "direct_roi": _summary(direct), "switch_off_roi": _summary(switch),
        "synergies_included": sorted(f"{a} x {b}" for a, b in pairs),
        "members_direct_roi": {m: _summary([v / spend[m] for v in draws[m]]) for m in members},
        "note": "direct: members' own outcomes summed per draw over combined spend; switch-off "
                "adds every synergy involving a member once (all members off together)",
    }


def write_views(export_dir: str | Path, views: dict[str, Sequence[str]]) -> Path:
    out = Path(export_dir) / VIEWS_FILE
    data = {name: combined_view(export_dir, members, name) for name, members in views.items()}
    write_text(out, json.dumps(data, indent=1) + "\n")
    return out


def posterior_roi_draws(export_dir: str | Path) -> dict[str, list[float]]:
    """Per channel, the posterior ROI at current spend per exported draw (own
    effect), for the prior-vs-posterior table (R23 c4)."""
    spend, draws = own_draws(export_dir)
    return {c: [v / spend[c] for v in x] for c, x in draws.items() if spend.get(c)}


def main(argv: list[str] | None = None) -> None:
    import argparse

    p = argparse.ArgumentParser(description="Write views.json: combined channel views "
                                            "from an export folder.")
    p.add_argument("export_dir")
    p.add_argument("--view", action="append", required=True,
                   help="NAME=channel+channel, e.g. video=tv+olv")
    a = p.parse_args(argv)
    views = {}
    for v in a.view:
        name, _, members = v.partition("=")
        views[name] = [m for m in members.split("+") if m]
    print(write_views(a.export_dir, views))


if __name__ == "__main__":
    main()
