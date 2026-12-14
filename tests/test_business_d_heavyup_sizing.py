"""data/business_d/heavyup_sizing.json is what scripts/business_d_heavyup_sizing.py
writes from the committed data and code, and the plan's table is rendered
from it.

- The file records no local path, and the inputs it was built from are
  unchanged (sha256 of the code, D's data and the three exports).
- Every row's true lift matches the generator, recomputed noise-free for
  the row's treated geos; the base design is recomputed in full (groups,
  false positive rate, the null's spread and each assurance).
- Its flags follow from its figures and the bar: within the per-dollar
  cap, meets the bar, and whether any design does.
- The plan's sizing table is ``render_table`` of the file, character for
  character.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import business_d_heavyup_sizing as hs  # noqa: E402
from test_portable_paths import LOCAL_PATH  # noqa: E402

OUT = ROOT / "data" / "business_d" / "heavyup_sizing.json"
PLAN = ROOT / "docs" / "fitting_plans" / "v0.11_plan.md"


@pytest.fixture(scope="module")
def doc():
    return json.loads(OUT.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def sizer():
    return hs.Sizer()


def test_the_file_records_no_local_path(doc):
    text = OUT.read_text(encoding="utf-8")
    assert not LOCAL_PATH.search(text)
    for p in [*doc["inputs_sha256"], *doc["engines"].values()]:
        assert not Path(p).is_absolute() and (ROOT / p).exists(), p


def code_updates() -> list[dict]:
    """Dated notes beside the record, each listing inputs whose code changed
    without changing what they compute (proved in the note). The record
    itself is historical and isn't regenerated."""
    return [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(OUT.parent.glob("heavyup_sizing_code_update_*.json"))]


def test_the_inputs_are_unchanged(doc):
    """Each input's hash is the record's, or the one a dated note gives for
    it. A real change to the calculations still fails the recomputation
    tests below, which compare against the record."""
    accepted = {p: {h} for p, h in doc["inputs_sha256"].items()}
    for note in code_updates():
        assert note["reason"] and note["proof"]["identical"] is True, note["date"]
        for p, h in note["inputs_sha256"].items():
            assert p in accepted, f"{note['date']} names {p}, which the record doesn't hash"
            accepted[p].add(h)
    now = hs.input_hashes()
    assert set(now) == set(accepted)
    changed = {p: h for p, h in now.items() if h not in accepted[p]}
    assert not changed, ("inputs changed since the record and since any dated note: "
                         f"{sorted(changed)}")


def test_the_rows_are_the_scripts_designs(doc):
    got = [(r["lever"], r["design"], r["first_week_2026"], r["weeks"], r["factor"],
            r["cooldown_weeks"], r["seed"], r["geo_pool"]) for r in doc["rows"]]
    want = [(lv, lb, wk, n, f, c, s, p or 18) for lv, lb, wk, n, f, c, s, p in hs.DESIGNS]
    assert got == want


def test_every_true_lift_matches_the_generator(doc, sizer):
    for r in doc["rows"]:
        t = sizer.truth(sizer.span(r["first_week_2026"], r["weeks"]), r["factor"],
                        r["cooldown_weeks"], r["treated"])
        for k, v in t.items():
            assert v == pytest.approx(r["truth"][k], rel=1e-9), (r["design"], k)


def test_the_base_design_recomputes(doc, sizer):
    i = next(i for i, d in enumerate(hs.DESIGNS) if d[1].endswith("(base)"))
    want = doc["rows"][i]
    got = sizer.size(*hs.DESIGNS[i], n_sims=doc["n_sims"])
    assert got["treated"] == want["treated"] and got["control"] == want["control"]
    for k in ("rope", "false_positive_rate", "null_predictive_sd", "assurance_truth",
              "lift_over_null_sd"):
        assert got[k] == pytest.approx(want[k], rel=1e-9), k
    for e, v in want["engines"].items():
        assert got["engines"][e]["assurance"] == pytest.approx(v["assurance"], rel=1e-9), e
        assert got["engines"][e]["expected_lift"] == pytest.approx(v["expected_lift"], rel=1e-9)


def test_the_flags_follow_from_the_figures(doc):
    bar = doc["bar"]
    for r in doc["rows"]:
        assert r["within_per_dollar_cap"] == (r["truth"]["per_dollar"] <= bar["per_dollar_cap"])
        passes = (r["false_positive_rate"] <= bar["max_false_positive_rate"]
                  and r["assurance_truth"] >= bar["min_assurance"]
                  and all(e["assurance"] >= bar["min_assurance"] for e in r["engines"].values()))
        assert r["meets_bar"] == passes, r["design"]
    assert doc["any_meets_bar"] == any(r["meets_bar"] for r in doc["rows"])
    from rapid_mmm.design import MAX_FPR, TARGET_ASSURANCE
    assert (bar["min_assurance"], bar["max_false_positive_rate"]) == (TARGET_ASSURANCE, MAX_FPR)


def test_the_plans_table_is_rendered_from_the_file(doc):
    plan = PLAN.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert hs.render_table(doc) in plan
