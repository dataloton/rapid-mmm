"""Business F: a synthetic business planned so the data can tell the
channels apart (scripts/generate_business_f.py, seed 20261215), fitted with
hb and PyMC-Marketing as configured, with a holdout from 2025-10-06 to 2025-12-22 (12 weeks).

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
    """Both fits healthy, the predictive check passes (coverage 10 of 12;
    holdout WMAPE over 1.5x in-sample but under 5%, Amendment A), and every
    channel is B: no experiment backing on all four, and on social the
    ranges overlap by less than half too (inconclusive, Amendment B)."""
    g = json.loads((F / "grades.json").read_text(encoding="utf-8"))
    assert g["healthy_models"] == ["hb_fit", "pymc_fit"]
    for m, v in g["models"].items():
        ppc = v["predictive_check"]
        assert (ppc["level"], ppc["coverage"]["status"], ppc["wmape"]["status"]) == ("pass", "pass", "pass")
        assert ppc["coverage"]["weeks"] == 12            # 2025-10-06 to 2025-12-22
        for ch, row in v["channels"].items():
            comps = {k: c["level"] for k, c in row["components"].items()}
            assert (row["roi_grade"], row["curve_grade"]) == ("B", "B"), (m, ch)
            assert comps["experiment"] is None and comps.pop("experiment", None) is None
            if ch == "social":
                assert row["set_by"] == ["agreement", "no experiment backing"], (m, row["set_by"])
                assert comps.pop("agreement") == "B"
            else:
                assert row["set_by"] == ["no experiment backing"], (m, ch, row["set_by"])
            assert set(comps.values()) == {"A"}, (m, ch, comps)
    assert {c: (h["roi_grade"], h["curve_grade"]) for c, h in g["headline"].items()} == \
        dict.fromkeys(("tv", "olv", "search", "social"), ("B", "B"))


def test_the_summary_file_is_the_summary_of_grades_json():
    from rapid_mmm.grades import summary_markdown

    g = json.loads((F / "grades.json").read_text(encoding="utf-8"))
    text = (F / "grades_summary.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert text == summary_markdown(g)
