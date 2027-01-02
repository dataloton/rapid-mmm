"""Load marketing mix model (MMM) output files and answer questions about them.

This module has no MCP dependency, so it can be tested on its own. It reads a
folder of output files exported from a fitted model (see docs/engines.md):

Required
- model_info.json            model metadata and total / baseline outcome
- channel_summary.csv        spend, incremental outcome, ROI and mROI per channel

Optional
- response_curves.csv        (channel, spend, incremental_outcome) curve points
- response_curve_draws.csv   (channel, draw, spend, incremental_outcome): one
                             response curve per posterior draw. When present,
                             every answer carries a credible interval.
- interactions.csv           (channel_a, channel_b, lift[, source]): extra
                             outcome two channels produce together at current
                             spend, on top of their separate contributions;
                             source is "estimated" (by the model) or "input".
- interaction_draws.csv      (channel_a, channel_b, draw, lift): the lift on
                             each posterior draw, so synergy uncertainty flows
                             into scenarios, the optimiser and P(gain).
- creative_summary.csv,      creative effectiveness (hb engine), see
  creative_attributes_effects.csv   creative_effectiveness.

A ``geo`` column, where present, splits rows by geo: rows with an empty geo
are national and the rest load as one sub-model per geo (``for_geo``).

Between curve points the curves are monotone cubic (PCHIP) by default, or
linear when model_info.json says ``"interpolation": "linear"``.
"""

from __future__ import annotations

import csv
import json
import math
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from functools import lru_cache, partial
from pathlib import Path
from typing import Mapping

from . import data_check, missing_weeks, outcomes, regions
from .errors import InternalError, UserFileNotFoundError, UserKeyError, UserValueError
from .health_rules import STANDARD as CONVERGENCE_STANDARD
from .health_rules import GOODNESS, UNKNOWN, VERDICTS, fit_findings, judged, missing_fit, with_fit_check

# holdout_predictions.csv's interval columns (export_common.INTERVAL_COLUMNS).
HOLDOUT_BAND = ("lower_90", "upper_90")

Points = tuple[tuple[float, float], ...]

# Relative spend increase used for marginal ROI, matching Meridian's 1% default.
MROI_STEP = 0.01

# What each health verdict asks of the reader. The rules are health_rules'.
EXPLANATIONS = {
    "PASS": "The model passed all of its exported quality checks.",
    "REVIEW": ("The model passed the critical checks, but some results "
               "need a closer look before you act on them."),
    "FAIL": ("The model failed at least one critical check. Don't base "
             "budget decisions on it until the issues below are fixed."),
}


def masked_fit(fit: dict) -> dict:
    """Fit metrics when the engine's holdout carries only masked region-weeks
    (exclude_geo_weeks; Meridian): the fitted weeks (its Train split) become
    the fit, and the masked weeks are scored nowhere. Already-cleaned metrics
    pass through."""
    out = {}
    for level, sets in (fit or {}).items():
        if isinstance(sets, dict) and "train" in sets:
            out[level] = {"all": sets["train"]}
        else:
            out[level] = sets
    return out


INTERPOLATIONS = ("pchip", "linear")
UNCERTAINTY_KINDS = ("posterior", "model_selection")
OBJECTIVES = ("mean", "p10")


# The optimiser's change limit when none is given (decision 2026-12-20):
# each channel within +/-30% of today's spend, as Meridian's fixed-budget
# optimisation does by default (spend_constraint_lower/upper = 0.3). One
# value for the server tool, compare_models and the dashboard, which all
# reach optimize_budget. NO_CHANGE_LIMIT turns the limit off.
DEFAULT_MAX_CHANGE_PCT = 30
NO_CHANGE_LIMIT = "none"


def change_limit(value) -> dict | None:
    """Read `max_change_pct` the one way it can be read, or refuse it.

    Below 1 it is a share (0.3 is +/-30%); a whole number of 2 or more is a
    percentage (30 is +/-30%). Exactly 1 and decimals above 1 (1.5: 1.5% or
    150%?) could be either and are refused, as are negative numbers and
    true/false. "none" (NO_CHANGE_LIMIT) is no limit, and returns None; the
    optimiser's default (None) is applied by optimize_budget, not here.
    Returns what was given, the share used and a sentence saying how it was
    read, for the result to state.
    """
    if value is None or (isinstance(value, str) and value.strip().lower() == NO_CHANGE_LIMIT):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise UserValueError(
            what=f"max_change_pct must be a number or \"none\", got {value!r}.",
            why="it is the largest move allowed per channel, either way, from current spend.",
            next_step="give 30 (or 0.3) for +/-30%, or \"none\" for no limit.")
    if value < 0:
        raise UserValueError(
            what=f"max_change_pct must be 0 or more, got {value}.",
            why="it is the largest move allowed either way, so it can't be negative.",
            next_step="give 30 (or 0.3) for +/-30%, or \"none\" for no limit.")
    if value == 1 or (value > 1 and value != int(value)):
        raise UserValueError(
            what=f"max_change_pct {value:g} could mean {value:g}% or {value * 100:g}%.",
            why=("a value below 1 is read as a share (0.3 is 30%) and a whole number of 2 or more "
                 "as a percentage (30 is 30%); 1, and decimals above 1, could be either."),
            next_step=f"give {value / 100:g} for {value:g}%, or {value * 100:g} for {value * 100:g}%.")
    share = float(value) if value < 1 else float(value) / 100
    pct = f"{share * 100:g}%"
    how = "a share" if value < 1 else "a percentage"
    return {"given": value, "share": share,
            "read_as": f"{value} read as {how}: each channel may move up to +/-{pct} from current spend."}


def signed_int(v: float) -> str:
    """A whole number with thousands separators and the minus sign "−":
    −177,364 (never the hyphen)."""
    s = f"{v:,.0f}"
    return "−" + s[1:] if s.startswith("-") and s.strip("-0,") else s.lstrip("-")


def three_digits(v: float) -> str:
    """A number a count brings per unit of spend, with three digits that say
    something: 0.00813 orders per euro is 0.01 with two decimals, and so is
    0.00733 (issue 152). ``digits`` in app.js has the same rule."""
    if not math.isfinite(v):
        return f"{v:.2f}"
    return f"{v:.{min(10, max(0, 2 - int(f'{v:.2e}'.split('e')[1])))}f}"


def interpolate(points: Points, spend: float, method: str = "pchip") -> float:
    """Incremental outcome at ``spend`` on a response curve.

    Below the first point the curve runs from (0, 0); above the last point it
    is held flat, since the model gives no evidence there. ``method`` is
    "pchip" (monotone cubic, see ``_hermite``) or "linear".
    """
    if method == "pchip":
        return _pchip_value(points, spend)
    if method != "linear":
        raise UserValueError(
            what=f"the curve interpolation {method!r} isn't known.",
            why=f"interpolation must be one of {INTERPOLATIONS}.",
            next_step="use \"pchip\" (smooth, the default) or \"linear\".")
    if spend <= 0 or not points:
        return 0.0
    spends = [p[0] for p in points]
    if spend >= spends[-1]:
        return points[-1][1]
    i = bisect_left(spends, spend)
    x0, y0 = (0.0, 0.0) if i == 0 else points[i - 1]
    x1, y1 = points[i]
    if x1 == x0:
        return y1
    return y0 + (y1 - y0) * (spend - x0) / (x1 - x0)


def _sign(v: float) -> int:
    return -1 if v < 0 else 1


def _edge_slope(h0: float, h1: float, d0: float, d1: float) -> float:
    """End slope, as in SciPy's PchipInterpolator (three-point, shape-preserving)."""
    e = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
    if _sign(e) != _sign(d0):
        return 0.0
    if _sign(d0) != _sign(d1) and abs(e) > abs(3 * d0):
        return 3 * d0
    return e


@lru_cache(maxsize=8192)
def _hermite(points: Points) -> tuple[list[float], list[float], list[float], list[float]]:
    """Knots and per-segment end slopes of the PCHIP curve through ``points``.

    Knots are the points with (0, 0) in front (unless a point sits at 0);
    at a repeated spend the last point wins. Slopes are Fritsch-Carlson
    (weighted harmonic mean inside, SciPy's rule at the ends), so the curve
    is monotone wherever the points are, never overshoots them and passes
    through every one.

    Concavity guard: plain PCHIP keeps a curve monotone but not concave, so
    a concave set of points could still give a marginal return that rises
    in places. On a segment where the points are concave (start slope >=
    secant >= end slope), the excess a = start - secant and the shortfall
    b = secant - end must be within a factor of 2 of each other for the
    cubic to stay concave; when they aren't, the larger one is pulled in to
    exactly twice the smaller. That only ever lowers a segment's start slope
    or raises its end slope, so slopes still fall across each point, and it
    leaves non-concave (S-shaped) stretches as PCHIP draws them.

    Returns (xs, ys, start_slopes, end_slopes), one slope pair per segment.
    """
    xs: list[float] = []
    ys: list[float] = []
    if points and points[0][0] > 0:
        xs.append(0.0)
        ys.append(0.0)
    for x, y in points:
        if xs and x == xs[-1]:
            ys[-1] = y
        else:
            xs.append(x)
            ys.append(y)
    n = len(xs)
    if n < 2:
        return xs, ys, [], []
    h = [xs[k + 1] - xs[k] for k in range(n - 1)]
    d = [(ys[k + 1] - ys[k]) / h[k] for k in range(n - 1)]
    if n == 2:
        m = [d[0], d[0]]
    else:
        m = [0.0] * n
        for k in range(1, n - 1):
            if d[k - 1] * d[k] > 0:
                w1 = 2 * h[k] + h[k - 1]
                w2 = h[k] + 2 * h[k - 1]
                m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])
        m[0] = _edge_slope(h[0], h[1], d[0], d[1])
        m[n - 1] = _edge_slope(h[n - 2], h[n - 3], d[n - 2], d[n - 3])
    start = [m[k] for k in range(n - 1)]
    end = [m[k + 1] for k in range(n - 1)]
    for k in range(n - 1):
        a = start[k] - d[k]
        b = d[k] - end[k]
        if a >= 0 and b >= 0:
            if a > 2 * b:
                start[k] = d[k] + 2 * b
            elif 2 * a < b:
                end[k] = d[k] - 2 * a
    return xs, ys, start, end


def _pchip_value(points: Points, spend: float) -> float:
    if spend <= 0 or not points:
        return 0.0
    xs, ys, start, end = _hermite(points)
    n = len(xs)
    if spend >= xs[n - 1]:
        return ys[n - 1]
    if n < 2:
        return 0.0
    i = bisect_right(xs, spend) - 1
    x0 = xs[i]
    h = xs[i + 1] - x0
    t = (spend - x0) / h
    u = 1 - t
    return ((1 + 2 * t) * u * u * ys[i] + t * u * u * h * start[i]
            + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * h * end[i])


# Relative tolerance when checking that a curve's slopes fall.
CONCAVE_TOL = 1e-9


def curve_shape(points: Points) -> dict | None:
    """None when the points are concave (each segment's return on spend,
    from (0, 0), is no higher than the one before); otherwise where the
    return first rises: {"rising_from": spend, "rising_to": spend}."""
    xs, ys, _, _ = _hermite(points)
    slopes = [(ys[k + 1] - ys[k]) / (xs[k + 1] - xs[k]) for k in range(len(xs) - 1)]
    for k in range(1, len(slopes)):
        if slopes[k] > slopes[k - 1] + CONCAVE_TOL * max(abs(slopes[k - 1]), 1.0):
            return {"rising_from": xs[k], "rising_to": xs[k + 1]}
    return None


