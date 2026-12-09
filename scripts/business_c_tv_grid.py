"""Business C's TV go-dark test: dark weeks x cool-down grid.

    python scripts/business_c_tv_grid.py            # writes data/business_c/tv_carryover_grid.json

For each design (TV dark 2, 3, 4 or 5 weeks, measured over the dark weeks
plus a cool-down of 0, 2, 4 or 6 weeks) it reports the false positive rate,
the placebo windows behind it, and the assurance under each engine rated
usable (Meridian and PyMC-Marketing, each with its own adstock; an engine
whose export has no adstock is left out with the reason), under Robyn as a
separate point-estimate scenario, and under the true effect from the
generator (scripts/generate_business_c.py, SEED 9101, noise-free; the
generator isn't changed: TV is switched off for the dark weeks and back at
the planned level after, using the generator's own functions).

Test-week spend is the generator's: each geo's average TV spend over the
last 13 history weeks, passed as planned_weekly_spend.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import generate_business_c as gen  # noqa: E402

C = ROOT / "data" / "business_c"
DARK = (2, 3, 4, 5)
COOLDOWN = (0, 2, 4, 6)
USABLE = {"meridian": "meridian_before", "pymc-marketing": "pymc_before"}
SCENARIO = {"robyn": "robyn_before"}
GENERATOR_TV_ADSTOCK = gen.ADSTOCK["tv"]


def _revenue(dark: int, horizon: int, off_geos) -> "object":
    """Noise-free revenue for the history plus ``horizon`` test weeks, TV at
    the planned level in the test weeks except off in ``off_geos`` for the
    first ``dark`` of them. Mirrors gen.simulate with noise=False."""
    s = gen._structure()
    beta, gamma, refs = gen._betas(s)
    n = gen.N_HIST + horizon
    spend = {c: s["spend"][c][:, :n].copy() for c in gen.CHANNELS}
    recent = s["spend"]["tv"][:, gen.N_HIST - 13:gen.N_HIST].mean(axis=1)
    spend["tv"][:, gen.N_HIST:] = recent[:, None]
    for g in off_geos:
        spend["tv"][s["geos"].index(g), gen.N_HIST:gen.N_HIST + dark] = 0.0
    sat = {c: gen._saturation(spend[c], c, refs[c]) for c in gen.CHANNELS}
    base = s["base"][:, :n]
    media = sum(beta[c] * base * sat[c] for c in gen.CHANNELS)
    syn = gamma * base * sat["tv"] * sat["search"]
    return base + media + syn, s["geos"]


def true_lift(dark: int, measured: int, treated) -> float:
    """True expected lift in the treated geos over the first ``measured``
    test weeks when TV is dark for the first ``dark``."""
    a, geos = _revenue(dark, measured, treated)
    b, _ = _revenue(0, measured, [])
    idx = [geos.index(g) for g in treated]
    return float((a[idx, gen.N_HIST:] - b[idx, gen.N_HIST:]).sum())


def truth(dark: int, cooldown: int, treated) -> dict:
    """{"lift", "share_captured"}: the lift over the measured weeks and its
    share of the eventual lift (adstock ends L_MAX - 1 weeks after the last
    dark week)."""
    lift = true_lift(dark, dark + cooldown, treated)
    total = true_lift(dark, dark + gen.L_MAX, treated)
    return {"lift": lift, "share_captured": lift / total if total else None}


def planned_spend(panel) -> dict:
    """Each geo's average TV spend over the last 13 history weeks: the
    generator's test-week level."""
    n = panel.n_weeks
    return {g: sum(panel.spend["tv"][g][n - 13:n]) / 13 for g in panel.geos}


def input_hashes() -> dict[str, str]:
    """sha256 of the code and exports the grid comes from, line endings
    normalised to LF, so a grid older than its inputs can be spotted."""
    import hashlib

    src = ROOT / "src" / "rapid_mmm"
    files = [src / "design.py", src / "carryover.py", src / "placebo.py",
             Path(__file__).resolve(), Path(gen.__file__).resolve()]
    files += [C / d / "model_info.json" for d in {**USABLE, **SCENARIO}.values()]
    return {p.relative_to(ROOT).as_posix():
            hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in files}


def run(dark=DARK, cooldown=COOLDOWN, n_sims: int = 4000) -> dict:
    from rapid_mmm.design import carryover_grid
    from rapid_mmm.geo_data import load_workspace_panel
    from rapid_mmm.results import MMMResults

    panel = load_workspace_panel(C)
    plan = planned_spend(panel)
    usable = {n: MMMResults.load(C / d) for n, d in USABLE.items()}
    out = {"inputs_sha256": input_hashes(),
           "generator": {"seed": gen.SEED, "test_seed": gen.TEST_SEED,
                         "tv_adstock": GENERATOR_TV_ADSTOCK, "l_max": gen.L_MAX,
                         "tv_switch_off_roi": json.loads(
                             (C / "truth.json").read_text(encoding="utf-8"))["roi_switch_off"]["tv"]},
           "planned_weekly_spend": {g: round(v, 2) for g, v in plan.items()},
           "usable": carryover_grid(usable, panel, "tv", dark_weeks=dark, cooldowns=cooldown,
                                    planned_weekly_spend=plan, truth=truth, n_sims=n_sims)}
    scen = {n: MMMResults.load(C / d) for n, d in SCENARIO.items()}
    out["robyn_scenario"] = carryover_grid(scen, panel, "tv", dark_weeks=dark,
                                           cooldowns=cooldown, planned_weekly_spend=plan,
                                           n_sims=n_sims)
    theta = (scen["robyn"].carryover.get("tv") or {}).get("mean")
    out["robyn_scenario"]["note"] = (
        f"Robyn's adstock is a point estimate (theta {theta}, its selected model; no "
        "posterior), so this scenario carries no carryover uncertainty. Its theta is below "
        f"the generator's TV adstock ({GENERATOR_TV_ADSTOCK}, normalised over {gen.L_MAX} "
        "lags; the conventions differ, so compare shares rather than parameters): it expects "
        "more of the effect inside the window than the truth does."
        if theta is not None else "Robyn's export records no adstock.")
    return out


if __name__ == "__main__":
    res = run()
    path = C / "tv_carryover_grid.json"
    path.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {path}")
