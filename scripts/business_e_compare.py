"""Check a generator re-run against the published business E v6 files.

Text files (JSON, CSV) must match byte for byte once line endings are normalised
(the published zip has CRLF, the generator writes LF). Workbooks must match cell
for cell on every sheet.

    python scripts/business_e_compare.py WORK_DIR
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "business_e" / "source"

TEXT = {
    "work6/answer_key.json": "truth/answer_key_raw.json",
    "work6/experiments.json": "truth/experiments.json",
    "work6/experiment_results.json": "truth/experiment_results.json",
    "work6/crm_holdouts.json": "truth/crm_holdouts.json",
    "mmm/colab/mmm_model_data.csv": "data/model_ready/mmm_model_data.csv",
    "mmm/colab/mmm_brand_data.csv": "data/model_ready/mmm_brand_data.csv",
}
BOOKS = {
    "work2/Canadian_FMCG_MMM_Synthetic_Dataset_2024-2026_v6.xlsx":
        "data/raw/Canadian_FMCG_MMM_Synthetic_Dataset_2024-2026_v6.xlsx",
    "mmm/out/Canadian_FMCG_MMM_Clean_2024-2026.xlsx":
        "data/clean/Canadian_FMCG_MMM_Clean_2024-2026_v6.xlsx",
}


def norm(b: bytes) -> bytes:
    return b.replace(b"\r\n", b"\n")


def compare_text(a: Path, b: Path) -> dict:
    x, y = norm(a.read_bytes()), norm(b.read_bytes())
    if x == y:
        return {"match": True}
    xl, yl = x.split(b"\n"), y.split(b"\n")
    diff = [i for i in range(min(len(xl), len(yl))) if xl[i] != yl[i]]
    return {"match": False, "lines": [len(xl), len(yl)], "differing_lines": len(diff),
            "first": [diff[0] + 1, xl[diff[0]][:160].decode(errors="replace"),
                      yl[diff[0]][:160].decode(errors="replace")] if diff else None}


def compare_book(a: Path, b: Path) -> dict:
    import openpyxl
    wa = openpyxl.load_workbook(a, read_only=True, data_only=True)
    wb = openpyxl.load_workbook(b, read_only=True, data_only=True)
    out = {"sheets": [wa.sheetnames, wb.sheetnames] if wa.sheetnames != wb.sheetnames else wa.sheetnames}
    cells = bad = 0
    first = {}
    for name in wa.sheetnames:
        if name not in wb.sheetnames:
            continue
        ra = list(wa[name].iter_rows(values_only=True))
        rb = list(wb[name].iter_rows(values_only=True))
        n = 0
        if len(ra) != len(rb):
            first.setdefault(name, f"rows {len(ra)} vs {len(rb)}")
        for i, (p, q) in enumerate(zip(ra, rb)):
            for j in range(max(len(p), len(q))):
                u = p[j] if j < len(p) else None
                v = q[j] if j < len(q) else None
                cells += 1
                if u != v:
                    n += 1
                    first.setdefault(name, [i + 1, j + 1, repr(u)[:80], repr(v)[:80]])
        bad += n
        if n:
            out.setdefault("differing_by_sheet", {})[name] = n
    out.update(cells=cells, differing_cells=bad, first=first or None,
               match=bad == 0 and wa.sheetnames == wb.sheetnames and not first)
    return out


def main(work: Path) -> dict:
    res = {}
    for k, v in TEXT.items():
        res[k] = compare_text(work / k, SRC / v)
    for k, v in BOOKS.items():
        res[k] = compare_book(work / k, SRC / v)
    res["all_match"] = all(r["match"] for r in res.values() if isinstance(r, dict))
    return res


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(json.dumps(main(Path(sys.argv[1])), indent=1))