def quantile(values: list[float], q: float) -> float:
    """Linear-interpolated quantile, ``q`` in [0, 1]."""
    s = sorted(values)
    if not s:
        raise InternalError("no values")
    pos = (len(s) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def _opt_float(v) -> float | None:
    return float(v) if v not in (None, "") else None


def at_median(row: dict) -> dict:
    """A channel's figures (``channel_roi``, a comparison's row) with ROI and
    marginal ROI at the median of the model's draws, as the grades, the
    report and the dashboard show them (docs/DECISIONS.md, 2026-12-31). The
    exported point is their mean, which a few extreme draws can pull far from
    the middle; Robyn's is its selected model, and its draws are the
    candidate models. A model without draws keeps its point, and a figure
    the export doesn't have stays missing."""
    return {**row, **{k: row[f"{k}_median"] for k in ("roi", "mroi")
                      if f"{k}_median" in row and row.get(k) is not None}}


# An export's curve-shape texts called the return "reliable" up to 0.12.3,
# from a check of the curve's shape alone. An export can't be written again,
# so they are put right as it is read.
_SHAPE_TEXTS = (
    ("returns near current spend are reliable, large moves rely partly on assumptions",
     "large changes in spend rely partly on assumptions. This check doesn't cover the return itself; see its grade"),
    ("Returns near current spend are reliable; large moves rely partly on the model's assumptions about the curve.",
     "Large changes in spend rely partly on the model's assumptions about the curve. "
     "This check doesn't cover the return itself; see its grade."))


def shape_texts(value):
    """``value`` (an export's health or notes) with today's curve-shape texts."""
    if isinstance(value, str):
        for old, new in _SHAPE_TEXTS:
            value = value.replace(old, new)
        return value
    if isinstance(value, dict):
        return {k: shape_texts(v) for k, v in value.items()}
    return [shape_texts(v) for v in value] if isinstance(value, list) else value


ROI_DEFINITION_KEY = "switch_off"
ROI_DEFINITION = (
    "Switch-off ROI: the outcome lost if the channel were switched off for the whole "
    "period, per unit of its spend. It includes every synergy the channel is part of, so "
    "it means the same for every engine: Meridian, PyMC-Marketing and Robyn have no synergy "
    "term and report exactly this counterfactual; for hb (and any model given a synergy) the "
    "synergy is added to the channel's own effect. mROI is the return on one more unit, with "
    "synergies scaled as budget scenarios scale them.")
OWN_EFFECT_LABEL = ("Own effect only: the channel's own response curve, synergy excluded "
                    "(hb's own-effect ROI). Not comparable with other engines' ROI.")


@dataclass(frozen=True)
class Channel:
    name: str
    spend: float
    incremental_outcome: float
    roi: float
    mroi: float | None
    # Point-estimate curve (posterior mean for Meridian), sorted by spend.
    response_curve: Points
    # One curve per posterior draw; empty when no draws were exported.
    draws: tuple[Points, ...] = ()
    # "pchip" (monotone cubic) or "linear" between curve points.
    interpolation: str = "pchip"
    # Switch-off outcome and mROI as the exporter computed them (hb, which
    # has synergy terms); None means compute from the curve and synergies.
    switch_off_outcome: float | None = None
    switch_off_mroi: float | None = None

    def predict(self, spend: float, draw: int | None = None) -> float:
        """Incremental outcome at a spend level (point curve, or one draw)."""
        if spend < 0:
            raise UserValueError(
                what=f"spend for {self.name} must be >= 0, got {spend}.",
                why="a channel's spend can't be negative.",
                next_step=f"give {self.name} a spend of 0 or more (0 switches it off).")
        if draw is not None:
            return interpolate(self.draws[draw], spend, self.interpolation)
        if not self.response_curve:
            # No curve exported: only the current point is known.
            return self.incremental_outcome if spend == self.spend else math.nan
        return interpolate(self.response_curve, spend, self.interpolation)

    @property
    def max_curve_spend(self) -> float:
        return self.response_curve[-1][0] if self.response_curve else self.spend


@dataclass(frozen=True)
class Interaction:
    """Extra outcome two channels produce together, beyond their own curves.

    ``lift`` is the extra outcome at current spend. At other spend levels it
    scales with how much of each channel's current response is kept:

        lift * (f_a(s_a) / f_a(current_a)) * (f_b(s_b) / f_b(current_b))

    so it inherits each channel's saturation and falls to zero if either
    channel is switched off.
    """

    channel_a: str
    channel_b: str
    lift: float
    # "estimated" by the model, or "input" (supplied from elsewhere).
    source: str = "input"
    # The lift on each posterior draw, when the model estimated it.
    lift_draws: tuple[float, ...] = ()

    @property
    def name(self) -> str:
        return f"{self.channel_a} x {self.channel_b}"

    def lift_at(self, draw: int | None) -> float:
        return self.lift if draw is None or not self.lift_draws else self.lift_draws[draw]


def extrapolation_flag(rng: dict | None, current: float, scenario: float) -> dict | None:
    """The extrapolation rule on one spend range (export_common.spend_range
    stats): the implied average on-air week, scenario / current times the
    observed mean, against the observed weekly range. None when inside."""
    if not rng or current <= 0 or abs(scenario - current) <= 1e-9 * current:
        return None
    implied = scenario / current * rng["mean_on_week"]
    base = {"implied_mean_weekly_spend": round(implied, 2),
            "observed_weekly_range": [rng["min_on_week"], rng["max_week"]]}
    if implied > rng["max_week"] * (1 + 1e-9):
        return {"direction": "above", **base, "note": (
            f"An average on-air week would spend {implied:,.0f}; the highest week "
            f"observed was {rng['max_week']:,.0f}. Above that the curve's shape comes "
            "from the prior, not the data.")}
    never_off = rng["weeks_on"] == rng["weeks"]
    if (implied < rng["min_on_week"] * (1 - 1e-9)) and (implied > 0 or never_off):
        return {"direction": "below", **base, "note": (
            f"An average on-air week would spend {implied:,.0f}; the lowest on-air "
            f"week observed was {rng['min_on_week']:,.0f}"
            + ("" if implied > 0 else ", and the channel was never off") + ". Below "
            "that the curve's shape comes from the prior, not the data.")}
    return None


@dataclass(frozen=True)
class MMMResults:
    model_name: str
    outcome: str
    currency: str
    period: str
    total_outcome: float
    baseline_outcome: float
    channels: dict[str, Channel]
    interactions: tuple[Interaction, ...] = ()
    ci_level: float = 0.9
    notes: dict = field(default_factory=dict)
    # Observed national weekly spend per channel (export_common.spend_range);
    # empty for exports written before v0.9.
    spend_range: dict = field(default_factory=dict)
    # The period's length in weekly rows (export_common.stamp_spend_range);
    # None for exports without it, whose period is read as calendar dates.
    period_weeks: int | None = None
    # Each channel's carryover as fitted ({"type": "geometric", "decay",
    # "decay_ci90", "l_max", "normalised"}), for designs that ramp a spend
    # change through it; empty when the export doesn't record it.
    carryover: dict = field(default_factory=dict)
    # Fit diagnostics exported from the model (see model_health).
    health: dict = field(default_factory=dict)
    # Lift tests used to calibrate ROI priors, keyed by channel.
    calibration: dict = field(default_factory=dict)
    # True when the export says which channels were calibrated (even none).
    calibration_recorded: bool = False
    # "roi_prior" (Meridian: tests shape the ROI prior) or "likelihood"
    # (PyMC-Marketing: tests are extra observations the model must fit).
    calibration_kind: str = "roi_prior"
    # The fit's registry search (model_info.calibration_experiments): the
    # registry folder, the tests used, and a note per test set aside; older
    # exports hold a list of the tests used (read it with
    # export_common.calibration_tests).
    calibration_experiments: dict | list = field(default_factory=dict)
    # A re-export that couldn't carry the calibration record of the export it
    # replaced (export_common.carry_forward): {"reason", "previous"}. The
    # model may be calibrated, so it never reads as uncalibrated (v0.12).
    calibration_unknown: dict = field(default_factory=dict)
    # What fitted the model, e.g. "Google Meridian 2.2.2" or "PyMC-Marketing 1.5.0".
    engine: str = ""
    # The outcome's column, and where its label in ``outcome`` comes from
    # (outcomes.record). Exports have both from 0.12.4; an older one gets them
    # from the files its fit left, else "" (outcomes.recorded). Whether the
    # outcome is a count is for outcomes.says_count to say.
    outcome_column: str = ""
    outcome_from: str = ""
    # How curves are drawn between their points: "pchip" or "linear".
    interpolation: str = "pchip"
    # What the draws are: "posterior" (Meridian, PyMC-Marketing), or
    # "model_selection" (Robyn: one curve per Pareto-optimal model), where
    # intervals are the range across models and probabilities are counts.
    uncertainty_kind: str = "posterior"
    # National holdout weeks: ({"date", "actual", "predicted"}, ...), from
    # holdout_predictions.csv when the exporter wrote one; with "lower_90"
    # and "upper_90", the 90% predictive interval, from v0.12 exporters.
    holdout_predictions: tuple = ()
    # Hash of the data the model was fitted on ({"sha256", "file"}), if exported.
    data_fingerprint: dict | None = None
    # The fit record ({"config_sha256", "data_fingerprint"}, v0.12 fits) from
    # model_info.json, or None (fitted before v0.12, or a generated export).
    fit_identity: dict | None = None
    # A recorded derivation of that data from another file, checked at load
    # (derived_data.Derivation), or None when the export records none.
    data_derivation: object | None = field(default=None, compare=False)
    # A recorded preprocessing of the data (derived_data.Preprocessing): a
    # different input, named so comparisons can say so and leave it out.
    data_preprocessing: object | None = field(default=None, compare=False)
    # Geo-level sub-models, keyed by geo (see for_geo).
    geos: dict = field(default_factory=dict, compare=False)
    # The regions in the data the model was fitted on, from the record of
    # regional spend; also there when the model has national results only.
    data_regions: tuple = field(default=(), compare=False)
    # Creative effectiveness rows (creative_summary.csv) and attribute effects.
    creatives: tuple = ()
    creative_attributes: tuple = ()

    # ------------------------------------------------------------------ load

    @classmethod
    def load(cls, data_dir: str | Path) -> "MMMResults":
        data_dir = Path(data_dir)
        info = json.loads((data_dir / "model_info.json").read_text(encoding="utf-8"))
        method = info.get("interpolation", "pchip")
        if method not in INTERPOLATIONS:
            raise UserValueError(
                what=f"{data_dir.name}/model_info.json gives the interpolation {method!r}.",
                why=f"model_info.json interpolation must be one of {INTERPOLATIONS}.",
                next_step=("set \"interpolation\" in model_info.json to \"pchip\" or \"linear\", "
                           "or leave it out for \"pchip\"."))
        kind = info.get("uncertainty_kind", "posterior")
        if kind not in UNCERTAINTY_KINDS:
            raise UserValueError(
                what=f"{data_dir.name}/model_info.json gives the uncertainty_kind {kind!r}.",
                why=f"model_info.json uncertainty_kind must be one of {UNCERTAINTY_KINDS}.",
                next_step=("set \"uncertainty_kind\" to \"posterior\" (Bayesian draws) or "
                           "\"model_selection\" (Robyn's spread of models), or leave it out "
                           "for \"posterior\"."))

        tables = {name: _read_csv(data_dir / f"{name}.csv", required=name == "channel_summary")
                  for name in ("channel_summary", "response_curves", "response_curve_draws",
                               "interactions", "interaction_draws", "creative_summary",
                               "creative_attributes_effects")}
        one_row_each(tables["channel_summary"], data_dir)
        geo_names = sorted({r.get("geo") or "" for r in tables["channel_summary"]} - {""})
        info.update({k: shape_texts(info[k]) for k in ("health", "notes") if k in info})
        # Exports written before calibrate.stamp added them (business E's
        # calibrated Meridian fit) carry a converted ROI prior that the
        # calibration block doesn't list: add each such channel.
        if "calibration" in info:
            from .calibrate import with_converted
            info["calibration"] = with_converted(info["calibration"],
                                                 info.get("calibration_experiments"))
        base = dict(
            model_name=info.get("model_name", "mmm"),
            # Never assumed to be revenue: money_outcome decides whether
            # spend can be taken off it.
            outcome=info.get("outcome") or "outcome",
            **outcomes.recorded(info, data_dir),
            currency=info.get("currency", ""),
            period=info.get("period", ""),
            ci_level=float(info.get("ci_level", 0.9)),
            notes=info.get("notes", {}),
            spend_range=info.get("spend_range") or {},
            period_weeks=info.get("period_weeks"),
            carryover=info.get("carryover") or {},
            health=with_fit_check(data_check.with_check(info, missing_weeks.with_check(info, regions.with_check(info)))),
            calibration_recorded="calibration" in info,
            calibration_kind=(info.get("calibration") or {}).get("kind", "roi_prior"),
            calibration_experiments=info.get("calibration_experiments") or {},
            calibration_unknown=info.get("calibration_unknown") or {},
            engine=info.get("engine") or (info.get("health") or {}).get("source", ""),
            interpolation=method,
            uncertainty_kind=kind,
            data_fingerprint=info.get("data_fingerprint"),
            fit_identity=info.get("fit_identity"),
        )
        from .derived_data import check as check_derivation, check_preprocessing
        base["data_derivation"] = check_derivation(data_dir, info.get("data_fingerprint"))
        base["data_preprocessing"] = check_preprocessing(data_dir, info.get("data_fingerprint"))
        geo_info = info.get("geos") or {}
        geos = {}
        geo_ranges = info.get("spend_range_geo") or {}
        for g in geo_names:
            gi = geo_info.get(g, {})
            geos[g] = cls._build(tables, g, {**base, "model_name": f"{base['model_name']} ({g})",
                                             "spend_range": geo_ranges.get(g, {}),
                                             "notes": {**base["notes"], "geo_view": g}},
                                 gi.get("total_outcome"), gi.get("baseline_outcome"), {})
        national = cls._build(tables, "", base, info.get("total_outcome"),
                              info.get("baseline_outcome"),
                              (info.get("calibration") or {}).get("channels", {}))
        return replace(
            national, geos=geos, data_regions=tuple(geo_ranges),
            holdout_predictions=tuple(
                {"date": r["date"], "actual": float(r["actual"]),
                 "predicted": float(r["predicted"]),
                 **{k: float(r[k]) for k in HOLDOUT_BAND if r.get(k) not in (None, "")}}
                for r in _read_csv(data_dir / "holdout_predictions.csv")),
            creatives=tuple(_creative_row(r) for r in tables["creative_summary"]),
            creative_attributes=tuple(_attribute_row(r)
                                      for r in tables["creative_attributes_effects"]))

    @classmethod
    def _build(cls, tables: dict, geo: str, base: dict, total, baseline,
               calibration: dict) -> "MMMResults":
        """One (national or geo) results object from the rows for ``geo``."""
        def rows(name):
            return [r for r in tables[name] if (r.get("geo") or "") == geo]
        method = base["interpolation"]
        where = f" for geo {geo!r}" if geo else ""

        curves: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for row in rows("response_curves"):
            curves[row["channel"]].append(
                (float(row["spend"]), float(row["incremental_outcome"]))
            )

        draw_curves: dict[str, dict[int, list[tuple[float, float]]]] = defaultdict(
            lambda: defaultdict(list)
        )
        for row in rows("response_curve_draws"):
            draw_curves[row["channel"]][int(row["draw"])].append(
                (float(row["spend"]), float(row["incremental_outcome"]))
            )

        channels: dict[str, Channel] = {}
        for row in rows("channel_summary"):
            name = row["channel"]
            mroi = row.get("mroi")
            by_draw = draw_curves.get(name, {})
            channel = Channel(
                name=name,
                spend=float(row["spend"]),
                incremental_outcome=float(row["incremental_outcome"]),
                roi=float(row["roi"]),
                mroi=float(mroi) if mroi not in (None, "") else None,
                response_curve=tuple(sorted(curves.get(name, []))),
                draws=tuple(tuple(sorted(by_draw[d])) for d in sorted(by_draw)),
                interpolation=method,
                switch_off_outcome=_opt_float(row.get("switch_off_outcome")),
                switch_off_mroi=_opt_float(row.get("switch_off_mroi")),
            )
            if channel.draws and not channel.response_curve:
                channel = _with_mean_curve(channel)
            channels[name] = channel

        n_draws = 0
        if draw_curves:
            counts = {n: len(c.draws) for n, c in channels.items()}
            if len(set(counts.values())) > 1:
                raise UserValueError(
                    what=("response_curve_draws.csv must have the same number of draws "
                          f"for every channel{where}, got {counts}."),
                    why="each draw is one version of the whole model, so every channel needs one curve per draw.",
                    next_step=("re-export the model with its export command, or fix the file so "
                               "every channel has the same draws."))
            n_draws = min(counts.values(), default=0)

        lift_draws: dict[tuple[str, str], dict[int, float]] = defaultdict(dict)
        for row in rows("interaction_draws"):
            lift_draws[(row["channel_a"], row["channel_b"])][int(row["draw"])] = float(row["lift"])
        interactions = []
        for row in rows("interactions"):
            a, b = row["channel_a"], row["channel_b"]
            for ch in (a, b):
                if ch not in channels:
                    raise UserValueError(
                        what=f"interactions.csv names unknown channel {ch!r}.",
                        why="every channel in interactions.csv needs a response curve in the same export.",
                        next_step=(f"fix the channel name in interactions.csv (known: "
                                   f"{', '.join(sorted(channels))}), or re-export the model."))
            by_draw = lift_draws.get((a, b), {})
            if by_draw and sorted(by_draw) != list(range(n_draws)):
                raise UserValueError(
                    what=(f"interaction_draws.csv has {len(by_draw)} draws for {a} x {b}{where}; "
                          f"the curves have {n_draws}."),
                    why="each synergy draw belongs to one curve draw, numbered 0 upwards, so the counts must match.",
                    next_step="re-export the model so the synergy draws and the curve draws come from the same fit.")
            interactions.append(Interaction(
                a, b, float(row["lift"]), source=row.get("source") or "input",
                lift_draws=tuple(by_draw[d] for d in sorted(by_draw))))

        for ch in calibration:
            if ch not in channels:
                raise UserValueError(
                    what=f"model_info.json calibration names unknown channel {ch!r}.",
                    why="a calibration entry must belong to a channel the model has.",
                    next_step=(f"fix the channel name under \"calibration\" in model_info.json (known: "
                               f"{', '.join(sorted(channels))}), or remove that entry."))

        media_total = sum(c.incremental_outcome for c in channels.values())
        synergy_total = sum(i.lift for i in interactions)
        total = float(total if total is not None else media_total + synergy_total)
        return cls(
            **base,
            total_outcome=total,
            baseline_outcome=float(
                baseline if baseline is not None else total - media_total - synergy_total),
            channels=channels,
            interactions=tuple(interactions),
            calibration=calibration,
        )

    # --------------------------------------------------------------- helpers

    def with_interpolation(self, method: str) -> "MMMResults":
        """The same model drawn with another interpolation ("pchip" or "linear")."""
        if method not in INTERPOLATIONS:
            raise UserValueError(
                what=f"the curve interpolation {method!r} isn't known.",
                why=f"interpolation must be one of {INTERPOLATIONS}.",
                next_step="ask again with \"pchip\" (smooth, the default) or \"linear\".")
        return replace(self, interpolation=method, channels={
            n: replace(c, interpolation=method) for n, c in self.channels.items()})

    def without_interactions(self) -> "MMMResults":
        """The same model with synergy left out: channel curves only."""
        return replace(self, interactions=(), geos={
            g: r.without_interactions() for g, r in self.geos.items()})

    def list_geos(self) -> list[str]:
        return sorted(self.geos)

    def for_geo(self, geo: str | None) -> "MMMResults":
        """The geo's own model (its curves, spend and synergy), or the
        national one when ``geo`` is None or empty."""
        if not geo:
            return self
        if not self.geos:
            raise UserValueError(
                what=f"a geo ({geo!r}) was asked for, but {self.model_name} has no geo-level results.",
                why="this model was exported with national results only.",
                next_step="ask again without a geo to get the national results.")
        try:
            return self.geos[geo]
        except KeyError:
            raise UserKeyError(
                what=f"Unknown geo {geo!r}. Known geos: {', '.join(self.list_geos())}.",
                why=f"{self.model_name} has results only for the geos it was fitted on.",
                next_step="ask again with one of those geo names, spelled as listed.") from None

    @property
    def n_draws(self) -> int:
        return min((len(c.draws) for c in self.channels.values()), default=0)

    def _channel(self, name: str) -> Channel:
        try:
            return self.channels[name]
        except KeyError:
            known = ", ".join(sorted(self.channels))
            raise UserKeyError(
                what=f"Unknown channel {name!r}. Known channels: {known}.",
                why=f"{self.model_name} has results only for the channels it was fitted on.",
                next_step="ask again with one of those channel names, spelled as listed.") from None

    @property
    def model_selection(self) -> bool:
        return self.uncertainty_kind == "model_selection"

    def _ci(self, values: list[float]) -> list[float]:
        """Credible interval over posterior draws; for model-selection
        spread (a handful of models, not a posterior) the full range."""
        if self.model_selection:
            return [min(values), max(values)]
        tail = (1 - self.ci_level) / 2
        return [quantile(values, tail), quantile(values, 1 - tail)]

    def _share(self, flags: list[bool], key: str) -> dict:
        """P(...) over posterior draws, or "k of N models" for model-selection
        spread. ``key`` is the probability field's suffix, e.g. "change_positive"."""
        k, n = sum(flags), len(flags)
        if self.model_selection:
            names = {"change_positive": "models_with_gain",
                     "net_positive": "models_with_net_gain",
                     "roi_above_1": "models_with_roi_above_1",
                     "synergy_positive": "models_with_positive_synergy"}
            return {names[key]: {"count": k, "of": n, "text": f"{k} of {n} models"}}
        return {f"probability_{key}": k / n}

    def _uncertainty(self) -> dict:
        if self.n_draws and self.model_selection:
            return {
                "uncertainty_kind": "model_selection",
                "uncertainty": f"range across {self.n_draws} Pareto-optimal models in "
                               "the selected cluster (model-selection spread, not a "
                               "posterior)",
            }
        if self.n_draws:
            return {
                "ci_level": self.ci_level,
                "uncertainty": f"{self.ci_level:.0%} credible intervals from "
                               f"{self.n_draws} posterior draws",
            }
        return {"uncertainty": "point estimates only (no posterior draws exported)"}

    def _synergy(self, inter: Interaction, spend: dict[str, float],
                 draw: int | None) -> float:
        ratio = 1.0
        for name in (inter.channel_a, inter.channel_b):
            c = self.channels[name]
            current = c.predict(c.spend, draw)
            if not current or math.isnan(current):
                return 0.0
            ratio *= c.predict(spend[name], draw) / current
        return inter.lift_at(draw) * ratio

    def _evaluate(self, spend: dict[str, float], draw: int | None = None
                  ) -> tuple[dict[str, float], dict[str, float]]:
        """Outcome per channel and per interaction for a full spend map."""
        per_channel = {n: self.channels[n].predict(spend[n], draw) for n in spend}
        per_inter = {i.name: self._synergy(i, spend, draw) for i in self.interactions}
        return per_channel, per_inter

    def _total(self, spend: dict[str, float], draw: int | None = None) -> float:
        ch, inter = self._evaluate(spend, draw)
        return sum(ch.values()) + sum(inter.values())

    def _current_spend(self) -> dict[str, float]:
        return {n: c.spend for n, c in self.channels.items()}

    # ----------------------------------------------------------------- tools

    def list_channels(self) -> list[str]:
        return sorted(self.channels)

    def synergy(self, inter: Interaction) -> dict:
        """One synergy at current spend, with its interval and P(> 0) when
        the model estimated it per draw."""
        out = {"channels": [inter.channel_a, inter.channel_b], "lift": inter.lift,
               "source": inter.source}
        if inter.lift_draws:
            out["lift_ci"] = self._ci(list(inter.lift_draws))
            out.update(self._share([v > 0 for v in inter.lift_draws], "synergy_positive"))
        if inter.source == "input":
            out["note"] = ("Supplied with the model (an experiment or another model), not "
                           "estimated by it.")
        return out

    def _synergies_of(self, name: str) -> list[Interaction]:
        return [i for i in self.interactions if name in (i.channel_a, i.channel_b)]

    def _switch_off(self, c: Channel, draw: int | None) -> tuple[float, float | None]:
        """Outcome lost if channel ``c`` were off for the whole period, and the
        return on one more unit, both as budget scenarios compute them
        (``_total``): its own effect plus every synergy it's part of, since a
        synergy falls to zero when either channel is off. With no synergy
        these are the exported incremental outcome and mROI, unchanged."""
        syn = self._synergies_of(c.name)
        if draw is None and not syn:
            return c.incremental_outcome, c.mroi
        own = c.incremental_outcome if draw is None else c.predict(c.spend, draw)
        lost = own + sum(i.lift_at(draw) for i in syn)
        if draw is None and c.switch_off_outcome is not None:
            return c.switch_off_outcome, c.switch_off_mroi
        if draw is None and not c.response_curve:
            return lost, None
        cur = self._current_spend()
        new = {**cur, c.name: c.spend * (1 + MROI_STEP)}
        marg = (self._total(new, draw) - self._total(cur, draw)) / (c.spend * MROI_STEP)
        return lost, marg

    def roi_draws(self, name: str) -> list[float]:
        """Switch-off ROI per exported draw (what ``channel_roi``'s interval
        is taken from); empty without draws or spend."""
        c = self._channel(name)
        if not (self.n_draws and c.spend > 0):
            return []
        return [self._switch_off(c, d)[0] / c.spend for d in range(self.n_draws)]

    def middle_curve(self, name: str, spend: list[float]) -> list[float]:
        """The channel's response curve at each spend level: the median of
        the draws' curves, or the exported curve for a model without draws."""
        c = self._channel(name)
        if not self.n_draws:
            return [c.predict(s) for s in spend]
        return [quantile([c.predict(s, d) for d in range(self.n_draws)], 0.5) for s in spend]

    def channel_roi(self, name: str) -> dict:
        """ROI by one definition for every engine: switch-off (see ROI_DEFINITION).
        A model with synergies also gets ``own_effect``: the channel's own
        curve alone, synergy excluded (hb's own-effect ROI)."""
        c = self._channel(name)
        syn = self._synergies_of(c.name)
        lost, mroi = self._switch_off(c, None)
        out = {
            "channel": c.name,
            "spend": c.spend,
            "incremental_outcome": lost,
            # No synergy: the exported ROI is already switch-off ROI, kept exactly.
            "roi": (lost / c.spend if c.spend else float("nan")) if syn else c.roi,
            "mroi": mroi if syn else c.mroi,
            "roi_definition": ROI_DEFINITION_KEY,
            "currency": self.currency,
            "period": self.period,
        }
        own = {"incremental_outcome": c.incremental_outcome, "roi": c.roi, "mroi": c.mroi}
        if self.n_draws and c.spend > 0:
            draws = range(self.n_draws)
            pairs = [self._switch_off(c, d) for d in draws]
            inc = [v for v, _ in pairs]
            out["incremental_outcome_ci"] = self._ci(inc)
            out["roi_ci"] = self._ci([v / c.spend for v in inc])
            out["mroi_ci"] = self._ci([m for _, m in pairs])
            # The middle of the draws beside the point (roi, mroi): what the
            # report and the dashboard show (0.12.4).
            out["roi_median"] = quantile([v / c.spend for v in inc], 0.5)
            out["mroi_median"] = quantile([m for _, m in pairs], 0.5)
            out.update(self._share([v > c.spend for v in inc], "roi_above_1"))
            if syn:
                own_inc = [c.predict(c.spend, d) for d in draws]
                bump = c.spend * (1 + MROI_STEP)
                own["incremental_outcome_ci"] = self._ci(own_inc)
                own["roi_ci"] = self._ci([v / c.spend for v in own_inc])
                own["mroi_ci"] = self._ci(
                    [(c.predict(bump, d) - c.predict(c.spend, d)) / (c.spend * MROI_STEP)
                     for d in draws])
        if syn:
            out["own_effect"] = {"label": OWN_EFFECT_LABEL, **own}
        out.update(self._uncertainty())
        if self.calibration_recorded or self.calibration_unknown:
            out["calibration"] = self._calibration_for(c.name)
        warnings = self.health.get("channel_warnings", {}).get(c.name)
        if warnings:
            out["model_warnings"] = list(warnings)
        shape = self.curve_shape(c.name)
        if shape:
            out["curve_shape"] = shape
        ident = (self.notes.get("curve_shape") or {}).get(c.name)
        if isinstance(ident, dict) and ident.get("note"):
            out["curve_shape_identification"] = ident
        geo_diff = self.notes.get("geo_differences") or {}
        gd = (geo_diff.get("channels") or {}).get(c.name)
        if self.notes.get("geo_view") and gd and gd.get("status"):
            g = self.notes["geo_view"]
            lo, hi = gd["geo_sd_interval"]
            out["regional_note"] = {
                "none": (f"No meaningful regional differences on {c.name} (spread {lo:.2f} to "
                         f"{hi:.2f}, all below {geo_diff.get('threshold', 0.05):.2f}): "
                         f"{g}'s figure is essentially the national one."),
                "indistinguishable": (
                    f"Regional differences on {c.name} may exist but can't be distinguished "
                    f"from this data (spread {lo:.2f} to {hi:.2f}): {g}'s figure is pooled "
                    "toward the national one."),
                "differ": (f"Regions differ on {c.name} (spread {lo:.2f} to {hi:.2f}); "
                           f"{g}'s effect relative to the channel's: "
                           + (lambda r: f"{r['relative_effect']:.2f} ({r['interval'][0]:.2f} "
                              f"to {r['interval'][1]:.2f})." if r else "not exported.")(
                               (gd.get("by_geo") or {}).get(g))),
            }[gd["status"]]
        syn = [i for i in self.interactions if c.name in (i.channel_a, i.channel_b)]
        if syn:
            out["synergies"] = [
                {"with": i.channel_b if i.channel_a == c.name else i.channel_a,
                 **self.synergy(i)} for i in syn]
            out["synergy_note"] = (
                "ROI above is switch-off ROI: it includes the whole of each synergy the "
                "channel is part of, since switching either channel off loses it, so the two "
                "channels' switch-off outcomes overlap by the synergy and don't add up to the "
                "total. own_effect is the channel's own curve alone; contribution shares "
                "count each synergy once, for the pair.")
        return out

    def curve_shape(self, name: str) -> dict | None:
        """None when the channel's curve is concave (each extra unit of spend
        returns no more than the one before). Otherwise a flag saying where
        returns rise, plus how many draws aren't concave."""
        c = self._channel(name)
        where = curve_shape(c.response_curve) if c.response_curve else None
        bent = sum(curve_shape(d) is not None for d in c.draws[: self.n_draws])
        if where is None and not bent:
            return None
        out: dict = {"concave": where is None}
        if where:
            lo, hi = where["rising_from"], where["rising_to"]
            out["rising_between"] = [lo, hi]
            out["note"] = (f"{c.name}'s curve is not concave: the return on extra spend "
                           f"rises between {lo:,.0f} and {hi:,.0f} (an S-shaped curve), "
                           "so marginal ROI does not fall steadily with spend there.")
        if bent:
            out["draws_not_concave"] = bent
            noun = "models" if self.model_selection else "posterior draws"
            out.setdefault("note", f"{c.name}'s estimated curve is concave, but")
            out["note"] += (f" {bent} of {self.n_draws} {noun} give a curve that "
                            "is not concave.")
        return out

    def _calibration_for(self, name: str) -> dict:
        tests = self.calibration.get(name)
        if not tests and self.calibration_unknown:
            return {"calibrated": None,
                    "note": f"Calibration unknown: {self.calibration_unknown.get('reason')}"}
        if not tests:
            return {"calibrated": False,
                    "note": "Not calibrated: this channel's ROI comes from the model alone."}
        tests = tests if isinstance(tests, list) else [tests]
        parts = []
        for t in tests:
            if "converted_prior" in t:     # Meridian's converted route
                q = (t["converted_prior"] or {}).get("q05_q50_q95") or []
                p = f"experiment {t.get('experiment')}"
                if len(q) == 3:
                    low, median, high = map(self.per_unit, q)
                    p += f", converted into an ROI prior with median {median} (90% {low} to {high})"
                parts.append(p)
                continue
            if "in_model" in t:            # hb's and PyMC-Marketing's in-model test
                im = t["in_model"] or {}
                p = (f"experiment {t.get('experiment')}, simulated inside the model over its "
                     f"{im.get('measured_weeks')} measured weeks: measured lift "
                     f"{signed_int(im.get('measured_lift', float('nan')))}")
                pl = im.get("predicted_lift") or {}
                if pl.get("ci"):
                    p += (f", the fit predicts {signed_int(pl['median'])} "
                          f"(90% {signed_int(pl['ci'][0])} to {signed_int(pl['ci'][1])})")
                parts.append(p)
                continue
            p = f"lift test ROI {self.per_unit(t['experiment_roi'])}"
            if t.get("standard_error") is not None:
                p += f" (SE {self.per_unit(t['standard_error'])})"
            if t.get("start_date") and t.get("end_date"):
                p += f", {t['start_date']} to {t['end_date']}"
            parts.append(p)
        one = len(tests) == 1
        # A channel's entries are all converted or all the engine's own
        # (calibrate.with_converted adds only channels the engine didn't list).
        if all("converted_prior" in t for t in tests):
            how = (" The model's ROI prior for this channel was built from "
                   + ("this test" if one else "these tests")
                   + ", scaled by the uncalibrated fit's own prediction of the same "
                   "experiment. It is a sensitivity: a prior moves the answer only "
                   "as far as the data allow.")
        elif all("in_model" in t for t in tests):
            how = (" The model was fitted with " + ("this test" if one else "these tests")
                   + " simulated inside it (the regions, weeks and spend change, through its "
                   "carryover and curve), as an extra observation of the measured lift.")
        elif self.calibration_kind == "likelihood":
            how = (" The model was fitted with " + ("this test" if one else "these tests")
                   + " as extra observations, which pull its response curve toward "
                   + ("the test's" if one else "the tests'") + " result.")
        elif self.calibration_kind == "objective":
            how = (" Robyn used " + ("this test" if one else "these tests")
                   + " as a third objective when choosing among its models: models whose "
                   "effect in the test window is far from the measured lift ranked lower. "
                   "It doesn't constrain the curve directly.")
            lifts = [t["model_lift"] for t in tests if t.get("model_lift") is not None]
            if lifts:
                how += (" The selected model's effect in the test window: "
                        + ", ".join(f"{v:,.0f}" for v in lifts) + " vs measured "
                        + ", ".join(f"{t['robyn']['liftAbs']:,.0f}" for t in tests
                                    if t.get("model_lift") is not None and t.get("robyn"))
                        + ".")
        else:
            how = (" The model's ROI prior for this channel was built from "
                   + ("this test." if one else "these tests."))
        return {
            "calibrated": True,
            "experiments": tests,
            "note": "Calibrated with experiment: " + "; ".join(parts) + "." + how,
        }

    def judged_health(self) -> dict:
        """The export's health block with its one status and a check for each
        reason (``health_rules.judged``): what the report, the dashboard, the
        grades and the tools all read."""
        return judged(self.health, self.engine)

    def health_status(self) -> str:
        """PASS, REVIEW, FAIL, or UNKNOWN when there is nothing to judge."""
        return self.judged_health()["status"]

    def model_health(self) -> dict:
        """Fit diagnostics with a plain-English verdict and warnings."""
        if not self.health:
            return {
                "verdict": "Unknown",
                "explanation": "No diagnostics were exported with this model, so "
                               "its fit can't be checked. Re-export with "
                               "rapid-mmm-export to include them.",
                "warnings": [],
            }

        h = self.judged_health()
        status, checks = h["status"], h.get("checks") or []
        if status == UNKNOWN:
            # Diagnostics with nothing to judge (v0.12): unknown, never healthy.
            return {"verdict": VERDICTS[UNKNOWN],
                    "explanation": "The exported diagnostics have no status and no checks, so "
                                   "this model's fit can't be judged. Re-export it.",
                    "warnings": []}
        # Our own short warnings about the fit figures, said in place of the
        # check that covers the same ground, so its message isn't repeated.
        figures = [msg for _, msg in fit_findings(h)]
        if figures and (gap := missing_fit(h)):
            figures.append(gap["message"])
        rhat = h.get("max_r_hat")

        fit = h.get("fit") or {}
        level = "national" if "national" in fit else next(iter(fit), None)
        test = (fit.get(level) or {}).get("test") if level else None
        if h.get("masked_geo_weeks") and not h.get("holdout_window"):
            # Masked region-weeks (exclude_geo_weeks) are left out of the
            # likelihood through the engine's holdout; they are not a test set.
            # Fit is judged on the fitted weeks only (Meridian's Train split).
            fit = masked_fit(fit)
            test = None
        said: dict[str, list[str]] = {"FAIL": [], "REVIEW": []}
        for chk in checks:
            st = chk["status"]
            if st == "PASS":
                continue
            name = chk.get("name", "Check")
            if name == GOODNESS and figures:
                said[st] += figures
                continue
            text = chk.get("message") or st.lower()
            # A "not assessed" message already starts with the check's name.
            said[st].append(text if text.startswith(name) else f"{name}: {text}")

        out = {
            "verdict": VERDICTS[status],
            "explanation": EXPLANATIONS[status],
            "warnings": said["FAIL"] + said["REVIEW"],
            "status": status,
            "status_summary": h.get("summary"),
            "health_score": h.get("health_score"),
            "max_r_hat": rhat,
            "max_r_hat_parameter": h.get("max_r_hat_parameter"),
            "fit": fit,
            "holdout": bool(test),
            "holdout_window": h.get("holdout_window"),
            **({"holdout_clean": False, "holdout_caveat": h["holdout_leak"]}
               if h.get("holdout_leak") else {}),
            **({"kpi_scaling_train_only": True} if h.get("kpi_scaling_train_only") is True else {}),
            "channel_warnings": h.get("channel_warnings", {}),
            "calibrated_channels": sorted(self.calibration),
            **({"calibration_unknown": self.calibration_unknown["reason"]}
               if self.calibration_unknown else {}),
            "checks": checks,
            "convergence_standard": CONVERGENCE_STANDARD,
        }
        if self.engine or h.get("source"):
            out["source"] = self.engine or h["source"]
        if h.get("notes"):
            out["notes"] = h["notes"]
        return out

    def channel_contribution(self, name: str | None = None) -> dict:
        """Each channel's incremental outcome as a share of total outcome.

        With ``name`` returns one channel; otherwise all channels, the
        interaction terms and baseline.
        """
        def share(v: float) -> float | None:
            return v / self.total_outcome if self.total_outcome else None

        def row(c: Channel) -> dict:
            r = {
                "channel": c.name,
                "incremental_outcome": c.incremental_outcome,
                "share_of_total": share(c.incremental_outcome),
            }
            if self.n_draws:
                ci = self._ci([c.predict(c.spend, d) for d in range(self.n_draws)])
                r["incremental_outcome_ci"] = ci
                r["share_of_total_ci"] = [share(v) for v in ci]
            return r

        if name is not None:
            return {**row(self._channel(name)), "outcome": self.outcome,
                    "period": self.period, **self._uncertainty()}
        return {
            "outcome": self.outcome,
            "period": self.period,
            "total_outcome": self.total_outcome,
            "baseline_outcome": self.baseline_outcome,
            "baseline_share": share(self.baseline_outcome),
            "channels": [row(self.channels[n]) for n in self.list_channels()],
            "interactions": [
                {"channels": [i.channel_a, i.channel_b],
                 "incremental_outcome": i.lift,
                 "share_of_total": share(i.lift),
                 **({"incremental_outcome_ci": self._ci(list(i.lift_draws))}
                    if i.lift_draws else {})}
                for i in self.interactions
            ],
            **self._uncertainty(),
        }

    def summary(self) -> dict:
        total_spend = sum(c.spend for c in self.channels.values())
        media_inc = sum(c.incremental_outcome for c in self.channels.values())
        synergy = sum(i.lift for i in self.interactions)
        total_inc = media_inc + synergy
        out = {
            "model_name": self.model_name,
            **({"engine": self.engine} if self.engine else {}),
            "outcome": self.outcome,
            "currency": self.currency,
            "period": self.period,
            "total_outcome": self.total_outcome,
            "total_spend": total_spend,
            "total_incremental_outcome": total_inc,
            "interaction_outcome": synergy,
            "total_roi": total_inc / total_spend if total_spend else None,
            "channels": [self.channel_roi(n) for n in self.list_channels()],
            "interactions": [self.synergy(i) for i in self.interactions],
        }
        if self.geos:
            out["geos"] = self.list_geos()
        if self.creatives:
            out["creatives"] = len(self.creatives)
        if self.n_draws and total_spend:
            cur = self._current_spend()
            totals = [self._total(cur, d) for d in range(self.n_draws)]
            out["total_incremental_outcome_ci"] = self._ci(totals)
            out["total_roi_ci"] = [v / total_spend for v in self._ci(totals)]
        if self.notes:
            out["notes"] = self.notes
        if self.health:
            out["model_health"] = self.model_health()["verdict"]
        if self.calibration_recorded:
            out["calibrated_channels"] = sorted(self.calibration)
        if self.calibration_unknown:
            out["calibration_unknown"] = self.calibration_unknown["reason"]
        out.update(self._uncertainty())
        return out

    def run_scenario(self, budget: dict[str, float]) -> dict:
        """Predict incremental outcome for a spend allocation.

        Channels missing from ``budget`` keep their current spend.
        """
        for name, value in budget.items():
            self._channel(name)  # validate names up front
            if not math.isfinite(value):
                raise UserValueError(
                    what=f"spend for {name} must be a number, got {value}.",
                    why="a budget is an amount of money for each channel.",
                    next_step=f"give {name} an amount, or leave it out to keep its current spend.")
            if value < 0:
                raise UserValueError(
                    what=f"spend for {name} must be >= 0, got {value}.",
                    why="a channel's spend can't be negative.",
                    next_step=f"give {name} a spend of 0 or more (0 switches it off).")
        current = self._current_spend()
        scenario = {n: float(budget.get(n, s)) for n, s in current.items()}

        cur_ch, cur_int = self._evaluate(current)
        new_ch, new_int = self._evaluate(scenario)

        draws = range(self.n_draws)
        d_cur = [self._evaluate(current, d) for d in draws]
        d_new = [self._evaluate(scenario, d) for d in draws]

        rows = []
        for name in self.list_channels():
            r = {
                "channel": name,
                "current_spend": current[name],
                "scenario_spend": scenario[name],
                "current_incremental_outcome": cur_ch[name],
                "scenario_incremental_outcome": new_ch[name],
                "change": new_ch[name] - cur_ch[name],
            }
            if scenario[name] > self.channels[name].max_curve_spend:
                r["warning"] = ("spend is beyond the model's curve; treated as "
                                "fully saturated")
            ext = self._extrapolation(name, current[name], scenario[name])
            if ext:
                r["extrapolation"] = ext
            shp = self._shape_caution(name, current[name], scenario[name])
            if shp:
                r["curve_shape"] = shp
            if self.n_draws:
                r["change_ci"] = self._ci(
                    [n[0][name] - c[0][name] for c, n in zip(d_cur, d_new)])
            rows.append(r)

        inter_rows = []
        for i in self.interactions:
            r = {
                "channels": [i.channel_a, i.channel_b],
                "current_outcome": cur_int[i.name],
                "scenario_outcome": new_int[i.name],
                "change": new_int[i.name] - cur_int[i.name],
            }
            if self.n_draws:
                r["change_ci"] = self._ci(
                    [n[1][i.name] - c[1][i.name] for c, n in zip(d_cur, d_new)])
            inter_rows.append(r)

        cur_spend = sum(current.values())
        new_spend = sum(scenario.values())
        cur_out = sum(cur_ch.values()) + sum(cur_int.values())
        new_out = sum(new_ch.values()) + sum(new_int.values())
        out = {
            "currency": self.currency,
            "total_current_spend": cur_spend,
            "total_scenario_spend": new_spend,
            "total_current_incremental_outcome": cur_out,
            "total_scenario_incremental_outcome": new_out,
            "total_change": _change((cur_ch, cur_int), (new_ch, new_int)),
            "scenario_roi": new_out / new_spend if new_spend else None,
            "channels": rows,
        }
        if inter_rows:
            out["interactions"] = inter_rows
        changes = [_change(c, n) for c, n in zip(d_cur, d_new)]
        if self.n_draws:
            out["total_change_ci"] = self._ci(changes)
            out.update(self._share([v > 0 for v in changes], "change_positive"))
        extra = out["spend_change"] = _spend_change(current, scenario)
        if self.money_outcome:
            out["net_change"] = out["total_change"] - extra
            if self.n_draws:
                net = [v - extra for v in changes]
                out["net_change_ci"] = self._ci(net)
                out.update(self._share([v > 0 for v in net], "net_positive"))
        if extra:
            out["net_note"] = self._net_note(extra)
        out.update(self._uncertainty())
        out["note"] = ("Interpolated from exported response curves; spend beyond "
                       "the last curve point is treated as fully saturated.")
        ext = [r["channel"] for r in rows if "extrapolation" in r]
        if ext:
            out["extrapolation_note"] = (
                f"{', '.join(ext)}: the scenario implies an average on-air week outside the "
                "weekly spend observed in the training weeks, so the predicted change rests "
                "on the model's prior for the curve's shape rather than on data.")
        shp = [r for r in rows if "curve_shape" in r]
        if shp:
            out["curve_shape_note"] = " ".join(
                f"{r['channel']}: {r['curve_shape']['message']}" for r in shp)
        return out

    @property
    def money_outcome(self) -> bool:
        """Whether the outcome is money, so spend can be taken off it. Only
        "revenue" says so: "sales" or a KPI can be a count. It doesn't in an
        export that calls orders revenue without anyone having chosen that
        (``outcomes.says_count``, issue 152)."""
        return self.outcome.strip().lower() == "revenue" and not outcomes.says_count(self)

    @property
    def outcome_label(self) -> str:
        """The outcome as models are compared by it (``outcomes.label_of``)."""
        return outcomes.label_of(self)

    @property
    def outcome_name(self) -> str:
        """The outcome in a sentence: its label, or its column's name when
        the export calls a count revenue."""
        return self.outcome_column if outcomes.says_count(self) == "column" else self.outcome

    def per_unit(self, v: float) -> str:
        """A return per unit of spend, in a sentence: a count's needs three digits."""
        return three_digits(v) if outcomes.says_count(self) else f"{v:.2f}"

    def _net_note(self, extra: float) -> str:
        """What a change in total spend means for the figures beside it."""
        amount = f"{abs(extra):,.0f} {self.currency}".strip()
        more = "more" if extra > 0 else "less"
        said = f"This budget spends {amount} {more} than now. "
        if not self.money_outcome:
            why = (f"The model was exported as revenue, but its outcome column, {self.outcome_column}, {outcomes.LOOKS}"
                   if outcomes.says_count(self) == "column" else
                   f"The model's outcome is \"{self.outcome}\", which isn't recorded as revenue")
            return said + (f"{why}, so the spend can't be taken off it: total_change is the change in "
                           f"{self.outcome_name} before counting the spend.")
        key = "models_with_net_gain" if self.model_selection else "probability_net_positive"
        if extra > 0:
            said += ("total_change is the extra revenue before that spend is taken off; net_change is "
                     "what is left after it, so a negative net_change loses money even when revenue rises.")
        else:
            said += "net_change adds the spend saved to the change in revenue."
        if self.n_draws:
            said += f" Judge the budget by net_change and {key}."
        return said + " Neither figure takes off what the products sold cost to make or deliver."

    # A move this large (either way) counts as "large" for a channel whose
    # shape is only weakly identified (contraction signal alone).
    LARGE_MOVE = 0.2

    def _shape_caution(self, name: str, current: float, scenario: float) -> dict | None:
        """The model's own curve-shape signals (hb's notes.curve_shape) for a
        scenario that moves the channel. Too few spend levels: any move away
        from current spend. Weak contraction only: moves over LARGE_MOVE."""
        info = (self.notes.get("curve_shape") or {}).get(name)
        if not isinstance(info, dict) or current <= 0:
            return None
        move = scenario / current - 1
        if abs(move) <= 1e-9:
            return None
        if info.get("spend_levels_ok") is False:
            return {"signal": "spend_levels", "status": info.get("status"),
                    "message": ("the model can't identify this channel's curve shape from "
                                "the data (too few spend levels): don't trust predictions at "
                                "other spend levels; a scale-up test would help.")}
        if info.get("contraction_ok") is False and abs(move) > self.LARGE_MOVE:
            return {"signal": "contraction", "status": info.get("status"),
                    "message": ("the curve shape is only weakly identified: a move this large "
                                "relies partly on the model's assumptions. This check doesn't "
                                "cover the return itself; see its grade.")}
        return None

    def _extrapolation(self, name: str, current: float, scenario: float) -> dict | None:
        """Whether a scenario's spend for a channel implies an average on-air
        week outside the weekly spend observed in the training weeks (this
        model's own range: national, or the geo's for a geo model). Budget
        scenarios scale every week of the period by scenario / current, so the
        implied average on-air week is that ratio times the observed mean."""
        return extrapolation_flag(self.spend_range.get(name), current, scenario)

    def optimize_budget(
        self,
        total_budget: float | None = None,
        min_spend: dict[str, float] | None = None,
        max_spend: dict[str, float] | None = None,
        max_change_pct: float | str | None = None,
        step: float | None = None,
        objective: str = "mean",
        min_prob_gain: float | None = None,
        channel_limits: Mapping | None = None,
    ) -> dict:
        """Find the spend split that maximises predicted incremental outcome.

        - ``total_budget``: amount to allocate; defaults to current total spend.
        - ``min_spend`` / ``max_spend``: per-channel bounds.
        - ``max_change_pct``: limit each channel to +/- this much of its
          share of the requested budget at today's mix (the total budget
          times its share of today's spend, Meridian's fixed-budget rule):
          30 or 0.3 both mean +/-30% (below 1 a share, a whole number of 2 or
          more a percentage; 1 and decimals above 1 are refused as
          ambiguous). At today's budget that is +/-30% of current spend; any
          total budget stays reachable, and the limit sets how far the mix
          shifts. One departure from Meridian: the floor is 0.7 x the
          smaller of that share and today's spend, so part of a bigger
          budget can still be held back for min_prob_gain. Left out, it is
          each channel's limit in ``channel_limits`` when given (from its
          grade: ``grade_limits.read``; a channel missing there keeps
          DEFAULT_MAX_CHANGE_PCT), else DEFAULT_MAX_CHANGE_PCT (+/-30%,
          Meridian's default) for every channel; "none"
          removes the limit. ``optimizer.max_change`` states
          the limit used, whether it was the default, and the channels held
          at it (``at_limit``); ``optimizer.limit_note`` says it in plain
          words. When an explicit limit with min_spend, max_spend or the
          curves' ends can't reach the budget, the answer is the closest plan
          inside them, with ``budget_reachable`` false and a warning.
        - ``objective``: "mean" maximises the outcome on the point-estimate
          curves (the default). "p10" maximises the 10th percentile of total
          outcome across the draws: a cautious plan that protects the bad case.
        - ``min_prob_gain``: only accept plans that beat current spend in at
          least this share of draws (e.g. 0.8), and maximise the objective
          among those. When total spend changes, the gain is what is left
          after it (``net_change``), and part of a bigger budget stays
          unspent when spending it all would miss the floor. When no plan
          found reaches the floor, it is dropped: the answer is the plan with
          the best average gain after the extra spend, with
          ``min_prob_gain_reached`` false and ``highest_probability_found``.
          ``net_warning`` says when the plan is under the floor or within
          5 points of it. For an outcome that isn't revenue the gain is in
          the outcome alone.

        Spend is never pushed past a channel's last curve point, because the
        model has no evidence there. "mean" without a floor uses greedy
        marginal allocation and pairwise rebalancing on the point curves. With
        "p10" or a floor, the search runs on the draws: it starts from the
        better of that plan and current spend (scaled down when it is over
        the budget) and moves money between pairs
        of channels, with a step that shrinks from 1/50 to 1/1000 of the
        budget. Every plan is scored on every draw.
        """
        if objective not in OBJECTIVES:
            raise UserValueError(
                what=f"the optimisation objective {objective!r} isn't known.",
                why=f"objective must be one of {OBJECTIVES}.",
                next_step=("use \"mean\" for the plan with the highest expected outcome, or "
                           "\"p10\" for a cautious plan that protects the bad case."))
        if min_prob_gain is not None and not 0 < min_prob_gain < 1:
            raise UserValueError(
                what=f"min_prob_gain must be between 0 and 1, got {min_prob_gain}.",
                why="it is the share of draws in which the plan must beat current spend.",
                next_step="give a share strictly between 0 and 1, e.g. 0.8 for 80% of draws, or leave it out.")
        draw_based = objective != "mean" or min_prob_gain is not None
        if draw_based and not self.n_draws:
            raise UserValueError(
                what=(f"objective {objective!r} and min_prob_gain need draws "
                      "(response_curve_draws.csv); this model has none."),
                why="a cautious plan or a probability floor is judged across the model's draws.",
                next_step=("use objective \"mean\" with no min_prob_gain for this model, or use a "
                           "model exported with response_curve_draws.csv."))
        min_spend = min_spend or {}
        max_spend = max_spend or {}
        for name in [*min_spend, *max_spend]:
            self._channel(name)
        names = self.list_channels()
        for n in names:
            if not self.channels[n].response_curve:
                raise UserValueError(
                    what=f"channel {n} has no response curve to optimise on.",
                    why="the optimiser moves money along each channel's curve, and this export has none for it.",
                    next_step=(f"add {n}'s rows to response_curves.csv by re-exporting the model, "
                               "or plan with a model that has a curve for every channel."))
        current = self._current_spend()
        total = float(sum(current.values()) if total_budget is None else total_budget)
        if total < 0 or not math.isfinite(total):
            raise UserValueError(
                what=f"total_budget must be an amount of 0 or more, got {total:,.0f}.",
                why="a budget can't be negative.",
                next_step="give a total budget of 0 or more, or leave it out to keep current total spend.")
        by_default = max_change_pct is None
        limit = change_limit(DEFAULT_MAX_CHANGE_PCT if by_default else max_change_pct)
        max_change_pct = limit["share"] if limit else None
        # Each channel's share: one for all, or with no max_change_pct each
        # channel's grade limit (decision 2026-12-21); a channel with no
        # grade keeps the flat default.
        by_channel = None
        if by_default and channel_limits is not None:
            from .grade_limits import agreement_label
            given = channel_limits.get("by_channel") or {}
            by_channel = {n: dict(given[n]) if n in given
                          else {"grade": None, "limit_pct": DEFAULT_MAX_CHANGE_PCT} for n in names}
            shares = {n: by_channel[n]["limit_pct"] / 100 for n in names}
            common = set(shares.values())
            limit = {"given": None, "share": common.pop() if len(common) == 1 else None,
                     "read_as": (f"grades on file {'unconfirmed' if channel_limits.get('grades_unconfirmed') else 'for other models'}: "
                                 f"each channel may move up to "
                                 f"+/-{DEFAULT_MAX_CHANGE_PCT}% from its share of the budget."
                                 if channel_limits.get("grades_mismatch") else
                                 f"no grades file: each channel may move up to +/-{DEFAULT_MAX_CHANGE_PCT}% from "
                                 "its share of the budget." if channel_limits.get("grades_file") is None else
                                 "each channel's grade sets its limit: "
                                 + ", ".join(f"{n} {v['grade'] or 'not graded'} +/-{v['limit_pct']:g}%"
                                             for n, v in by_channel.items()) + ".")}
        else:
            shares = {n: max_change_pct for n in names}

        # What the limit is measured against, as in Meridian's fixed-budget
        # optimisation: the requested budget times the channel's share of
        # today's spend. Any total budget stays reachable; the limit sets how
        # far the mix can shift.
        now_total = sum(current.values())
        ref = {n: (total * current[n] / now_total if now_total > 0 else total / len(names)) for n in names}
        if sum(float(min_spend.get(n, 0.0)) for n in names) > total + 1e-6:
            # min_spend alone is over the budget: say that, before any limit's
            # per-channel conflict it also causes.
            raise UserValueError(
                what=(f"minimum spend across channels ({sum(min_spend.values()):,.0f}) exceeds "
                      f"total_budget ({total:,.0f})."),
                why="every channel's min_spend must fit inside the budget.",
                next_step="raise total_budget or lower some channels' min_spend.")
        lo, hi, free_lo, free_hi = {}, {}, {}, {}      # free_*: the bounds without the change limit
        for n in names:
            c = self.channels[n]
            low = float(min_spend.get(n, 0.0))
            free_lo[n] = low
            high = c.max_curve_spend
            if n in max_spend:
                high = min(high, float(max_spend[n]))
            free_hi[n] = high
            if shares[n] is not None:
                # The floor is measured against the smaller of the channel's
                # share of the budget and today's spend: the one departure
                # from Meridian (whose fixed budget is spent in full), so a
                # bigger budget can still be held back for min_prob_gain and
                # the default never forces a plan that loses money after
                # spend. It never goes past the curve's end or max_spend.
                low = max(low, min(min(ref[n], c.spend) * (1 - shares[n]), high))
                high = min(high, ref[n] * (1 + shares[n]))
            if low > high + 1e-9:
                which = "its grade's limit" if by_channel else "max_change_pct"
                raise UserValueError(
                    what=f"constraints for {n} are infeasible: min {low:,.0f} > max {high:,.0f}.",
                    why=(f"{n}'s lowest allowed spend (from min_spend and {which}) is above its "
                         f"highest (from max_spend, {which} and the end of its response curve)."),
                    next_step=f"lower {n}'s min_spend, raise its max_spend, or loosen max_change_pct.")
            lo[n], hi[n] = low, max(low, high)
        requested = total
        limit_text = None
        # Measured against the requested budget, the limit alone always
        # reaches it; with min_spend, max_spend or a curve's end it may not.
        # Only an explicit limit is warned about here: the default's
        # shortfalls are the bounds' doing, as the warnings below say.
        if max_change_pct is not None and not by_default:
            pct = f"{max_change_pct * 100:g}%"
            if sum(lo.values()) > total + 1e-6 and sum(free_lo.values()) <= total + 1e-6:
                # The limit's floors with min_spend overshoot the budget: the
                # closest plan keeps every channel at its floor, and says so.
                total = sum(lo.values())
                limit_text = (f"A total budget of {requested:,.0f} {self.currency} can't be reached with "
                              f"max_change_pct {limit['given']:g} (each channel within {pct} of its share of "
                              f"the budget): the least the channels can take is {total:,.0f}. This is the "
                              f"closest plan, at {total:,.0f}; give a larger max_change_pct, or \"none\".")
            elif sum(hi.values()) < total - max(total / 2000, 1e-6) < sum(free_hi.values()):
                limit_text = (f"A total budget of {requested:,.0f} {self.currency} can't be reached with "
                              f"max_change_pct {limit['given']:g} (each channel within {pct} of its share of "
                              f"the budget) and the channels' other bounds: the most they can take is "
                              f"{sum(hi.values()):,.0f}, so the rest is left unallocated. This is the "
                              "closest plan; give a larger max_change_pct, or \"none\".")
        if sum(lo.values()) > total + 1e-6:
            raise UserValueError(
                what=(f"minimum spend across channels ({sum(lo.values()):,.0f}) exceeds "
                      f"total_budget ({total:,.0f})."),
                why="every channel's minimum (from min_spend and max_change_pct) must fit inside the budget.",
                next_step="raise total_budget, lower some channels' min_spend, or loosen max_change_pct.")

        # A share of the budget, whatever unit spend is kept in: a floor of 1
        # was the whole budget for spend kept in millions.
        step = float(step) if step else (total / 2000 or 1.0)
        plan = self._mean_plan(names, lo, hi, total, step)
        search = {"method": "greedy marginal allocation + pairwise rebalancing on "
                            "point-estimate curves"}
        # Adding money step by step can miss a channel whose curve starts
        # slowly (Robyn's S-curves). When today's split, sized to this
        # budget, beats the plan, the search starts from that split.
        split = self._todays_split(names, lo, hi, total)
        if self._total(split) > self._total(plan) + 1e-9:
            plan = self._mean_plan(names, lo, hi, total, step, start=split)
            search["method"] += ", from today's split"
        unspent = 0.0
        if draw_based:
            plan, unspent, search = self._draw_search(plan, names, lo, hi, total, objective,
                                                      min_prob_gain)

        # To the cent; finer when the data's unit is large (spend in millions).
        digits = 2 if total >= 1000 else 8
        plan = {n: round(v, digits) for n, v in plan.items()}
        over = sum(plan.values()) - total
        if over > (1e-6 if digits == 2 else 1e-9):        # rounding up must not overspend the budget
            for n in sorted(names, key=lambda n: lo[n] - plan[n]):
                cut = min(over, max(plan[n] - lo[n], 0.0))
                if cut > 0:              # down to a whole cent
                    plan[n] = math.floor(round((plan[n] - cut) * 10**digits, 3)) / 10**digits
                over -= cut
                if over <= 0:
                    break
        result = self.run_scenario(plan)
        unallocated = round(max(total - sum(plan.values()), 0.0), digits)
        scores = self._plan_scores(plan)
        extra = result["spend_change"]
        if extra and self.money_outcome and self.n_draws:
            # share_with_gain is before the change in spend; this is after it.
            scores["share_with_net_gain"] = (
                result["models_with_net_gain"]["count"] / self.n_draws if self.model_selection
                else result["probability_net_positive"])
        result["optimizer"] = {
            "objective": objective,
            "min_prob_gain": min_prob_gain,
            "objective_value": (scores["p10_total_outcome"] if objective == "p10"
                                else result["total_scenario_incremental_outcome"]),
            "scores": scores,
            "total_budget": requested,
            "budget_reachable": limit_text is None,
            "allocated": round(sum(plan.values()), digits),
            "unallocated": unallocated,
            "bounds": {n: [round(lo[n], 2), round(hi[n], 2)] for n in names},
            # The limit actually used, so a misread value can't pass unseen.
            "max_change": {**(limit or {"given": max_change_pct, "share": None,
                                        "read_as": "no limit: each channel may move anywhere on its curve."}),
                           "default": by_default,
                           "measured_against": ("the requested budget times each channel's share of "
                                                "today's spend"),
                           **({"by_channel": by_channel, "limits": dict(channel_limits["limits"]),
                               "limits_from": channel_limits["limits_from"],
                               "grades_file": channel_limits["grades_file"],
                               **agreement_label(channel_limits, by_channel),
                               **({"grades_mismatch": channel_limits["grades_mismatch"]}
                                  if channel_limits.get("grades_mismatch") else {}),
                               **({"grades_unconfirmed": True}
                                  if channel_limits.get("grades_unconfirmed") else {})}
                              if by_channel is not None else {}),
                           "at_limit": self._at_limit(plan, names, shares, ref, free_lo, free_hi,
                                                      graded=by_channel is not None)},
            **search,
        }
        result["optimizer"]["limit_note"] = self._limit_note(result["optimizer"]["max_change"])
        warnings = [limit_text] if limit_text else []
        net_share = scores.get("share_with_net_gain")
        if min_prob_gain is not None:
            # After the change in spend, as net_change is.
            share = scores["share_with_gain"] if net_share is None else net_share
            missed = share < min_prob_gain - 1e-12
            highest = search.get("highest_probability_found", share)
            # Enough decimals to show the floor as it was given, and so that
            # neither share reads as the floor when it isn't.
            p = next((p for p in range(6) if abs(round(min_prob_gain * 100, p) - min_prob_gain * 100) < 1e-9
                      and all(abs(s - min_prob_gain) < 1e-12 or f"{s:.{p}%}" != f"{min_prob_gain:.{p}%}"
                              for s in (share, highest))), 6)
            if not search["min_prob_gain_reached"]:
                does = self._floor_text(total).replace("beat ", "beats ").replace("leave ", "leaves ")
                q = max(p, 1)
                after = self.money_outcome and abs(total - sum(current.values())) > 1e-6 * sum(current.values())
                gain = scores["mean_gain"] - (extra if self.money_outcome else 0.0)
                best = "best average gain" if gain >= 0 else "smallest average loss"
                warnings.append(
                    f"No plan found that {does} in at least {min_prob_gain:.{p}%} of {self._draw_noun()}: the "
                    f"highest is {highest:.{q}%}. This is the plan with the {best}"
                    f"{' after the change in spend' if after else ''} instead"
                    f"{', not the best 10th percentile' if objective == 'p10' else ''}; it comes out ahead in "
                    f"{share:.{q}%}.")
            elif missed:          # reached, then lost in rounding the plan to the cent
                warnings.append(f"Rounded to the cent, this plan is ahead in {share:.{max(p, 1)}%} of "
                                f"{self._draw_noun()}, just under the {min_prob_gain:.{p}%} asked for.")
            if net_share is not None and share < min(min_prob_gain + NEAR_FLOOR, 1.0):
                result["optimizer"]["net_warning"] = (
                    f"Once the change in spend is counted, this plan comes out ahead in {share:.{p}%} of "
                    f"{self._draw_noun()}, {'under' if missed else 'close to'} the {min_prob_gain:.{p}%} "
                    "asked for." + ("" if missed else " A small change in the plan or the model could take "
                                                      "it under."))
            elif extra and not self.money_outcome:
                result["optimizer"]["net_warning"] = (
                    f"min_prob_gain counts a gain in {self.outcome_name} before the change in spend, which can't "
                    f"be taken off {self.outcome_name}.")
        # What no channel may take is the limits' doing, not the floor's.
        unspent = min(unspent, sum(max(hi[n] - plan[n], 0.0) for n in names))
        if unspent > step:
            why = ("more would take the plan under min_prob_gain, or add nothing."
                   if search.get("min_prob_gain_reached", True) else
                   "more brings in less than it costs on average.")
            warnings.append(f"{unspent:,.0f} {self.currency} of the extra budget is left unspent: spending {why}")
        room = sum(max(hi[n] - plan[n], 0.0) for n in names)
        if unallocated - unspent > step and limit_text is None:
            if room <= step:
                warnings.append("Part of the budget was left unallocated: every channel reached "
                                "its upper bound or the end of its response curve.")
            elif unspent > step:
                warnings.append(f"Another {unallocated - unspent:,.0f} {self.currency} is more than the channels "
                                "can take inside their upper bounds and response curves.")
            else:
                warnings.append("Part of the budget was left unallocated: spending more in any channel "
                                "that has room would add nothing.")
        if warnings:
            result["optimizer"]["warning"] = " ".join(warnings)
        return result

    def _at_limit(self, plan, names, shares, ref, free_lo, free_hi, graded: bool = False) -> dict[str, str]:
        """Channels the change limit holds back, where the model would go
        further: "cut" at the limit's floor (around the smaller of ``ref``
        and today's spend), "raise" at its ceiling (around ``ref``, the
        requested budget times the channel's share of today's spend).
        ``shares``: each channel's limit as a share, None for none. With
        grade limits (``graded``), a channel whose limit of 0 (a D grade)
        leaves floor and ceiling the same is "held" there. A bound that
        min_spend, max_spend or the curve's end sets instead isn't the
        limit's doing."""
        out = {}
        for n in names:
            share = shares[n]
            if share is None:
                continue
            now = self.channels[n].spend
            floor, ceiling = min(ref[n], now) * (1 - share), ref[n] * (1 + share)
            tol = 1e-4 * ref[n] + 0.01
            if graded and share == 0 and ceiling - floor <= tol:
                if floor > free_lo[n] + tol or ceiling < free_hi[n] - tol:
                    out[n] = "held"
            elif floor > free_lo[n] + tol and plan[n] <= floor + tol:
                out[n] = "cut"
            elif ceiling < free_hi[n] - tol and plan[n] >= ceiling - tol:
                out[n] = "raise"
        return out

    @staticmethod
    def _limit_note(max_change: dict) -> str:
        """The change limit in plain words, for every optimiser answer: one
        sentence for any budget, since the limit is each channel's current
        share of the requested budget (as in Meridian). With limits from
        grades (``by_channel``) it gives the limit per grade, names any
        channel without a grade, says when no second engine was compared
        ("One model: agreement not checked"), and gives each held channel
        its own limit; with no grades file it says so."""
        share, by = max_change.get("share"), max_change.get("by_channel")
        at = max_change.get("at_limit") or {}
        if by is None:
            if share is None:
                return "No limit on how far a channel moves from today's spend (max_change_pct to set one)."
            note = (f"Each channel's spend stays within {share * 100:g}% of its current share of the budget "
                    "(max_change_pct to change it).")
            held = [f"{n} ({'cut' if s == 'cut' else 'raised'} {share * 100:g}%)" for n, s in at.items()]
        else:
            def join(xs):
                return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]
            if max_change.get("grades_mismatch"):
                said = ("can't be confirmed for these models" if max_change.get("grades_unconfirmed")
                        else "are for other models")
                note = (f"Grades on file ({max_change['grades_file']}) {said} "
                        f"({max_change['grades_mismatch']}); using {DEFAULT_MAX_CHANGE_PCT}%: each channel's spend "
                        f"stays within {DEFAULT_MAX_CHANGE_PCT}% of its current share of the budget "
                        "(max_change_pct to change it).")
            elif max_change.get("grades_file") is None:
                note = (f"No grades file was found, so each channel's spend stays within {DEFAULT_MAX_CHANGE_PCT}% "
                        "of its current share of the budget (max_change_pct to change it).")
            else:
                lim = max_change["limits"]
                note = ("Each channel's spend stays within its grade's limit of its current share of the budget ("
                        + ", ".join(f"{g} {lim[g]:g}%" for g in lim) + "; max_change_pct to change it).")
                unlisted = [n for n, v in by.items() if v["grade"] is None and not v.get("not_graded")]
                if unlisted:
                    one = len(unlisted) == 1
                    note += (f" {join(unlisted)} {'has' if one else 'have'} no grade, so "
                             f"{'it stays' if one else 'they stay'} within {DEFAULT_MAX_CHANGE_PCT}%.")
                for n, v in by.items():
                    if v["grade"] is None and v.get("not_graded"):
                        note += (f" {n} isn't graded ({v['not_graded'].removeprefix('Not graded: ')}), so it "
                                 f"gets the lowest grade's limit of {v['limit_pct']:g}%.")
                if max_change.get("agreement_unchecked"):       # said wherever a grade is shown (0.12.2)
                    note += f" {max_change['agreement_unchecked']}."
            held = []
            for n, s in at.items():
                g, pct = by[n]["grade"], by[n]["limit_pct"]
                grade = f", grade {g}" if g else ""
                if s == "held":
                    held.append(f"{n} (held at today's share{grade})")
                elif pct == 0:          # a limit of 0 with a budget that isn't today's
                    where = "today's spend" if s == "cut" else "its share of the budget"
                    held.append(f"{n} (held at {where}{grade})")
                else:
                    held.append(f"{n} ({'cut' if s == 'cut' else 'raised'} {pct:g}%{grade})")
        if held:
            note += f" Held at the limit, where the model would go further: {', '.join(held)}."
        return note

    def _draw_noun(self) -> str:
        return f"{self.n_draws} models" if self.model_selection else \
            f"{self.n_draws} posterior draws"

    def _todays_split(self, names, lo, hi, total) -> dict[str, float]:
        """Current spend inside the bounds, scaled down (towards each
        channel's minimum) when it is over the budget."""
        now = self._current_spend()
        plan = {n: min(max(now[n], lo[n]), hi[n]) for n in names}
        size, least = sum(plan.values()), sum(lo.values())
        if size > total and size > least:
            keep = max(total - least, 0.0) / (size - least)
            plan = {n: lo[n] + (plan[n] - lo[n]) * keep for n in names}
        return plan

    def _mean_plan(self, names, lo, hi, total, step, start=None) -> dict[str, float]:
        """Greedy marginal allocation (from each channel's minimum, or
        `start`) then pairwise rebalancing, on the point-estimate curves
        (plus interactions)."""
        plan = dict(start or lo)
        remaining = total - sum(plan.values())
        value = self._total(plan)
        while remaining > 1e-9:
            best, best_gain, best_inc = None, 0.0, 0.0
            for n in names:
                inc = min(step, remaining, hi[n] - plan[n])
                if inc <= 1e-9:
                    continue
                gain = (self._total({**plan, n: plan[n] + inc}) - value) / inc
                if gain > best_gain + 1e-12:
                    best, best_gain, best_inc = n, gain, inc
            if best is None:
                break  # nothing left with a positive return inside the bounds
            plan[best] += best_inc
            remaining -= best_inc
            value = self._total(plan)

        # Rebalance: move steps between channels while it helps (handles
        # interactions, which make one channel's return depend on another's).
        for _ in range(10_000):
            best_move, best_value = None, value + 1e-9
            for a in names:
                for b in names:
                    if a == b:
                        continue
                    amt = min(step, plan[a] - lo[a], hi[b] - plan[b])
                    if amt <= 1e-9:
                        continue
                    v = self._total({**plan, a: plan[a] - amt, b: plan[b] + amt})
                    if v > best_value:
                        best_move, best_value = (a, b, amt), v
            if best_move is None:
                break
            a, b, amt = best_move
            plan[a] -= amt
            plan[b] += amt
            value = best_value
        return plan

    def creative_effectiveness(self, channel: str | None = None) -> dict:
        """How each creative performs against its channel, and which creative
        attributes help, from the hb engine's creative_summary.csv."""
        if not self.creatives:
            return {"available": False,
                    "note": "This model has no creative-level results; the hb engine "
                            "estimates them when the fit config has a creatives section."}
        if channel is not None:
            self._channel(channel)
        rows = [dict(r) for r in self.creatives if channel is None or r["channel"] == channel]
        if channel is not None and not rows:
            return {"available": False, "channel": channel,
                    "note": f"{channel} has no creative-level spend in this model."}
        for r in rows:
            lo, hi = r.get("relative_effect_low"), r.get("relative_effect_high")
            if r.get("flags"):
                r["reading"] = ("Not estimated on its own (" + r["flags"] + "): its effect "
                                "is what its attributes predict.")
            elif lo is not None and lo > 1:
                r["reading"] = "More effective than its channel's average creative."
            elif hi is not None and hi < 1:
                r["reading"] = "Less effective than its channel's average creative."
            else:
                r["reading"] = "Can't be told apart from its channel's average creative."
        rows.sort(key=lambda r: (r["channel"], -(r.get("relative_effect") or 0)))
        out = {
            "available": True,
            "channel": channel,
            "currency": self.currency,
            "period": self.period,
            "creatives": rows,
            "attributes": [dict(a) for a in self.creative_attributes],
            "how_to_read": (
                "relative_effect is a creative's effect per unit of spend against its "
                "channel's spend-weighted average (1 = average; 1.2 = 20% more effective). "
                "Attribute effects compare a level with the reference level, within "
                "channels. Intervals are " + f"{self.ci_level:.0%} credible intervals."),
        }
        flagged = [r["creative"] for r in rows if r.get("flags")]
        if flagged:
            out["flagged"] = flagged
        return out

    def _draw_totals(self, plan: dict[str, float], memo: dict) -> list[float]:
        """Total outcome (channels + synergy) on every draw, with per-channel
        curve values memoised by (channel, spend)."""
        def vals(n: str, s: float) -> list[float]:
            key = (n, s)
            if key not in memo:
                c = self.channels[n]
                memo[key] = [c.predict(s, d) for d in range(self.n_draws)]
            return memo[key]

        per = {n: vals(n, plan[n]) for n in plan}
        cur = {n: vals(n, c.spend) for n, c in self.channels.items()}
        totals = []
        for d in range(self.n_draws):
            t = sum(per[n][d] for n in plan)
            for i in self.interactions:
                ratio = 1.0
                for n in (i.channel_a, i.channel_b):
                    if not cur[n][d] or math.isnan(cur[n][d]):
                        ratio = 0.0
                        break
                    ratio *= per[n][d] / cur[n][d]
                t += i.lift_at(d) * ratio
            totals.append(t)
        return totals

    def _draw_search(self, start, names, lo, hi, total, objective, floor):
        memo: dict = {}
        current = self._current_spend()
        base = self._draw_totals(current, memo)
        net = floor is not None and self.money_outcome
        # Judged after spend, a bigger budget can miss the floor when all of
        # it is spent and meet it when part is. So with a floor, the extra
        # money (never today's) may stay unspent: one more place to move it.
        spare = max(total - sum(current.values()), 0.0) if net else 0.0
        lo, hi = {**lo, _UNSPENT: 0.0}, {**hi, _UNSPENT: spare}
        places = [*names, _UNSPENT] if spare > 1e-9 else names

        def gains_and_goal(plan) -> tuple[list[float], float]:
            spend = {n: plan[n] for n in names}
            totals = self._draw_totals(spend, memo)
            extra = _spend_change(current, spend) if net else 0.0
            goal = quantile(totals, 0.1) if objective == "p10" else self._total(spend)
            return [t - b - extra for t, b in zip(totals, base)], goal

        def share_ahead(plan) -> float:
            return sum(g > 0 for g in gains_and_goal(plan)[0]) / len(base)

        def key(plan, aim=floor) -> tuple:
            gains, goal = gains_and_goal(plan)
            share = sum(g > 0 for g in gains) / len(gains)
            # Reach the floor first, then maximise the objective.
            return (min(share, aim) if aim is not None else 0.0, goal)

        def shortfall_key(plan, aim=floor) -> tuple:
            # The share moves in steps, so a climb on it can stop short of a
            # plan that meets the floor. The gain in the draw that decides
            # the floor is smooth, and above 0 exactly when the floor is met.
            gains, goal = gains_and_goal(plan)
            needed = min(len(gains), max(1, math.ceil(aim * len(gains) - 1e-9)))
            return (min(sorted(gains, reverse=True)[needed - 1], 0.0), goal)

        # The moves below keep a start's total, so both must fit the budget.
        both = []
        for cand in (start, self._todays_split(names, lo, hi, total)):
            cand = {n: min(max(cand[n], lo[n]), hi[n]) for n in names}
            cand[_UNSPENT] = min(max(total - sum(cand.values()), 0.0), spare)
            both.append(cand)
        fractions = (50, 100, 200, 500, 1000)
        evaluations = 0

        def climb(at, key) -> dict:
            nonlocal evaluations
            current_key = key(at)
            for frac in fractions:
                step = total / frac
                while True:
                    best_move, best_move_key = None, current_key
                    for a in places:
                        for b in places:
                            if a == b:
                                continue
                            amt = min(step, at[a] - lo[a], hi[b] - at[b])
                            if amt <= 1e-9:
                                continue
                            cand = {**at, a: at[a] - amt, b: at[b] + amt}
                            k = key(cand)
                            evaluations += 1
                            if k > best_move_key and (k[0] > best_move_key[0]
                                                       or k[1] > best_move_key[1] + 1e-9):
                                best_move, best_move_key = cand, k
                    if best_move is None:
                        break
                    at, current_key = best_move, best_move_key
            return at

        def search(aim) -> list[dict]:
            at_aim = partial(key, aim=aim)
            # One climb, from the better start; with money that may stay
            # unspent, one from each.
            froms = both if spare > 1e-9 else [max(both, key=at_aim)]
            plans = [climb(at, at_aim) for at in froms]
            if aim is not None and max(map(share_ahead, plans)) < aim - 1e-12:
                # Before saying no plan meets the floor, look for one the smooth way.
                plans += [climb(at, partial(shortfall_key, aim=aim)) for at in (*plans, *both)]
            return plans

        def free_key(plan) -> tuple:
            spend = {n: plan[n] for n in names}
            return (0.0, self._total(spend) - (_spend_change(current, spend) if net else 0.0))

        found, fallback = search(floor), []
        if floor is not None and max(map(share_ahead, found)) < floor - 1e-12:
            # The best plan on average, after the extra spend, as the floor is
            # judged: the answer if no plan reaches the floor.
            froms = both if spare > 1e-9 else [max(both, key=free_key)]
            fallback = [climb(at, free_key) for at in froms]
            found += fallback
            # The highest share is an answer of its own, and a search aimed
            # far above it stops short of it. Aim one draw higher until that
            # fails, so a floor just above the share given fails too.
            while (top := max(map(share_ahead, found))) < floor - 1e-12:
                found += search(min(floor, top + 1 / len(base)))
                if max(map(share_ahead, found)) <= top + 1e-12:
                    break
        plan = max(found, key=key)
        what = ("10th percentile of total outcome" if objective == "p10"
                else "outcome on the point-estimate curves")
        floor_text = ("" if floor is None else
                      f", among plans that {self._floor_text(total)} in at least {floor:.0%} "
                      f"of {self._draw_noun()}")
        reached = {}
        if floor is not None:
            reached = {"min_prob_gain_reached": key(plan)[0] >= floor - 1e-12}
            if not reached["min_prob_gain_reached"]:
                # The floor is dropped, not traded for. For "p10" too: its
                # best plan can lose on average as well as miss the floor by
                # more.
                plan = max(fallback, key=free_key)
                reached["highest_probability_found"] = max(map(share_ahead, found))
                what = "outcome on the point-estimate curves"
                floor_text = (f"{' after the extra spend' if spare > 1e-9 else ''}; no plan found reached "
                              "min_prob_gain, so it was left out")
        unspent = plan[_UNSPENT]
        plan = {n: plan[n] for n in names}
        return plan, unspent, {
            **reached,
            "method": f"pairwise moves maximising the {what}{floor_text}; scored on "
                      f"{self._draw_noun()}; step from 1/{fractions[0]} to "
                      f"1/{fractions[-1]} of the budget",
            "step": round(total / fractions[-1], 2),
            "evaluations": evaluations,
        }

    def _floor_text(self, total: float) -> str:
        """What min_prob_gain asks of a plan for this budget."""
        now = sum(self._current_spend().values())
        if not self.money_outcome or abs(total - now) <= 1e-6 * now:
            return "beat current spend"
        return "leave more money than current spend does, counting the change in spend,"

    def _plan_scores(self, plan: dict[str, float]) -> dict:
        """How a plan does under every objective, so plans found with
        different objectives can be compared on the same terms."""
        out = {"mean_gain": self._total(plan) - self._total(self._current_spend())}
        if not self.n_draws:
            return out
        memo: dict = {}
        totals = self._draw_totals(plan, memo)
        base = self._draw_totals(self._current_spend(), memo)
        gains = [t - b for t, b in zip(totals, base)]
        out["p10_total_outcome"] = quantile(totals, 0.1)
        out["p10_gain"] = quantile(gains, 0.1)
        out["share_with_gain"] = sum(g > 0 for g in gains) / len(gains)
        if self.model_selection:
            out["p10_note"] = (f"10th percentile across {self.n_draws} models "
                               "(model-selection spread, not a posterior)")
        return out


