"""Business D's TV heavy-up for phase 2: every design sized, none detectable.

    python scripts/business_d_heavyup_sizing.py         # writes results/business_d/ (git-ignored)
    python scripts/business_d_heavyup_sizing.py --out data/business_d/heavyup_sizing.json

Phase 2 needs a TV heavy-up on business D whose true per-dollar lift is at
most 0.40 (half TV's true direct ROI), sized to v0.10's bar: assurance at
least 0.80 with a false positive rate of at most 0.05, under the true lift
and under each engine (addition 5). This script sizes one design per row
with ``design_experiment`` (``design="scale_up"``), moving one lever at a
time from a base design: heavy-up size, flight, geo split (the matching
seed), number of treated geos (the geo pool), cool-down, and a heavy-up
held across several flights.

- The test runs in 2026, after D's 156 history weeks. The generator's
  noise-free tail repeats 2025's spend, so its 2026 flights are the
  planned on-air weeks and their mean weekly spend per geo is the planned
  spend.
- Each design is sized under hb (``hb_plan``), PyMC-Marketing
  (``pymc_plan``) and Meridian 11C (``meridian_plan_11c``), each with its
  own adstock and alone, at the pooled design's ROPE.
- The true lift comes from the generator (scripts/generate_business_d.py),
  run noise-free with and without the heavy-up in the treated geos, over
  the flight weeks plus the cool-down. Nothing is simulated with noise;
  D's data, the generator and the bar are unchanged. The design is then
  sized once more with that lift as a fixed effect.

``render_table`` writes the plan's table from the output file, so the two
can't disagree (tests/test_business_d_heavyup_sizing.py checks it).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import generate_business_d as gen  # noqa: E402

D = ROOT / "data" / "business_d"
ENGINES = {"hb": "hb_plan", "pymc": "pymc_plan", "meridian_11c": "meridian_plan_11c"}
ENGINE_LABELS = {"hb": "hb", "pymc": "PyMC-Marketing", "meridian_11c": "Meridian 11C"}
CHANNEL = "tv"
PER_DOLLAR_CAP = 0.40      # phase 2's condition: at most half TV's true direct ROI (0.80)
COOLDOWN = gen.ADSTOCK[CHANNEL][1] - 1   # 12: the generator's adstock length minus one
YEAR = 2025                # the tail (2026) repeats this year's spend

# (lever, label, first flight week of 2026, weeks, factor, cool-down, seed, pool size)
# pool None: all 18 geos; n: the n geos with the most TV spend over the history.
DESIGNS = (
    ("Size", "wk10 flight ×1.5", 10, 5, 1.5, COOLDOWN, 0, None),
    ("Size", "wk10 flight ×2", 10, 5, 2.0, COOLDOWN, 0, None),
    ("Size", "wk10 flight ×3 (base)", 10, 5, 3.0, COOLDOWN, 0, None),
    ("Flight", "wk19 flight (weight 1.5) ×2", 19, 6, 2.0, COOLDOWN, 0, None),
    ("Flight", "wk19 flight (weight 1.5) ×3", 19, 6, 3.0, COOLDOWN, 0, None),
    ("Flight", "wk45 flight (weight 0.7) ×3", 45, 4, 3.0, COOLDOWN, 0, None),
    ("Geo split", "wk10 ×3, matching seed 1", 10, 5, 3.0, COOLDOWN, 1, None),
    ("Geo split", "wk10 ×3, matching seed 2", 10, 5, 3.0, COOLDOWN, 2, None),
    ("Geo split", "wk10 ×3, matching seed 3", 10, 5, 3.0, COOLDOWN, 3, None),
    ("Treated geos", "wk10 ×3, the 12 biggest TV geos", 10, 5, 3.0, COOLDOWN, 0, 12),
    ("Treated geos", "wk10 ×3, the 8 biggest TV geos", 10, 5, 3.0, COOLDOWN, 0, 8),
    ("Cool-down", "wk10 ×3, no cool-down", 10, 5, 3.0, 0, 0, None),
    ("Cool-down", "wk10 ×3, 4-week cool-down", 10, 5, 3.0, 4, 0, None),
    ("Several flights", "two flights (wk10–wk24) ×2.5", 10, 15, 2.5, COOLDOWN, 0, None),
    ("Several flights", "two flights (wk10–wk24) ×3", 10, 15, 3.0, COOLDOWN, 0, None),
    ("Several flights", "four flights (wk10–wk48) ×4", 10, 39, 4.0, COOLDOWN, 0, None),
    ("Several flights", "four flights (wk10–wk48) ×5", 10, 39, 5.0, COOLDOWN, 0, None),
)


def rel(path: Path) -> str:
    return Path(path).resolve().relative_to(ROOT).as_posix()


def input_hashes() -> dict[str, str]:
    """sha256 of the code and data the sizing comes from, line endings
    normalised to LF, so an output older than its inputs can be spotted."""
    src = ROOT / "src" / "rapid_mmm"
    files = [src / "design.py", src / "placebo.py", src / "carryover.py",
             Path(__file__).resolve(), Path(gen.__file__).resolve(),
             D / "weekly.csv", D / "workspace.json"]
    files += [D / d / "model_info.json" for d in ENGINES.values()]
    return {rel(p): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in files}


class Sizer:
    """Loads D once: the panel, the three exports, the generator's spend and
    its noise-free run without any test."""

    def __init__(self):
        from rapid_mmm.geo_data import load_workspace_panel
        from rapid_mmm.results import MMMResults

        self.T = gen.N_HIST + gen.N_TAIL
        self.panel = load_workspace_panel(D)
        self.models = {n: MMMResults.load(D / d) for n, d in ENGINES.items()}
        self.tv = gen._structure()["spend"][CHANNEL]
        self.codes = list(gen.GEO_CODES)
        if sorted(self.codes) != sorted(self.panel.geos):
            raise ValueError("the generator's geos and the workspace's differ")
        self.base_run = gen.simulate(observed=False, weeks=self.T)
        hist = self.tv[:, :gen.N_HIST].sum(axis=1)
        self.by_tv = sorted(self.panel.geos, key=lambda g: -hist[self.codes.index(g)])

    def span(self, start_wk: int, weeks: int) -> list[int]:
        return list(range(gen.N_HIST + start_wk, gen.N_HIST + start_wk + weeks))

    def truth(self, span: list[int], factor: float, cool: int, treated) -> dict:
        """The generator's noise-free lift in the treated geos over the span
        plus the cool-down: revenue with the planned spend times ``factor``
        in the span's on-air weeks, minus revenue without the change."""
        gi = [self.codes.index(g) for g in treated]
        arr = self.tv.copy()
        arr[gi, span[0]:span[-1] + 1] *= factor        # off-air weeks stay at zero
        x = gen.simulate(observed=False, weeks=self.T, spend_override={CHANNEL: arr})
        k0, k1 = span[0], span[-1] + 1 + cool
        lift = float((x["revenue"][gi] - self.base_run["revenue"][gi])[:, k0:k1].sum())
        direct = float((x["direct"][CHANNEL][gi]
                        - self.base_run["direct"][CHANNEL][gi])[:, k0:k1].sum())
        dspend = float((arr[gi] - self.tv[gi])[:, span].sum())
        return {"lift": lift, "lift_direct": direct, "spend_change": dspend,
                "per_dollar": lift / dspend, "per_dollar_direct": direct / dspend}

    def size(self, lever, label, start_wk, weeks, factor, cool, seed, pool, n_sims=4000) -> dict:
        from rapid_mmm.design import MAX_FPR, TARGET_ASSURANCE, design_experiment

        span = self.span(start_wk, weeks)
        on = [bool(self.tv[:, k].sum() > 0) for k in span]
        on_weeks = [k for k, o in zip(span, on) if o]
        plan = {g: float(self.tv[self.codes.index(g), on_weeks].mean()) for g in self.panel.geos}
        kw = dict(design="scale_up", channel=CHANNEL, weeks=weeks, spend_change_pct=factor - 1,
                  cooldown_weeks=cool, planned_weekly_spend=plan, planned_on_air=on, seed=seed,
                  suggest=False, fold_strategy="all", n_sims=n_sims,
                  geos=self.by_tv[:pool] if pool else None)
        pooled = design_experiment(self.models, self.panel, **kw)
        rope, r = pooled["rope"], pooled["reliability"] or {}
        fpr = (r.get("operating_characteristics") or {}).get("false_positive_rate")
        treated = pooled["geos"]["treatment"]
        t = self.truth(span, factor, cool, treated)
        engines = {}
        for name in self.models:
            one = design_experiment({name: self.models[name]}, self.panel, rope=rope, **kw)
            o = (one["reliability"] or {}).get("operating_characteristics") or {}
            engines[name] = {"expected_lift": one["expected_effect"]["by_model"][name]["mean"],
                             "assurance": o.get("assurance")}
        tr = design_experiment(self.models, self.panel, rope=rope,
                               effect_prior={"mean": t["lift"], "sd": 0.0}, **kw)
        ta = ((tr["reliability"] or {}).get("operating_characteristics") or {}).get("assurance")
        sd = r.get("null_predictive_sd")
        under_cap = t["per_dollar"] <= PER_DOLLAR_CAP
        meets = bool(fpr is not None and fpr <= MAX_FPR and ta is not None
                     and ta >= TARGET_ASSURANCE
                     and all(e["assurance"] is not None and e["assurance"] >= TARGET_ASSURANCE
                             for e in engines.values()))
        return {"lever": lever, "design": label, "first_week_2026": start_wk, "weeks": weeks,
                "on_air_weeks": len(on_weeks), "factor": factor, "cooldown_weeks": cool,
                "measured_weeks": weeks + cool, "seed": seed, "geo_pool": pool or len(self.codes),
                "treated": treated, "control": pooled["geos"]["control"],
                "rope": rope, "false_positive_rate": fpr,
                "separate_windows": r.get("separate_windows"), "null_predictive_sd": sd,
                "truth": t, "lift_over_null_sd": t["lift"] / sd if sd else None,
                "assurance_truth": ta, "engines": engines,
                "within_per_dollar_cap": under_cap, "meets_bar": meets}


