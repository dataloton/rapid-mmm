"""Compare two or more MMMs channel by channel.

Pure Python, like results.py. Every model is compared on its channel
response curves only: synergy from interactions.csv is left out, because it
comes from outside the model and would otherwise make two models look
different (or alike) for reasons the models themselves don't support.
"""

from __future__ import annotations

import statistics
from itertools import combinations

from .errors import InternalError, UserValueError
from .evidence import _fp, health_with_benchmarks, media_adds, mta_crosscheck, mta_short
from .health_rules import holdout_label
from .i18n import t
from .results import ROI_DEFINITION, MMMResults, at_median

# Intervals "overlap substantially" when the overlap covers at least this
# share of the narrower interval.
OVERLAP_AGREE = 0.5
# Without posterior draws, point ROIs agree when within this relative gap.
POINT_AGREE = 0.25
# An optimised spend within +/- this share of current spend counts as "hold".
HOLD_BAND = 0.02
# Current spend differing by more than this between models gets a warning.
SPEND_MISMATCH = 0.05

def basis_text(direct: list[str], with_synergy: list[str]) -> str:
    """What the comparison compares, naming the models being compared:
    ``direct`` report switch-off ROI as their channel ROI (no synergy term),
    ``with_synergy`` add their synergy to the channel's own effect. Names
    are whatever the caller shows (model keys here, the page's labels on the
    dashboard)."""
    parts = []
    if direct:
        parts.append(f"{_join(direct)} report{'s' if len(direct) == 1 else ''} this directly")
    if with_synergy:
        one = len(with_synergy) == 1
        parts.append(f"{_join(with_synergy)} add{'s' if one else ''} {'its' if one else 'their'} "
                     "synergy to the channel's own effect")
    text = ("Switch-off ROI for every model: the outcome lost if the channel were off for "
            "the whole period, per unit of its spend, including any synergy the channel is "
            "part of.")
    if parts:
        text += " " + "; ".join(parts)[:1].upper() + "; ".join(parts)[1:] + "."
    if with_synergy:
        text += (f" {_join(with_synergy)}'s own-effect ROI is not compared." if len(with_synergy) == 1
                 else " Their own-effect ROIs are not compared.")
    return text + " The optimiser runs on each model as loaded, synergy included."

CURVES_ONLY_LABEL = (
    "Secondary view, not the verdict: channel response curves only, every synergy left "
    "out. For hb this is its own-effect ROI; for Meridian, PyMC-Marketing and Robyn it "
    "equals switch-off ROI unless a synergy was supplied with the model. Engines without "
    "a synergy term absorb any synergy into their channel effects, so this view doesn't "
    "compare like with like.")


def overlap_share(a: list[float], b: list[float]) -> float:
    """Overlap of two intervals as a share of the narrower one (0 to 1)."""
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    narrow = min(a[1] - a[0], b[1] - b[0])
    if hi < lo:
        return 0.0
    if narrow <= 0:  # a point inside the other interval
        return 1.0
    return min((hi - lo) / narrow, 1.0)


def overlap_text(x: float) -> str:
    """An overlap below the bar, rounded as shown everywhere but never onto
    the bar (0.496 would read "50% (less than 50%)")."""
    shown = f"{x:.0%}"
    return f"just under {shown}" if shown == f"{OVERLAP_AGREE:.0%}" and x < OVERLAP_AGREE else shown


def is_inconclusive(roi: float, roi_ci: list[float] | None) -> bool:
    """An ROI whose interval is wider than the ROI itself says little."""
    return roi_ci is not None and (roi_ci[1] - roi_ci[0]) > roi