# How near min_prob_gain a plan is warned about (my choice: with 200 draws a
# share of 80% has a sampling error of about 3 points, so under two of those).
NEAR_FLOOR = 0.05
# Where the optimiser keeps extra money a floor won't let it spend (no channel's name).
_UNSPENT = ("unspent",)


def _change(cur: tuple[dict, dict], new: tuple[dict, dict]) -> float:
    """Scenario minus current, summed item by item, so an unchanged budget
    gives exactly 0 (a difference of totals leaves rounding noise, which
    would count as a gain or loss on some draws)."""
    return (sum(new[0][k] - cur[0][k] for k in cur[0])
            + sum(new[1][k] - cur[1][k] for k in cur[1]))


def _spend_change(current: dict[str, float], scenario: dict[str, float]) -> float:
    """Scenario spend minus current, 0 when the total is the same: moving
    money between channels leaves rounding noise (a plan is rounded to the
    cent), which isn't a change. mmm.js does the same."""
    change = sum(scenario[n] - current[n] for n in current)
    return 0.0 if abs(change) <= 1e-6 * sum(current.values()) else change


def _opt_float(v) -> float | None:
    return float(v) if v not in (None, "") else None


def _creative_row(r: dict) -> dict:
    out = {"creative": r["creative"], "channel": r["channel"],
           "estimated_from": r.get("estimated_from") or "", "flags": r.get("flags") or ""}
    for k in ("spend", "incremental_outcome", "roi", "relative_effect", "relative_effect_low",
              "relative_effect_high", "probability_above_channel"):
        out[k] = _opt_float(r.get(k))
    return out


