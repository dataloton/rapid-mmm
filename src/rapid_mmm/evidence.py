"""Evidence that isn't an MMM: a no-media forecast benchmark and multi-touch
attribution (MTA). Standard library only, like results.py.

Neither is ever part of compare_models' agreement verdicts, ranking or
optimiser: they answer different questions.

- A **benchmark** (``"kind": "benchmark"``, written by
  rapid-mmm-benchmark-arima) forecasts the holdout weeks without media.
  Its primary forecast is an ARIMAX using the same controls as the MMMs; a
  pure ARIMA on the outcome alone is kept as a secondary line. Setting each
  MMM's holdout error against it says what media adds to prediction.
- **MTA** (``"kind": "mta"``, written by rapid-mmm-import-mta) credits
  digital conversions to channels by path. It is correlational, over-credits
  lower-funnel channels and can't see offline media, so it is a cross-check
  on the MMMs' ROI, not a rival estimate.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import i18n
from .errors import UserFileNotFoundError, UserValueError
from .export_common import fingerprints_differ, fit_stats

KINDS = ("mmm", "benchmark", "mta")

# "What media adds": an MMM within this share of the benchmark's MAPE is
# "about the same"; better by more is "better".
SAME_BAND = 0.05
# MTA ROAS / MMM ROI readings.
MTA_MORE = 1.5
MTA_LESS = 1 / 1.5

MTA_CAVEATS = (
    "MTA is correlational: it credits the touchpoints on converting paths, not "
    "the conversions a channel caused, so it can't separate a channel's effect "
    "from who it reaches.",
    "MTA over-credits lower-funnel channels such as search, which sit close to "
    "the conversion, and under-credits upper-funnel ones that start the journey.",
    "MTA can't see offline media (TV, radio, out of home) or untracked "
    "touchpoints, so those channels are not measurable by MTA, which is not the "
    "same as having no effect.",
)
NOT_MEASURABLE = "not measurable by MTA"


def folder_kind(folder: str | Path) -> str:
    info = json.loads((Path(folder) / "model_info.json").read_text(encoding="utf-8"))
    kind = info.get("kind", "mmm")
    if kind not in KINDS:
        raise UserValueError(
            what=f"{folder}/model_info.json gives the kind {kind!r}.",
            why=f"model_info.json kind must be one of {KINDS}.",
            next_step=("set \"kind\" to \"mmm\" (a model; the default if left out), \"benchmark\" "
                       "(rapid-mmm-benchmark-arima) or \"mta\" (rapid-mmm-import-mta)."))
    return kind


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _f(v) -> float | None:
    return None if v in (None, "") else float(v)


def _join(names) -> str:
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# Why a model that passes its own checks is held at REVIEW, for the tools,
# the dashboard and the report.
UNBEATEN = ("The model passed its own checks but doesn't beat a no-media forecast on "
            "held-out weeks; see the warnings.")

# ----------------------------------------------------------- benchmark

@dataclass(frozen=True)
class Benchmark:
    kind = "benchmark"
    model_name: str
    engine: str
    outcome: str
    currency: str
    holdout_window: dict
    # The primary forecast: {"label", "exog", "order", "seasonal_order", "aic",
    # "fit": {"train": {...}, "test": {...}}}; the secondary likewise or None.
    primary: dict
    secondary: dict | None
    # One row per held-out date: date, actual, forecast, lower, upper and,
    # with a secondary forecast, forecast_arima, lower_arima, upper_arima.
    forecast: tuple = ()
    interval_level: float = 0.9
    notes: dict = field(default_factory=dict)
    data_fingerprint: dict | None = None
    outcome_column: str = ""            # as on MMMResults, for outcomes.says_count
    outcome_from: str = ""

    @classmethod
    def load(cls, folder: str | Path) -> "Benchmark":
        folder = Path(folder)
        info = json.loads((folder / "model_info.json").read_text(encoding="utf-8"))
        rows = []
        for r in _read_csv(folder / "holdout_forecast.csv"):
            rows.append({k: (r[k] if k == "date" else _f(r[k])) for k in r})
        if not rows:
            raise UserFileNotFoundError(
                what=f"{folder} has no holdout_forecast.csv (or it has no rows).",
                why="a benchmark folder is read from the holdout forecast that rapid-mmm-benchmark-arima writes.",
                next_step="rerun rapid-mmm-benchmark-arima into that folder, or remove it from the model list.")
        return cls(model_name=info.get("model_name", "benchmark"),
                   engine=info.get("engine", ""), outcome=info.get("outcome", "revenue"),
                   currency=info.get("currency", ""),
                   holdout_window=info["holdout_window"], primary=info["primary"],
                   secondary=info.get("secondary"), forecast=tuple(rows),
                   interval_level=float(info.get("interval_level", 0.9)),
                   notes=info.get("notes") or {},
                   data_fingerprint=info.get("data_fingerprint"),
                   outcome_column=info.get("outcome_column") or "", outcome_from=info.get("outcome_from") or "")

    def describe(self) -> dict:
        return {"kind": "benchmark", "model_name": self.model_name,
                "engine": self.engine or None, "outcome": self.outcome,
                "currency": self.currency, "holdout_window": self.holdout_window,
                "forecast": self.primary["label"],
                "note": "A no-media forecast: a benchmark for the MMMs' holdout fit, "
                        "not an MMM. It has no channels."}

    def summary(self) -> dict:
        out = {**self.describe(), "primary": self.primary, "interval_level": self.interval_level}
        if self.secondary:
            out["secondary"] = self.secondary
        if self.notes:
            out["notes"] = self.notes
        return out


def _fp(fp: dict | None) -> str:
    """A fingerprint in a message: the file name and the hash's first 12 characters."""
    if not fp:
        return "no fingerprint"
    return f"{fp.get('file') or 'data'} {fp['sha256'][:12]}"


