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
    listed = json.loads((F / "models.json").read_text(encoding="utf-8"))
    assert set(listed) == {"hb_fit", "pymc_fit", "meridian_fit"}
    infos = [_info(folder) for folder in listed.values()]
    assert all(i["health"]["holdout_window"] == infos[0]["health"]["holdout_window"] for i in infos)
    assert {(i["period"], i["period_weeks"]) for i in infos} == {("2023-01-02/2025-12-22", 156)}
