"""Load marketing mix model (MMM) output files and answer questions about them.

This module has no MCP dependency, so it can be tested on its own. It reads a
folder of output files exported from a fitted model (see README):

Required
- model_info.json            model metadata and total / baseline outcome
- channel_summary.csv        spend, incremental outcome, ROI and mROI per channel

Optional
- response_curves.csv        (channel, spend, incremental_outcome) curve points
- response_curve_draws.csv   (channel, draw, spend, incremental_outcome): one
                             response curve per posterior draw. When present,
                             every answer carries a credible interval.
- interactions.csv           (channel_a, channel_b, lift): extra outcome two
                             channels produce together at current spend, on
                             top of their separate contributions.
"""

from __future__ import annotations

import csv
import json
import math
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path

Points = tuple[tuple[float, float], ...]

# Relative spend increase used for marginal ROI, matching Meridian's 1% default.
MROI_STEP = 0.01

# Model-health thresholds. R-hat limits match Meridian's ConvergenceConfig.
RHAT_OK = 1.2
RHAT_FAIL = 10.0
HOLDOUT_MAPE_CAUTION = 0.20


def interpolate(points: Points, spend: float) -> float:
    """Incremental outcome at ``spend`` on a piecewise-linear curve.

    Below the first point the curve runs from (0, 0); above the last point it
    is held flat, since the model gives no evidence there.
    """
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


