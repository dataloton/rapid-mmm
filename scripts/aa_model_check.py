"""The model's A/A-style placebo check (0.12.1 item 3b, docs/design/aa_checks.md
part 2): add a channel that does nothing, refit, and see what the model gives it.

Stages, each run on its own:

    python scripts/aa_model_check.py build --business business_f --work <folder>
    python scripts/aa_model_check.py fit --business business_f --engine hb --work <folder>
    python scripts/aa_model_check.py summarise --business business_f --engine hb --work <folder>

``build`` writes the data with the fake channel and the two configs into
``<work>/<business>/``. ``fit`` runs the engine's own fit command there, with
the run history off, and times it. The fits stay in ``<work>``, outside the
repository, so the fake channel never reaches a ``models.json``, the run
history, grades or reports. ``summarise`` writes the committed record,
``data/<business>/aa_check/<engine>.json``: the build, the fit's health and
P1–P3 as fixed before any fit (2026-12-21):

- P1: the fake channel's posterior median ROI is at or below its prior median.
- P2: its 90% interval for its share of revenue reaches below 0.5%.
- P3: no real channel's median ROI moves by more than its own posterior sd
  from the shipped fit.

Fixed seeds and settings: each engine's shipped config, unchanged, plus the
fake channel (its adstock prior copied from its source channel's), with one
recorded change: the prior gate is off for these fits only. A channel the
size of TV pushes media's prior share past the gate's 30% (business F:
6.9% to 33.7%); the gate guards a business's real priors, and the fake
channel adds media by construction (approved 2026-12-21).

Businesses E and F only. Business D is left out: its shipped hb and
PyMC-Marketing fits fail the convergence standard and take about an hour,
so P3 against them couldn't be judged (approved 2026-12-21).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from rapid_mmm import fake_channel  # noqa: E402
from rapid_mmm.derived_data import sha256  # noqa: E402
from rapid_mmm.textfiles import write_text  # noqa: E402

ENGINES = {"hb": ("rapid_mmm.hb_export", "hb_fit"), "pymc": ("rapid_mmm.pymc_export", "pymc_fit")}
SOURCE = "tv_spend"           # every business has one; flighted, so the fake keeps flights
SHARE_LIMIT = 0.005           # P2: 0.5% of revenue, half the prior gate's 1% floor for all media
# The fake channel's correlation bound, fixed 2026-12-21 before any fit: 0.1,
# and 0.16 on E (4 regions: 2 / sqrt(4 x 39 blocks), what chance alone gives).
LIMITS = {"business_e": 0.16, "business_f": fake_channel.MAX_CORRELATION}
PYTHON = {"hb": sys.executable,
          "pymc": os.environ.get("RAPID_MMM_PYMC_PYTHON", sys.executable)}


def _text(path: Path) -> str:
    return path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")


def _config(business: str, engine: str) -> dict:
    return json.loads((ROOT / "data" / business / "configs" / f"{engine}.json").read_text(encoding="utf-8"))


def build(business: str, work: Path) -> dict:
    source = ROOT / "data" / business / "weekly.csv"
    text = _text(source)
    cfg = _config(business, "hb")
    against = [*cfg["channel_columns"], *(cfg.get("control_columns") or [])]
    chosen = fake_channel.choose_seed(text, source_column=SOURCE, against=against,
                                      limit=LIMITS[business], date_column=cfg["date_column"],
                                      geo_column=cfg.get("geo_column"))
    built = fake_channel.add_fake_channel(text, source_column=SOURCE, seed=chosen["seed"],
                                          block=chosen["block_weeks"], date_column=cfg["date_column"],
                                          geo_column=cfg.get("geo_column"))
    folder = work / business
    folder.mkdir(parents=True, exist_ok=True)
    data = folder / "weekly_aa.csv"
    write_text(data, built)
    src_channel = cfg["channel_columns"][SOURCE]
    for engine in ENGINES:
        c = _config(business, engine)
        c["csv_path"] = str(data.resolve())
        c["channel_columns"] = {**c["channel_columns"], fake_channel.COLUMN: fake_channel.CHANNEL}
        prior = (c.get("model_spec") or {}).get("adstock_prior")
        if isinstance(prior, dict) and src_channel in prior:
            prior[fake_channel.CHANNEL] = prior[src_channel]
        c["prior_gate"] = False          # for these fits only (see the docstring)
        write_text(folder / f"{engine}.json", json.dumps(c, indent=2) + "\n")
    rec = {"source_file": f"data/{business}/weekly.csv", "source_sha256": sha256(source.read_bytes()),
           "built_sha256": sha256(built.encode("utf-8")),
           "rebuild": {"function": "rapid_mmm.fake_channel.add_fake_channel",
                       "source_column": SOURCE, "seed": chosen["seed"],
                       "block": chosen["block_weeks"]},
           **{k: chosen[k] for k in ("weeks", "seeds_tried", "limit", "max_abs_correlation",
                                     "correlations")},
           "adstock_prior_from": src_channel,
           "config_changes": {"prior_gate": "off for these fits only (shipped config: "
                                            f"{_config(business, 'hb').get('prior_gate', False)})"}}
    write_text(folder / "build.json", json.dumps(rec, indent=2) + "\n")
    return rec


def fit(business: str, engine: str, work: Path) -> dict:
    module, _ = ENGINES[engine]
    folder = work / business
    out = folder / f"{engine}_fit"
    shipped = json.loads((ROOT / "data" / business / ENGINES[engine][1] / "model_info.json")
                         .read_text(encoding="utf-8"))
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "MMM_RUNS": "off"}
    cmd = [PYTHON[engine], "-c", f"import sys; from {module} import main_fit; main_fit(sys.argv[1:])",
           "--config", str(folder / f"{engine}.json"), "--out", str(out),
           "--model-name", f"{shipped['model_name']}-aa", "--currency", shipped.get("currency") or ""]
    start = time.time()
    done = subprocess.run(cmd, env=env, cwd=str(ROOT))
    seconds = round(time.time() - start, 1)
    rec = {"engine": engine, "seconds": seconds, "returncode": done.returncode}
    write_text(folder / f"{engine}_timing.json", json.dumps(rec, indent=2) + "\n")
    return rec


def _roi_draws(folder: Path) -> dict[str, list[float]]:
    """Each channel's national ROI per exported draw (the geo column empty)."""
    out: dict[str, list[float]] = {}
    with open(folder / "response_curve_draws.csv", encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if not r.get("geo")]
    # The draws file holds every curve point; the ROI is at the spend actually run.
    actual = {}
    with open(folder / "channel_summary.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if not r.get("geo"):
                actual[r["channel"]] = float(r["spend"])
    for r in rows:
        if abs(float(r["spend"]) - actual[r["channel"]]) <= 1e-6 * max(1.0, actual[r["channel"]]):
            out.setdefault(r["channel"], []).append(float(r["incremental_outcome"]) / float(r["spend"]))
    return out


def _q(xs: list[float], p: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, max(0, round(p * (len(s) - 1))))]