def _test_fit(health: dict) -> dict | None:
    fit = health.get("fit") or {}
    level = "national" if "national" in fit else next(iter(fit), None)
    return (fit.get(level) or {}).get("test") if level else None


def same_data_fingerprint(r) -> dict | None:
    """The fingerprint a model counts as fitted on: its own, or, when its
    export records a derivation that checks out (derived_data.check), the
    source file's. Nothing looser: an unchecked or failed derivation leaves
    the model's own fingerprint. It is here and not in compare.py because
    ``media_adds`` needs it and compare.py imports this module."""
    d = r.data_derivation
    if d is not None and getattr(d, "source", None):
        return d.source
    return r.data_fingerprint


def read_other_data(mmm, bench: Benchmark) -> bool:
    """Whether the benchmark's file is neither the one the model read nor the
    checked source of the model's copy."""
    return all(fingerprints_differ(file, bench.data_fingerprint)
               for file in (mmm.data_fingerprint, same_data_fingerprint(mmm)))


def _different_data(name: str, mmm, bench: Benchmark) -> str:
    """Why a model isn't set against the benchmark, for the tools' answers. A
    copy that can't be confirmed may still hold the same data, so its reason
    is given. The dashboard has a sentence of its own, without files and
    hashes (``dash.bench_other_files``). Its page still holds this one in its
    data, so the source is named without its folder."""
    files = f"{_fp(mmm.data_fingerprint)} vs {_fp(bench.data_fingerprint)}"
    d = mmm.data_derivation
    if getattr(d, "problem", None):
        why = d.problem.replace(str(d.derived_from.get("path")), str(d.derived_from.get("file")))
        return (f"{name} and the benchmark read different files ({files}), and the note on {name}'s copy can't show "
                f"that they hold the same data: {why}. So their holdout errors aren't comparable.")
    return (f"{name} and the benchmark were fitted on different data ({files}), "
            "so their holdout errors aren't comparable.")