def channel_verdict(rows: dict[str, dict]) -> dict:
    """agree / disagree / inconclusive for one channel across models.

    ``rows`` maps model name to that model's channel figures (``roi``,
    optional ``roi_ci``, ``mroi_ci``, ``share_of_total_ci``).
    """
    vague = [m for m, r in rows.items() if is_inconclusive(r["roi"], r.get("roi_ci"))]
    out: dict = {}
    if all(r.get("roi_ci") for r in rows.values()):
        pairs = list(combinations(rows, 2))
        out["roi_overlap"] = _min_overlap(rows, pairs, "roi_ci")
        for key, name in (("mroi_ci", "mroi_overlap"),
                          ("share_of_total_ci", "contribution_overlap")):
            if all(r.get(key) for r in rows.values()):
                out[name] = _min_overlap(rows, pairs, key)
        method = "intervals"
    else:
        rois = [r["roi"] for r in rows.values()]
        gap = (max(rois) - min(rois)) / max(abs(max(rois)), 1e-12)
        out["roi_relative_gap"] = round(gap, 4)
        method = "point estimates"

    # Amendment B (2026-12-15): "disagree" only when two ranges don't overlap
    # at all, or two medians have opposite signs; these come before the
    # too-uncertain check, since an ROI below zero is always "too uncertain".
    apart = _apart(rows) if method == "intervals" else None
    if apart:
        out["verdict"] = "disagree"
        out["reason"] = apart
    elif vague:
        out["verdict"] = "inconclusive"
        out["reason"] = (f"ROI is too uncertain in {_join(vague)} to compare: its "
                         f"{'interval is' if len(vague) == 1 else 'intervals are'} "
                         "wider than the ROI itself.")
    elif method == "intervals":
        agree = out["roi_overlap"] >= OVERLAP_AGREE
        out["verdict"] = "agree" if agree else "inconclusive"
        out["reason"] = (f"ROI intervals overlap by {overlap_text(out['roi_overlap'])} of the "
                         f"narrower one ({'at least' if agree else 'less than'} "
                         f"{OVERLAP_AGREE:.0%}).")
    else:
        agree = out["roi_relative_gap"] <= POINT_AGREE
        out["verdict"] = "agree" if agree else "disagree"
        out["reason"] = (f"No posterior draws, so point ROIs are compared: they "
                         f"differ by {out['roi_relative_gap']:.0%} "
                         f"({'within' if agree else 'more than'} {POINT_AGREE:.0%}).")
    if len(rows) > 2:
        pairs = {}
        for a, b in combinations(rows, 2):
            v = channel_verdict({a: rows[a], b: rows[b]})["verdict"]
            pairs[f"{a} vs {b}"] = v
        out["pairwise"] = pairs
        if out["verdict"] == "disagree":
            odd = _outlier(list(rows), pairs)
            if odd:
                out["outlier"] = odd
    return out


def _median(r: dict) -> float:
    return r.get("roi_median", r["roi"])


def _apart(rows: dict[str, dict]) -> str | None:
    """Why two models' ROIs disagree (Amendment B), or None: a pair whose
    90% ranges don't overlap at all, or whose medians have opposite signs."""
    for a, b in combinations(rows, 2):
        if overlap_share(rows[a]["roi_ci"], rows[b]["roi_ci"]) == 0:
            return "Two models' ROI intervals don't overlap."
        if _median(rows[a]) * _median(rows[b]) < 0:
            return (f"Two models' ROI medians have opposite signs ({_median(rows[a]):.2f} "
                    f"and {_median(rows[b]):.2f}).")
    return None


def _outlier(names: list[str], pairs: dict[str, str]) -> str | None:
    """The one model that disagrees with every other, while the others all
    agree with each other; None if there isn't exactly one."""
    def verdict(a, b):
        return pairs.get(f"{a} vs {b}") or pairs.get(f"{b} vs {a}")
    found = []
    for m in names:
        rest = [n for n in names if n != m]
        if (all(verdict(m, n) == "disagree" for n in rest)
                and all(verdict(a, b) == "agree" for a, b in combinations(rest, 2))):
            found.append(m)
    return found[0] if len(found) == 1 else None


# One wording for the agreement verdicts, shared by the report's cross-check
# slide and the dashboard's Channels tab. Grading stores "outlier" where
# channel_verdict says "disagree" with an outlier; both mean one model apart
# from the others, who agree.
# "inconclusive" covers ranges too wide to compare and, from Amendment B
# (2026-12-15), ranges that overlap by less than half.
AGREEMENT_VERDICTS = ("disagree", "agree", "inconclusive")


def named_verdict(verdict: str | None, outlier: str | None, name) -> tuple[str | None, str | None]:
    """(verdict, outlier's display name). A disagreement with an outlier that
    ``name`` can name is "outlier"; one it can't name reads "disagree"
    (still true). None (not compared) stays None; any other verdict without
    wording raises, rather than falling through to "not compared"."""
    if verdict is None:
        return None, None
    if verdict in ("outlier", "disagree") and outlier:
        who = name(outlier)
        return ("outlier", who) if who else ("disagree", None)
    if verdict == "outlier":
        return "disagree", None
    if verdict not in AGREEMENT_VERDICTS:
        raise InternalError(f"no wording for the agreement verdict {verdict!r}")
    return verdict, None


def agreement_tag(verdict: str | None, apart: str | None = None) -> str:
    """The short tag for a channel's row: "Meridian apart", "diverge", ..."""
    if verdict is None:
        return t("agreement.tag.none")
    if verdict == "outlier":
        return t("agreement.tag.outlier", model=apart)
    if verdict not in AGREEMENT_VERDICTS:
        raise InternalError(f"no wording for the agreement verdict {verdict!r}")
    return t(f"agreement.tag.{verdict}")


