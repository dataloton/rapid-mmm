"""Businesses D's and E's committed grades (v0.10) against a fresh grading.

grades.json and grades_summary.md are historical records and aren't
regenerated. Two v0.12 changes (both 2026-12-13) move what a fresh grading
writes, and a fresh grading may differ from the records only as they say:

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

No grade may change, and any other difference, text included, fails.
"""

from __future__ import annotations

import copy
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PPC = "predictive check not assessed: the export has no holdout"
GRADES = ("roi_grade", "curve_grade")

D_LEFT_OUT = "meridian_plan_11c"
D_POOL_ROWS = {("hb_plan", "tv"), ("pymc_plan", "tv")}      # plus every Meridian row
D_TV_ACTION = ("run a test", "run flights in off-peak weeks, or run a test")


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


def _strip(x, texts: set[str]):
    """x without the documented new reasons: as list items, and as binding
    entries whose reason is one of them."""
    if isinstance(x, list):
        return [_strip(i, texts) for i in x
                if not (isinstance(i, str) and i in texts)
                and not (isinstance(i, dict) and i.get("reason") in texts)]
    if isinstance(x, dict):
        return {k: _strip(v, texts) for k, v in x.items()}
    return x


def _d_pool_change(committed: dict) -> dict:
    """The record with change 2 applied by hand."""
    c = copy.deepcopy(committed)
    rows = D_POOL_ROWS | {(D_LEFT_OUT, ch) for ch in c["models"][D_LEFT_OUT]["channels"]}
    for m, ch in rows:
        row = c["models"][m]["channels"][ch]
        row["set_by"] = [s for s in row["set_by"] if s != "agreement"]
        head = c["headline"][ch]
        if m in head["set_by"]:                    # only models at the headline grade are listed
            head["set_by"][m] = [s for s in head["set_by"][m] if s != "agreement"]
        head["raise_grade"]["binding"] = [b for b in head["raise_grade"]["binding"]
                                          if not (b["model"] == m and b["reason"] == "disagreement")]
        row["components"].pop("agreement")
    for m, mv in c["models"].items():              # two models compared instead of three
        for row in mv["channels"].values():
            row["components"].pop("agreement", None)
    assert c["headline"]["tv"]["raise_grade"]["action"] == D_TV_ACTION[0]
    c["headline"]["tv"]["raise_grade"]["action"] = D_TV_ACTION[1]
    tv = next(r for r in c["raise_ranking"] if r["channel"] == "tv")
    assert tv["action"] == D_TV_ACTION[0]
    tv["action"] = D_TV_ACTION[1]
    return c


# The caps a row can list under "also_limited_by" (new in v0.12), with the
# level each caps at: each must be looser than the row's grade.
CAP_LEVELS = {"no experiment backing": "B", "a shared blind spot": "C", PPC: "C", "Robyn": "C",
              "the model failed health": "D", "a validated experiment contradicts the model": "D"}


def _cap_level(reason: str) -> str | None:
    if reason.startswith("agreement not assessed: "):
        return "C"
    return CAP_LEVELS.get(reason)


def check(name: str, fresh: dict, committed: dict) -> None:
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
    texts = {PPC} | ({agree_na} if agree_na else set())
    for s in (s for mv in fresh["models"].values() for r in mv["channels"].values() for s in r["set_by"]):
        assert not s.startswith("convergence not assessed"), (name, s)
    # Everything else exactly as recorded, after the documented changes.
    expected = _d_pool_change(committed) if agree_na else committed
    got = copy.deepcopy(_strip(fresh, texts))
    for ch, h in got["headline"].items():                # the headline's are its models' rows'
        if "set_by" in h:
            rows = {m: got["models"][m]["channels"][ch]["also_limited_by"] for m in h["set_by"]}
            assert h.pop("also_limited_by") == rows, (name, ch)
    for mv in got["models"].values():
        for row in mv["channels"].values():
            row.pop("also_limited_by")                     # checked above
            if agree_na:
                row["components"].pop("agreement")
    if agree_na:
        hb_tv = fresh["models"]["hb_plan"]["channels"]["tv"]["components"]["agreement"]
        assert (hb_tv["level"], hb_tv["value"]["models"]) == ("A", ["hb_plan", "pymc_plan"]), hb_tv
    # Change 4 (v0.12 sweep, 2026-12-14): health gains "unknown" (False for
    # every graded model), and an MCMC export with no bulk ESS gains an
    # "Effective sample size" check held at REVIEW (not assessed). Nothing
    # else in the health block may move: status and verdict stay as recorded.
    for m, mv in got["models"].items():
        h, rec = mv["health"], expected["models"][m]["health"]
        assert h.pop("unknown") is False, (name, m)
        if rec.get("min_ess_bulk") is None and "Effective sample size" not in rec["checks"]:
            assert h["checks"].pop("Effective sample size") == "REVIEW", (name, m)
    # Change 5 (v0.12 audit, 2026-12-15): no registry is said, not silent.
    na = got["not_assessed"].pop("experiments", None)
    assert (na is None) == (name == "business_e"), (name, na)
    if na is not None:      # repository-relative, or the last two folders of a copy elsewhere
        assert na in ("no experiments folder found (looked in data/business_d/experiments)",
                      "no experiments folder found (looked in .../business_d/experiments)"), na
    diffs = diff_paths(got, expected)
    assert not diffs, (f"{name}'s grades differ from the record beyond the 2026-12-13 changes: "
                       f"{sorted(diffs)[:5]}")