def _health(info: dict) -> dict:
    h = info.get("health") or {}
    return {"status": h.get("status"), "max_r_hat": h.get("max_r_hat"),
            "max_r_hat_parameter": h.get("max_r_hat_parameter"),
            "divergences": h.get("divergences"), "min_ess_bulk": h.get("min_ess_bulk"),
            "checks_not_passed": [{"name": c.get("name"), "status": c.get("status"),
                                   "message": c.get("message")}
                                  for c in h.get("checks") or [] if c.get("status") != "PASS"]}


def summarise(business: str, engine: str, work: Path, replace: bool = False) -> dict:
    out = ROOT / "data" / business / "aa_check" / f"{engine}.json"
    if out.exists() and not replace:
        raise SystemExit(f"{out.relative_to(ROOT)} exists: a record is never overwritten. Pass "
                         "--replace only to rewrite it from the same fit.")
    folder = work / business
    fitted = folder / f"{engine}_fit"
    shipped = ROOT / "data" / business / ENGINES[engine][1]
    info = json.loads((fitted / "model_info.json").read_text(encoding="utf-8"))
    new, old = _roi_draws(fitted), _roi_draws(shipped)
    if set(new) - {fake_channel.CHANNEL} != set(old):
        raise SystemExit(f"the A/A fit's channels {sorted(set(new) - {fake_channel.CHANNEL})} "
                         f"aren't the shipped fit's {sorted(old)}.")
    shipped_info = json.loads((shipped / "model_info.json").read_text(encoding="utf-8"))
    fake = new[fake_channel.CHANNEL]
    # The prior's ROI draws, through the exporter's own ROI path.
    prior = ((info.get("prior_roi") or {}).get("channels") or {}).get(fake_channel.CHANNEL)
    prior_median = round(statistics.median(prior), 4) if prior else None
    post = ((info.get("prior_roi") or {}).get("posterior") or {}).get(fake_channel.CHANNEL)
    post_median = round(statistics.median(post), 4) if post else None
    spend = sum(float(r["spend"]) for r in csv.DictReader(io.StringIO(
        (fitted / "channel_summary.csv").read_text(encoding="utf-8")))
        if r["channel"] == fake_channel.CHANNEL and not r.get("geo"))
    revenue = info.get("total_outcome")
    share = [roi * spend / revenue for roi in fake] if revenue else None
    p3 = {}
    for ch, draws in old.items():
        sd = statistics.stdev(draws)
        move = statistics.median(new[ch]) - statistics.median(draws)
        p3[ch] = {"shipped_median": round(statistics.median(draws), 4),
                  "aa_median": round(statistics.median(new[ch]), 4), "shipped_sd": round(sd, 4),
                  "moved_sds": round(abs(move) / sd, 3) if sd else None}
    rec = {
        "business": business, "engine": engine, "date": time.strftime("%Y-%m-%d"),
        "build": json.loads((folder / "build.json").read_text(encoding="utf-8")),
        "timing": json.loads((folder / f"{engine}_timing.json").read_text(encoding="utf-8")),
        "health": info.get("health", {}).get("status"),
        "health_detail": _health(info),
        "shipped_health": shipped_info.get("health", {}).get("status"),
        "fake_channel": {"median_roi": round(statistics.median(fake), 4),
                         "roi_ci90": [round(_q(fake, 0.05), 4), round(_q(fake, 0.95), 4)],
                         "prior_median_roi": prior_median,
                         # The posterior through the prior's own path (switch-off), beside
                         # the curve reading P1 was fixed on, for comparison only.
                         "posterior_median_roi_prior_path": post_median,
                         "share_ci90": ([round(_q(share, 0.05), 6), round(_q(share, 0.95), 6)]
                                        if share else None)},
        "real_channels": p3,
    }
    rec["criteria"] = {
        "P1": (None if prior_median is None else rec["fake_channel"]["median_roi"] <= prior_median),
        "P2": None if share is None else rec["fake_channel"]["share_ci90"][0] < SHARE_LIMIT,
        "P3": all(v["moved_sds"] is not None and v["moved_sds"] <= 1 for v in p3.values()),
    }
    # A fit that fails the convergence standard isn't judged (as everywhere
    # else): its numbers stay in the record, the criteria don't.
    # So is one compared (P3) with a shipped fit that fails it.
    failing = [f"{who} fit's health is {h}" for who, h in (("the A/A", rec["health"]),
               ("the shipped", rec["shipped_health"])) if h not in ("PASS", "REVIEW")]
    if failing:
        rec["criteria"] = {k: None for k in rec["criteria"]}
        rec["not_judged"] = "; ".join(failing) + ": it fails the convergence standard"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_text(out, json.dumps(rec, indent=2) + "\n")
    return rec


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("stage", choices=["build", "fit", "summarise"])
    p.add_argument("--business", required=True, choices=sorted(LIMITS))
    p.add_argument("--engine", choices=list(ENGINES))
    p.add_argument("--work", required=True, type=Path, help="a folder outside the repository")
    p.add_argument("--replace", action="store_true", help="rewrite an existing record (summarise)")
    a = p.parse_args(argv)
    if a.work.resolve().is_relative_to(ROOT):
        p.error("--work must be outside the repository: the fits must not reach its data.")
    if a.stage != "build" and not a.engine:
        p.error("--engine is needed for fit and summarise")
    rec = {"build": lambda: build(a.business, a.work),
           "fit": lambda: fit(a.business, a.engine, a.work),
           "summarise": lambda: summarise(a.business, a.engine, a.work, a.replace)}[a.stage]()
    print(json.dumps({k: v for k, v in rec.items() if k != "correlations"}, indent=2)[:2000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