def media_adds(name: str, mmm, bench: Benchmark) -> dict:
    """An MMM's holdout error against the benchmark's no-media forecasts.

    The gap to the primary forecast (same controls, no media) is what media
    adds; the pure ARIMA line is shown for context. Comparable only when both
    read the same data and held out the same window. A model that read a
    checked copy read the same data as its source: Meridian, on the copy with
    a population column that ``init`` writes (issue 168).
    """
    out: dict = {"benchmark": bench.model_name, "against": bench.primary["label"]}
    if read_other_data(mmm, bench):
        out.update(comparable=False, verdict="not comparable", text=_different_data(name, mmm, bench))
        return out
    window = mmm.health.get("holdout_window")
    if not window or "dates" not in window:
        out.update(comparable=False, verdict="not comparable",
                   text=f"{name} has no date holdout window, so it can't be set against "
                        "the no-media forecast.")
        return out
    primary_fit = bench.primary["fit"]["test"]
    secondary_fit = ((bench.secondary or {}).get("fit") or {}).get("test")
    if window != bench.holdout_window:
        # A model that reports only part of the benchmark's window (Robyn's
        # test half) is compared on those weeks, the benchmark rescored there.
        rows = [r for r in bench.forecast
                if any(a <= r["date"] <= b for a, b in window["dates"])]
        if not rows or not _inside(window, bench.holdout_window):
            out.update(comparable=False, verdict="not comparable",
                       text=f"{name} held out different weeks from the benchmark "
                            f"({_window(window)} vs {_window(bench.holdout_window)}), so "
                            "their holdout errors aren't comparable.")
            return out
        actual = [r["actual"] for r in rows]
        primary_fit = fit_stats(actual, [r["forecast"] for r in rows])
        if secondary_fit and "forecast_arima" in rows[0]:
            secondary_fit = fit_stats(actual, [r["forecast_arima"] for r in rows])
        out["weeks_compared"] = (f"{name} reports {len(rows)} of the benchmark's held-out "
                                 f"weeks ({_window(window)}); the benchmark is scored on "
                                 "those weeks too.")
    test = _test_fit(mmm.health)
    b = primary_fit
    if not test or test.get("mape") is None or not b.get("mape"):
        out.update(comparable=False, verdict="not comparable",
                   text=f"{name} exported no holdout MAPE to compare.")
        return out
    gain = 1 - test["mape"] / b["mape"]
    out.update(comparable=True, holdout_window=window,
               mmm={"mape": test["mape"], "r_squared": test.get("r_squared")},
               no_media={"mape": b["mape"], "r_squared": b.get("r_squared")},
               mape_improvement=gain)
    against = ("a forecast using the same controls but no media"
               if bench.primary.get("exog") else "a forecast with no media")
    nums = f"holdout MAPE {test['mape']:.1%} vs {b['mape']:.1%}"
    if gain >= SAME_BAND:
        out["verdict"] = "better"
        out["text"] = (f"{name} predicts held-out weeks {gain:.0%} more accurately than "
                       f"{against} ({nums}).")
    elif gain > -SAME_BAND:
        out["verdict"] = "about the same"
        out["text"] = (f"{name} predicts held-out weeks no more accurately than {against} "
                       f"({nums}): its media effects add little to the fit. Treat its "
                       "channel results with caution.")
    else:
        out["verdict"] = "worse"
        out["text"] = (f"{name} predicts held-out weeks {-gain:.0%} less accurately than "
                       f"{against} ({nums}). Its media effects are not helping it "
                       "predict: don't rely on its channel results until that's explained.")
    if bench.primary.get("converged") is False:      # recorded from v0.12
        out["benchmark_caveat"] = ("The benchmark's own fit didn't converge, so its forecast is rough and "
                                   "this comparison may flatter the model.")
        out["text"] += " " + out["benchmark_caveat"]
    if secondary_fit and secondary_fit.get("mape"):
        s = secondary_fit
        out["outcome_only"] = {"label": bench.secondary["label"], "mape": s["mape"],
                               "r_squared": s.get("r_squared"),
                               "mape_improvement": 1 - test["mape"] / s["mape"]}
        if bench.secondary.get("converged") is False:
            out["outcome_only"]["caveat"] = "This forecast's own fit didn't converge, so it is rough."
    out["note"] = ("The MMM saw the held-out weeks' actual spend and controls; the "
                   "benchmark saw the same controls but no media. Beating it is "
                   "necessary, not sufficient, evidence that the media effects are right.")
    if kept := _kept({name: _learned_from(mmm, bench)}):
        out["weeks_note"] = kept_note("forecast", kept)
    leak = mmm.health.get("holdout_leak")
    if leak:
        out["holdout_clean"] = False
        out["holdout_caveat"] = (f"{leak} The benchmark's holdout is clean (it is fitted "
                                 f"on the training weeks only), so this comparison "
                                 f"slightly favours {name}.")
    return out


