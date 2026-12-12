"""Coverage study for the hb engine: how often its 90% intervals contain
the truth, over many simulated datasets (examples/hb_recovery.ipynb runs
this; it can also run locally).

For each seed in generate_hb_data.COLAB_SEEDS (fixed before any fit), it
simulates a 4-geo dataset with a synergy, fits it with the same sampler
settings as tests/test_hb_fit.py, and records, per parameter, the truth and
the 90% interval. Results are appended to a JSON-lines file, so an
interrupted run resumes where it stopped.

    python scripts/hb_coverage.py --out coverage.jsonl            # every seed
    python scripts/hb_coverage.py --out c.jsonl --shard 0 --of 2  # half of them
    python scripts/hb_coverage.py --summarise coverage.jsonl

The summary gives, per parameter, the share of datasets whose interval
covered the truth, with a 95% Clopper-Pearson interval for that share: a
well-calibrated 90% interval should give a coverage interval containing 0.9.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import generate_hb_data as gen  # noqa: E402

from rapid_mmm.health_rules import rhat_status  # noqa: E402

N_GEOS = 4
N_DRAWS = 400


def roi_interval(export: dict, channel: str) -> list[float]:
    spend = next(r["spend"] for r in export["channel_summary"]
                 if r["channel"] == channel and "geo" not in r)
    vals = sorted(r["incremental_outcome"] / spend for r in export["response_curve_draws"]
                  if r["channel"] == channel and "geo" not in r
                  and abs(r["spend"] - spend) < 1e-6 * spend)
    n = len(vals)
    return [vals[int(0.05 * (n - 1))], vals[int(round(0.95 * (n - 1)))]]


def one(seed: int, sampling: dict | None = None) -> dict:
    """Fit one simulated dataset; returns {parameter: [truth, low, high]}."""
    from rapid_mmm import hb_export

    ds = gen.simulate(seed, n_geos=N_GEOS)
    truth = ds["truth"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cfg = gen.write_dataset(ds, tmp / "data", sampling=sampling)
        t0 = time.time()
        hb_export.fit(cfg, tmp / "model", tmp / "data")
        data, post, meta, spec = hb_export.load_saved(tmp / "model")
        export = hb_export.extract(data, post, meta, spec, n_draws=N_DRAWS)
        seconds = time.time() - t0
    out: dict = {}
    for ch, roi in truth["roi"].items():
        out[f"roi {ch}"] = [roi, *roi_interval(export, ch)]
    (syn,) = export["model_info"]["synergies"]
    out["synergy tv x search"] = [truth["synergy_lift"]["tv x search"], *syn["lift_ci"]]
    for r in export["creative_summary"]:
        if r["flags"]:
            continue   # not estimated on its own; reported, not scored
        out[f"creative {r['creative']}"] = [truth["creative_effects"][r["creative"]],
                                            r["relative_effect_low"], r["relative_effect_high"]]
    for r in export["creative_attribute_effects"]:
        t = truth["attribute_effects"].get(f"{r['attribute']}={r['level']}")
        if t is None:
            t = 1 / truth["attribute_effects"][f"{r['attribute']}={r['reference']}"]
        out[f"attribute {r['label']}"] = [t, r["effect_low"], r["effect_high"]]
    h = export["model_info"]["health"]
    return {"seed": seed, "seconds": seconds, "max_r_hat": h.get("max_r_hat"),
            "r_hat_undefined": h.get("r_hat_undefined", []), "r_hat_status": rhat_status(h),
            "divergences": h["divergences"], "intervals": out}


def clopper_pearson(k: int, n: int, level: float = 0.95) -> list[float]:
    from scipy.stats import beta

    a = (1 - level) / 2
    lo = 0.0 if k == 0 else float(beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - a, k + 1, n - k))
    return [lo, hi]


def rhat_line(rows: list[dict]) -> str:
    """R-hat over the datasets. A row whose R-hat is undefined (no
    max_r_hat, or r_hat_undefined) counts as a convergence failure, never as
    missing; rows written before 2026-12-11 always carry max_r_hat."""
    finite = [r["max_r_hat"] for r in rows if r.get("max_r_hat") is not None]
    failed = sum(rhat_status(r) == "FAIL" for r in rows)
    top = f"max R-hat {max(finite):.3f}" if finite else "no finite R-hat"
    return f"{top}; datasets failing R-hat {failed} (undefined counted as failing)"


def summarise(rows: list[dict]) -> list[dict]:
    names = sorted({p for r in rows for p in r["intervals"]})
    out = []
    for p in names:
        hits = [lo <= t <= hi for r in rows if p in r["intervals"]
                for t, lo, hi in [r["intervals"][p]]]
        k, n = sum(hits), len(hits)
        out.append({"parameter": p, "covered": k, "datasets": n, "coverage": k / n,
                    "coverage_95ci": clopper_pearson(k, n)})
    return out


def read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--out", help="JSON-lines file to append results to")
    p.add_argument("--n", type=int, default=len(gen.COLAB_SEEDS),
                   help="how many of the fixed seeds to run (the first N)")
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--of", type=int, default=1)
    p.add_argument("--summarise", nargs="+", help="JSON-lines files to summarise")
    args = p.parse_args(argv)
    if args.summarise:
        rows = [r for f in args.summarise for r in read(Path(f))]
        print(f"{len(rows)} datasets; mean fit time {sum(r['seconds'] for r in rows) / len(rows):.0f}s; "
              f"{rhat_line(rows)}; "
              f"datasets with divergences {sum(r['divergences'] > 0 for r in rows)}")
        for s in summarise(rows):
            lo, hi = s["coverage_95ci"]
            print(f"{s['parameter']:<32} {s['covered']:>3}/{s['datasets']:<3} "
                  f"{s['coverage']:.0%}  (95% CI {lo:.0%} to {hi:.0%})")
        return
    out = Path(args.out)
    done = {r["seed"] for r in read(out)}
    seeds = gen.COLAB_SEEDS[: args.n][args.shard:: args.of]
    for seed in seeds:
        if seed in done:
            continue
        row = one(seed)
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + chr(10))
        print(f"seed {seed}: {row['seconds']:.0f}s", flush=True)


if __name__ == "__main__":
    import checkout_guard
    checkout_guard.require(__file__)
    main()
