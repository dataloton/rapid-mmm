"""Sample business C's true ROI means what the exporters' ROI means.

Each exporter reports ROI as incremental outcome over the fit's weeks,
summed over geos, divided by spend over the same weeks. hb's incremental
outcome is the channel's own term (beta * saturated spend), with the
TV x search synergy reported separately for the pair. Meridian,
PyMC-Marketing and Robyn have no synergy term: their incremental outcome
is outcome minus outcome with the channel switched off, so in this data it
also contains the synergy the channel takes with it. truth.json has both:
``roi_realised`` (own effect) and ``roi_switch_off``.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parent.parent
C = ROOT / "data" / "business_c"
sys.path.insert(0, str(ROOT / "scripts"))
import generate_business_c as gc  # noqa: E402

TRUTH = json.loads((C / "truth.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def hist():
    return gc.roi_truth()


def test_committed_data_is_what_the_generator_writes(tmp_path):
    gc.write_csv(tmp_path / "w.csv", gc.simulate())
    new = (tmp_path / "w.csv").read_bytes().replace(b"\r\n", b"\n")
    old = (C / "weekly.csv").read_bytes().replace(b"\r\n", b"\n")
    assert new == old


def test_truth_json_own_roi_is_the_own_effect_over_all_weeks_and_geos(hist):
    assert hist["weeks"] == TRUTH["history"]["weeks"] == 104
    for c in gc.CHANNELS:
        assert hist["own"][c] == pytest.approx(TRUTH["roi_realised"][c], rel=1e-12)
        assert hist["spend"][c] == pytest.approx(TRUTH["spend_history"][c], rel=1e-12)


def test_switch_off_roi_adds_exactly_the_channels_synergy(hist):
    """Switching TV (or search) off removes its own term and the whole
    TV x search synergy; social has no synergy, so its two ROIs are equal."""
    syn = hist["synergy_total"]
    assert syn == pytest.approx(TRUTH["synergy"]["total_history"], rel=1e-12)
    for c in ("tv", "search"):
        lost = hist["switch_off"][c] * hist["spend"][c]
        assert lost == pytest.approx(hist["own"][c] * hist["spend"][c] + syn, rel=1e-10)
    assert hist["switch_off"]["social"] == pytest.approx(hist["own"]["social"], rel=1e-10)
    for c in gc.CHANNELS:
        assert TRUTH["roi_switch_off"][c] == pytest.approx(hist["switch_off"][c], rel=1e-12)


def test_the_same_holds_on_the_panel_with_the_test_weeks():
    """The after fits see 112 weeks with TV off in some geos for the last 8."""
    geos = gc.simulate()["geos"]
    off = {"tv": geos[::2]}
    t = gc.roi_truth(off, 8)
    assert t["weeks"] == 112
    full = gc.simulate(off, 8)
    for c in gc.CHANNELS:
        assert t["spend"][c] == pytest.approx(float(full["spend"][c].sum()))
    for c in ("tv", "search"):
        assert t["switch_off"][c] * t["spend"][c] == pytest.approx(
            t["own"][c] * t["spend"][c] + t["synergy_total"], rel=1e-10)


def test_fit_configs_cover_the_weeks_truth_covers():
    """No analysis_period or holdout: every engine's ROI is over all weeks
    of its data, as the truth is."""
    for p in (C / "configs").glob("*.json"):
        cfg = json.loads(p.read_text(encoding="utf-8"))
        assert "analysis_period" not in cfg, p.name
        assert "holdout" not in cfg, p.name
        csv_name = Path(cfg["csv_path"]).name.replace("meridian_", "")
        # hb_tuned (v0.12) refits the "before" period with more tuning.
        before = p.stem.endswith("_before") or p.stem == "hb_tuned"
        expected = "weekly.csv" if before else "weekly_test.csv"
        assert csv_name == expected, p.name
