"""Grade businesses D and E (Phase 3) and write grades.json and grades_summary.md next to each
dataset. Reads no truth file; validation is scripts/validate_grades.py.

    python scripts/grade_businesses.py [business_d|business_e ...]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from rapid_mmm.grades import summary_markdown
from rapid_mmm.grading import grade_dataset

ROOT = Path(__file__).resolve().parents[1]

DATASETS = {
    "business_d": {
        "hb_plan": {"config": "configs/hb_plan.json"},
        "pymc_plan": {"config": "configs/pymc_plan.json"},
        "meridian_plan_11c": {"config": "configs/meridian_plan_11c.json"},
    },
    "business_e": {
        "hb_fit": {"config": "configs/hb.json"},
        "pymc_fit": {"config": "configs/pymc.json"},
        "meridian_fit": {"config": "configs/meridian.json"},
        "meridian_calibrated": {"config": "configs/meridian_calibrated.json",
                                "uncalibrated": "meridian_fit"},
    },
}


def models_for(name: str) -> dict:
    d = ROOT / "data" / name
    out = {}
    for m, spec in DATASETS[name].items():
        out[m] = {"export": d / m, "config": d / spec["config"]}
        if spec.get("uncalibrated"):
            out[m]["uncalibrated"] = d / spec["uncalibrated"]
    return out


def main(names: list[str]) -> None:
    for name in names or list(DATASETS):
        d = ROOT / "data" / name
        res = grade_dataset(d / "diagnosis" / "config.json", models_for(name))
        res["dataset"] = f"data/{name}"
        for m in res["models"].values():
            m["export"] = str(Path(m["export"]).resolve().relative_to(ROOT)).replace("\\", "/")
        out = d / "grades.json"
        text = json.dumps(res, indent=1, default=float) + "\n"
        out.write_text(text, encoding="utf-8", newline="\n")
        # The summary is built from the file's own data, by the function the grades tool uses.
        (d / "grades_summary.md").write_text(summary_markdown(json.loads(text)), encoding="utf-8",
                                             newline="\n")
        print(f"{out.relative_to(ROOT)}: "
              + ", ".join(f"{c} {h.get('roi_grade') or '-'}/{h.get('curve_grade') or '-'}"
                          for c, h in res["headline"].items()))


if __name__ == "__main__":
    main(sys.argv[1:])
