"""The packaged sample gains weekly geo data (F06, option A, approved
2026-12-13), so test design works out of the box.

Conditions: reuse existing synthetic data (business C's history, from
scripts/generate_business_c.py with its recorded seed, unchanged); only add
data, so every file the sample already had keeps its hash; the geo tools
succeed on the sample.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# sha256 of each file as committed at 32ee86d (origin/main before v0.12):
# the 22 files the packaged sample held, and the business C history it now
# reuses. None may change, except robyn_sample/model_info.json: its holdout
# wording was corrected on purpose on 2026-12-23 (see REWORDED).
BEFORE = {
    "data/arima_sample/holdout_forecast.csv": "67208152fd0c5455547357f256e65ff2eacf2c1aa86699c8c27ed959398ee2b7",
    "data/arima_sample/model_info.json": "1d7a117444f1d8395b89723fe6d28f61bedb978caf42b797277f11756411d5ae",
    "data/business_c/weekly.csv": "9646150f64c4d30bec0fb5fd738f034cc6e477c638dff469f1c547d72be2a6c4",
    "data/meridian_sample/channel_summary.csv": "cd5415ea6efcd28f85565ab3e4c7380915e88b70c250a38928c919fb8c4ad7b0",
    "data/meridian_sample/holdout_predictions.csv": "33efe8a1c1700059ee957a7f16a29ed5c8d633c785391a9a46eb796285494bb0",
    "data/meridian_sample/interactions.csv": "1827910c7d3413e68aceb57bd42caf5cf47f87e233751ecfbe7556646d0e2a0d",
    "data/meridian_sample/model_info.json": "31e83a3c5c4072a61acc3d49a9f8cc31dcec73e7263bd8bd7970766cbe491490",
    "data/meridian_sample/response_curve_draws.csv": "91fec4d8944c74fe8a1ceff93bdfadca422dcfd833f2af253a465b3dcca0f4d0",
    "data/meridian_sample/response_curves.csv": "f9601dd011f9302af3bed9c872c864377a128b8081494cb9fd3db7b51b14c130",
    "data/models.json": "f05d0ddff3896596fabbdbe248b8ac9b8a637a2ade36379221f8a9a422250fb0",
    "data/mta_sample/attribution.csv": "69cd102f7b38931df4520b876b6341713090db69fd28c0d7c6cb05ea4f341e8b",
    "data/mta_sample/model_info.json": "dbdb801fba5309aa90416059b0e00ff633fe28c601eda3f21c616bb7a4e6f5ad",
    "data/pymc_sample/channel_summary.csv": "180cb6994a14e99c5eac5aa37a614797b4bd6365a6978101c98bfb39da8a97e8",
    "data/pymc_sample/holdout_predictions.csv": "cbd848f05310b8f7c619cb18059dda50131ab64c3458390ac73ecd470dfb1053",
    "data/pymc_sample/model_info.json": "4bbd14e58bc931025d86bd8dbf609f1b769e8415d57d81271e1f5e8019fd632e",
    "data/pymc_sample/response_curve_draws.csv": "3eaef038d796237433b8e4512beb60141dfed1eae2c3eee0b52036729a9d8d92",
    "data/pymc_sample/response_curves.csv": "caef38d14f46d083d3d478f63015b583e13fa40b7f0e8737cbf607e3cfc2c906",
    "data/report.json": "1d952213c648729086165f81186e6ad7c1b148c6eae2e41a45ba5e24364ea761",
    "data/robyn_sample/channel_summary.csv": "f6de52eed3448c24ae603e832257ee5c2015cb53773af8d3dcaa17e270f41162",
    "data/robyn_sample/holdout_predictions.csv": "8160d62deeb1572bf931e9d9ae3390b94a0b9edf3a6eebc00d52f9bde5be78cb",
    "data/robyn_sample/model_info.json": "663073ab960e1025122862fdc1a3ed5c516609470dae94b2d40b9efebe2fc591",
    "data/robyn_sample/response_curve_draws.csv": "7ef7be882726373f104fd824ab513f62ad3e0e34acde1e1a6de55976e4ae98bb",
    "data/robyn_sample/response_curves.csv": "2a7df45805e4a8d360e100ada44b5cd2805e760c1538911572f3daf279a93e29",
}
ADDED = {"data/workspace.json"}
# robyn_sample/model_info.json at 32ee86d, and each corrected sentence with
# the one it replaced: Robyn's error_score uses the test weeks too.
REWORDED = "52a5b534b6ec8a7e6df55f06902ce55a0b3139521182787c6c597f4a6f38523a"
WORDING = {
    " The final model was also picked by Robyn's error_score, which in Robyn 3.12.1 uses the error on the "
    "weeks reported as the test, so none of the held-out weeks is unseen.": ("", 2),
    "Robyn's search used the first 4 held-out weeks (validation), so only the last 5 are reported.": (
        "Robyn chose models on the first half of the configured holdout (validation), so only the "
        "second half is reported.", 1),
}


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def packaged_files() -> set[str]:
    """Every file the wheel's sample_data is built from, as repository paths."""
    import tomllib
    force = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    out = set()
    for src in force:
        p = ROOT / src
        out |= ({f.relative_to(ROOT).as_posix() for f in p.rglob("*") if f.is_file()}
                if p.is_dir() else {src})
    return out


def test_every_file_already_there_keeps_its_hash():
    changed = {rel: _sha(rel) for rel in BEFORE if _sha(rel) != BEFORE[rel]}
    assert changed == {}, f"changed: {sorted(changed)}"


