"""Carryover: how much of a spend change's effect falls in a test window.

Each engine's adstock is kept in its own convention; nothing is converted
to one formula. An export's ``model_info.json`` may carry, per channel:

    "carryover": {"tv": {
        "convention": "meridian",          # meridian | pymc | hb | robyn
        "decay_function": "geometric",     # meridian: geometric | binomial;
                                           # robyn: geometric | weibull_cdf | weibull_pdf
        "n_lags": 9,                       # number of lag weights (None: infinite)
        "engine_lag_setting": {"max_lag": 8},   # as the engine names it
        "normalised": true,                # weights divided by their sum
        "parameter": "alpha_m",            # the engine's posterior name
        "mean": 0.61, "ci90": [0.5, 0.7],
        "draws": [...],                    # one per exported posterior draw, in
                                           # the same order as the curve draws
        "point_estimate_only": false,      # true for Robyn (no posterior)
        "source": "..."}}

Lag-weight conventions (lag l = weeks since the spend):

- pymc (PyMC-Marketing GeometricAdstock): alpha**l for l = 0..l_max-1
  (l_max weights), divided by their sum if ``normalize`` (read from the
  saved model, not the library default).
- meridian (2.2.2, ``adstock_hill._adstock``): l = 0..max_lag (max_lag + 1
  weights); geometric alpha**l, or binomial (1 - l/W)**(1/alpha - 1) with
  W = max_lag + 1; always normalised.
- hb: alpha**l for l = 0..l_max-1, normalised.
- robyn geometric: x_t + theta * a_(t-1), i.e. theta**l for every l >= 0
  (infinite, unnormalised). Robyn's Weibull adstocks aren't supported here.

Normalisation doesn't change the shares below (they are ratios of sums of
weights); it is recorded because it is part of the engine's model.

Standard library only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .errors import InternalError, UserFacingError

INFINITE_TOL = 1e-12        # stop an infinite geometric decay below this weight
SUPPORTED = {("pymc", "geometric"), ("hb", "geometric"), ("meridian", "geometric"),
             ("meridian", "binomial"), ("robyn", "geometric")}


class UnsupportedCarryover(UserFacingError, ValueError):
    """The export's adstock convention isn't one this module can apply."""


_REEXPORT = ("re-export the model with this version of rapid-mmm, so its model_info.json "
             "carries a complete carryover entry for the channel.")


def lag_weights(spec: Mapping, value: float) -> list[float]:
    """The lag weights w_0, w_1, ... of one channel's adstock at one value of
    its decay parameter, in the engine's own convention."""
    conv, fn = spec.get("convention"), spec.get("decay_function", "geometric")
    n = spec.get("n_lags")
    a = float(value)
    if conv in ("pymc", "hb", "meridian") and fn == "geometric":
        if not n or n < 1:
            raise UnsupportedCarryover(
                what=f"{conv} geometric adstock needs n_lags",
                why=f"the export's carryover entry gives n_lags as {n!r}, so the number of "
                    "weeks the adstock spreads over isn't known.",
                next_step=_REEXPORT)
        w = [a ** l for l in range(int(n))]
    elif conv == "meridian" and fn == "binomial":
        if not n or n < 1:
            raise UnsupportedCarryover(
                what="meridian binomial adstock needs n_lags",
                why=f"the export's carryover entry gives n_lags as {n!r}, so the number of "
                    "weeks the adstock spreads over isn't known.",
                next_step=_REEXPORT)
        if not 0 < a <= 1:
            raise UnsupportedCarryover(
                what=f"binomial alpha must be in (0, 1], got {a}",
                why="Meridian's binomial adstock is defined only for alpha above 0 and up to 1.",
                next_step="check the channel's carryover values in the export's model_info.json; "
                          + _REEXPORT)
        W = int(n)
        w = [(1 - l / W) ** (1 / a - 1) for l in range(W)]
    elif conv == "robyn" and fn == "geometric":
        if not 0 <= a < 1:
            raise UnsupportedCarryover(
                what=f"Robyn theta must be in [0, 1), got {a}",
                why="Robyn's geometric decay keeps a share theta of last week's level, "
                    "so it must be at least 0 and below 1.",
                next_step="check the channel's theta in the Robyn export's model_info.json; "
                          + _REEXPORT)
        w, l = [], 0
        while True:
            v = a ** l
            w.append(v)
            l += 1
            if v < INFINITE_TOL or (n and l >= n):
                break
    else:
        raise InternalError(f"no rule for {conv} {fn} adstock")
    if spec.get("normalised"):
        s = sum(w)
        w = [x / s for x in w]
    return w


def remaining(weights: Sequence[float], k: int) -> float:
    """Share of the adstock weight at lags >= k: the part of a week's
    adstocked level still made of spend from k or more weeks earlier."""
    s = sum(weights)
    return sum(weights[k:]) / s if s else 0.0


