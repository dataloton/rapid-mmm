"""With a holdout, every engine's export covers the same weeks: the whole
analysis period, held-out weeks included (2026-12-19). Business F's hb export
covered its 144 training weeks and its PyMC-Marketing export all 156, so a
budget question across the two came back "not comparable".
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"


def _info(model: str) -> dict:
    return json.loads((F / model / "model_info.json").read_text(encoding="utf-8"))


def test_business_fs_exports_cover_the_same_weeks():
    hb, pymc = _info("hb_fit"), _info("pymc_fit")
    assert hb["health"]["holdout_window"] == pymc["health"]["holdout_window"]   # both hold out weeks
    assert (hb["period"], hb["period_weeks"]) == (pymc["period"], pymc["period_weeks"])
    assert hb["period"] == "2023-01-02/2025-12-22" and hb["period_weeks"] == 156
