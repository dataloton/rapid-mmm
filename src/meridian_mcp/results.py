"""Load marketing mix model (MMM) output files and answer questions about them.

This module has no MCP dependency, so it can be tested on its own. It reads a
folder of output files exported from a fitted model (see README):

- model_info.json      model metadata and total / baseline outcome
- channel_summary.csv  spend, incremental outcome, ROI and mROI per channel
- response_curves.csv  (channel, spend, incremental_outcome) curve points
"""

from __future__ import annotations

import csv
import json
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Channel:
    name: str
    spend: float
    incremental_outcome: float
    roi: float
    mroi: float | None
    # Response curve as (spend, incremental_outcome) points, sorted by spend.
    response_curve: tuple[tuple[float, float], ...]

    def predict(self, spend: float) -> float:
        """Incremental outcome at a spend level, by linear interpolation.

        Below the first point the curve is interpolated from (0, 0); above the
        last point it is held flat, since the model gives no evidence there.
        """
        if spend < 0:
            raise ValueError(f"spend for {self.name} must be >= 0, got {spend}")
        points = self.response_curve
        if not points:
            return self.incremental_outcome
        if spend == 0:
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


@dataclass(frozen=True)
class MMMResults:
    model_name: str
    outcome: str
    currency: str
    period: str
    total_outcome: float
    baseline_outcome: float
    channels: dict[str, Channel]

    @classmethod
    def load(cls, data_dir: str | Path) -> "MMMResults":
        data_dir = Path(data_dir)
        info = json.loads((data_dir / "model_info.json").read_text(encoding="utf-8"))

        curves: dict[str, list[tuple[float, float]]] = defaultdict(list)
        curves_path = data_dir / "response_curves.csv"
        if curves_path.exists():
            with curves_path.open(newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    curves[row["channel"]].append(
                        (float(row["spend"]), float(row["incremental_outcome"]))
                    )

        channels: dict[str, Channel] = {}
        with (data_dir / "channel_summary.csv").open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                name = row["channel"]
                mroi = row.get("mroi")
                channels[name] = Channel(
                    name=name,
                    spend=float(row["spend"]),
                    incremental_outcome=float(row["incremental_outcome"]),
                    roi=float(row["roi"]),
                    mroi=float(mroi) if mroi not in (None, "") else None,
                    response_curve=tuple(sorted(curves.get(name, []))),
                )

        media_total = sum(c.incremental_outcome for c in channels.values())
        total = float(info.get("total_outcome", media_total))
        return cls(
            model_name=info.get("model_name", "mmm"),
            outcome=info.get("outcome", "revenue"),
            currency=info.get("currency", ""),
            period=info.get("period", ""),
            total_outcome=total,
            baseline_outcome=float(info.get("baseline_outcome", total - media_total)),
            channels=channels,
        )

    def _channel(self, name: str) -> Channel:
        try:
            return self.channels[name]
        except KeyError:
            known = ", ".join(sorted(self.channels))
            raise KeyError(f"Unknown channel {name!r}. Known channels: {known}") from None

    def list_channels(self) -> list[str]:
        return sorted(self.channels)

    def channel_roi(self, name: str) -> dict:
        c = self._channel(name)
        return {
            "channel": c.name,
            "spend": c.spend,
            "incremental_outcome": c.incremental_outcome,
            "roi": c.roi,
            "mroi": c.mroi,
            "currency": self.currency,
            "period": self.period,
        }

    def channel_contribution(self, name: str | None = None) -> dict:
        """Each channel's incremental outcome as a share of total outcome.

        With ``name`` returns one channel; otherwise all channels plus baseline.
        """
        def row(c: Channel) -> dict:
            return {
                "channel": c.name,
                "incremental_outcome": c.incremental_outcome,
                "share_of_total": c.incremental_outcome / self.total_outcome
                if self.total_outcome else None,
            }

        if name is not None:
            return {**row(self._channel(name)), "outcome": self.outcome,
                    "period": self.period}
        return {
            "outcome": self.outcome,
            "period": self.period,
            "total_outcome": self.total_outcome,
            "baseline_outcome": self.baseline_outcome,
            "baseline_share": self.baseline_outcome / self.total_outcome
            if self.total_outcome else None,
            "channels": [row(self.channels[n]) for n in self.list_channels()],
        }

    def summary(self) -> dict:
        total_spend = sum(c.spend for c in self.channels.values())
        total_inc = sum(c.incremental_outcome for c in self.channels.values())
        return {
            "model_name": self.model_name,
            "outcome": self.outcome,
            "currency": self.currency,
            "period": self.period,
            "total_outcome": self.total_outcome,
            "total_spend": total_spend,
            "total_incremental_outcome": total_inc,
            "total_roi": total_inc / total_spend if total_spend else None,
            "channels": [self.channel_roi(n) for n in self.list_channels()],
        }

    def run_scenario(self, budget: dict[str, float]) -> dict:
        """Predict incremental outcome for a spend allocation.

        Channels missing from ``budget`` keep their current spend.
        """
        for name in budget:
            self._channel(name)  # validate names up front
        rows = []
        for name in self.list_channels():
            c = self.channels[name]
            new_spend = float(budget.get(name, c.spend))
            baseline = c.predict(c.spend)
            predicted = c.predict(new_spend) if c.response_curve else baseline
            rows.append({
                "channel": name,
                "current_spend": c.spend,
                "scenario_spend": new_spend,
                "current_incremental_outcome": baseline,
                "scenario_incremental_outcome": predicted,
                "change": predicted - baseline,
            })
        cur_spend = sum(r["current_spend"] for r in rows)
        new_spend = sum(r["scenario_spend"] for r in rows)
        cur_out = sum(r["current_incremental_outcome"] for r in rows)
        new_out = sum(r["scenario_incremental_outcome"] for r in rows)
        return {
            "currency": self.currency,
            "total_current_spend": cur_spend,
            "total_scenario_spend": new_spend,
            "total_current_incremental_outcome": cur_out,
            "total_scenario_incremental_outcome": new_out,
            "total_change": new_out - cur_out,
            "scenario_roi": new_out / new_spend if new_spend else None,
            "channels": rows,
            "note": "Interpolated from exported response curves; spend beyond the "
                    "last curve point is treated as fully saturated.",
        }
