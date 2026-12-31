"""Which test to run next: candidates ranked by what they'd settle per cost.

For every channel (and every channel pair a model gives a synergy for),
design_experiment proposes a test. Its placebo check gives the test's
noise, se_test^2 = mean fold variance + tau^2 (structural spread). Each
model's expected effect from its draws is read as normal, N(mu_m, s_m^2).
A preposterior normal update then says what the test is expected to do:

- **Uncertainty**: each model's sd after the test is
  1 / sqrt(1/s_m^2 + 1/se_test^2), whatever the result; the reduction is
  the average over models of s_m minus that.
- **Disagreement**: models move toward the result by their weight
  w_m = s_m^2 / (s_m^2 + se_test^2). With the result at the models'
  pooled mean, the spread of their posterior means (max minus min) is the
  disagreement left; the reduction is the spread before minus after.

Both are in outcome per unit of spend changed (an ROI over the test), so
channels compare. The cost is the expected net outcome the test gives up
(what's lost minus spend saved for go-dark, extra spend minus what it
returns for scale-up), floored at 1% of the spend changed so a test that
pays for itself still ranks by size; plus ``fixed_cost`` per test.
Channels whose curve shape a model flags as not identifiable from the data
(too few spend levels, hb's ``curve_shape`` note) also get a scale-up
candidate. Its ranking still counts only what it settles about ROI at the
test's spend; what it teaches about the curve's shape isn't scored, so it is
listed with that reason rather than given a made-up value.
Where models split widely on a channel's ROI (highest at least 1.5x the
lowest in size), or disagree on the sign of the effect (always flagged),
the candidate says so: averaging them wouldn't settle it, a test would.
Standard library only.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from .design import (DEFAULT_FOLD_STRATEGY, MAX_FPR, design_experiment, models_for_design,
                     one_outcome, regional_currency, regional_outcome, why_no_net, windows_text)
from .errors import UserValueError
from .evidence import kept_by_robyn, kept_note
from .geo_data import GeoPanel
from .results import three_digits


def _ms(xs):
    m = sum(xs) / len(xs)
    v = sum((x - m) ** 2 for x in xs) / max(len(xs) - 1, 1)
    return m, math.sqrt(v)


def _models_normal(d: dict, per_model: Mapping[str, list[float]] | None, scale: float):
    """{model: (mean, sd)} per unit of spend. ``scale``: the spend changed,
    with its sign, so that outcome lost over spend saved is the positive
    return it is. A model that gives this effect as one number is left out:
    an sd of 0 would score it as certain."""
    out = {}
    for name, q in d["expected_effect"]["by_model"].items():
        if q["ci90"] is None:
            continue
        lo, hi = q["ci90"]
        out[name] = (q["mean"] / scale + 0.0, max((hi - lo) / (2 * 1.645), 0.0) / abs(scale))   # + 0.0: no "-0.0"
    return out


def preposterior(models: Mapping[str, tuple[float, float]], se_test: float) -> dict:
    if not models:
        return {"disagreement_before": None, "disagreement_after": None,
                "uncertainty_before": None, "uncertainty_after": None}
    mus = {n: m for n, (m, _) in models.items()}
    y = sum(mus.values()) / len(mus)
    after_mu, after_sd = {}, {}
    for n, (mu, s) in models.items():
        if s <= 0:  # a model that's sure (or has no term for it) doesn't move
            after_mu[n], after_sd[n] = mu, 0.0
            continue
        w = s * s / (s * s + se_test * se_test)
        after_mu[n] = w * y + (1 - w) * mu
        after_sd[n] = 1 / math.sqrt(1 / (s * s) + 1 / (se_test * se_test))
    spread = lambda v: max(v) - min(v)  # noqa: E731
    return {"disagreement_before": spread(list(mus.values())),
            "disagreement_after": spread(list(after_mu.values())),
            "uncertainty_before": sum(s for _, s in models.values()) / len(models),
            "uncertainty_after": sum(after_sd.values()) / len(models)}


SPLIT_RATIO = 1.5   # highest model ROI over lowest that counts as a wide split


def model_split(channel: str, means: Mapping[str, float]) -> str | None:
    """A note when models split widely on a channel's expected effect per unit
    of spend changed: opposite signs always (the strongest disagreement);
    with the same sign, when the largest magnitude is at least SPLIT_RATIO
    times the smallest. Models can agree that a channel loses money, so
    magnitudes are compared, not signed values."""
    vals = {n: m for n, m in means.items() if m}
    if len(vals) < 2:
        return None
    pos = {n: m for n, m in vals.items() if m > 0}
    neg = {n: m for n, m in vals.items() if m < 0}
    if pos and neg:
        return (f"The models disagree on the direction of {channel}'s effect: "
                f"{', '.join(f'{n} {m:+.2f}' for n, m in sorted(vals.items()))} per unit of "
                "spend changed. That is the strongest disagreement; a test would settle it.")
    mag = {n: abs(m) for n, m in vals.items()}
    hi, lo = max(mag, key=mag.get), min(mag, key=mag.get)
    if mag[hi] >= SPLIT_RATIO * mag[lo]:
        return (f"The models split widely on {channel}: {hi} puts its return at "
                f"{vals[hi]:.2f} per unit of spend, {lo} at {vals[lo]:.2f}. Averaging them "
                "wouldn't settle which is right; a test would.")
    return None


def _shape_flags(models: Mapping) -> dict[str, list[str]]:
    """{channel: [models whose curve shape for it is not identifiable]}."""
    out: dict[str, list[str]] = {}
    for name, r in models.items():
        for ch, v in ((getattr(r, "notes", None) or {}).get("curve_shape") or {}).items():
            if isinstance(v, dict) and v.get("spend_levels_ok") is False:
                out.setdefault(ch, []).append(name)
    return out


BIAS_SHARE = 0.5    # the bias a check should catch: true ROI half the models' average


def _bias_flags(models: Mapping) -> dict[str, list[str]]:
    """{channel: [models whose own health check flags it for potential
    confounder bias]} (Meridian's "Potential bias" review check)."""
    out: dict[str, list[str]] = {}
    for name, r in models.items():
        warns = (getattr(r, "health", None) or {}).get("channel_warnings") or {}
        for ch, msgs in warns.items():
            if any(str(m).startswith("Potential bias") for m in msgs):
                out.setdefault(ch, []).append(name)
    return out


def bias_check_power(mean_roi: float, se_test: float, share: float = BIAS_SHARE) -> float | None:
    """Chance a test with this noise (in ROI) shows the true ROI is below the
    models' average when it is really ``share`` of it: a one-sided 5% test
    of the average against the observed result, normal approximation."""
    if not se_test or not mean_roi:
        return None
    z = abs(mean_roi) * (1 - share) / se_test
    return 0.5 * (1 + math.erf((z - 1.645) / math.sqrt(2)))


def recommend_next_measurement(models: Mapping, panel: GeoPanel, *, weeks: int = 8,
                               channels: Sequence[str] | None = None,
                               objective: str = "disagreement", fixed_cost: float = 0.0,
                               include_factorial: bool = True, seed: int = 0,
                               n_sims: int = 2000,
                               fold_strategy: str = DEFAULT_FOLD_STRATEGY,
                               other_tests: Sequence[Mapping] | None = None) -> dict:
    if objective not in ("disagreement", "uncertainty"):
        raise UserValueError(
            what=f"the objective {objective!r} isn't known.",
            why="objective must be disagreement or uncertainty.",
            next_step=("use \"disagreement\" to test where the models disagree most, or "
                       "\"uncertainty\" to test where they are least sure."))
    models, left_out, model_warnings = models_for_design(models)
    model_warnings += [*one_outcome(models), *regional_outcome(models, panel)]
    regional_currency(models, panel)
    if kept := kept_by_robyn(models):            # those weeks can be part of what the ranking calls disagreement
        model_warnings.append(kept_note("robyn", kept))
    if not any(r.n_draws for r in models.values()):
        raise UserValueError(
            what="tests can't be ranked: none of the models has draws.",
            why="the ranking scores how much a test would move each model, which depends on how sure "
                "the model is, and a single estimate doesn't say.",
            next_step="export the models again with draws (the fit commands write them by default), or "
                      "design one test at a time with design_experiment.")
    if objective == "disagreement" and len(models) == 1:
        raise UserValueError(
            what=f"tests can't be ranked by disagreement: {next(iter(models))} is the only model counted.",
            why="disagreement needs two models." + "".join(" " + w for w in model_warnings),
            next_step="use objective \"uncertainty\", which ranks by how sure that model is, or fit or "
                      "repair a second model.")
    common = set.intersection(*(set(r.channels) for r in models.values()))
    chans = [c for c in (channels or sorted(common)) if c in common and c in panel.spend]
    skipped = sorted(set(channels or common) - set(chans))
    cands, notes = [], list(model_warnings)
    no_net = why_no_net(models)

    def rounded(v: float | None) -> float | None:
        """Four decimals for money. Three digits otherwise, since a return in orders is small."""
        return None if v is None else (float(three_digits(v)) if no_net else round(v, 4)) + 0.0    # no "-0.0"
    dropped = "left out" if no_net else "not ranked"
    if skipped:
        notes.append(f"No candidates for {', '.join(skipped)}: not in every model and the geo data.")
    specs = [dict(design="go_dark", channel=c) for c in chans]
    shape_flags = _shape_flags(models)
    bias_flags = _bias_flags(models)
    specs += [dict(design="scale_up", channel=c) for c in chans if c in shape_flags]
    if include_factorial:
        pairs = sorted({tuple(sorted((i.channel_a, i.channel_b)))
                        for r in models.values() for i in r.interactions})
        specs += [dict(design="factorial", channels=list(p)) for p in pairs
                  if all(c in panel.spend for c in p) and len(panel.geos) >= 8]
    for kw in specs:
        try:
            d = design_experiment(models, panel, weeks=weeks, seed=seed, n_sims=n_sims,
                                  suggest=False, fold_strategy=fold_strategy,
                                  other_tests=other_tests, **kw)
        except ValueError as e:
            notes.append(f"{kw.get('channel') or ' x '.join(kw['channels'])}: {e}")
            continue
        rel = d["reliability"]
        if not rel:
            notes.append(f"{_label(d)}: reliability couldn't be assessed; {dropped}.")
            continue
        spent = d["cost"]["spend_change"] or 1.0
        change = abs(spent)
        nm = rel["null_model"]
        fold_var = sum(f["sd"] ** 2 for f in rel["folds"]) / len(rel["folds"])
        se_test = math.sqrt(fold_var + nm["tau"]["mean"] ** 2) / change
        # A 2x2 test's figure is the synergy, whose own sign says whether two channels help each other.
        mods = _models_normal(d, None, change if d["design_type"] == "factorial" else spent)
        points = [n for n in d["expected_effect"]["by_model"] if n not in mods]
        if points:
            notes.append(f"{_label(d)}: {', '.join(points)} {'gives' if len(points) == 1 else 'give'} this effect "
                         "without draws, so how sure it is isn't known; not counted"
                         + ("." if no_net else " in its rank."))
        if not mods:
            notes.append(f"{_label(d)}: no model gives this effect with draws; {dropped}.")
            continue
        if d["design_type"] == "factorial":
            additive = [n for n in models if n not in mods and n not in points]
            for n in additive:
                mods[n] = (0.0, 0.0)
        pp = preposterior(mods, se_test)
        means = {n: m for n, (m, _) in mods.items()}
        net = d["cost"].get("net")
        cost = None if no_net else max(-(net or 0.0), 0.01 * change) + fixed_cost
        key = "disagreement" if objective == "disagreement" else "uncertainty"
        before, after = pp[f"{key}_before"], pp[f"{key}_after"]
        gain = (before - after) if before is not None else 0.0
        oc = rel["operating_characteristics"]
        cands.append({
            "test": _label(d), "design_type": d["design_type"],
            "channel": d.get("channel"), "channels": d.get("channels"), "weeks": weeks,
            "geos": {k: len(v) for k, v in d["geos"].items()},
            "assurance": oc.get("assurance"), "false_positive_rate": oc["false_positive_rate"],
            "effective_windows": rel.get("effective_windows"),
            "fpr_can_tell_target": rel.get("fpr_can_tell_target"),
            "test_se_per_unit_spend": rounded(se_test),
            **{f"{k}_roi": {at: rounded(pp[f"{k}_{at}"]) for at in ("before", "after")}
               for k in ("disagreement", "uncertainty")},
            "cost": None if no_net else round(cost, 2), "reduction": rounded(gain),
            "reduction_per_1000_cost": round(1000 * gain / cost, 5) if cost else None,
            **({k: d["cost"][k] for k in ("spend_change", "expected_outcome_change")} if no_net else {}),
            "model_roi": {n: rounded(m) for n, m in means.items()},
            # Which models' curves this test reads outside the spend they saw.
            "extrapolation_after_change": (d.get("spend") or {}).get("extrapolation_after_change") or {},
            "other_tests": d["other_tests"],
            "design_summary": d["summary"]})
        cand = cands[-1]
        if d["design_type"] != "factorial":
            note = model_split(d["channel"], means)
            if note:
                cand["split_note"] = note
        if d["design_type"] == "go_dark" and d["channel"] in bias_flags:
            avg = sum(means.values()) / len(means)
            power = bias_check_power(avg, se_test)
            cand["shared_bias_risk"] = {
                "flagged_by": bias_flags[d["channel"]],
                "models_average_roi": rounded(avg),
                "power_to_detect_half": None if power is None else round(power, 3),
                "note": (
                    f"{' and '.join(bias_flags[d['channel']])} "
                    f"{'flags' if len(bias_flags[d['channel']]) == 1 else 'flag'} "
                    f"{d['channel']} for potential "
                    "confounder bias. Models fitted to the same confounded data can agree and "
                    + ("all be wrong, which their disagreement doesn't show. " if no_net else
                       "all be wrong, and the ranking scores only their disagreement, so it can't see that. ")
                    + f"This test would show a true ROI of half the models' average "
                    f"({avg * BIAS_SHARE:.2f} against {avg:.2f}) with "
                    f"{_pct(power)} power.")}
        if d["design_type"] == "scale_up":
            cand["learns_curve_shape"] = True
            cand["shape_note"] = (
                f"{', '.join(shape_flags[d['channel']])} can't identify {d['channel']}'s curve "
                "shape from the data (too few spend levels). A scale-up test shows the return "
                "at a new spend level, which "
                + ("its reduction leaves out: that" if no_net else "the ranking doesn't score: it")
                + " counts only what the test settles about ROI.")
    cands.sort(key=lambda c: -(c["reduction_per_1000_cost"] or 0))
    for i, c in enumerate(cands, 1):
        c["rank"] = None if no_net else i
    top = cands[0] if cands and not no_net else None
    text = ("No test could be designed." if not cands else _unranked(cands, objective, no_net, fixed_cost) if no_net else
            f"Best next test for {objective}: {top['test']} ({top['weeks']} weeks). It is "
            f"expected to cut {objective} in ROI from {_f(top[f'{objective}_roi']['before'])} "
            f"to {_f(top[f'{objective}_roi']['after'])} for a cost of about "
            f"{top['cost']:,.0f}, with {_pct(top['assurance'])} assurance and a "
            f"{_pct(top['false_positive_rate'])} false positive rate"
            + (f" (from {windows_text(top['effective_windows'])})" if top.get("effective_windows") else "")
            + ".")
    if top and top.get("fpr_can_tell_target") is False:
        text += (f" Its false positive rate rests on {windows_text(top['effective_windows'] or 0)}, "
                 f"too few to tell {MAX_FPR:.0%} from {2 * MAX_FPR:.0%}.")
    if top and len(cands) > 1:
        nxt = cands[1]
        if (nxt["reduction_per_1000_cost"] or 0) >= 0.5 * (top["reduction_per_1000_cost"] or 0):
            text += (f" Close behind: {nxt['test']} "
                     f"({_f(nxt['reduction_per_1000_cost'])} per 1,000 of cost against "
                     f"{_f(top['reduction_per_1000_cost'])}).")
    split = [c for c in cands if c.get("split_note") and c["design_type"] == "go_dark"]
    if split:
        text += " " + " ".join(c["split_note"] for c in split)
    bias = sorted((c for c in cands if c.get("shared_bias_risk")),
                  key=lambda c: -(c["shared_bias_risk"]["power_to_detect_half"] or 0))
    for c in bias:
        where = ("" if no_net else " tops the ranking and is also a bias check" if c["rank"] == 1 else
                 f" ranks {c['rank']} on {objective}, which understates it")
        text += f" Bias check: {c['test']}{where}. {c['shared_bias_risk']['note']}"
    shape = [c for c in cands if c.get("learns_curve_shape")]
    if shape:
        text += (" For curve shape: " + "; ".join(
            c["test"] + ("" if no_net else f" (rank {c['rank']})") for c in shape)
            + " would show the return at a new spend level, which no go-dark test can.")
    text = " ".join([text, *model_warnings])
    return {"objective": objective, "candidates": cands, "summary": text, "notes": notes,
            "models_left_out": left_out,
            "bias_checks": [{"test": c["test"], "rank": c["rank"], **c["shared_bias_risk"]}
                            for c in bias],
            "method": ("preposterior normal update with the test's noise from its placebo "
                       "check (fold variance plus structural tau^2); "
                       + ("not ranked, because the tests have no cost figure. " if no_net else
                          "ranked by reduction per cost. ")
                       + "Robyn's spread is model selection, read as if it were a posterior.")}


def _unranked(cands: Sequence[Mapping], objective: str, no_net: str, fixed_cost: float) -> str:
    """The answer for an outcome that isn't money (issue 176): the spend a
    test changes can't be taken off the outcome it changes."""
    several = len(cands) > 1
    return ((f"These {len(cands)} tests can't be ranked by cost: {no_net}. They are in no particular order. Each comes"
             if several else f"This test has no cost figure: {no_net}. It comes")
            + f" with the spend and the outcome it changes, its assurance, and how far it should cut {objective} in ROI."
            + (" fixed_cost isn't used." if fixed_cost else ""))


def _label(d):
    if d["design_type"] == "factorial":
        return f"2x2 factorial {d['channels'][0]} x {d['channels'][1]}"
    return f"{d['design_type'].replace('_', '-')} {d['channel']}"


def _f(v):
    return "n/a" if v is None else f"{v:.2f}"


def _pct(v):
    return "unknown" if v is None else f"{v:.0%}"
