"""The fake channel for the model's A/A-style placebo check (0.12.1 item 3b,
docs/design/aa_checks.md part 2)."""

from __future__ import annotations

import csv
import io
import math
from pathlib import Path

import pytest

from rapid_mmm import fake_channel as fc
from rapid_mmm.errors import UserValueError

ROOT = Path(__file__).resolve().parent.parent


def _text(path):
    return path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")


def toy(weeks=12, seasonal=False):
    """Two geos of different size; tv flighted, or purely seasonal."""
    rows = ["date,geo,revenue,tv_spend,price"]
    for g, size in (("a", 1.0), ("b", 5.0)):
        for w in range(weeks):
            tv = (100 * (1 + math.sin(2 * math.pi * w / fc.YEAR)) if seasonal
                  else (100.0 if w % 4 < 2 else 0.0) + w)
            rows.append(f"2025-{1 + w // 28:02d}-{1 + w % 28:02d},{g},{1000 * size + w},"
                        f"{tv * size:.2f},{3 + (w % 3) / 10}")
    return "\n".join(rows) + "\n"


def _col(text, column, geo):
    return [r[column] for r in csv.DictReader(io.StringIO(text)) if r["geo"] == geo]


def test_the_fake_channel_is_the_source_with_its_blocks_shuffled_per_geo():
    text = toy(weeks=14)          # 4 blocks, the last of 2 weeks
    out = fc.add_fake_channel(text, source_column="tv_spend", seed=3)
    orders = fc.block_order(14, 4, ["a", "b"], 3)
    assert orders["a"] != orders["b"]              # a separate shuffle in each geo
    for g in ("a", "b"):
        src, fake = _col(text, "tv_spend", g), _col(out, fc.COLUMN, g)
        assert sorted(orders[g]) == list(range(14))
        assert fake == [src[w] for w in orders[g]]
        # Whole blocks move: each block's weeks stay together, in order.
        starts = [k for k in range(14) if orders[g][k] % 4 == 0]
        for k in starts:
            first = orders[g][k]
            size = min(4, 14 - first)
            assert orders[g][k:k + size] == list(range(first, first + size))
        assert sorted(fake) == sorted(src)      # same values: same total and levels
    # Every other column is left exactly as it was.
    assert [line.rsplit(",", 1)[0] for line in out.splitlines()[1:]] == text.splitlines()[1:]
    # The same seed rebuilds the same bytes.
    assert fc.add_fake_channel(text, source_column="tv_spend", seed=3) == out


def test_the_outcome_is_unchanged_so_the_true_effect_is_zero():
    text = toy()
    out = fc.add_fake_channel(text, source_column="tv_spend", seed=0)
    for g in ("a", "b"):
        assert _col(out, "revenue", g) == _col(text, "revenue", g)


def test_a_file_that_has_the_column_is_refused():
    out = fc.add_fake_channel(toy(), source_column="tv_spend", seed=0)
    with pytest.raises(UserValueError, match=fc.COLUMN):
        fc.add_fake_channel(out, source_column="tv_spend", seed=0)


