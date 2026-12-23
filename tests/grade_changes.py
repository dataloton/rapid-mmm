"""Businesses D's and E's committed grades against a fresh grading.

Until 2026-12-15 grades.json and grades_summary.md were the v0.10 records,
and a fresh grading could differ from them only as the v0.12 changes below
said. On 2026-12-15 I regenerated them to the current code (the commit
lists every difference), so a fresh grading must now equal them exactly.
The changes' own properties are still checked on the fresh grading:

1. A check that can't be done caps a grade where weak measured evidence
   would, and "set by" names it. On D and E the one such check that shows
   is the predictive check (no export has a holdout): its reason is on
   exactly the rows graded C, the level it caps at. No convergence-status
   reason appears (neither business has a model without a sampler status).
2. Grading leaves D's Meridian 11C out of the agreement pool, because it was
   fitted on a preprocessed file (data/business_d/note_2026-12-13_meridian_input.md).
   Meridian's rows graded C then name "agreement not assessed: <why>"
   instead of "agreement"; hb_plan's and pymc_plan's TV rows lose
   "agreement" (the two agree); TV's action becomes "run flights in
   off-peak weeks, or run a test"; and D's agreement components compare two
   models instead of three.

3. Each row gains "also_limited_by": the caps that apply but don't decide
   the grade. Each must be a known cap, looser than the row's grade.
4. (2026-12-14) Each model's health gains "unknown" (False on D and E),
   and an MCMC export without bulk ESS gains an "Effective sample size"
   check at REVIEW ("not assessed"). No status or verdict moves.
5. (2026-12-15, v0.12 audit item 36) A dataset with no experiments folder
   gains not_assessed["experiments"], saying where grading looked: D has
   none, E has one. Each channel's experiment reason stays as recorded.

Any difference from the record, text included, fails.
"""

from __future__ import annotations

import copy
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PPC = "predictive check not assessed: the export has no holdout"
GRADES = ("roi_grade", "curve_grade")

D_LEFT_OUT = "meridian_plan_11c"


def d_agreement_not_assessed() -> str:
    """The reason Meridian's rows give, built the way grading builds it."""
    from rapid_mmm.compare import preprocessed
    from rapid_mmm.results import MMMResults
    d = ROOT / "data" / "business_d"
    models = {D_LEFT_OUT: MMMResults.load(d / "meridian_plan_11c"), "hb_plan": MMMResults.load(d / "hb_plan")}
    return "agreement not assessed: " + preprocessed(models)[D_LEFT_OUT]


TWO_CAPS_MAIN = "agreement not assessed: one healthy engine"
TWO_CAPS_ALSO = "no experiment backing"


def give_two_caps(g: dict, channel: str) -> dict:
    """g (a grades.json) with the channel's headline reasons replaced by
    those of a row with two caps, graded by grade_channel itself: agreement
    not assessed (C) decides, and no experiment backing (B) also applies."""
    from rapid_mmm.grades import grade_channel
    row = grade_channel({"convergence": "A", "identifiability": "A", "agreement": None,
                         "experiment": None, "kb": "A"},
                        not_assessed_why={"agreement": "one healthy engine"})
    assert (row["roi_grade"], row["set_by"], row["also_limited_by"]) == ("C", [TWO_CAPS_MAIN], [TWO_CAPS_ALSO])
    h = g["headline"][channel]
    h["set_by"] = {m: list(row["set_by"]) for m in h["set_by"]}
    h["also_limited_by"] = {m: list(row["also_limited_by"]) for m in h["set_by"]}
    return g


def diff_paths(fresh, committed, path="$") -> dict[str, tuple]:
    """Every leaf where the two differ, as {path: (committed, fresh)}; a key
    on one side only is reported at the dict's path plus the key."""
    out: dict[str, tuple] = {}
    if isinstance(fresh, dict) and isinstance(committed, dict):
        for k in sorted(set(fresh) | set(committed)):
            p = f"{path}.{k}"
            if k not in fresh or k not in committed:
                out[p] = (committed.get(k), fresh.get(k))
            else:
                out.update(diff_paths(fresh[k], committed[k], p))
    elif isinstance(fresh, list) and isinstance(committed, list) and len(fresh) == len(committed):
        for i, (a, b) in enumerate(zip(fresh, committed)):
            out.update(diff_paths(a, b, f"{path}[{i}]"))
    elif isinstance(fresh, float) and isinstance(committed, float):
        if not (math.isclose(fresh, committed, rel_tol=1e-9, abs_tol=1e-12)
                or (fresh != fresh and committed != committed)):
            out[path] = (committed, fresh)
    elif fresh != committed:
        out[path] = (committed, fresh)
    return out


