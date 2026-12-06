"""Load exported Meridian MMM results and answer questions about them.

This module has no MCP or Meridian dependency, so it can be tested on its own.
Results are read from a JSON file exported from a fitted Meridian model
(see README for the schema).
"""

from __future__ import annotations

import json
from bisect import bisect_left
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
        if not points or spend == 0:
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
    channels: dict[str, Channel]

    @classmethod
    def from_dict(cls, data: dict) -> "MMMResults":
        channels = {}
        for c in data["channels"]:
            curve = tuple(
                sorted((float(p["spend"]), float(p["incremental_outcome"]))
                       for p in c.get("response_curve", []))
            )
            channels[c["name"]] = Channel(
                name=c["name"],
                spend=float(c["spend"]),
                incremental_outcome=float(c["incremental_outcome"]),
                roi=float(c["roi"]),
                mroi=float(c["mroi"]) if c.get("mroi") is not None else None,
                response_curve=curve,
            )
        return cls(
            model_name=data.get("model_name", "meridian"),
            outcome=data.get("outcome", "revenue"),
            currency=data.get("currency", ""),
            period=data.get("period", ""),
            channels=channels,
        )

    @classmethod
    def load(cls, path: str | Path) -> "MMMResults":
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))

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

    def summary(self) -> dict:
        total_spend = sum(c.spend for c in self.channels.values())
        total_inc = sum(c.incremental_outcome for c in self.channels.values())
        return {
            "model_name": self.model_name,
            "outcome": self.outcome,
            "currency": self.currency,
            "period": self.period,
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
            baseline = c.predict(c.spend) if c.response_curve else c.incremental_outcome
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