def _inside(inner: dict, outer: dict) -> bool:
    """Every date range of ``inner`` lies within one of ``outer``'s."""
    return all(any(c <= a and b <= d for c, d in outer["dates"]) for a, b in inner["dates"])


def unbeaten(adds: list[dict]) -> list[dict]:
    """The comparisons (``media_adds``) in which the model doesn't predict
    better than the no-media forecast. One that couldn't be made isn't one."""
    return [a for a in adds if a.get("comparable") and a["verdict"] != "better"]


# --------------------------------------- weeks that one fit left out and another kept

# What hb and Meridian call the one series of national data.
NATIONAL = {"national", "national_geo"}
KEPT = {"forecast": "note.forecast_weeks", "robyn": "note.robyn_weeks"}
MOST_NAMED = 5         # regions; for more, their number


def left_out_weeks(r) -> set[tuple[str, str]] | None:
    """The region-weeks a fit left out, as its export records them: Meridian's
    ``health.masked_geo_weeks``, hb's and PyMC-Marketing's
    ``notes.plan_options.excluded_geo_weeks``. None when the export doesn't
    say (PyMC-Marketing's didn't before 0.12.4), or not as such pairs."""
    health, plan = getattr(r, "health", None) or {}, (getattr(r, "notes", None) or {}).get("plan_options")
    listed = health.get("masked_geo_weeks", plan.get("excluded_geo_weeks") if isinstance(plan, dict) else None)
    if isinstance(listed, (list, tuple)) and all(
            isinstance(w, (list, tuple)) and [type(x) for x in w] == [str, str] for w in listed):
        return {tuple(w) for w in listed}
    return None


def _weeks(r) -> set[tuple[str, str]]:
    """The same, with "" for the region of data with one series: a file whose
    region column holds one name is one too."""
    one = len(getattr(r, "data_regions", ())) == 1
    return {("" if one or g in NATIONAL else g, day) for g, day in left_out_weeks(r) or ()}


def _kept(left: dict[str, set]) -> dict | None:
    """Who left weeks out that the other kept, whether they left out the same
    ones, how many weeks that is and in which regions. The same week in two
    regions is one week."""
    left = {m: weeks for m, weeks in left.items() if weeks}
    if not left:
        return None
    every = set().union(*left.values())
    return {"models": list(left), "same": all(weeks == every for weeks in left.values()),
            "weeks": len({day for _, day in every}), "regions": sorted({g for g, _ in every} - {""})}


def _learned_from(r, bench: Benchmark) -> set:
    """The weeks a model left out that the forecast learned from: those before
    its held-out ones."""
    start = min(a for a, _ in bench.holdout_window["dates"])
    return {w for w in _weeks(r) if w[1] < start}


def kept_by_forecast(models: dict, benchmarks: dict) -> dict | None:
    """The weeks a no-media forecast learned from and a model compared with it
    left out (issue 145)."""
    left: dict[str, set] = {}
    for m, r in models.items():
        for b in benchmarks.values():
            if media_adds(m, r, b).get("comparable"):
                left.setdefault(m, set()).update(_learned_from(r, b))
    return _kept(left)


def _never_saw(r, day: str) -> bool:
    """Whether the exported model wouldn't have learned from this week anyway,
    because it holds it out. PyMC-Marketing's exported model is fitted on
    every week; only its holdout figures come from a fit without them."""
    held = (r.health.get("holdout_window") or {}).get("dates") or []
    return "pymc-marketing" not in (r.engine or "").lower() and any(a <= day <= b for a, b in held)


def kept_by_robyn(models: dict) -> dict | None:
    """The weeks Robyn read and a model beside it left out (issue 145). Not a
    week that model wouldn't have learned from anyway (``_never_saw``), nor
    one outside the weeks Robyn models. Only fits of the same data count."""
    robyn = [r for r in models.values() if "robyn" in (getattr(r, "engine", None) or "").lower()]
    left = {}
    for m, r in models.items():
        beside = [x for x in robyn if not fingerprints_differ(same_data_fingerprint(r), same_data_fingerprint(x))]
        left[m] = {w for w in _weeks(r) if not _never_saw(r, w[1]) and any(_in_period(w[1], x.period) for x in beside)}
    return _kept(left)