def quantile(values: list[float], q: float) -> float:
    """Linear-interpolated quantile, ``q`` in [0, 1]."""
    s = sorted(values)
    if not s:
        raise ValueError("no values")
    pos = (len(s) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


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

    def predict(self, spend: float, draw: int | None = None) -> float:
        """Incremental outcome at a spend level (point curve, or one draw)."""
        if spend < 0:
            raise ValueError(f"spend for {self.name} must be >= 0, got {spend}")
        if draw is not None:
            return interpolate(self.draws[draw], spend)
        if not self.response_curve:
            # No curve exported: only the current point is known.
            return self.incremental_outcome if spend == self.spend else math.nan
        return interpolate(self.response_curve, spend)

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

    @property
    def name(self) -> str:
        return f"{self.channel_a} x {self.channel_b}"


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
    # Fit diagnostics exported from the model (see model_health).
    health: dict = field(default_factory=dict)
    # Lift tests used to calibrate ROI priors, keyed by channel.
    calibration: dict = field(default_factory=dict)
    # True when the export says which channels were calibrated (even none).
    calibration_recorded: bool = False
    # "roi_prior" (Meridian: tests shape the ROI prior) or "likelihood"
    # (PyMC-Marketing: tests are extra observations the model must fit).
    calibration_kind: str = "roi_prior"
    # What fitted the model, e.g. "Google Meridian 2.2.2" or "PyMC-Marketing 1.5.0".
    engine: str = ""

    # ------------------------------------------------------------------ load

    @classmethod
    def load(cls, data_dir: str | Path) -> "MMMResults":
        data_dir = Path(data_dir)
        info = json.loads((data_dir / "model_info.json").read_text(encoding="utf-8"))

        curves: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for row in _read_csv(data_dir / "response_curves.csv"):
            curves[row["channel"]].append(
                (float(row["spend"]), float(row["incremental_outcome"]))
            )

        draw_curves: dict[str, dict[int, list[tuple[float, float]]]] = defaultdict(
            lambda: defaultdict(list)
        )
        for row in _read_csv(data_dir / "response_curve_draws.csv"):
            draw_curves[row["channel"]][int(row["draw"])].append(
                (float(row["spend"]), float(row["incremental_outcome"]))
            )

        channels: dict[str, Channel] = {}
        for row in _read_csv(data_dir / "channel_summary.csv", required=True):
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
            )
            if channel.draws and not channel.response_curve:
                channel = _with_mean_curve(channel)
            channels[name] = channel

        if draw_curves:
            counts = {n: len(c.draws) for n, c in channels.items()}
            if len(set(counts.values())) > 1:
                raise ValueError(
                    "response_curve_draws.csv must have the same number of draws "
                    f"for every channel, got {counts}")

        interactions = []
        for row in _read_csv(data_dir / "interactions.csv"):
            a, b = row["channel_a"], row["channel_b"]
            for ch in (a, b):
                if ch not in channels:
                    raise ValueError(f"interactions.csv names unknown channel {ch!r}")
            interactions.append(Interaction(a, b, float(row["lift"])))

        calibration = (info.get("calibration") or {}).get("channels", {})
        for ch in calibration:
            if ch not in channels:
                raise ValueError(f"model_info.json calibration names unknown channel {ch!r}")

        media_total = sum(c.incremental_outcome for c in channels.values())
        synergy_total = sum(i.lift for i in interactions)
        total = float(info.get("total_outcome", media_total + synergy_total))
        return cls(
            model_name=info.get("model_name", "mmm"),
            outcome=info.get("outcome", "revenue"),
            currency=info.get("currency", ""),
            period=info.get("period", ""),
            total_outcome=total,
            baseline_outcome=float(
                info.get("baseline_outcome", total - media_total - synergy_total)
            ),
            channels=channels,
            interactions=tuple(interactions),
            ci_level=float(info.get("ci_level", 0.9)),
            notes=info.get("notes", {}),
            health=info.get("health") or {},
            calibration=calibration,
            calibration_recorded="calibration" in info,
            calibration_kind=(info.get("calibration") or {}).get("kind", "roi_prior"),
            engine=info.get("engine") or (info.get("health") or {}).get("source", ""),
        )

    # --------------------------------------------------------------- helpers

    def without_interactions(self) -> "MMMResults":
        """The same model with synergy left out: channel curves only."""
        return replace(self, interactions=())

    @property
    def n_draws(self) -> int:
        return min((len(c.draws) for c in self.channels.values()), default=0)

    def _channel(self, name: str) -> Channel:
        try:
            return self.channels[name]
        except KeyError:
            known = ", ".join(sorted(self.channels))
            raise KeyError(f"Unknown channel {name!r}. Known channels: {known}") from None

    def _ci(self, values: list[float]) -> list[float]:
        tail = (1 - self.ci_level) / 2
        return [quantile(values, tail), quantile(values, 1 - tail)]

    def _uncertainty(self) -> dict:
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
        return inter.lift * ratio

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

    def channel_roi(self, name: str) -> dict:
        c = self._channel(name)
        out = {
            "channel": c.name,
            "spend": c.spend,
            "incremental_outcome": c.incremental_outcome,
            "roi": c.roi,
            "mroi": c.mroi,
            "currency": self.currency,
            "period": self.period,
        }
        if self.n_draws and c.spend > 0:
            draws = range(self.n_draws)
            inc = [c.predict(c.spend, d) for d in draws]
            bump = c.spend * (1 + MROI_STEP)
            mroi = [(c.predict(bump, d) - c.predict(c.spend, d)) / (c.spend * MROI_STEP)
                    for d in draws]
            out["incremental_outcome_ci"] = self._ci(inc)
            out["roi_ci"] = self._ci([v / c.spend for v in inc])
            out["mroi_ci"] = self._ci(mroi)
            out["probability_roi_above_1"] = sum(v > c.spend for v in inc) / len(inc)
        out.update(self._uncertainty())
        if self.calibration_recorded:
            out["calibration"] = self._calibration_for(c.name)
        warnings = self.health.get("channel_warnings", {}).get(c.name)
        if warnings:
            out["model_warnings"] = list(warnings)
        return out

    def _calibration_for(self, name: str) -> dict:
        tests = self.calibration.get(name)
        if not tests:
            return {"calibrated": False,
                    "note": "Not calibrated: this channel's ROI comes from the model alone."}
        tests = tests if isinstance(tests, list) else [tests]
        parts = []
        for t in tests:
            p = f"lift test ROI {t['experiment_roi']:.2f}"
            if t.get("standard_error") is not None:
                p += f" (SE {t['standard_error']:.2f})"
            if t.get("start_date") and t.get("end_date"):
                p += f", {t['start_date']} to {t['end_date']}"
            parts.append(p)
        one = len(tests) == 1
        if self.calibration_kind == "likelihood":
            how = (" The model was fitted with " + ("this test" if one else "these tests")
                   + " as extra observations, which pull its response curve toward "
                   + ("the test's" if one else "the tests'") + " result.")
        else:
            how = (" The model's ROI prior for this channel was built from "
                   + ("this test." if one else "these tests."))
        return {
            "calibrated": True,
            "experiments": tests,
            "note": "Calibrated with experiment: " + "; ".join(parts) + "." + how,
        }

    def model_health(self) -> dict:
        """Fit diagnostics with a plain-English verdict and warnings."""
        h = self.health
        if not h:
            return {
                "verdict": "Unknown",
                "explanation": "No diagnostics were exported with this model, so "
                               "its fit can't be checked. Re-export with "
                               "rapid-mmm-export to include them.",
                "warnings": [],
            }

        # Our own short warnings, keyed by the model check that covers the
        # same ground, so that check's longer message isn't repeated.
        own: dict[str, list[tuple[bool, str]]] = {}  # check -> [(is_fatal, msg)]
        rhat = h.get("max_r_hat")
        if rhat is not None:
            if rhat > RHAT_FAIL:
                own.setdefault("Convergence", []).append((True, (
                    f"Chains did not converge: max R-hat is {rhat:.2f} (should be "
                    f"below {RHAT_OK}). Results are unreliable; run more MCMC "
                    "samples or simplify the model.")))
            elif rhat > RHAT_OK:
                own.setdefault("Convergence", []).append((False, (
                    f"Chains are not fully converged: max R-hat is {rhat:.2f} "
                    f"(should be below {RHAT_OK}); run more MCMC samples.")))

        fit = h.get("fit", {})
        level = "national" if "national" in fit else next(iter(fit), None)
        test = (fit.get(level) or {}).get("test") if level else None
        if test:
            if test.get("r_squared") is not None and test["r_squared"] < 0:
                own.setdefault("Goodness of fit", []).append((True, (
                    f"Holdout R² is {test['r_squared']:.2f}: the model predicts "
                    "held-out weeks worse than their average.")))
            if test.get("mape") is not None and test["mape"] > HOLDOUT_MAPE_CAUTION:
                own.setdefault("Goodness of fit", []).append((False, (
                    f"Holdout error is high: MAPE {test['mape']:.0%} on weeks the "
                    f"model didn't see (above {HOLDOUT_MAPE_CAUTION:.0%}).")))

        fatal, caution = [], []
        status = (h.get("status") or "").upper()
        checks = h.get("checks", [])
        for chk in checks:
            st = (chk.get("status") or "").upper()
            name = chk.get("name", "Check")
            if name in own:
                # The model failing the check makes our warnings for it fatal.
                for is_fatal, msg in own.pop(name):
                    (fatal if is_fatal or st == "FAIL" else caution).append(msg)
                continue
            msg = f"{name}: {chk.get('message') or st.lower()}"
            if st == "FAIL":
                fatal.append(msg)
            elif st == "REVIEW":
                caution.append(msg)
        for items in own.values():
            for is_fatal, msg in items:
                (fatal if is_fatal else caution).append(msg)

        if status == "FAIL" or fatal:
            verdict = "Not reliable"
            explanation = ("The model failed at least one critical check. Don't base "
                           "budget decisions on it until the issues below are fixed.")
        elif status == "REVIEW" or caution:
            verdict = "Usable with caution"
            explanation = ("The model passed the critical checks, but some results "
                           "need a closer look before you act on them.")
        else:
            verdict = "Healthy"
            explanation = "The model passed all of its exported quality checks."

        out = {
            "verdict": verdict,
            "explanation": explanation,
            "warnings": fatal + caution,
            "status": h.get("status"),
            "status_summary": h.get("summary"),
            "health_score": h.get("health_score"),
            "max_r_hat": rhat,
            "max_r_hat_parameter": h.get("max_r_hat_parameter"),
            "fit": fit,
            "holdout": bool(test),
            "holdout_window": h.get("holdout_window"),
            "channel_warnings": h.get("channel_warnings", {}),
            "calibrated_channels": sorted(self.calibration),
            "checks": checks,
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
                 "share_of_total": share(i.lift)}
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
            "interactions": [
                {"channels": [i.channel_a, i.channel_b], "lift": i.lift}
                for i in self.interactions
            ],
        }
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
        out.update(self._uncertainty())
        return out

    def run_scenario(self, budget: dict[str, float]) -> dict:
        """Predict incremental outcome for a spend allocation.

        Channels missing from ``budget`` keep their current spend.
        """
        for name, value in budget.items():
            self._channel(name)  # validate names up front
            if value < 0:
                raise ValueError(f"spend for {name} must be >= 0, got {value}")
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
            "total_change": new_out - cur_out,
            "scenario_roi": new_out / new_spend if new_spend else None,
            "channels": rows,
        }
        if inter_rows:
            out["interactions"] = inter_rows
        if self.n_draws:
            changes = [sum(n[0].values()) + sum(n[1].values())
                       - sum(c[0].values()) - sum(c[1].values())
                       for c, n in zip(d_cur, d_new)]
            out["total_change_ci"] = self._ci(changes)
            out["probability_change_positive"] = (
                sum(v > 0 for v in changes) / len(changes))
        out.update(self._uncertainty())
        out["note"] = ("Interpolated from exported response curves; spend beyond "
                       "the last curve point is treated as fully saturated.")
        return out

    def optimize_budget(
        self,
        total_budget: float | None = None,
        min_spend: dict[str, float] | None = None,
        max_spend: dict[str, float] | None = None,
        max_change_pct: float | None = None,
        step: float | None = None,
    ) -> dict:
        """Find the spend split that maximises predicted incremental outcome.

        - ``total_budget``: amount to allocate; defaults to current total spend.
        - ``min_spend`` / ``max_spend``: per-channel bounds.
        - ``max_change_pct``: limit each channel to +/- this fraction of its
          current spend (e.g. 0.3 for +/-30%), a common guardrail.

        Spend is never pushed past a channel's last curve point, because the
        model has no evidence there. The search optimises the point-estimate
        curves (plus interactions) with greedy marginal allocation followed by
        pairwise rebalancing; the result is then scored on every posterior
        draw so the gain comes with a credible interval.
        """
        min_spend = min_spend or {}
        max_spend = max_spend or {}
        for name in [*min_spend, *max_spend]:
            self._channel(name)
        names = self.list_channels()
        for n in names:
            if not self.channels[n].response_curve:
                raise ValueError(f"channel {n} has no response curve to optimise on")
        current = self._current_spend()
        total = float(sum(current.values()) if total_budget is None else total_budget)
        if total < 0:
            raise ValueError("total_budget must be >= 0")
        if max_change_pct is not None and max_change_pct < 0:
            raise ValueError("max_change_pct must be >= 0")

        lo, hi = {}, {}
        for n in names:
            c = self.channels[n]
            low = float(min_spend.get(n, 0.0))
            high = c.max_curve_spend
            if n in max_spend:
                high = min(high, float(max_spend[n]))
            if max_change_pct is not None:
                low = max(low, c.spend * (1 - max_change_pct))
                high = min(high, c.spend * (1 + max_change_pct))
            if low > high + 1e-9:
                raise ValueError(
                    f"constraints for {n} are infeasible: min {low:,.0f} > max {high:,.0f}")
            lo[n], hi[n] = low, max(low, high)
        if sum(lo.values()) > total + 1e-6:
            raise ValueError(
                f"minimum spend across channels ({sum(lo.values()):,.0f}) exceeds "
                f"total_budget ({total:,.0f})")

        step = float(step) if step else max(total / 2000, 1.0)
        plan = dict(lo)
        remaining = total - sum(plan.values())

        # Greedy: give each step to the channel with the best marginal return.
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

        plan = {n: round(v, 2) for n, v in plan.items()}
        result = self.run_scenario(plan)
        unallocated = round(max(total - sum(plan.values()), 0.0), 2)
        result["optimizer"] = {
            "total_budget": total,
            "allocated": round(sum(plan.values()), 2),
            "unallocated": unallocated,
            "bounds": {n: [round(lo[n], 2), round(hi[n], 2)] for n in names},
            "method": "greedy marginal allocation + pairwise rebalancing on "
                      "point-estimate curves",
        }
        if unallocated > step:
            result["optimizer"]["warning"] = (
                "Part of the budget was left unallocated: every channel reached "
                "its upper bound or the end of its response curve.")
        return result


def _read_csv(path: Path, required: bool = False) -> list[dict]:
    if not path.exists():
        if required:
            raise FileNotFoundError(path)
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _with_mean_curve(c: Channel) -> Channel:
    spends = sorted({s for d in c.draws for s, _ in d})
    mean = tuple(
        (s, sum(interpolate(d, s) for d in c.draws) / len(c.draws)) for s in spends
    )
    return Channel(c.name, c.spend, c.incremental_outcome, c.roi, c.mroi, mean, c.draws)