def levels(weights: Sequence[float], factor: float, dark_weeks: int,
           cooldown_weeks: int = 0) -> list[float]:
    """The adstocked level, relative to the steady level before the test,
    in each measured week: ``dark_weeks`` with spend times ``factor``
    (0 for go-dark), then ``cooldown_weeks`` back at the old spend.

    Test week k (1-based): r_k + (1 - r_k) * factor, r_k = remaining(k).
    Cool-down week j: 1 - (1 - factor) * (r_j - r_(n+j)): the test weeks'
    spend sits at lags j..n+j-1."""
    n = int(dark_weeks)
    out = [remaining(weights, k) + (1 - remaining(weights, k)) * factor
           for k in range(1, n + 1)]
    out += [1 - (1 - factor) * (remaining(weights, j) - remaining(weights, n + j))
            for j in range(1, int(cooldown_weeks) + 1)]
    return out


def captured_share(weights: Sequence[float], dark_weeks: int, cooldown_weeks: int = 0) -> float:
    """Share of the total (eventual) adstock change from ``dark_weeks`` of a
    spend change that falls in the dark weeks plus ``cooldown_weeks``. In
    adstock units, so before saturation; with factor 0 or 1+x it is the same."""
    n = int(dark_weeks)
    lost = sum(1 - v for v in levels(weights, 0.0, n, cooldown_weeks))
    return lost / n if n else 0.0


def cooldown_for(weights: Sequence[float], dark_weeks: int, target: float = 0.9,
                 max_weeks: int = 52) -> int | None:
    """The shortest cool-down capturing at least ``target`` of the effect."""
    for c in range(0, max_weeks + 1):
        if captured_share(weights, dark_weeks, c) >= target - 1e-12:
            return c
    return None


def spec_problem(spec: Mapping | None, n_draws: int | None) -> str | None:
    """Why a channel's carryover can't be used, or None if it can."""
    if not spec:
        return "no adstock in export; re-export pending"
    rule = (spec.get("convention"), spec.get("decay_function"))
    if rule not in SUPPORTED:
        return (f"its adstock ({rule[0]} {rule[1]}) has no rule here yet, so its carryover "
                "can't be applied")
    if (spec.get("engine_lag_setting") or {}).get("hill_before_adstock"):
        return ("it applies saturation before adstock, so the curve can't be read at the "
                "adstocked spend")
    if spec.get("varies_by"):
        return (f"its adstock varies by {spec['varies_by']}, which designs don't apply yet "
                "(the export keeps each one under 'by')")
    try:
        lag_weights(spec, spec.get("mean"))
    except (UnsupportedCarryover, TypeError) as e:
        return e.what if isinstance(e, UserFacingError) else str(e)
    if not spec.get("point_estimate_only"):
        d = spec.get("draws") or []
        if n_draws and len(d) != n_draws:
            return (f"its adstock has {len(d)} draws but the export has {n_draws} curve draws, "
                    "so they can't be paired")
    return None


def decay_at(spec: Mapping, draw: int | None) -> float:
    """The decay parameter for one exported draw (the mean for a point
    estimate or draw None)."""
    d = spec.get("draws") or []
    if draw is None or spec.get("point_estimate_only") or not d:
        return float(spec["mean"])
    return float(d[draw])


# Engine lag settings -> number of lag weights, and each engine's decay parameter.
ENGINE_DECAY = {
    "pymc": ("alpha", "l_max", 0),        # GeometricAdstock(l_max): l_max weights
    "hb": ("alpha", "l_max", 0),          # hb_export.adstock_weights: l_max weights
    "meridian": ("alpha_m", "max_lag", 1),  # adstock_hill._adstock: max_lag + 1 weights
}


def from_robyn_theta(theta: float, engine: str, lag_setting: int) -> dict:
    """Robyn's geometric theta (weekly decay: theta**l at every lag, infinite,
    unnormalised) as the same weekly decay in another engine's convention.

    Every engine here decays geometrically, so the parameter carries over
    unchanged: alpha = theta (Meridian's alpha_m, PyMC-Marketing's and hb's
    alpha). What differs is the lag count and normalisation: the engine keeps
    only its first n lags and divides by their sum. So a benchmark range on
    theta is a range on alpha; the truncated tail share is returned so a plan
    can say how much of Robyn's carryover the engine's window drops."""
    if engine not in ENGINE_DECAY:
        raise InternalError(f"no theta mapping for {engine}")
    if not 0 <= theta < 1:
        raise UnsupportedCarryover(
            what=f"Robyn theta must be in [0, 1), got {theta}",
            why="Robyn's geometric decay keeps a share theta of last week's level, "
                "so it must be at least 0 and below 1.",
            next_step="give a theta from 0 up to (not including) 1.")
    param, setting, extra = ENGINE_DECAY[engine]
    n = int(lag_setting) + extra
    spec = {"convention": engine, "decay_function": "geometric", "n_lags": n, "normalised": True,
            "engine_lag_setting": {setting: int(lag_setting)}, "parameter": param}
    robyn = lag_weights({"convention": "robyn", "decay_function": "geometric"}, theta)
    total = sum(robyn)
    return {"parameter": param, "value": float(theta), "spec": spec,
            "tail_share_dropped": sum(robyn[n:]) / total if total else 0.0}