def _in_period(day: str, period: str | None) -> bool:
    start, _, end = (period or "").partition("/")
    return not end or start <= day <= end


def kept_text(kind: str, kept: dict, model=str, region=str) -> i18n.Text:
    """The sentence on weeks that the no-media forecast (``kind`` "forecast")
    or Robyn ("robyn") kept, in the active language. ``model`` and
    ``region`` give the reader's names for them."""
    places = len(kept["regions"])
    return i18n.t(KEPT[kind], models=i18n.join([model(m) for m in kept["models"]], "and" if kept["same"] else "or"),
                  n=len(kept["models"]), weeks=kept["weeks"], named="many" if places > MOST_NAMED else bool(places),
                  regions=i18n.join(region(g) for g in kept["regions"]), places=places, kept=kept)


def kept_note(kind: str, kept: dict) -> i18n.Text:
    """The same for the tools, which answer in English whatever language a page
    is being written in. ``kept_again`` writes it for the page."""
    with i18n.use(i18n.DEFAULT, i18n.currency()):
        return kept_text(kind, kept)


def kept_again(text: str, model=str, region=str) -> i18n.Text | None:
    """A tool's ``kept_note`` in the active language, with the page's names.
    None for any other text."""
    for kind, key in KEPT.items():
        if getattr(text, "key", None) == key:
            return kept_text(kind, text.params["kept"], model, region)
    return None


def forecast_warnings(adds) -> list[str]:
    """What a model's health warns about the no-media forecast: each comparison
    it doesn't win, then the weeks it left out and the forecast kept. One
    sentence is enough for several forecasts: the one whose holdout starts
    last kept every week that the others did. ``adds``: a health answer's
    ``what_media_adds``."""
    weak = unbeaten([adds] if isinstance(adds, dict) else adds or [])
    kept = sorted((a["weeks_note"] for a in weak if "weeks_note" in a), key=lambda note: note.params["weeks"])
    return [*(a["text"] for a in weak), *kept[-1:]]


def health_with_benchmarks(name: str, mmm, benchmarks: dict) -> dict:
    """``mmm.model_health()`` plus "what media adds" against each benchmark.

    An MMM that doesn't beat the no-media forecast gets a warning, and a
    "Healthy" verdict drops to "Usable with caution".
    """
    out = mmm.model_health()
    if not benchmarks:
        return out
    adds = [media_adds(name, mmm, b) for b in benchmarks.values()]
    out["what_media_adds"] = adds if len(adds) > 1 else adds[0]
    if weak := forecast_warnings(adds):
        out["warnings"] = [*(out.get("warnings") or []), *weak]
        if out["verdict"] == "Healthy":
            out["verdict"] = "Usable with caution"
            out["explanation"] = UNBEATEN
            out |= {"status": "REVIEW", "status_summary": out["explanation"]}
    return out


def _window(w) -> str:
    if isinstance(w, dict) and w.get("dates"):
        return ", ".join(f"{a} to {b}" for a, b in w["dates"])
    return str(w)


# ----------------------------------------------------------------- MTA