def agreement_clause(verdict: str, channels: str, n: int, apart: str | None = None) -> str:
    """A clause naming ``channels`` (already joined, ``n`` of them) under one
    verdict, for a headline or a takeaway."""
    if verdict not in (*AGREEMENT_VERDICTS, "outlier"):
        raise InternalError(f"no wording for the agreement verdict {verdict!r}")
    return t(f"agreement.{verdict}", names=channels, n=n, model=apart)


def _min_overlap(rows, pairs, key) -> float:
    return round(min(overlap_share(rows[a][key], rows[b][key]) for a, b in pairs), 4)


def _join(names: list[str]) -> str:
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def ranking(models: dict[str, MMMResults], channels: list[str], median: bool = False) -> dict:
    """The channels by each model's ROI: the exported point, or with
    ``median`` the middle of the draws, which the dashboard shows (0.12.4)."""
    shown = at_median if median else dict
    roi = {m: {c: shown(r.channel_roi(c))["roi"] for c in channels} for m, r in models.items()}
    by_model = {m: sorted(channels, key=lambda c: -roi[m][c]) for m in models}
    swapped = []
    names = list(models)
    for a, b in combinations(channels, 2):
        signs = {(roi[m][a] > roi[m][b]) for m in names}
        if len(signs) > 1:
            swapped.append([a, b])
    return {"same_order": not swapped, "by_roi": by_model, "swapped_pairs": swapped}


def direction(change_pct: float) -> str:
    if change_pct > HOLD_BAND:
        return "increase"
    if change_pct < -HOLD_BAND:
        return "decrease"
    return "hold"


def lacking(models: dict[str, MMMResults]) -> dict[str, list[str]]:
    """{model: the channels it doesn't have and another model does}, for the
    models that lack any."""
    every = sorted({c for r in models.values() for c in r.channels})
    return {m: gone for m, r in models.items() if (gone := [c for c in every if c not in r.channels])}


def lacking_notes(models: dict[str, MMMResults]) -> list[str]:
    """Which channels aren't compared and which models lack them, then whose
    budget advice isn't. Until 0.12.4 the channels were said to be "in only
    one model" when two of three had them."""
    lacks = lacking(models)
    groups: dict[tuple, list[str]] = {}
    for ch in sorted({c for gone in lacks.values() for c in gone}):
        groups.setdefault(tuple(m for m in lacks if ch in lacks[m]), []).append(ch)
    out = []
    for without, chs in groups.items():
        one = len(chs) == 1
        out.append(f"{_join(chs)} {'is' if one else 'are'}n't compared: {_join(without)} "
                   f"{'does' if len(without) == 1 else 'do'}n't include {'it' if one else 'them'}.")
    return out + [f"{m}'s budget advice isn't compared: it doesn't include {_join(gone)}."
                  for m, gone in lacks.items()]


NO_ADVICE = "Fewer than two models include every channel, so there is no budget advice to compare."