D_NO_EXPERIMENTS = "no experiments folder found (looked in data/business_d/experiments)"


# The caps a row can list under "also_limited_by" (new in v0.12), with the
# level each caps at: each must be looser than the row's grade.
CAP_LEVELS = {"no experiment backing": "B", "a shared blind spot": "C", PPC: "C", "Robyn": "C",
              "the model failed health": "D", "a validated experiment contradicts the model": "D"}


def _cap_level(reason: str) -> str | None:
    if reason.startswith("agreement not assessed: "):
        return "C"
    return CAP_LEVELS.get(reason)


def check(name: str, fresh: dict, committed: dict) -> None:
    # 0.12.2: graded_at is when grading ran, not what it found.
    fresh, committed = ({k: v for k, v in g.items() if k != "graded_at"} for g in (fresh, committed))
    # No grade changes.
    for m, mv in committed["models"].items():
        for ch, c in mv["channels"].items():
            for g in GRADES:
                assert fresh["models"][m]["channels"][ch][g] == c[g], (name, m, ch, g)
    for ch, h in committed["headline"].items():
        for g in GRADES:
            assert fresh["headline"][ch][g] == h[g], (name, ch, g)
    # The new reasons, on exactly the rows expected.
    agree_na = d_agreement_not_assessed() if name == "business_d" else None
    order = "ABCD"
    for m, mv in fresh["models"].items():
        for ch, row in mv["channels"].items():
            at_c = row["roi_grade"] == "C"
            assert (PPC in row["set_by"]) == at_c, (name, m, ch, row["set_by"])
            for reason in row["also_limited_by"]:          # secondary: known caps, looser than the grade
                level = _cap_level(reason)
                assert level and order.index(level) < order.index(row["roi_grade"]), (name, m, ch, reason)
                assert reason not in row["set_by"], (name, m, ch, reason)
            if agree_na:
                assert (agree_na in row["set_by"]) == (m == D_LEFT_OUT and at_c), (name, m, ch)
                if m == D_LEFT_OUT:
                    comp = row["components"]["agreement"]
                    assert comp["level"] is None and agree_na.endswith(comp["reason"]), (m, ch, comp)
    for s in (s for mv in fresh["models"].values() for r in mv["channels"].values() for s in r["set_by"]):
        assert not s.startswith("convergence not assessed"), (name, s)
    for ch, h in fresh["headline"].items():              # the headline's are its models' rows'
        if "set_by" in h:
            rows = {m: fresh["models"][m]["channels"][ch]["also_limited_by"] for m in h["set_by"]}
            assert h["also_limited_by"] == rows, (name, ch)
    if agree_na:
        hb_tv = fresh["models"]["hb_plan"]["channels"]["tv"]["components"]["agreement"]
        assert (hb_tv["level"], hb_tv["value"]["models"]) == ("A", ["hb_plan", "pymc_plan"]), hb_tv
    for m, mv in fresh["models"].items():                # change 4: no model's health is unknown
        assert mv["health"]["unknown"] is False, (name, m)
    # Change 5 (v0.12 audit, 2026-12-15): no registry is said, not silent.
    got = copy.deepcopy(fresh)
    na = got["not_assessed"].get("experiments")
    assert (na is None) == (name == "business_e"), (name, na)
    if na is not None:      # repository-relative, or the last two folders of a copy elsewhere
        assert na in (D_NO_EXPERIMENTS, D_NO_EXPERIMENTS.replace("data/", ".../")), na
        got["not_assessed"]["experiments"] = D_NO_EXPERIMENTS
    # Since 2026-12-15 the records are regenerated to the current code (the
    # commit that did it lists every difference), so everything else must
    # equal them exactly.
    diffs = diff_paths(got, committed)
    assert not diffs, f"{name}'s grades differ from the record: {sorted(diffs)[:5]}"