@dataclass(frozen=True)
class MTAEvidence:
    kind = "mta"
    model_name: str
    source: str
    period: str
    currency: str
    methods: tuple
    # MMM channel -> {method: {"attributed_conversions", "attributed_revenue", "spend"}}
    channels: dict
    mapping: dict = field(default_factory=dict)
    not_in_mmm: tuple = ()
    warnings: tuple = ()
    notes: dict = field(default_factory=dict)

    @classmethod
    def load(cls, folder: str | Path) -> "MTAEvidence":
        folder = Path(folder)
        info = json.loads((folder / "model_info.json").read_text(encoding="utf-8"))
        channels: dict = {}
        methods: list[str] = []
        for r in _read_csv(folder / "attribution.csv"):
            if r["method"] not in methods:
                methods.append(r["method"])
            channels.setdefault(r["channel"], {})[r["method"]] = {
                "attributed_conversions": _f(r["attributed_conversions"]) or 0.0,
                "attributed_revenue": _f(r["attributed_revenue"]) or 0.0,
                "spend": _f(r["spend"]) or 0.0}
        if not channels:
            raise UserFileNotFoundError(
                what=f"{folder} has no attribution.csv (or it has no rows).",
                why="an MTA folder is read from the attribution table that rapid-mmm-import-mta writes.",
                next_step="rerun rapid-mmm-import-mta into that folder, or remove it from the model list.")
        return cls(model_name=info.get("model_name", "mta"), source=info.get("source", ""),
                   period=info.get("period", ""), currency=info.get("currency", ""),
                   methods=tuple(info.get("methods") or methods), channels=channels,
                   mapping=info.get("mapping") or {},
                   not_in_mmm=tuple(info.get("not_in_mmm") or ()),
                   warnings=tuple(info.get("warnings") or ()), notes=info.get("notes") or {})

    def describe(self) -> dict:
        return {"kind": "mta", "model_name": self.model_name, "source": self.source,
                "period": self.period, "currency": self.currency,
                "methods": list(self.methods), "channels": sorted(self.channels),
                "note": "Multi-touch attribution: digital cross-check evidence, not an "
                        "MMM. Never part of the models' agreement verdicts."}


def _reading(ratio: float | None) -> str:
    if ratio is None:
        return "n/a"
    if ratio > MTA_MORE:
        return "MTA credits more"
    if ratio < MTA_LESS:
        return "MTA credits less"
    return "similar"


def mta_crosscheck(mta: MTAEvidence, mmms: dict, method: str | None = None,
                   name: str = "mta") -> dict:
    """Per MMM channel: MTA ROAS by method, each MMM's ROI, and their ratio.

    MMM channels with no MTA data are listed as not measurable by MTA, never
    as zero. When an MMM's outcome isn't revenue, MTA conversions per unit of
    spend are compared instead.
    """
    methods = list(mta.methods)
    if method is not None:
        if method not in methods:
            raise UserValueError(
                what=f"MTA method {method!r} isn't in {name}; it has {', '.join(methods)}.",
                why="the methods are the attribution methods the MTA export was imported with.",
                next_step="ask again with one of those methods, or leave the method out to compare them all.")
        methods = [method]
    warnings = list(mta.warnings)
    for m, r in mmms.items():
        if mta.period and r.period and mta.period != r.period:
            warnings.append(f"The MTA data covers {mta.period} but {m} covers {r.period}; "
                            "ratios compare different periods.")
        if mta.currency and r.currency and mta.currency != r.currency:
            warnings.append(f"The MTA data is in {mta.currency} but {m} is in {r.currency}.")
    if mta.not_in_mmm:
        warnings.append(f"MTA channels not mapped to any MMM channel, left out: "
                        f"{', '.join(mta.not_in_mmm)}.")
    mmm_channels = sorted({c for r in mmms.values() for c in r.channels})
    rows = []
    for ch in sorted(set(mmm_channels) | set(mta.channels)):
        rois = {m: r.channel_roi(ch) for m, r in mmms.items() if ch in r.channels}
        mmm = {m: {"roi": x["roi"], "roi_definition": x["roi_definition"],
                   **({"roi_ci": x.get("roi_ci")} if mmms[m].n_draws else {})}
               for m, x in rois.items()}
        if ch not in mta.channels:
            rows.append({"channel": ch, "measurable": False, "mmm": mmm,
                         "note": f"{NOT_MEASURABLE}: no tracked touchpoints, as is usual "
                                 "for offline media. This is not evidence of zero effect."})
            continue
        by = mta.channels[ch]
        mta_rows, ratio, reading = {}, {}, {}
        for meth in methods:
            a = by.get(meth)
            if not a:
                continue
            spend = a["spend"]
            mta_rows[meth] = {
                "spend": spend,
                "attributed_revenue": a["attributed_revenue"],
                "attributed_conversions": a["attributed_conversions"],
                "roas": a["attributed_revenue"] / spend if spend else None,
                "conversions_per_spend": a["attributed_conversions"] / spend if spend else None}
            ratio[meth], reading[meth] = {}, {}
            for m, r in mmms.items():
                if m not in rois or not rois[m]["roi"]:
                    continue
                key = "roas" if r.money_outcome else "conversions_per_spend"
                v = mta_rows[meth][key]
                q = v / rois[m]["roi"] if v is not None else None
                ratio[meth][m] = q
                reading[meth][m] = _reading(q)
        row = {"channel": ch, "measurable": True, "mta": mta_rows, "mmm": mmm,
               "ratio": ratio, "reading": reading}
        if ch not in mmm_channels:
            row["note"] = "In the MTA data but in none of the MMMs."
        rows.append(row)
    return {
        "evidence": name,
        "source": mta.source,
        "period": mta.period,
        "methods": methods,
        "caveats": list(MTA_CAVEATS),
        "warnings": warnings,
        "channels": rows,
        "summary": _mta_summary(rows, methods, {r.money_outcome for r in mmms.values()}),
        "note": ("Ratio = MTA ROAS / MMM ROI (for an MMM whose outcome isn't revenue, MTA "
                 f"conversions per unit of spend / MMM ROI). Above {MTA_MORE:.1f}: MTA "
                 f"credits more; below {MTA_LESS:.2f}: MTA credits less. Cross-check "
                 "evidence only: never part of the models' agreement verdicts."),
    }


