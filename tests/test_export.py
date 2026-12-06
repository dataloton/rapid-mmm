"""Round-trip test for the Meridian exporter's file writer (no Meridian needed)."""

from meridian_mcp.meridian_export import write_export
from meridian_mcp.results import MMMResults


def _export():
    curve = [(50.0, 80.0), (100.0, 120.0), (200.0, 150.0)]
    return {
        "model_info": {"model_name": "t", "outcome": "revenue", "currency": "USD",
                       "period": "2026-01-05/2026-06-29", "total_outcome": 1000.0,
                       "baseline_outcome": 880.0, "ci_level": 0.8},
        "channel_summary": [{"channel": "tv", "spend": 100.0, "incremental_outcome": 120.0,
                             "roi": 1.2, "mroi": 0.3}],
        "response_curves": [{"channel": "tv", "spend": s, "incremental_outcome": y}
                            for s, y in curve],
        "response_curve_draws": [
            {"channel": "tv", "draw": d, "spend": s, "incremental_outcome": y * k}
            for d, k in enumerate((0.8, 1.0, 1.2)) for s, y in curve],
    }


def test_write_and_load_round_trip(tmp_path):
    write_export(_export(), tmp_path)
    r = MMMResults.load(tmp_path)
    assert r.n_draws == 3
    assert r.ci_level == 0.8
    roi = r.channel_roi("tv")
    assert roi["roi"] == 1.2
    assert roi["roi_ci"][0] < 1.2 < roi["roi_ci"][1]


def test_interactions_reduce_baseline(tmp_path):
    lift = tmp_path / "lift.csv"
    lift.write_text("channel_a,channel_b,lift\ntv,tv,20\n", encoding="utf-8")
    out = write_export(_export(), tmp_path / "out", interactions=lift)
    r = MMMResults.load(out)
    assert r.baseline_outcome == 860.0
    c = r.channel_contribution()
    total = c["baseline_share"] + sum(x["share_of_total"] for x in c["channels"]) \
        + sum(x["share_of_total"] for x in c["interactions"])
    assert abs(total - 1) < 1e-9
