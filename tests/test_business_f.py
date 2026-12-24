"""Business F: a synthetic business planned so the data can tell the
channels apart (scripts/generate_business_f.py, seed 20261215), fitted with
hb and PyMC-Marketing as configured and (from 0.12.2) Meridian on Colab,
with a holdout from 2025-10-06 to 2025-12-22 (12 weeks).

The committed data must come from the generator, every data check must
pass, and grades.json must be what grading writes today.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

pytest.importorskip("pandas")

from rapid_mmm import grading  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def test_the_generator_reproduces_the_committed_data(tmp_path, capsys):
    import generate_business_f as gen

    gen.main(tmp_path)
    capsys.readouterr()                       # the generator prints its truth; keep it off the log
    assert _sha(tmp_path / "weekly.csv") == _sha(F / "weekly.csv")
    assert _sha(tmp_path / "truth.json") == _sha(F / "truth.json")


def test_every_data_check_passes():
    """Every check passes; the only finding is the missing readiness
    questionnaire, and the experiment checks have no test to read."""
    from rapid_mmm.diagnose import diagnose

    d = diagnose(str(F / "diagnosis" / "config.json"))
    others = [c for c in d["checks"] if c["status"] != "pass"]
    assert [c["status"] for c in others] == ["not applicable", "warn"], others
    assert others[0]["finding"] == "No experiments are registered."
    assert others[1]["finding"].startswith("No readiness questionnaire"), others[1]


def test_the_committed_grades_are_a_fresh_grading():
    committed = json.loads((F / "grades.json").read_text(encoding="utf-8"))
    committed.pop("graded_at", None)               # when it ran, not what it found (a regrade adds it, 0.12.2)
    cfg, models = grading.load_manifest(F)
    fresh =json.loads(json.dumps(grading.grade_dataset(cfg, models), default=float))
    fresh["dataset"] = committed["dataset"]
    for m, v in fresh["models"].items():
        v["export"] = committed["models"][m]["export"]
    assert fresh == committed


def test_what_set_the_grades():
    """Every fit passes the predictive check (coverage 10 or 11 of 12; holdout
    WMAPE over 1.5x in-sample but under 5%, Amendment A). Search is C: since
    Meridian was added (2026-12-23) two models' ranges don't overlap. The
    rest are B: no experiment backing on all, ranges that overlap by less
    than half on TV and social (inconclusive, Amendment B), and Meridian's
    convergence at REVIEW for its divergences."""
    g = json.loads((F / "grades.json").read_text(encoding="utf-8"))
    assert g["healthy_models"] == ["hb_fit", "pymc_fit", "meridian_fit"]
    agreement = {"tv": "B", "olv": "A", "search": "C", "social": "B"}
    for m, v in g["models"].items():
        ppc = v["predictive_check"]
        assert (ppc["level"], ppc["coverage"]["status"], ppc["wmape"]["status"]) == ("pass", "pass", "pass")
        assert ppc["coverage"]["weeks"] == 12            # 2025-10-06 to 2025-12-22
        convergence = "B" if m == "meridian_fit" else "A"
        for ch, row in v["channels"].items():
            comps = {k: c["level"] for k, c in row["components"].items()}
            want = "C" if ch == "search" else "B"
            assert (row["roi_grade"], row["curve_grade"]) == (want, want), (m, ch)
            assert comps["experiment"] is None and comps.pop("experiment", None) is None
            assert comps.pop("agreement") == agreement[ch], (m, ch)
            assert comps.pop("convergence") == convergence, (m, ch)
            assert set(comps.values()) == {"A"}, (m, ch, comps)
            if ch == "search":
                assert row["set_by"] == ["agreement"], (m, row["set_by"])
                assert row["also_limited_by"] == ["no experiment backing"], (m, row["also_limited_by"])
            else:
                assert row["set_by"] == [*(["convergence"] if convergence == "B" else []),
                                         *(["agreement"] if agreement[ch] == "B" else []),
                                         "no experiment backing"], (m, ch, row["set_by"])
    assert {c: (h["roi_grade"], h["curve_grade"]) for c, h in g["headline"].items()} == \
        {"tv": ("B", "B"), "olv": ("B", "B"), "search": ("C", "C"), "social": ("B", "B")}


def test_meridian_is_usable_with_caution_for_its_divergences_only():
    """The one check at REVIEW is the 12 divergent draws; R-hat and ESS pass."""
    from rapid_mmm.results import MMMResults

    r = MMMResults.load(F / "meridian_fit")
    health = r.model_health()
    assert health["verdict"] == "Usable with caution"
    raw = json.loads((F / "meridian_fit" / "model_info.json").read_text(encoding="utf-8"))["health"]
    assert (raw["divergences"], raw["draws"]) == (12, 4000)
    assert {c["name"] for c in raw["checks"] if c["status"] != "PASS"} == {"Divergences"}


def test_search_is_where_the_models_disagree_and_a_geo_test_is_the_next_step():
    """Meridian's search range (4.21-6.42) clears hb's (3.01-4.05), so the
    models disagree and the grade's next step is a geo test, not a refit."""
    from rapid_mmm.compare import compare_models
    from rapid_mmm.results import MMMResults

    out = compare_models({m: MMMResults.load(F / m) for m in ("hb_fit", "pymc_fit", "meridian_fit")})
    row = next(r for r in out["channels"] if r["channel"] == "search")
    assert row["verdict"] == "disagree"
    lo = row["models"]["meridian_fit"]["roi_ci"][0]
    assert lo > row["models"]["hb_fit"]["roi_ci"][1] and lo > row["models"]["pymc_fit"]["roi_ci"][1]
    h = json.loads((F / "grades.json").read_text(encoding="utf-8"))["headline"]["search"]
    assert h["next_step"] == "A geo test settles which is closer."