def optimizer_directions(models: dict[str, MMMResults], channels: list[str],
                         max_change_pct: float | None, objective: str = "mean",
                         min_prob_gain: float | None = None, channel_limits: dict | None = None) -> dict:
    """Each model's optimiser plan, channel by channel. ``channel_limits``
    (``grade_limits.read``) gives each channel its grade's limit when no
    max_change_pct is given, as optimize_budget does. Only models with every
    channel: one without a channel splits another total over fewer channels,
    so its moves differ for that reason alone (0.12.4)."""
    lacks = lacking(models)
    # The model with the most channels, to read the limit off when there is
    # no advice to compare: the answer states it either way.
    fullest = max(models.values(), key=lambda r: len(r.channels))
    models = {m: r for m, r in models.items() if m not in lacks}
    if len(models) < 2:
        models = {}

    def optimised(r):
        return r.optimize_budget(max_change_pct=max_change_pct, objective=objective,
                                 min_prob_gain=min_prob_gain, channel_limits=channel_limits)
    plans = {m: optimised(r) for m, r in models.items()}
    word = "both" if len(models) == 2 else "all"
    rows = []
    for ch in channels if plans else []:
        dirs, changes = {}, {}
        for m, plan in plans.items():
            row = next(x for x in plan["channels"] if x["channel"] == ch)
            pct = ((row["scenario_spend"] - row["current_spend"]) / row["current_spend"]
                   if row["current_spend"] else 0.0)
            dirs[m], changes[m] = direction(pct), round(pct, 4)
        kinds = set(dirs.values())
        if len(kinds) == 1:
            verdict = f"{word} {kinds.pop()}"
        elif kinds == {"hold", "increase"} or kinds == {"hold", "decrease"}:
            verdict = "partly agree"
        else:
            verdict = "conflict"
        rows.append({"channel": ch, "directions": dirs, "spend_change_pct": changes,
                     "verdict": verdict})
    floor_missed = [m for m, p in plans.items() if p["optimizer"].get("min_prob_gain_reached") is False]
    out_note = (f"Each model's optimize_budget (objective {objective!r}"
                + (f", P(gain) floor {min_prob_gain:.0%}" if min_prob_gain is not None else "")
                + f") at its own current total spend, on channel curves only. A change "
                f"within ±{HOLD_BAND:.0%} counts as hold.") if plans else NO_ADVICE
    if floor_missed:
        out_note += (f" No plan found met the P(gain) floor for {_join(floor_missed)}, so "
                     f"{'its plan has' if len(floor_missed) == 1 else 'their plans have'} the best average "
                     "gain instead, without the floor"
                     + (" or the cautious objective" if objective == "p10" else "")
                     + "; see each model's optimize_budget warning.")
    # The limit each model's optimiser actually used (the same reading for
    # all); the channels held at it differ by model.
    read = list(plans.values()) or [optimised(fullest)]
    shared = {k: v for k, v in read[0]["optimizer"]["max_change"].items() if k != "at_limit"}
    if "by_channel" in shared:
        # Every model's channels, not only the first's, so a channel only
        # another model has still gets its limit stated.
        shared["by_channel"] = {c: v for p in read
                                for c, v in p["optimizer"]["max_change"]["by_channel"].items()}
        # Likewise the label: for the channels shown here, not the first plan's.
        from .grade_limits import agreement_label
        shared.pop("agreement_unchecked", None)
        shared.update(agreement_label(channel_limits, shared["by_channel"]))
    if plans:
        out_note = (MMMResults._limit_note(shared) + " " + out_note)
    return {
        "max_change_pct": max_change_pct,
        "max_change": shared,
        "at_limit": {m: p["optimizer"]["max_change"]["at_limit"] for m, p in plans.items()},
        "objective": objective,
        "min_prob_gain": min_prob_gain,
        "objective_value": {m: p["optimizer"]["objective_value"] for m, p in plans.items()},
        "total_budget": {m: p["optimizer"]["total_budget"] for m, p in plans.items()},
        "expected_gain": {m: p["total_change"] for m, p in plans.items()},
        "channels": rows,
        "note": out_note,
    }


def _channel_row(r: MMMResults, ch: str) -> dict:
    roi = r.channel_roi(ch)
    share = r.channel_contribution(ch)
    row = {"roi": roi["roi"], "mroi": roi["mroi"], "roi_definition": roi["roi_definition"],
           "share_of_total": share["share_of_total"]}
    for key in ("roi_ci", "mroi_ci"):
        if key in roi:
            row[key] = roi[key]
    draws = r.roi_draws(ch) if "roi_ci" in row else []
    if draws:                  # the median, for Amendment B's opposite-sign rule
        row["roi_median"] = statistics.median(draws)
    if "share_of_total_ci" in share:
        row["share_of_total_ci"] = share["share_of_total_ci"]
    cal = roi.get("calibration")
    if cal and cal.get("calibrated"):
        row["calibrated"] = True
    if r.model_selection and "roi_ci" in row:
        row["range_across_models"] = r.n_draws
    return row


def _fit_comparison(models: dict[str, MMMResults]) -> tuple[dict, list[str]]:
    """Holdout metrics side by side, only when every model held out the same
    window. A model that reports part of its configured window (Robyn's test
    half) counts as holding out the configured one, with a caveat."""
    windows = {m: r.health.get("configured_holdout") or r.health.get("holdout_window")
               for m, r in models.items()}
    out: dict = {"holdout_window": None, "test": {}, "train": {}}
    warnings = []
    if any(w is None for w in windows.values()):
        missing = [m for m, w in windows.items() if w is None]
        warnings.append(f"No holdout window recorded for {_join(missing)}, so holdout "
                        "fit can't be compared.")
    elif len({repr(w) for w in windows.values()}) > 1:
        warnings.append("The models held out different windows ("
                        + "; ".join(f"{m}: {_window_text(w)}" for m, w in windows.items())
                        + "), so their holdout fit isn't comparable and is left out. "
                        "Refit with the same holdout block in both configs.")
    else:
        out["holdout_window"] = next(iter(windows.values()))
        for m, r in models.items():
            fit = r.health.get("fit", {})
            level = "national" if "national" in fit else next(iter(fit), None)
            for split in ("test", "train"):
                if level and split in fit[level]:
                    out[split][m] = fit[level][split]
        caveats = {}
        for m, r in models.items():
            h, why = r.health, []
            if h.get("configured_holdout") and h.get("holdout_window") != h["configured_holdout"]:
                why.append(f"Its holdout figures cover only {_window_text(h['holdout_window'])}.")
            if h.get("holdout_leak"):
                why.append(holdout_label(h))
            if why:
                caveats[m] = " ".join(why)
        if caveats:
            out["caveats"] = caveats
            clean = [m for m in models if m not in caveats]
            if clean:
                warnings.append(f"The holdout fit of {_join(sorted(caveats))} is not clean (see "
                                f"the fit caveats), so it looks slightly better against "
                                f"{_join(clean)} than it is.")
    return out, warnings