def test_only_the_wording_of_the_robyn_sample_changed():
    """With the old sentences put back it is the old file, byte for byte, so
    no number moved."""
    text = (ROOT / "data/robyn_sample/model_info.json").read_bytes().decode("utf-8")
    for new, (old, times) in WORDING.items():
        assert text.count(new) == times, new
        text = text.replace(new, old)
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == REWORDED


def test_the_sample_only_gains_the_workspace_and_the_reused_history():
    # v0.12 also packages business C as the default sample (approved
    # 2026-12-13), all inside data/business_c; test_packaging checks its
    # files. From 2026-12-19 business F, the default, is packaged the same
    # way, inside data/business_f. Sample A's part is as F06 left it.
    business_c = {f for f in packaged_files() if f.startswith("data/business_c/")}
    business_f = {f for f in packaged_files() if f.startswith("data/business_f/")}
    assert packaged_files() - (business_c - set(BEFORE)) - business_f == set(BEFORE) | ADDED
    assert len(BEFORE) == 23                   # 22 sample files + business C's history


def test_the_geo_data_is_business_c_from_its_seeded_generator(monkeypatch):
    # The generator lives in scripts/, which is on the path only when another
    # test has put it there: put it there for this test, so it runs alone.
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    spec = json.loads((ROOT / "data" / "workspace.json").read_text(encoding="utf-8"))
    assert spec["geo_data"]["csv"] == "business_c/weekly.csv"
    assert spec["geo_data"] == json.loads(
        (ROOT / "data" / "business_c" / "workspace.json").read_text(encoding="utf-8"))["geo_data"] | {
        "csv": "business_c/weekly.csv"}
    import generate_business_c as gen
    assert (gen.SEED, gen.TEST_SEED) == (9101, 9102)
    assert "SEED 9101" in spec["about"]
    from rapid_mmm.geo_data import load_workspace_panel
    panel = load_workspace_panel(ROOT / "data", env={})
    assert (len(panel.geos), panel.n_weeks) == (16, 104)
    assert set(panel.spend) == {"search", "social", "tv"}


def test_the_geo_tools_work_on_the_sample(monkeypatch):
    """F06: on the sample, design_experiment and recommend_next_measurement
    now return a design instead of the missing-geo-data error."""
    for k in ("MMM_MODELS", "MMM_GEO_DATA", "MMM_EXPERIMENTS"):
        monkeypatch.delenv(k, raising=False)
    from rapid_mmm import server
    from rapid_mmm.models import SAMPLE_A_DIR
    monkeypatch.setenv("MMM_DATA_DIR", str(SAMPLE_A_DIR))
    server.get_models.cache_clear()
    try:
        design = server.design_experiment(channel="tv")
        ranked = server.recommend_next_measurement()
    finally:
        server.get_models.cache_clear()
    assert design["channel"] == "tv" and len(design["geos"]["treatment"]) == 8
    assert ranked["candidates"] and ranked["candidates"][0]["channel"] in {"tv", "search", "social"}
    # Launch gate 10: the sample says it's an illustration, first and in one line
    for out in (design, ranked):
        assert next(iter(out)) == "sample_data_note"
        assert out["sample_data_note"] == server.SAMPLE_GEO_NOTE
        assert "\n" not in out["sample_data_note"]
        assert "illustration, not a recommendation" in out["sample_data_note"]


def test_no_sample_note_on_a_users_own_data(tmp_path, monkeypatch):
    """The same models and geo data, in the user's own folder: no sample
    note, because it isn't the bundled sample any more."""
    import shutil
    from rapid_mmm import server
    from rapid_mmm.models import SAMPLE_A_DIR
    mine = tmp_path / "my_models"
    mine.mkdir()
    listed = json.loads((SAMPLE_A_DIR / "models.json").read_text(encoding="utf-8"))
    shutil.copy(SAMPLE_A_DIR / "models.json", mine)
    for folder in listed.values():
        shutil.copytree(SAMPLE_A_DIR / folder, mine / folder)
    shutil.copy(SAMPLE_A_DIR / "workspace.json", mine)
    (mine / "business_c").mkdir()
    shutil.copy(SAMPLE_A_DIR / "business_c" / "weekly.csv", mine / "business_c")
    for k in ("MMM_MODELS", "MMM_GEO_DATA", "MMM_EXPERIMENTS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MMM_DATA_DIR", str(mine))
    server.get_models.cache_clear()                  # the models are cached per process
    try:
        design = server.design_experiment(channel="tv")
        ranked = server.recommend_next_measurement()
    finally:
        server.get_models.cache_clear()
    assert design["geos"]["treatment"] and ranked["candidates"]
    assert "sample_data_note" not in design and "sample_data_note" not in ranked


def test_no_sample_note_on_business_c_whose_geo_data_matches_its_models(monkeypatch):
    """Business C's models were fitted on its own weekly geo data, so a design
    there isn't sample A's mismatch: no illustration line."""
    from rapid_mmm import server
    from rapid_mmm.models import SAMPLE_A_DIR
    for k in ("MMM_MODELS", "MMM_GEO_DATA", "MMM_EXPERIMENTS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MMM_DATA_DIR", str(SAMPLE_A_DIR / "business_c"))
    server.get_models.cache_clear()
    try:
        design = server.design_experiment(channel="tv")
        ranked = server.recommend_next_measurement()
    finally:
        server.get_models.cache_clear()
    assert design["geos"]["treatment"] and ranked["candidates"]
    assert "sample_data_note" not in design and "sample_data_note" not in ranked