def test_the_meridian_config_is_the_one_the_committed_fit_ran():
    """configs/meridian.json hashes to the config in the export's fit record
    (TUNE 2000, 2 seasonal pairs, train-only KPI scaling), so grading reads
    the settings that were fitted, not the example's defaults."""
    from rapid_mmm.export_common import config_sha256

    cfg = json.loads((F / "configs" / "meridian.json").read_text(encoding="utf-8"))
    info = json.loads((F / "meridian_fit" / "model_info.json").read_text(encoding="utf-8"))
    assert config_sha256(cfg) == info["fit_identity"]["config_sha256"]
    assert (cfg["sampling"]["n_adapt"], cfg["seasonal_controls"]) == (2000, 2)


def test_what_the_sample_note_says_about_the_truth():
    """The note quotes the planted returns and says Meridian's search and TV
    ranges sit above them; the other two models' ranges hold both."""
    from rapid_mmm.results import MMMResults
    from rapid_mmm.server import DEFAULT_SAMPLE_NOTE

    truth = json.loads((F / "truth.json").read_text(encoding="utf-8"))["roi_switch_off"]
    assert (truth["search"], truth["tv"]) == (3.4, 2.6)
    assert "search is 3.4 and TV 2.6, and Meridian's ranges sit above both (TV 2.81)" in DEFAULT_SAMPLE_NOTE
    ci, roi = {}, {}
    for m in ("hb_fit", "pymc_fit", "meridian_fit"):
        r = MMMResults.load(F / m)
        for ch in truth:
            row = r.channel_roi(ch)
            ci[m, ch], roi[m, ch] = row["roi_ci"], row["roi"]
    for ch in ("search", "tv"):
        assert ci["meridian_fit", ch][0] > truth[ch]
        for m in ("hb_fit", "pymc_fit"):
            assert ci[m, ch][0] <= truth[ch] <= ci[m, ch][1], (m, ch)
    assert f"{roi['meridian_fit', 'tv']:.2f}" == "2.81"
    for m, name in (("meridian_fit", "Meridian's return is"), ("hb_fit", "hb's"), ("pymc_fit", "PyMC-Marketing's")):
        assert f"{name} {roi[m, 'search']:.2f}" in DEFAULT_SAMPLE_NOTE, m
    assert round(100 * (1 - roi["meridian_fit", "olv"] / truth["olv"])) == 6


def test_the_summary_file_is_the_summary_of_grades_json():
    from rapid_mmm.grades import summary_markdown

    g = json.loads((F / "grades.json").read_text(encoding="utf-8"))
    text = (F / "grades_summary.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert text == summary_markdown(g)