def _window_text(w) -> str:
    if isinstance(w, dict) and w.get("dates"):
        return ", ".join(f"{a} to {b}" for a, b in w["dates"])
    return str(w)


def same_data_fingerprint(r: MMMResults) -> dict | None:
    """The fingerprint a model counts as fitted on: its own, or, when its
    export records a derivation that checks out (derived_data.check), the
    source file's. Nothing looser: an unchecked or failed derivation leaves
    the model's own fingerprint."""
    d = r.data_derivation
    if d is not None and getattr(d, "source", None):
        return d.source
    return r.data_fingerprint


def preprocessed(models: dict[str, MMMResults]) -> dict[str, str]:
    """Models fitted on a recorded, checked preprocessing of another model's
    data file: {name: the line that says what the input was}. Such a fit read
    a different input, so it never counts toward same-data agreement."""
    out = {}
    others = {(r.data_fingerprint or {}).get("sha256") for r in models.values()}
    for m, r in models.items():
        p = r.data_preprocessing
        if p is not None and p.checked and p.derived_from.get("sha256") in others:
            out[m] = (f"{m} was fitted on {p.describe()}. That is a different input, so it is left "
                      "out of this comparison, which counts only models fitted on the same data.")
    return out


def derivation_notes(models: dict[str, MMMResults]) -> list[str]:
    """One line per model whose same-data link goes through a derivation:
    checked, or why the check failed."""
    out = []
    for m, r in models.items():
        d = r.data_derivation
        if d is None:
            continue
        if d.source:
            out.append(f"{m} was fitted on {d.describe()}: rebuilt from "
                       f"{d.derived_from.get('file')} and checked, so it counts as the same data.")
        else:
            out.append(f"{m} records a data derivation that doesn't check out: {d.problem}.")
    return out


def data_files(models: dict[str, MMMResults]) -> dict[str, list[str]] | None:
    """When the data the models count as fitted on differs (their recorded
    fingerprints, or a checked derivation's source), each data file's
    name and the models fitted on it (``{"weekly.csv": ["hb", ...], ...}``);
    None when they agree or too few are recorded to tell."""
    prints = {m: same_data_fingerprint(r) for m, r in models.items()}
    known = {m: fp for m, fp in prints.items() if fp and fp.get("sha256")}
    if len({fp["sha256"] for fp in known.values()}) < 2:
        return None
    names = {fp["sha256"]: fp.get("file") or "a data file" for fp in known.values()}
    if len(set(names.values())) < len(names):     # one name, different contents
        names = {s: f"{n} ({s[:12]})" for s, n in names.items()}
    out: dict[str, list[str]] = {}
    for m, fp in known.items():
        out.setdefault(names[fp["sha256"]], []).append(m)
    return out


