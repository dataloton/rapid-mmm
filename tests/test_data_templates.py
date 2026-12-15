"""The data templates (templates/data/) and docs/data_requirements.md agree
with what diagnose_data checks: merged as the doc says, the templates pass
every structure check but history (they are six weeks, to show the shape),
the brand-health columns arrive as declared mediators, and the experiments
template reads into registry records the readout check uses."""

from __future__ import annotations

import csv
import json
import re
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "templates" / "data"
DOC = ROOT / "docs" / "data_requirements.md"
WEEKLY = ("weekly_media.csv", "weekly_sales.csv", "weekly_controls.csv", "brand_health.csv")

pd = pytest.importorskip("pandas")


def merged(folder: Path) -> Path:
    """The doc's merge: every weekly file on date and geo, into weekly.csv."""
    frames = [pd.read_csv(T / f) for f in WEEKLY]
    df = frames[0]
    for f in frames[1:]:
        df = df.merge(f, on=["date", "geo"], how="outer", validate="one_to_one")
    shutil.copy(T / "config.json", folder / "config.json")
    df.to_csv(folder / "weekly.csv", index=False, lineterminator="\n")
    return folder / "config.json"


def by_check(res):
    return {c["check"]: c for c in res["checks"]}


def test_templates_pass_the_structure_checks(tmp_path):
    from rapid_mmm import diagnose as dg

    res = by_check(dg.diagnose(merged(tmp_path), experiments=tmp_path / "none"))
    structure = {k: c["status"] for k, c in res.items() if k.startswith("structure.")}
    assert structure.pop("structure.history") == "block"          # six weeks: the shape only
    assert set(structure.values()) == {"pass"}, structure
    # Brand health arrives as declared mediators, not as controls.
    from rapid_mmm.diagnose import checks as ck

    p = ck.load(tmp_path / "config.json")
    assert p.mediators == ["awareness", "consideration"] and not set(p.mediators) & set(p.controls)
    assert set(p.mediators) <= set(p.df.columns)


def test_every_template_column_is_documented_and_used():
    doc = DOC.read_text(encoding="utf-8")
    cfg = json.loads((T / "config.json").read_text(encoding="utf-8"))
    used = {cfg["date_column"], cfg["geo_column"], cfg["target_column"], *cfg["channel_columns"],
            *cfg["control_columns"], *cfg["diagnosis"]["mediators"]}
    for f in WEEKLY + ("experiments.csv",):
        assert f"`{f}`" in doc, f
        with open(T / f, newline="", encoding="utf-8") as fh:
            header = next(csv.reader(fh))
        for col in header:
            assert re.search(rf"`{re.escape(col)}`", doc), (f, col)
            if f in WEEKLY:
                assert col in used, (f, col)
    # The thresholds the doc quotes are the ones the checks apply.
    from rapid_mmm.diagnose import checks as ck

    assert f"{ck.HISTORY_BLOCK} weeks" in doc and f"{ck.HISTORY_RECOMMENDED} weeks" in doc
    assert f"{ck.HISTORY_IDEAL} weeks" in doc and f"{ck.MEDIATOR_R2:g}" in doc


def test_experiments_template_reads_into_registry_records(tmp_path):
    from rapid_mmm import registry
    from rapid_mmm.diagnose import checks as ck

    [rec] = registry.records_from_csv(T / "experiments.csv")
    assert rec["pre_period"] == {"start_date": "2025-01-06", "end_date": "2025-01-20"}
    assert rec["geos"] == {"treatment": ["north"], "control": ["south"]}
    assert rec["spend"]["delta_x"] == {"north": -5067.0} and rec["lift"]["pct"]["estimate"] == -3.6
    registry.register(tmp_path / "experiments", rec)
    # The check group directly: six weeks block the structure, which skips the rest.
    p = ck.load(merged(tmp_path), experiments=tmp_path / "experiments")
    [c] = ck.experiments(p)
    assert c["check"] == "experiments.tv-go-dark-north"
    assert c["details"]["pre_period_source"] == "record"
    assert c["details"]["readout_weeks"]["pre"] == [0, 1, 2]
    assert {"awareness", "consideration"} <= set(c["details"]["driver_z"])   # mediators are drivers


def test_experiments_csv_with_a_byte_order_mark_reads_the_same(tmp_path):
    """Excel's "CSV UTF-8" starts the file with a byte-order mark. Read as
    plain UTF-8 it becomes part of the first column's name, and the reader
    says the file is missing that column."""
    from rapid_mmm import registry

    text = (T / "experiments.csv").read_text(encoding="utf-8")
    marked = tmp_path / "experiments.csv"
    marked.write_text(text, encoding="utf-8-sig", newline="")
    assert marked.read_bytes()[:3] == b"\xef\xbb\xbf"   # the mark is really there
    assert registry.records_from_csv(marked) == registry.records_from_csv(T / "experiments.csv")


def test_experiments_csv_errors_name_the_row(tmp_path):
    from rapid_mmm import registry

    rows = (T / "experiments.csv").read_text(encoding="utf-8").splitlines()
    bad = tmp_path / "experiments.csv"
    bad.write_text("\n".join([rows[0], rows[1].replace("2025-01-20", "2025-01-27", 1)]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"row 2 \(tv-go-dark-north\): pre_period must end before"):
        registry.records_from_csv(bad)