def run(designs=DESIGNS, n_sims: int = 4000) -> dict:
    from rapid_mmm.design import MAX_FPR, TARGET_ASSURANCE

    s = Sizer()
    rows = [s.size(*d, n_sims=n_sims) for d in designs]
    ok = [r for r in rows if r["within_per_dollar_cap"]]
    best = max(ok, key=lambda r: r["assurance_truth"]) if ok else None
    return {
        "inputs_sha256": input_hashes(),
        "bar": {"min_assurance": TARGET_ASSURANCE, "max_false_positive_rate": MAX_FPR,
                "under": "the true lift and each engine",
                "per_dollar_cap": PER_DOLLAR_CAP},
        "generator": {"seed": gen.SEED, "tv_adstock": list(gen.ADSTOCK[CHANNEL]),
                      "test_year": 2026, "spend_repeats": YEAR, "noise": "none (expected panel)"},
        "engines": {k: f"data/business_d/{v}" for k, v in ENGINES.items()},
        "n_sims": n_sims,
        "rows": rows,
        "any_meets_bar": any(r["meets_bar"] for r in rows),
        "best_within_cap_under_truth": best and {"design": best["design"],
                                                  "assurance_truth": best["assurance_truth"]},
        "best_under_any_engine": max(
            ({"design": r["design"], "engine": k, "assurance": e["assurance"]}
             for r in rows for k, e in r["engines"].items()), key=lambda x: x["assurance"]),
    }