def _channel_spans(rows, methods) -> list[tuple[str, float, float, str]]:
    """(channel, lowest ratio, highest ratio, word) per measurable channel.
    The word reads the span as a whole: all within the similar band
    "roughly agrees"; otherwise all below 1 "credits less", all above 1
    "credits more", and anything straddling 1 "is mixed"."""
    out = []
    for r in rows:
        if not r["measurable"]:
            continue
        qs = [q for meth in methods for q in (r["ratio"].get(meth) or {}).values()
              if q is not None]
        if not qs:
            continue
        lo, hi = min(qs), max(qs)
        word = ("roughly agrees" if lo >= MTA_LESS and hi <= MTA_MORE
                else "credits less" if hi < 1 else "credits more" if lo > 1 else "is mixed")
        out.append((r["channel"], lo, hi, word))
    return out


def _span(lo, hi) -> str:
    return f"{lo:.1f}×" if abs(hi - lo) < 0.05 else f"{lo:.1f}–{hi:.1f}×"


def _mta_summary(rows, methods, revenue: set[bool]) -> str:
    """``revenue``: whether the MMMs explain revenue. The ratio is of what
    each one is compared with (``mta_crosscheck``), so it is named by that."""
    what = {(True,): "MTA ROAS is", (False,): "MTA conversions per unit of spend are"}.get(tuple(revenue), "MTA is")
    parts = [f"for {ch}, {what} {_span(lo, hi)} the MMMs' ROI across methods "
             f"(MTA {word})" for ch, lo, hi, word in _channel_spans(rows, methods)]
    dark = [r["channel"] for r in rows if not r["measurable"]]
    text = ("Compared with the MMMs, " + "; ".join(parts) + "." if parts
            else "No channel has both MTA and MMM figures.")
    if dark:
        text += f" {_join(dark)} {'is' if len(dark) == 1 else 'are'} {NOT_MEASURABLE}."
    text += (" MTA is correlational and over-credits lower-funnel channels, so read "
             "this as a cross-check, not a verdict.")
    return text


def mta_short(crosscheck: dict) -> str:
    """One clause for compare_models' summary, e.g. "MTA credits search more
    (1.5–2.1× the MMMs' ROI across methods) and social less (0.1–0.7×); tv is
    not measurable by MTA"."""
    spans = _channel_spans(crosscheck["channels"], crosscheck["methods"])
    bits = []
    for i, (ch, lo, hi, word) in enumerate(spans):
        span = _span(lo, hi) + (" the MMMs' ROI" if i == 0 else "")
        bits.append(f"credits {ch} {word.split()[1]} ({span})" if word.startswith("credits")
                    else f"{word} on {ch} ({span})")
    text = "MTA " + _join(bits) if bits else ""
    dark = [r["channel"] for r in crosscheck["channels"] if not r["measurable"]]
    if dark:
        text += (("; " if text else "") + f"{_join(dark)} "
                 f"{'is' if len(dark) == 1 else 'are'} {NOT_MEASURABLE}")
    return text