def compare_models(models: dict[str, MMMResults],
                   max_change_pct: float | None = None, objective: str = "mean",
                   min_prob_gain: float | None = None,
                   evidence: dict | None = None, curves_only: bool = False,
                   channel_limits: dict | None = None) -> dict:
    """See server.compare_models. ``evidence`` (name -> Benchmark or
    MTAEvidence) adds "what media adds" and MTA cross-check sections; it never
    enters the verdicts, ranking or optimiser. ``channel_limits``
    (``grade_limits.read``): each channel's grade limit for the optimiser
    when no max_change_pct is given."""
    if len(models) < 2:
        raise UserValueError(
            what=f"compare_models needs at least two models; loaded: {', '.join(models) or 'none'}.",
            why="a comparison sets each model's results beside another's.",
            next_step=("list two or more fitted models in models.json (or the models setting), "
                       "or name at least two loaded models when you ask."))
    warnings: list[str] = []
    left_out = preprocessed(models)
    if left_out:
        models = {m: r for m, r in models.items() if m not in left_out}
        if len(models) < 2:
            raise UserValueError(
                what=" ".join(left_out.values()) + f" That leaves {', '.join(models) or 'no model'} to compare.",
                why="a comparison needs at least two models fitted on the same data.",
                next_step="add another model fitted on the same data file, or refit on the original file.")
        warnings.extend(left_out.values())
    names = list(models)

    prints = {m: r.data_fingerprint for m, r in models.items()}
    known = {m: fp for m, fp in prints.items() if fp and fp.get("sha256")}
    derived = derivation_notes(models)
    if data_files(models):
        raise UserValueError(
            what=("These models were fitted on different data: "
                  + "; ".join(f"{m}: {_fp(fp)}" for m, fp in known.items()) + "."
                  + "".join(f" {line}" for line in derived)),
            why="each model's results describe its own data, so comparing them would mislead.",
            next_step=("Compare models fitted on the same data file: pick models whose data file "
                       "matches, or refit one of them on the other's data."))
    warnings.extend(derived)
    if known and len(known) < len(prints):
        missing = [m for m in names if m not in known]
        warnings.append(f"{_join(missing)} recorded no data fingerprint, so it can't be "
                        "confirmed they were fitted on the same data as "
                        f"{_join(list(known))}.")
    if not known:
        generated = [m for m, r in models.items() if "synthetic" in (r.engine or "").lower()]
        warnings.append("None of these models recorded a data fingerprint, so it can't be confirmed "
                        "they were fitted on the same data"
                        + (f"; {_join(generated)} are generated sample models, made to illustrate "
                           "one story, not fitted on data." if generated else "."))

    for attr, label in (("period", "periods"), ("currency", "currencies"),
                        ("outcome_label", "outcomes")):
        values = {m: getattr(r, attr) for m, r in models.items()}
        if len(set(values.values())) > 1:
            warnings.append(f"The models cover different {label} ("
                            + ", ".join(f"{m}: {v or 'not set'}" for m, v in values.items())
                            + "), so their numbers aren't directly comparable.")

    sets = {m: set(r.channels) for m, r in models.items()}
    common = sorted(set.intersection(*sets.values()))
    warnings.extend(lacking_notes(models))
    if not common:
        raise UserValueError(
            what=("the models have no channels in common: "
                  + "; ".join(f"{m}: {', '.join(sorted(s)) or 'none'}" for m, s in sets.items()) + "."),
            why="models are compared channel by channel, so they need at least one channel name in common.",
            next_step=("compare models fitted on the same channels, with the channels named the same "
                       "way in each export."))

    for ch in common:
        spends = {m: models[m].channels[ch].spend for m in names}
        lo, hi = min(spends.values()), max(spends.values())
        if hi and (hi - lo) / hi > SPEND_MISMATCH:
            warnings.append(f"Current {ch} spend differs between models ("
                            + ", ".join(f"{m}: {v:,.0f}" for m, v in spends.items())
                            + "); check they were fitted on the same data.")

    evidence = evidence or {}
    benchmarks = {n: e for n, e in evidence.items() if e.kind == "benchmark"}
    mta = {n: e for n, e in evidence.items() if e.kind == "mta"}
    health = {m: health_with_benchmarks(m, r, benchmarks) for m, r in models.items()}
    for m, r in models.items():
        verdict = health[m]["verdict"]
        if verdict in ("Not reliable", "Unknown"):
            warnings.append(f"Model {m}'s health is {verdict!r}; treat its side of the "
                            "comparison with care (see get_model_health).")

    spread = [m for m, r in models.items() if r.model_selection]
    if spread:
        warnings.append(
            f"{_join(spread)}'s {'interval is' if len(spread) == 1 else 'intervals are'} "
            "the range across the Pareto-optimal models Robyn kept (model-selection "
            "spread, not a posterior), so overlap with a posterior interval compares "
            "different kinds of uncertainty. Read it as a rough guide.")

    synergy = {m: [{"channels": [i.channel_a, i.channel_b], "source": i.source,
                    "lift": i.lift} for i in r.interactions]
               for m, r in models.items()}
    for m, syn in synergy.items():
        supplied = [" x ".join(x["channels"]) for x in syn if x["source"] == "input"]
        if supplied:
            warnings.append(
                f"{m}'s switch-off ROI for the channels in {_join(supplied)} includes a "
                "synergy supplied with the model (from an experiment or another model), not "
                "one it estimated.")

    fit, fit_warnings = _fit_comparison(models)
    warnings += fit_warnings

    channels = []
    for ch in common:
        rows = {m: _channel_row(models[m], ch) for m in names}
        defs = {r["roi_definition"] for r in rows.values()}
        if len(defs) != 1:  # a guard: never compare ROIs defined differently
            raise InternalError(f"{ch}: the models' ROIs use different definitions {sorted(defs)}")
        channels.append({"channel": ch, "models": rows, **channel_verdict(rows)})

    rank = ranking(models, common)
    opt = optimizer_directions(models, common, max_change_pct, objective, min_prob_gain, channel_limits)

    extra, extra_text = {}, []
    if benchmarks:
        bench = {}
        for b, bm in benchmarks.items():
            rows = {m: media_adds(m, r, bm) for m, r in models.items()}
            bench[b] = {"forecast": bm.primary["label"], "models": rows}
            for m, a in rows.items():
                if a.get("comparable") and a["verdict"] != "better":
                    warnings.append(a["text"])
            ok = [m for m, a in rows.items() if a.get("verdict") == "better"]
            if ok:
                extra_text.append(
                    f"Against {b}'s no-media forecast, {_join(ok)} "
                    f"{'predicts' if len(ok) == 1 else 'predict'} held-out weeks better ("
                    + ", ".join(f"{m} {rows[m]['mape_improvement']:.0%}" for m in ok)
                    + " lower MAPE)")
            weak = [m for m, a in rows.items() if a.get("comparable") and m not in ok]
            if weak:
                extra_text.append(f"{_join(weak)} {'does' if len(weak) == 1 else 'do'} "
                                  f"not beat {b}'s no-media forecast")
        extra["benchmark"] = bench
    if mta:
        extra["mta"] = {n: mta_crosscheck(e, models, name=n) for n, e in mta.items()}
        for n, x in extra["mta"].items():
            extra_text.append(mta_short(x))

    if curves_only:
        bare = {m: r.without_interactions() for m, r in models.items()}
        view = []
        for ch in common:
            rows = {m: _channel_row(bare[m], ch) for m in names}
            for r in rows.values():
                r["roi_definition"] = "curves_only"
            view.append({"channel": ch, "models": rows, **channel_verdict(rows)})
        extra["curves_only"] = {
            "label": CURVES_ONLY_LABEL, "channels": view,
            "ranking": ranking(bare, common),
            "optimizer": optimizer_directions(bare, common, max_change_pct, objective,
                                              min_prob_gain, channel_limits)}

    summary = _summary(models, channels, rank, opt)
    if extra_text:
        summary += (" Other evidence, not part of the verdicts: "
                    + "; ".join(extra_text) + ".")

    return {
        "models": [{"model": m, "engine": r.engine or None, "period": r.period,
                    "currency": r.currency, "health_verdict": health[m]["verdict"],
                    "uncertainty_kind": r.uncertainty_kind,
                    "posterior_draws": 0 if r.model_selection else r.n_draws,
                    **({"pareto_models": r.n_draws} if r.model_selection else {}),
                    "calibrated_channels": sorted(r.calibration)}
                   for m, r in models.items()],
        "basis": basis_text([m for m in models if not synergy[m]], [m for m in models if synergy[m]]),
        "basis_models": {"direct": [m for m in models if not synergy[m]],
                         "with_synergy": [m for m in models if synergy[m]]},
        "roi_definition": ROI_DEFINITION,
        "synergy": {m: syn or None for m, syn in synergy.items()},
        "ci_level": {m: ("range across models" if r.model_selection else r.ci_level)
                     for m, r in models.items()},
        "warnings": warnings,
        "channels": channels,
        "ranking": rank,
        "optimizer": opt,
        "fit": fit,
        **extra,
        "summary": summary,
    }


