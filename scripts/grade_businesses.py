"""Grade businesses D and E (Phase 3) and write grades.json and grades_summary.md next to each
dataset, with the code the grade_models tool runs (grading.write_grades) and each dataset's
grading.json. Reads no truth file; validation is scripts/validate_grades.py.

    python scripts/grade_businesses.py [business_d|business_e ...]
"""
from __future__ import annotations

import sys
from pathlib import Path

from rapid_mmm.grading import load_exclusions, load_manifest, write_grades

ROOT = Path(__file__).resolve().parents[1]

DATASETS = ("business_d", "business_e")


def models_for(name: str) -> dict:
    return load_manifest(ROOT / "data" / name)[1]


def main(names: list[str]) -> None:
    for name in names or list(DATASETS):
        d = ROOT / "data" / name
        diag_cfg, models = load_manifest(d)
        res, _ = write_grades(diag_cfg, models, d, root=ROOT, exclude=load_exclusions(d))
        print(f"{(d / 'grades.json').relative_to(ROOT)}: "
              + ", ".join(f"{c} {h.get('roi_grade') or '-'}/{h.get('curve_grade') or '-'}"
                          for c, h in res["headline"].items()))


if __name__ == "__main__":
    main(sys.argv[1:])
