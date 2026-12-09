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
Standard library only.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from .design import design_experiment
from .geo_data import GeoPanel


def _ms(xs):
    m = sum(xs) / len(xs)
    v = sum((x - m) ** 2 for x in xs) / max(len(xs) - 1, 1)
    return m, math.sqrt(v)


def _models_normal(d: dict, per_model: Mapping[str, list[float]] | None, scale: float):
    out = {}
    for name, q in d["expected_effect"]["by_model"].items():
        lo, hi = q["ci90"]
        out[name] = (q["mean"] / scale, max((hi - lo) / (2 * 1.645), 0.0) / scale)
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


def recommend_next_measurement(models: Mapping, panel: GeoPanel, *, weeks: int = 8,
                               channels: Sequence[str] | None = None,
                               objective: str = "disagreement", fixed_cost: float = 0.0,
                               include_factorial: bool = True, seed: int = 0,
                               n_sims: int = 2000) -> dict:
    if objective not in ("disagreement", "uncertainty"):
        raise ValueError("objective must be disagreement or uncertainty")
    common = set.intersection(*(set(r.channels) for r in models.values()))
    chans = [c for c in (channels or sorted(common)) if c in common and c in panel.spend]
    skipped = sorted(set(channels or common) - set(chans))
    cands, notes = [], []
    if skipped:
        notes.append(f"No candidates for {', '.join(skipped)}: not in every model and the geo data.")
    specs = [dict(design="go_dark", channel=c) for c in chans]
    if include_factorial:
        pairs = sorted({tuple(sorted((i.channel_a, i.channel_b)))
                        for r in models.values() for i in r.interactions})
        specs += [dict(design="factorial", channels=list(p)) for p in pairs
                  if all(c in panel.spend for c in p) and len(panel.geos) >= 8]
    for kw in specs:
        try:
            d = design_experiment(models, panel, weeks=weeks, seed=seed, n_sims=n_sims,
                                  suggest=False, **kw)
        except ValueError as e:
            notes.append(f"{kw.get('channel') or ' x '.join(kw['channels'])}: {e}")
            continue
        rel = d["reliability"]
        if not rel:
            notes.append(f"{_label(d)}: reliability couldn't be assessed; not ranked.")
            continue
        change = abs(d["cost"]["spend_change"]) or 1.0
        nm = rel["null_model"]
        fold_var = sum(f["sd"] ** 2 for f in rel["folds"]) / len(rel["folds"])
        se_test = math.sqrt(fold_var + nm["tau"]["mean"] ** 2) / change
        mods = _models_normal(d, None, change)
        if d["design_type"] == "factorial":
            additive = [n for n in models if n not in mods]
            for n in additive:
                mods[n] = (0.0, 0.0)
        pp = preposterior(mods, se_test)
        net = d["cost"].get("net")
        cost = max(-(net or 0.0), 0.01 * change) + fixed_cost
        key = "disagreement" if objective == "disagreement" else "uncertainty"
        before, after = pp[f"{key}_before"], pp[f"{key}_after"]
        gain = (before - after) if before is not None else 0.0
        oc = rel["operating_characteristics"]
        cands.append({
            "test": _label(d), "design_type": d["design_type"],
            "channel": d.get("channel"), "channels": d.get("channels"), "weeks": weeks,
            "geos": {k: len(v) for k, v in d["geos"].items()},
            "assurance": oc.get("assurance"), "false_positive_rate": oc["false_positive_rate"],
            "test_se_per_unit_spend": round(se_test, 4),
            "disagreement_roi": _pair(pp["disagreement_before"], pp["disagreement_after"]),
            "uncertainty_roi": _pair(pp["uncertainty_before"], pp["uncertainty_after"]),
            "cost": round(cost, 2), "reduction": round(gain, 4),
            "reduction_per_1000_cost": round(1000 * gain / cost, 5) if cost else None,
            "design_summary": d["summary"]})
    cands.sort(key=lambda c: -(c["reduction_per_1000_cost"] or 0))
    for i, c in enumerate(cands, 1):
        c["rank"] = i
    top = cands[0] if cands else None
    text = ("No test could be designed." if not top else
            f"Best next test for {objective}: {top['test']} ({top['weeks']} weeks). It is "
            f"expected to cut {objective} in ROI from {_f(top[f'{objective}_roi']['before'])} "
            f"to {_f(top[f'{objective}_roi']['after'])} for a cost of about "
            f"{top['cost']:,.0f}, with {_pct(top['assurance'])} assurance.")
    return {"objective": objective, "candidates": cands, "summary": text, "notes": notes,
            "method": ("preposterior normal update with the test's noise from its placebo "
                       "check (fold variance plus structural tau^2); ranked by reduction per "
                       "cost. Robyn's spread is model selection, read as if it were a posterior.")}


def _label(d):
    if d["design_type"] == "factorial":
        return f"2x2 factorial {d['channels'][0]} x {d['channels'][1]}"
    return f"{d['design_type'].replace('_', '-')} {d['channel']}"


def _pair(b, a):
    return {"before": None if b is None else round(b, 4), "after": None if a is None else round(a, 4)}


def _f(v):
    return "n/a" if v is None else f"{v:.2f}"


def _pct(v):
    return "unknown" if v is None else f"{v:.0%}"