def _fmt_roi(row: dict, r: MMMResults) -> str:
    """'1.20 (0.77 to 1.83)' for a posterior interval; '1.30, range 0.76–1.91
    across 15 models' for model-selection spread, so it never reads as one."""
    roi = r.per_unit(row["roi"])
    if not row.get("roi_ci"):
        return roi
    low, high = map(r.per_unit, row["roi_ci"])
    if row.get("range_across_models"):
        return f"{roi}, range {low}–{high} across {row['range_across_models']} models"
    return f"{roi} ({low} to {high})"


def at_medians(result: dict, models: dict[str, MMMResults]) -> dict:
    """``compare_models``' ranking and summary with every ROI at the median,
    for the dashboard, whose tables show medians (0.12.4). Verdicts, budget
    advice and the tool's own answer don't change."""
    channels, opt = result["channels"], result["optimizer"]
    rank = ranking(models, [c["channel"] for c in channels], median=True)
    said = _summary(models, channels, result["ranking"], opt)
    if said not in result["summary"]:
        raise InternalError("the comparison's summary doesn't hold its own sentences")
    return {"ranking": rank,
            "summary": result["summary"].replace(said, _summary(models, channels, rank, opt, median=True))}


def _summary(models, channels, rank, opt, median: bool = False) -> str:
    shown = at_median if median else dict
    names = list(models)
    by = {v: [c["channel"] for c in channels if c["verdict"] == v]
          for v in ("agree", "disagree", "inconclusive")}
    conflicts = [r["channel"] for r in opt["channels"] if r["verdict"] == "conflict"]
    parts = []
    if by["agree"]:
        parts.append(f"The models agree on {_join(by['agree'])}.")
    for c in channels:
        if c["verdict"] == "disagree":
            rois = "; ".join(f"{m} {_fmt_roi(shown(c['models'][m]), models[m])}" for m in names)
            odd = c.get("outlier")
            if odd:
                rest = [m for m in names if m != odd]
                parts.append(f"{_join(rest)} agree on {c['channel']}; {odd} is the "
                             f"outlier ({rois}).")
            else:
                parts.append(f"They disagree on {c['channel']}'s ROI ({rois}).")
    # Each inconclusive channel by the reason channel_verdict gave it: an ROI
    # range wider than the ROI (checked first there), else too little overlap.
    vague, low = {}, []
    for c in channels:
        if c["verdict"] == "inconclusive":
            wide = [m for m in names if is_inconclusive(c["models"][m]["roi"], c["models"][m].get("roi_ci"))]
            if wide:
                vague[c["channel"]] = wide
            else:
                low.append(c)
    if low:
        one = len(low) == 1
        laps = (overlap_text(low[0]["roi_overlap"]) if one else
                ", ".join(f"{c['channel']} {overlap_text(c['roi_overlap'])}" for c in low))
        # roi_overlap is the smallest pairwise overlap: with three or more
        # models it is two of them, not all.
        who = "the models'" if len(names) == 2 else "two of the models'"
        parts.append(f"{_join([c['channel'] for c in low])} {'is' if one else 'are'} inconclusive: "
                     f"{who} ROI ranges overlap by {laps} of the narrower one, "
                     f"less than {OVERLAP_AGREE:.0%}.")
    if len(vague) == 1:
        (ch, wide), = vague.items()
        parts.append(f"{ch} is inconclusive: its ROI range in {_join(wide)} is wider than the ROI itself."
                     if len(wide) == 1 else
                     f"{ch} is inconclusive: its ROI ranges in {_join(wide)} are each wider than the ROI itself.")
    elif vague:
        parts.append(f"{_join(list(vague))} are inconclusive: an ROI range is wider than the ROI "
                     "itself (" + "; ".join(f"{ch} in {_join(w)}" for ch, w in vague.items()) + ").")
    unsettled = set(by["disagree"]) | set(by["inconclusive"])
    knock_on = []
    for r in opt["channels"]:
        if r["verdict"] != "conflict":
            continue
        verdict = next(c["verdict"] for c in channels if c["channel"] == r["channel"])
        if verdict == "agree" and unsettled:
            # Same ROI, opposite advice: with a fixed total budget, money moved
            # into a channel the models disagree on has to come from somewhere.
            # These are told together, in one sentence, after the real ones.
            knock_on.append(r)
            continue
        moves = ", ".join(f"{m} would {d} it" for m, d in r["directions"].items())
        parts.append(f"Their budget advice conflicts on {r['channel']}: {moves}.")
    if knock_on:
        chans = [r["channel"] for r in knock_on]
        one = len(chans) == 1
        same = all(r["directions"] == knock_on[0]["directions"] for r in knock_on)
        moves = ""
        if same:
            word = "it" if one else "them"
            moves = " (" + ", ".join(f"{m} would {d} {word}"
                                     for m, d in knock_on[0]["directions"].items()) + ")"
        parts.append(f"{_join(chans)[0].upper()}{_join(chans)[1:]} "
                     f"{'conflict follows' if one else 'conflicts follow'} from "
                     f"{_join(sorted(unsettled))}{moves}: the models rate "
                     f"{'it' if one else 'them'} alike, but with the same total budget, "
                     f"moving money into or out of {_join(sorted(unsettled))} means taking "
                     f"it from or giving it to the other channels.")
        knock_on = chans
    parts.append("Both rank channels by ROI in the same order." if rank["same_order"]
                 and len(names) == 2 else
                 "They rank channels by ROI in the same order." if rank["same_order"] else
                 "They rank channels differently ("
                 + "; ".join(f"{m}: {' > '.join(o)}" for m, o in rank["by_roi"].items())
                 + ").")
    unsure = sorted(unsettled | (set(conflicts) - set(knock_on)))
    if unsure:
        parts.append(f"Before moving budget on {_join(unsure)}, run a lift test there "
                     "(for example a geo holdout) and add the result to "
                     + ("both models'" if len(names) == 2 else "every model's")
                     + " calibration, then compare again.")
    else:
        parts.append("Where they agree, the answer doesn't hinge on the choice of model.")
    return " ".join(parts)