def _a(x) -> str:
    return f"{x:.2f}"


def render_table(doc: dict) -> str:
    """The plan's sizing table, from the output file."""
    eng = list(ENGINES)
    head = ("| Lever | Design (12-week cool-down unless stated) | True lift | Per $ | "
            "Lift ÷ placebo sd | False positive rate | Assurance: truth / "
            + " / ".join(ENGINE_LABELS[e] for e in eng) + " |")
    lines = [head, "| " + " | ".join(["---"] * 7) + " |"]
    for r in doc["rows"]:
        per = f"{r['truth']['per_dollar']:.3f}"
        if not r["within_per_dollar_cap"]:
            per += " (over 0.40)"
        lines.append(
            f"| {r['lever']} | {r['design']} | {r['truth']['lift']:,.0f} | {per} | "
            f"{r['lift_over_null_sd']:.2f} | {r['false_positive_rate']:.3f} | "
            + " / ".join(_a(x) for x in [r["assurance_truth"]]
                         + [r["engines"][e]["assurance"] for e in eng]) + " |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    import checkout_guard
    checkout_guard.require(__file__)

    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--out", type=Path,
                   help="output file (default: results/business_d/heavyup_sizing.json, "
                        "git-ignored; pass data/business_d/heavyup_sizing.json to replace "
                        "the committed one)")
    a = p.parse_args(argv)
    out = a.out or ROOT / "results" / "business_d" / "heavyup_sizing.json"
    doc = run()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(render_table(doc))
    print(f"any design meets the bar: {doc['any_meets_bar']}; wrote {out}")


if __name__ == "__main__":
    main()
