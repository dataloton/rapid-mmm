"""The simulator's hidden demand driver (v0.11 phase 2, the confounded
planted scenario) is off by default and changes nothing else.

The reference hashes were taken 2026-12-11 from the generator before the
switch was added: sha256 of the rows (as rounded for the CSV), first 16
hex digits, at default settings for the sample seed, the recovery seeds
11-14 and the coverage seeds 1000-1049, and at the planted check's settings
for seed 14. The truth's full-precision floats aren't hashed: their last
digits can differ across numpy versions."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import generate_hb_data as gen  # noqa: E402

REFERENCE = {
    "2026": "e18157a32e2d9650", "11": "bbea03a56a075f57", "12": "2aa7369e37065ffe",
    "13": "70adbda6546037f9", "14": "904d361b46d453e4", "1000": "ecb44eb0ce56acc4",
    "1001": "05aa6f92fd163203", "1002": "6aca1e6fa3c84767", "1003": "482061aad5aa6262",
    "1004": "55c78bec07fbc282", "1005": "c9d8e35a899914f5", "1006": "e94ce0ed939a3400",
    "1007": "e79f6887a1a6c84f", "1008": "757d1baf5532d7cb", "1009": "0af0c2d082b4ee65",
    "1010": "f17813ee20837af7", "1011": "b3839ce9170b7bcf", "1012": "3458bb3e79f53c7f",
    "1013": "aa6eb8bb733a4ba8", "1014": "bcf08c215806b2c0", "1015": "8ddea843c085005c",
    "1016": "121cd627eff7d05d", "1017": "e6145b143213c908", "1018": "62268b0f35cd4422",
    "1019": "3067265778cd7656", "1020": "284bb80352ef7ba9", "1021": "7e1d0840db778a1b",
    "1022": "e10fc1821aaaa765", "1023": "cf3f3f476415527b", "1024": "fbaa4cec74f323b5",
    "1025": "2eb1dd0df351f3dd", "1026": "b6ea9bbd867c4717", "1027": "73893067cdf0c0b0",
    "1028": "7ba0779d59d95ab9", "1029": "5782e85f5f995e26", "1030": "713e0af68310195a",
    "1031": "cfb2a4dfc233858c", "1032": "fae788b2468bc457", "1033": "4a945060e06a56ba",
    "1034": "930dbdd98d6c2712", "1035": "7a219532fa4d29a1", "1036": "439fbb430670d581",
    "1037": "ace44f82de508711", "1038": "76b7e36c1db80d79", "1039": "c7063e0e4df07e04",
    "1040": "0753ef2805aac723", "1041": "170f877c0962136e", "1042": "73ca7c4fcd055061",
    "1043": "4d129f98f3fab238", "1044": "89d5973d32ff97d2", "1045": "b811d6e9e2ad0003",
    "1046": "70d156f5b20427ba", "1047": "069b85886379cad3", "1048": "202197502117ac32",
    "1049": "9c9ceb798f41e78a", "14-planted": "ab1a7935fb1a0207",
}
DEMAND = {"rho": 0.8, "sd": 0.06, "search_response": 2.5}   # the seed-15 scenario


def _hash(ds: dict) -> str:
    return hashlib.sha256(json.dumps(ds["rows"], sort_keys=True).encode()).hexdigest()[:16]


def test_existing_seeds_give_the_same_data_as_before_the_switch():
    seeds = [gen.SAMPLE_SEED, *gen.RECOVERY_SEEDS.values(), 14, *gen.COLAB_SEEDS]
    now = {str(s): _hash(gen.simulate(s)) for s in sorted(set(seeds) - {1})}
    now["14-planted"] = _hash(gen.simulate(14, n_geos=4, synergy=0.0, noise_sd=0.25))
    assert now == REFERENCE


def test_demand_moves_only_revenue_and_search_and_is_never_a_column():
    off = gen.simulate(15, n_geos=4, synergy=0.0, noise_sd=0.25)
    on = gen.simulate(15, n_geos=4, synergy=0.0, noise_sd=0.25, demand=DEMAND)
    assert "hidden_demand" not in off["truth"] and on["truth"]["hidden_demand"] == DEMAND
    assert list(on["rows"][0]) == list(off["rows"][0])          # no demand column
    moved = {k for a, b in zip(off["rows"], on["rows"]) for k in a if a[k] != b[k]}
    assert moved == {"revenue", "search_spend"}
    # Search follows demand: its log change against the switch-off data
    # moves with the hidden series.
    d = on["internal"]["demand"]
    ratio = np.array([[b["search_spend"] / a["search_spend"]
                       for a, b in zip(off["rows"], on["rows"]) if a["region"] == g]
                      for g in gen.GEO_NAMES[:4]])
    assert np.corrcoef(d.ravel(), np.log(ratio).ravel())[0, 1] > 0.99
    assert d.std() == pytest.approx(DEMAND["sd"], rel=0.35)
    # Revenue moves by the demand itself plus search's effect of its changed
    # spend (recomputed with the generator's adstock and curve), nothing else.
    inn = on["internal"]

    def col(ds, name):
        return np.array([[r[name] for r in ds["rows"] if r["region"] == g]
                         for g in gen.GEO_NAMES[:4]])

    def search_effect(ds):
        s = col(ds, "search_spend")
        sat = gen.logistic(gen.adstock(s, inn["alpha"]["search"]) / s.mean(axis=1, keepdims=True),
                           inn["lam"]["search"])
        return inn["beta_g"]["search"][:, None] * sat

    size = inn["size"][:, None]
    want = size * (d + search_effect(on) - search_effect(off))
    got = col(on, "revenue") - col(off, "revenue")
    assert np.abs(got - want).max() < 5          # CSV rounding (cents, spend to cents)
    assert np.abs(size * d).max() > 1_000        # the demand term itself is far larger