def _attribute_row(r: dict) -> dict:
    out = {"attribute": r["attribute"], "level": r["level"], "reference": r["reference"],
           "label": f"{r['level']} vs {r['reference']}"}
    for k in ("effect", "effect_low", "effect_high", "probability_above_1"):
        out[k] = _opt_float(r.get(k))
    return out


def _read_csv(path: Path, required: bool = False) -> list[dict]:
    if not path.exists():
        if required:
            raise UserFileNotFoundError(
                what=f"{path.parent.name} has no {path.name}.",
                why=f"every model folder needs {path.name}, which the fit or export command writes.",
                next_step=(f"point the model folder at a folder an export command wrote, or "
                           f"re-export the model so {path.name} is there."))
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class RepeatedChannel(UserValueError):
    """An export that lists a channel more than once. ``ModelSet.load`` adds
    how to load the other models meanwhile."""

    REFIT = "give each column its own channel name in the fit config, then fit the model again."


def one_row_each(rows: list[dict], folder: str | Path) -> None:
    """Stop when a channel has more than one row for the same region, or for
    the whole: the last was kept and the others lost. Robyn wrote such exports
    up to 0.12.3, for a channel with several columns. An export by region names
    every channel once per region."""
    for (_, channel), times in Counter((r.get("geo") or "", r["channel"]) for r in rows).items():
        if times > 1:
            raise RepeatedChannel(
                what=f"channel {channel!r} appears {times} times in {Path(folder).resolve().name}'s results.",
                why="only one row per channel can be read, so part of its spend and return would be left out.",
                next_step=RepeatedChannel.REFIT)


def _with_mean_curve(c: Channel) -> Channel:
    spends = sorted({s for d in c.draws for s, _ in d})
    mean = tuple(
        (s, sum(interpolate(d, s, c.interpolation) for d in c.draws) / len(c.draws))
        for s in spends
    )
    return replace(c, response_curve=mean)
