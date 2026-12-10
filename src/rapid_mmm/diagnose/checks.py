"""The six groups of data-readiness checks (docs/fitting_plans/phase2_diagnosis.md).

Every check returns ``{"check", "status", "finding", "entries", "details"}``;
status is "pass", "warn", "block" or "not applicable". Thresholds are the
plan's, fixed at its approval (2026-12-10) before the new ones were run on
business D or E.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..knowledge import signals
from . import anomalies, panel, readout

# ------------------------------------------------------------- thresholds
HISTORY_BLOCK, HISTORY_RECOMMENDED, HISTORY_IDEAL = 52, 104, 156   # given in the request
ZERO_RUN_WEEKS = 26            # new
MIN_ON_AIR_SHARE = 0.10        # new
MIN_WITHIN_GEO_CV = 0.10       # new
ADSTOCK_DECAY = 0.5            # new: one decay for every channel, a sensitivity
PAIR_WITHIN_R, PAIR_NATIONAL_R = 0.5, 0.6     # existing (data_checks)
MAX_VIF = 10.0                 # existing
SHARED_VARIATION = 0.9         # new
MAX_CONDITION = 30.0           # new
SEASONAL_SHARE = 0.85          # existing (signals.demand_following)
TEMPERATURE_R = 0.5            # new
MEDIATOR_R2 = 0.3              # fixed 2026-12-10 before it was computed on business D
MEDIATOR_LAGS = 4
DRIVER_LOW_QUANTILE = 0.05     # plan: a driver at its lowest 5% explains an event

OPTIONS = ("group them into one channel; set priors on their ratio; or test one of them "
           "(a geo test or a go-dark breaks the tie)")
MEDIATOR_WORDING = ("may sit between media and sales, or may be planned alongside media; "
                    "declare it to silence this")


_LABELS = {"olv": "OLV", "ooh_dooh": "OOH/DOOH", "pmax": "Performance Max", "radio_print": "Radio and print",
           "display_programmatic": "Programmatic display", "crm": "CRM"}
MAX_PAIRS_NAMED = 5


def _label(name: str) -> str:
    from ..dashboard import label
    return _LABELS.get(name) or label(name)


def _c(check: str, status: str, finding: str, entries=(), **details) -> dict:
    return {"check": check, "status": status, "finding": finding, "entries": list(entries),
            "details": details}


@dataclass
class Panel:
    df: pd.DataFrame
    date: str
    geo: str
    outcome: str
    channels: list[str]
    controls: list[str]
    currency: str | None = None
    drivers: list[str] = field(default_factory=list)
    declared_drivers: list[str] = field(default_factory=list)
    mediators: list[str] = field(default_factory=list)
    monthly: list[str] = field(default_factory=list)
    experiments: Path | None = None
    source: str = ""

    @property
    def dates(self) -> list:
        return sorted(self.df[self.date].unique())


def load(config: str | Path, *, experiments: str | Path | None = None,
         currency: str | None = None) -> Panel:
    """An hb-style config: csv_path (relative to the config), date_column,
    geo_column, target_column, channel_columns (column -> channel, or a
    list), control_columns, optional creatives.spend_columns (summed into
    their channel), currency, and a "diagnosis" block (drivers, mediators,
    monthly)."""
    cfg_path = Path(config)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if "coord_to_columns" in cfg:                       # a Meridian config
        cc = cfg["coord_to_columns"]
        cfg = {**cfg, "date_column": cc["time"], "geo_column": cc["geo"], "target_column": cc["kpi"],
               "channel_columns": cfg.get("media_spend_to_channel") or cc.get("media_spend") or [],
               "control_columns": cc.get("controls") or []}
    # hb resolves csv_path against the config's folder; PyMC-Marketing and
    # Meridian against the working folder.
    csv = cfg_path.parent / cfg["csv_path"]
    df = pd.read_csv(csv if csv.exists() else Path(cfg["csv_path"]))
    cols = cfg.get("channel_columns") or {}
    cols = cols if isinstance(cols, dict) else {c: c for c in cols}
    groups: dict[str, list[str]] = {}
    for col, name in cols.items():
        groups.setdefault(name, []).append(col)
    for col, spec in ((cfg.get("creatives") or {}).get("spend_columns") or {}).items():
        groups.setdefault(spec[0] if isinstance(spec, list) else spec, []).append(col)
    for name, members in groups.items():
        if members != [name]:
            df[name] = df[members].sum(axis=1, min_count=1)
    diag = cfg.get("diagnosis") or {}
    controls = list(cfg.get("control_columns") or [])
    if experiments is None:
        cand = cfg_path.parent.parent / "experiments"
        experiments = cand if cand.is_dir() else None
    return Panel(df=df, date=cfg["date_column"], geo=cfg["geo_column"], outcome=cfg["target_column"],
                 channels=list(groups), controls=controls,
                 currency=currency or cfg.get("currency") or diag.get("currency"),
                 drivers=list(diag.get("drivers") or controls),
                 declared_drivers=list(diag.get("drivers") or []),
                 mediators=list(diag.get("mediators") or []), monthly=list(diag.get("monthly") or []),
                 experiments=Path(experiments) if experiments else None, source=cfg_path.as_posix())


# ------------------------------------------------------------- 1. structure

def structure(p: Panel) -> list[dict]:
    df, out = p.df, []
    d = pd.to_datetime(df[p.date])
    dates = sorted(d.unique())
    steps = sorted({int(x) for x in np.diff(np.array(dates, dtype="datetime64[D]")).astype(int)})
    if steps == [7]:
        out.append(_c("structure.cadence", "pass", "Every date is a week apart."))
    else:
        out.append(_c("structure.cadence", "block",
                      f"Dates are not weekly: steps between dates of {steps[:5]} days. Every engine "
                      "needs one row per geo per week.", steps=steps[:10]))
    month = d.dt.to_period("M")
    looks, bad_monthly = [], []
    for c in [p.outcome] + p.channels + p.controls + [m for m in p.monthly if m in df.columns]:
        if c not in df.columns or not np.issubdtype(df[c].dtype, np.number):
            continue
        per = df.groupby([df[p.geo], month])[c].nunique(dropna=False)
        constant = bool((per <= 1).all())
        if c in p.monthly:
            if not constant:
                bad_monthly.append(c)
        elif constant and df.groupby(month)[c].first().nunique() > 1:
            looks.append(c)
    if looks or bad_monthly:
        parts = []
        if looks:
            parts.append(f"{', '.join(map(_label, looks))} only change{'s' if len(looks) == 1 else ''} "
                         "once a month: monthly data spread over weeks. Declare it under diagnosis.monthly "
                         "if that is right")
        if bad_monthly:
            parts.append(f"{', '.join(map(_label, bad_monthly))} {'is' if len(bad_monthly) == 1 else 'are'} "
                         "declared monthly but change within a month")
        out.append(_c("structure.monthly_columns", "warn", "; ".join(parts) + ".",
                      looks_monthly=looks, declared_but_weekly=bad_monthly))
    else:
        out.append(_c("structure.monthly_columns", "pass", "No column looks monthly unless declared."))

    n = len(dates)
    if n < HISTORY_BLOCK:
        st, tier = "block", "too short (under a year): seasonality can't be told from media"
    elif n < HISTORY_RECOMMENDED:
        st, tier = "warn", "usable but short (under two years): one year of seasonality to learn from"
    elif n < HISTORY_IDEAL:
        st, tier = "pass", "recommended (two years or more)"
    else:
        st, tier = "pass", "ideal (three years or more)"
    out.append(_c("structure.history", st, f"{n} weeks of history: {tier}.", weeks=n))

    if p.currency:
        out.append(_c("structure.currency", "pass", f"Money is in {p.currency}.", currency=p.currency))
    else:
        out.append(_c("structure.currency", "warn",
                      "No currency is set: set `currency` in the config so ROI is read in the right units."))

    dup = df.duplicated([p.date, p.geo])
    if dup.any():
        rows = df.loc[dup, [p.geo, p.date]].astype(str).agg(" ".join, axis=1).tolist()
        out.append(_c("structure.duplicates", "block",
                      f"{int(dup.sum())} repeated geo-week row(s), e.g. {', '.join(rows[:3])}.", rows=rows[:20]))
    else:
        out.append(_c("structure.duplicates", "pass", "No repeated geo-weeks."))

    have = df.groupby(p.geo)[p.date].nunique()
    missing = {g: int(n - k) for g, k in have.items() if k < n}
    if missing:
        out.append(_c("structure.gaps", "block",
                      f"{sum(missing.values())} missing geo-week(s) in {len(missing)} geo(s): every geo "
                      "needs every week.", missing_weeks=missing))
    else:
        out.append(_c("structure.gaps", "pass", "Every geo has every week."))

    used = [p.outcome] + p.channels + p.controls
    nan = {c: int(df[c].isna().sum()) for c in used if c in df.columns and df[c].isna().any()}
    neg = {c: int((df[c] < 0).sum()) for c in p.channels if (df[c] < 0).any()}
    bad_y = int((df[p.outcome] <= 0).sum())
    if nan or neg or bad_y:
        parts = ([f"empty values in {', '.join(f'{_label(c)} ({k})' for c, k in nan.items())}"] if nan else []) + \
                ([f"negative spend in {', '.join(f'{_label(c)} ({k})' for c, k in neg.items())}"] if neg else []) + \
                ([f"{bad_y} row(s) with zero or negative {p.outcome}"] if bad_y else [])
        out.append(_c("structure.values", "block", "Bad values: " + "; ".join(parts) + ".",
                      empty=nan, negative_spend=neg, outcome_not_positive=bad_y))
    else:
        out.append(_c("structure.values", "pass", "No empty, negative or non-positive values."))

    nat = df.groupby(p.date)[p.channels].sum().sort_index()
    none, runs = [], {}
    for c in p.channels:
        on = (nat[c] > 0).to_numpy()
        if not on.any():
            none.append(c)
            continue
        best = cur = 0
        for x in on:
            cur = 0 if x else cur + 1
            best = max(best, cur)
        if best >= ZERO_RUN_WEEKS:
            runs[c] = best
    if none:
        out.append(_c("structure.zero_spend", "block",
                      f"{', '.join(map(_label, none))} never spend{'s' if len(none) == 1 else ''}: drop "
                      "the column.", no_spend=none, longest_dark_run=runs))
    elif runs:
        out.append(_c("structure.zero_spend", "warn",
                      "Long dark runs: " + ", ".join(f"{_label(c)} spends nothing for {k} weeks in a row"
                                                     for c, k in runs.items())
                      + f" ({ZERO_RUN_WEEKS}+ weeks). A channel that starts, stops or pauses for half a "
                        "year is measured on part of the history only.", longest_dark_run=runs))
    else:
        out.append(_c("structure.zero_spend", "pass",
                      f"No channel is dark for {ZERO_RUN_WEEKS} weeks in a row."))
    return out


# ------------------------------------------------------------- 2. anomalies

def anomaly_check(p: Panel) -> list[dict]:
    df = p.df
    drivers = [c for c in p.drivers if c in df.columns]
    if (df[p.outcome] <= 0).any() or df[[p.outcome] + drivers].isna().any().any():
        return [_c("anomalies", "not applicable", "Fix the bad values first (structure.values).")]
    run = anomalies.detect(df[[p.date, p.geo, p.outcome] + drivers].rename(
        columns={p.date: "date", p.geo: "geo", p.outcome: "revenue"}), drivers)
    explained, flagged = [], []
    idx = df.set_index([p.geo, p.date])
    # Only a driver the user declared (diagnosis.drivers: OSA, distribution...)
    # can explain an event, and only a low one: a stock-out lowers sales.
    declared = [d for d in p.declared_drivers if d in drivers and df[d].nunique() > 2]
    for e in run["events"]:
        why = [d for d in declared
               if e["direction"] == "low"
               and idx.loc[(e["geo"], e["first_week"]), d] <= df[d].quantile(DRIVER_LOW_QUANTILE)]
        (explained if why else flagged).append({**{k: e[k] for k in ("geo", "first_week", "last_week",
                                                                    "direction")},
                                                "weeks": len(e["weeks"]),
                                                "largest_residual_pct": max((w["residual_pct"] for w in e["weeks"]),
                                                                            key=abs),
                                                **({"explained_by": why} if why else {})})
    entries = ["low-osa-weeks-flagged-as-anomalies"] if explained else []
    details = dict(rule=run["rule"], drivers=drivers, events=flagged, explained=explained,
                   largest_unflagged_abs_z=run["largest_unflagged_abs_z"])
    if not flagged:
        note = (f" {len(explained)} event(s) fall in weeks where a known driver is at its lowest "
                "and are explained by it." if explained else "")
        return [_c("anomalies", "pass", "No unexplained anomalous geo-weeks." + note, entries, **details)]
    words = "; ".join(f"{e['geo']} {e['first_week']}"
                      + (f" to {e['last_week']}" if e["weeks"] > 1 else "")
                      + f" ({e['direction']}, {e['largest_residual_pct']:+.0f}%)" for e in flagged)
    return [_c("anomalies", "warn",
               f"{len(flagged)} anomalous event(s) the known drivers don't explain: {words}. Check each "
               "against the business's records; if it is a data error or a one-off, mask those geo-weeks "
               "(exclude_geo_weeks) rather than let the model explain them with media.", entries, **details)]


# ------------------------------------------------------------- 3. identifiability

def identifiability(p: Panel, dc: dict) -> list[dict]:
    ch, out = dc["channels"], []
    bad = {c: v["spend_levels"] for c, v in ch.items() if v["shape"] == "not identifiable"}
    out.append(_c("identifiability.spend_levels", "warn" if bad else "pass",
                  ("Too few spend levels to learn a response curve: "
                   + ", ".join(f"{_label(c)} ({v['levels']} levels spanning {v['range'] or 0:.1f}x)"
                               for c, v in bad.items())
                   + " (needs 4 levels spanning 2x). Its curve shape will come from the prior; "
                     "set a prior on it or vary its spend.") if bad
                  else "Every channel runs at 4 or more spend levels spanning 2x or more.",
                  spend_levels={c: v["spend_levels"] for c, v in ch.items()}))
    rare = {c: round(v["national_weeks_on"] / v["weeks"], 3) for c, v in ch.items()
            if v["national_weeks_on"] / v["weeks"] < MIN_ON_AIR_SHARE}
    out.append(_c("identifiability.weeks_on_air", "warn" if rare else "pass",
                  ("Rarely on air: " + ", ".join(f"{_label(c)} in {s:.0%} of weeks" for c, s in rare.items())
                   + f" (under {MIN_ON_AIR_SHARE:.0%}). Its effect rests on a handful of weeks.") if rare
                  else f"Every channel is on air in {MIN_ON_AIR_SHARE:.0%} of weeks or more.",
                  on_air_share={c: round(v["national_weeks_on"] / v["weeks"], 3) for c, v in ch.items()}))
    flat = {c: v["within_geo_cv_on_air"] for c, v in ch.items()
            if v["within_geo_cv_on_air"] == v["within_geo_cv_on_air"]
            and v["within_geo_cv_on_air"] < MIN_WITHIN_GEO_CV}
    out.append(_c("identifiability.within_region", "warn" if flat else "pass",
                  ("Little week-to-week variation within regions when on air: "
                   + ", ".join(f"{_label(c)} (cv {v:.2f})" for c, v in flat.items())
                   + f" (under {MIN_WITHIN_GEO_CV:.2f}). Its effect is learnt from on/off switches only.")
                  if flat else "Every channel varies within regions while on air.",
                  within_geo_cv={c: v["within_geo_cv_on_air"] for c, v in ch.items()}))
    stats = signals.flighting_stats(p.df.to_dict("records"), date=p.date, outcome=p.outcome,
                                    spend_columns=p.channels)
    ft = signals.flight_timing(stats)
    out.append(_c("identifiability.flight_timing", "warn" if ft["fired"] else "pass",
                  ("Flights run in high-sales weeks: "
                   + ", ".join(f"{_label(c)}'s on-air weeks sell {r - 1:.0%} more"
                               for c, r in ft["values"]["outcome_ratio"].items())
                   + ". A model may credit the flight with sales the season brought.") if ft["fired"]
                  else "No flighted channel runs mainly in high-sales weeks.",
                  ["flighted-channels-run-in-high-weeks"] if ft["fired"] else [],
                  outcome_ratio={c: s["outcome_ratio"] for c, s in stats.items()}))
    return out


# ------------------------------------------------------------- 4. collinearity

def _adstock(df: pd.DataFrame, cols: list[str], geo: str, date: str, decay: float) -> pd.DataFrame:
    df = df.sort_values([geo, date])
    out = pd.DataFrame(index=df.index, columns=cols, dtype=float)
    for _, g in df.groupby(geo):
        x = g[cols].to_numpy(float)
        a = np.zeros_like(x)
        for t in range(len(x)):
            a[t] = x[t] + (decay * a[t - 1] if t else 0.0)
        out.loc[g.index] = a
    return out.loc[df.index]


def _shared(df: pd.DataFrame, c: str, date: str) -> float:
    x = df[c].astype(float)
    tot = float(((x - x.mean()) ** 2).sum())
    wk = x.groupby(df[date]).transform("mean")
    return float(((wk - x.mean()) ** 2).sum() / tot) if tot > 0 else float("nan")


def collinearity(p: Panel, dc: dict) -> list[dict]:
    df, chs, out = p.df.sort_values([p.geo, p.date]), p.channels, []
    vif = dc["vif_over_10"]
    out.append(_c("collinearity.vif", "warn" if vif else "pass",
                  (f"Variance inflation over {MAX_VIF:g} within regions: "
                   + ", ".join(f"{_label(c)} ({dc['vif_within_geo'][c]})" for c in vif)
                   + ". The other inputs predict these channels almost exactly.") if vif
                  else f"No channel's variance inflation is over {MAX_VIF:g}.",
                  vif_within_geo=dc["vif_within_geo"]))

    ad = _adstock(df, chs, p.geo, p.date, ADSTOCK_DECAY)
    ad[p.geo], ad[p.date] = df[p.geo], df[p.date]
    w_ad = ad[chs] - ad.groupby(p.geo)[chs].transform("mean")
    corr_w = w_ad.corr()
    corr_n = ad.groupby(p.date)[chs].sum().corr()
    raw = {(q["a"], q["b"]): q for q in dc["correlated_pairs"]}
    pairs = []
    for i, a in enumerate(chs):
        for b in chs[i + 1:]:
            r_raw = raw.get((a, b)) or raw.get((b, a))
            ra_w, ra_n = float(corr_w.loc[a, b]), float(corr_n.loc[a, b])
            after = abs(ra_w) >= PAIR_WITHIN_R or abs(ra_n) >= PAIR_NATIONAL_R
            if not (r_raw or after):
                continue
            sa, sb = _shared(df, a, p.date), _shared(df, b, p.date)
            pairs.append({"a": a, "b": b,
                          "raw": {k: r_raw[k] for k in ("national", "within_geo")} if r_raw else None,
                          "after_carryover": {"national": round(ra_n, 3), "within_geo": round(ra_w, 3)},
                          "only_after_carryover": not r_raw,
                          "shared_across_regions": [round(sa, 3), round(sb, 3)],
                          "regions_cannot_separate": sa >= SHARED_VARIATION and sb >= SHARED_VARIATION})
    entries = []
    if pairs:
        entries.append("collinear-channels-swap-a-brand-effect")
        if signals.vif_misses_pairs(dc)["fired"]:
            entries.insert(0, "vif-passes-but-pairs-are-inseparable")

    def say(q):
        r = q["raw"] or q["after_carryover"]
        s = (f"{_label(q['a'])} and {_label(q['b'])} move together (r {r['within_geo']:.2f} within regions, "
             f"{r['national']:.2f} nationally{', after carryover only' if q['only_after_carryover'] else ''})")
        if q["regions_cannot_separate"]:
            s += ", and the regions add little to tell them apart"
        return s
    pairs.sort(key=lambda q: -abs((q["raw"] or q["after_carryover"])["within_geo"]))
    more = len(pairs) - MAX_PAIRS_NAMED
    out.append(_c("collinearity.pairs", "warn" if pairs else "pass",
                  ("Pairs the data may not separate: " + "; ".join(map(say, pairs[:MAX_PAIRS_NAMED]))
                   + (f"; and {more} more pair(s)" if more > 0 else "")
                   + f". Options: {OPTIONS}.") if pairs
                  else "No pair of channels moves together, raw or after carryover.",
                  entries, pairs=pairs, adstock_decay=ADSTOCK_DECAY))

    std = w_ad.std()
    keep = [c for c in chs if std[c] > 0]
    wr = df[keep] - df.groupby(p.geo)[keep].transform("mean")
    z = (wr / wr.std()).to_numpy(float)
    sv = np.linalg.svd(z, compute_uv=False) if len(keep) > 1 else np.array([1.0, 1.0])
    cond = float(sv[0] / sv[-1]) if sv[-1] > 0 else float("inf")
    out.append(_c("collinearity.condition_number", "warn" if cond > MAX_CONDITION else "pass",
                  (f"The channels together are close to redundant within regions (condition number "
                   f"{cond:.0f}, over {MAX_CONDITION:g}): some mix of channels barely varies, so their "
                   "split is fragile.") if cond > MAX_CONDITION
                  else f"Condition number {cond:.1f}: the channels vary independently enough.",
                  condition_number=round(cond, 2)))
    return out


# ------------------------------------------------------------- 5. confounding

def confounding(p: Panel, dc: dict) -> list[dict]:
    df, out = p.df.sort_values([p.geo, p.date]), []
    df_ = signals.demand_following(dc, min_seasonal_share=SEASONAL_SHARE)
    hit = dict(df_["values"].get("seasonal_share") or {}) if df_["fired"] else {}
    temps = [c for c in p.controls if "temp" in c.lower()]
    temp_hit = {}
    if temps:
        w = panel.within(df, p.channels + temps, p.geo)
        for c in p.channels:
            for t in temps:
                r = float(np.corrcoef(w[c], w[t])[0, 1]) if w[c].std() > 0 and w[t].std() > 0 else 0.0
                if abs(r) >= TEMPERATURE_R:
                    temp_hit[c] = round(r, 3)
    found = [f"{_label(c)} ({s:.0%} of its spend follows the season)" for c, s in hit.items()] + \
            [f"{_label(c)} (r {r:.2f} with temperature within regions)" for c, r in temp_hit.items()
             if c not in hit]
    out.append(_c("confounding.demand_following", "warn" if found else "pass",
                  ("Spend that follows demand: " + ", ".join(found)
                   + ". A model will tend to credit these channels with sales the season brought; "
                     "check them against an experiment.") if found
                  else "No channel's spend mainly follows the season or temperature.",
                  ["demand-following-channel-over-credited"] if found else [],
                  seasonal_share={c: v["seasonal_share"] for c, v in dc["channels"].items()},
                  temperature_r=temp_hit))

    ad = _adstock(df, p.channels, p.geo, p.date, ADSTOCK_DECAY)
    lagged = pd.concat([ad.groupby(df[p.geo]).shift(k).add_suffix(f"_l{k}") for k in range(MEDIATOR_LAGS + 1)],
                       axis=1)
    ok = lagged.notna().all(axis=1)
    X = lagged[ok] - lagged[ok].groupby(df.loc[ok, p.geo]).transform("mean")
    r2s = {}
    for c in p.controls:
        y = df.loc[ok, c].astype(float)
        y = y - y.groupby(df.loc[ok, p.geo]).transform("mean")
        r2s[c] = round(panel.r2(y.to_numpy(), X.to_numpy(float)), 3) if y.std() > 0 else None
    declared = [c for c in p.controls if c in p.mediators]
    sig = signals.mediator_controls(r2s, declared=declared, min_r_squared=MEDIATOR_R2)
    found = list((sig["values"].get("r_squared") or {}) if sig["fired"] else {})
    trade = ("With it as a control, media's effect through it (brand building, searches media prompted) is "
             "credited to the control and media are under-credited; left out, its other causes can bias "
             "media up. Options: leave it out and report total effects, keep it and report direct effects "
             "only, or model the pathway.")
    parts = []
    if found:
        parts.append(", ".join(f"{_label(c)} ({r2s[c]:.0%})" for c in found)
                     + f": media explain this share of {'its' if len(found) == 1 else 'each one'}'s "
                       f"variation within regions. {'It' if len(found) == 1 else 'Each'} {MEDIATOR_WORDING}")
    if declared:
        parts.append(f"{', '.join(map(_label, declared))} {'is' if len(declared) == 1 else 'are'} declared "
                     "as sitting between media and sales")
    out.append(_c("confounding.mediators", "warn" if found else "pass",
                  (". ".join(parts) + ". " + trade) if parts
                  else "No control looks like a step between media and sales.",
                  ["control-is-a-mediator"] if parts else [],
                  r_squared=r2s, declared=declared, undeclared=found, threshold=MEDIATOR_R2,
                  adstock_decay=ADSTOCK_DECAY, lags=MEDIATOR_LAGS))
    return out


# ------------------------------------------------------------- 6. experiments

def experiments(p: Panel) -> list[dict]:
    folder = p.experiments
    recs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(folder.glob("*.json"))] \
        if folder and folder.is_dir() else []
    if not recs:
        return [_c("experiments", "not applicable", "No experiments are registered.")]
    dates = [str(d) for d in p.dates]
    pos = {d: i for i, d in enumerate(dates)}
    tests = []
    for r in recs:
        if r.get("start_date") in pos:
            tests.append({"start": pos[r["start_date"]], "weeks": int(r["weeks"])})
    hol = [c for c in p.controls if "holiday" in c.lower()]
    skip_weeks = set()
    if hol:
        h = p.df.groupby(p.date)[hol].max().max(axis=1).reindex(p.dates)
        skip_weeks = {i for i, v in enumerate(h.to_numpy()) if v > 0}
    w = p.df.assign(t=p.df[p.date].astype(str).map(pos))
    out = []
    for r in recs:
        cid = f"experiments.{r['id']}"
        treat = (r.get("geos") or {}).get("treatment") or []
        if len(treat) != 1 or treat[0] not in set(p.df[p.geo]):
            out.append(_c(cid, "not applicable", "A readout check needs one treated region found in the data.",
                          treatment=treat))
            continue
        if r.get("start_date") not in pos:
            out.append(_c(cid, "warn", f"The test starts {r.get('start_date')}, outside the data's weeks.",
                          start=r.get("start_date")))
            continue
        start, weeks = pos[r["start_date"]], int(r["weeks"])
        measured = int(r.get("measured_weeks") or weeks)
        if start + measured > len(dates):
            out.append(_c(cid, "warn", "The test's measured weeks run past the data's last week."))
            continue
        pre, post = readout.readout_weeks(tests, start, weeks, extra=measured - weeks,
                                          skip=lambda t: t in skip_weeks)
        own = r.get("channel")
        drivers = [c for c in p.channels if c != own] + p.controls + \
                  [m for m in p.mediators if m in p.df.columns and m not in p.controls]
        rc = readout.check(w, region=treat[0], start=start, pre=pre, post=post, drivers=drivers,
                           outcome=p.outcome)
        first = (r.get("history") or [{"record": r}])[0]["record"]
        lift = ((r.get("lift") or {}).get("pct") or {}).get("estimate")
        if lift is None:
            out.append(_c(cid, "not applicable", "The record has no percentage lift to compare with."))
            continue
        chk = {"window": {"readout": measured, "record": int(first.get("measured_weeks", first["weeks"]))},
               "lift_pct": lift, **rc}
        sig = signals.readout_confounded(chk)
        found = sig["values"].get("found") or []
        words = {"window_mismatch": (f"its measured window was revised from {chk['window']['record']} to "
                                     f"{measured} weeks: check the readout uses the current one"),
                 "pre_trend": (f"the test region's gap to the controls moved {rc['pre_gap_drift_pct']:+.2f}% "
                               f"before the test began, against a lift of {lift:+.2f}%"),
                 "driver_moved": "other drivers moved in the test region: " + ", ".join(
                     f"{_label(k)} (z {v:+.2f})" for k, v in (sig["values"].get("drivers_moved") or {}).items())}
        name = f"The {_label(own or 'channel')} test in {treat[0]}"
        out.append(_c(cid, "warn" if found else "pass",
                      (f"{name} may measure more than the test: " + "; ".join(words[f] for f in found)
                       + ". Check the readout before calibrating with it.") if found
                      else f"{name}: no sign that the readout measures more than the test.",
                      ["experiment-readout-confounded"] if found else [],
                      readout_weeks={"pre": pre, "post": post}, **chk, found=found))
    return out