def test_correlations_are_within_geo_so_geo_size_isnt_a_tie():
    """Geo b spends and sells five times geo a: pooled raw, every column
    would correlate; within geo, a column that only differs by geo doesn't."""
    text = toy()
    out = fc.correlations(text.replace("tv_spend", fc.COLUMN, 1) .replace(
        "date,geo,revenue," + fc.COLUMN, "date,geo,revenue," + fc.COLUMN), ["price"])
    assert set(out) == {"price", "season_sin1", "season_cos1", "season_sin2", "season_cos2", "trend"}
    # A copy of the fake column, scaled by geo size, correlates exactly 1.
    built = fc.add_fake_channel(text, source_column="tv_spend", seed=0)
    lines = built.splitlines()
    dup = "\n".join([lines[0] + ",copy"] + [ln + "," + ln.rsplit(",", 1)[1] for ln in lines[1:]]) + "\n"
    assert fc.correlations(dup, ["copy"])["copy"] == pytest.approx(1.0)
    # A column that only follows geo size, with noise unrelated to the fake
    # channel, ties to it pooled raw but not within geo.
    import random
    rng = random.Random(7)
    rows = list(csv.DictReader(io.StringIO(fc.add_fake_channel(toy(weeks=104),
                                                               source_column="tv_spend", seed=0))))
    for r in rows:
        r["size_like"] = f"{(1.0 if r['geo'] == 'a' else 5.0) * 1000 + rng.gauss(0, 1):.3f}"
    out_io = io.StringIO()
    w = csv.DictWriter(out_io, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader(); w.writerows(rows)
    within = fc.correlations(out_io.getvalue(), ["size_like"])["size_like"]
    raw = fc._corr([float(r[fc.COLUMN]) for r in rows], [float(r["size_like"]) for r in rows])
    assert abs(within) < 0.2 and raw > 0.4


@pytest.mark.parametrize("value", ["", "nan", "inf"])
def test_a_missing_value_is_refused_not_read_as_0_or_nan(value):
    built = fc.add_fake_channel(toy(), source_column="tv_spend", seed=0)
    lines = built.splitlines()
    head = lines[0].split(",")
    cells = lines[3].split(",")
    cells[head.index("price")] = value
    lines[3] = ",".join(cells)
    with pytest.raises(UserValueError, match="price has no number"):
        fc.correlations("\n".join(lines) + "\n", ["price"])


def test_a_constant_fake_channel_is_refused():
    rows = ["date,geo,revenue,tv_spend,price"] + [
        f"2025-01-{d:02d},{g},{1000 + d},50.00,3" for g in "ab" for d in range(1, 13)]
    with pytest.raises(UserValueError, match="no correlation to check"):
        fc.choose_seed("\n".join(rows) + "\n", source_column="tv_spend", against=["price"])


def test_no_seed_passing_is_refused():
    with pytest.raises(UserValueError, match="none of seeds 0 to 4"):
        fc.choose_seed(toy(weeks=104, seasonal=True), source_column="tv_spend", against=["price"],
                       limit=0.0, max_seeds=5)


@pytest.mark.parametrize("business, limit, seed", [("business_f", 0.1, 0), ("business_e", 0.16, 0)])
def test_the_businesses_take_the_first_passing_seed(business, limit, seed):
    import json
    cfg = json.loads((ROOT / "data" / business / "configs" / "hb.json").read_text(encoding="utf-8"))
    against = [*cfg["channel_columns"], *cfg["control_columns"]]
    got = fc.choose_seed(_text(ROOT / "data" / business / "weekly.csv"),
                         source_column="tv_spend", against=against, limit=limit)
    assert (got["seed"], got["weeks"], got["seeds_tried"]) == (seed, 156, seed + 1)
    assert got["max_abs_correlation"] <= limit
    assert set(against) <= set(got["correlations"])


def test_the_fake_channel_appears_only_in_the_aa_check_records():
    """Never in grades, reports, exports, packaged samples or models.json:
    no file in the repository names it except the module that makes it and
    the aa_check records. Read from the tree, not git, so files not yet
    committed are scanned too."""
    skip = {".git", ".venv", ".venv-pymc", ".venv-causalpy", "node_modules", "__pycache__",
            "out", "dist", "build"}
    allowed = {"src/rapid_mmm/fake_channel.py"}
    hits = []
    for top in ("data", "src", "docs", "scripts", "README.md"):
        base = ROOT / top
        for p in ([base] if base.is_file() else base.rglob("*")):
            rel = p.relative_to(ROOT)
            if not p.is_file() or skip & set(rel.parts) or "aa_check" in rel.parts:
                continue
            if rel.as_posix() in allowed or p.suffix in (".pkl", ".nc", ".png", ".pdf", ".woff2"):
                continue
            if fc.CHANNEL.encode() in p.read_bytes():
                hits.append(rel.as_posix())
    assert hits == []
