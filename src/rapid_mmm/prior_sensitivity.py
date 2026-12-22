"""Prior sensitivity (0.12.1 item 3; docs/design/prior_sensitivity_threshold.md).

For each hb and PyMC-Marketing fit, three refits loosen one prior each
and keep everything else (data, seed, sampler settings):

- **roi:** the ROI prior's log-scale sigma doubled, median kept;
- **carryover:** every Beta(a, b) keeps its mean, with a + b cut to 4 and
  neither a nor b below 1;
- **saturation:** the spread doubled (hb: half-saturation sdlog, median
  kept; PyMC-Marketing: lam's Gamma with its standard deviation doubled
  and its mean kept, so its median falls from 2.67 to 1.82; the ROI
  prior's centre still uses the original lam median).

A refit whose setting the model wouldn't read (a wider ROI prior on a fit
without the ROI-scaled effect prior, a carryover prior already as wide as
a + b = 4) is refused: it would be the original fit again, read as a pass.

A channel whose posterior median switch-off ROI moves by more than 25% of
the original 90% interval width in any refit has its identifiability
capped at C. A refit that fails the convergence standard, or doesn't run,
is "not assessed" and caps nothing: a deliberately loosened prior can fail
to converge for reasons that say nothing about the original fit.

The prior predictive gate is computed for each refit and recorded, but it
doesn't stop the refit: a loosened prior is a probe, not a prior anyone
proposes to use (business F's hb ROI refit puts media's prior share at up
to 137% of revenue).

The summary is ``prior_sensitivity.json`` beside the original export,
which grading reads. numpy is imported inside functions.
"""

from __future__ import annotations

import copy
import json
import math
from collections.abc import Mapping
from pathlib import Path

from .errors import UserValueError
from .grades import sensitivity_capped

FILE = "prior_sensitivity.json"
FOLDER = "prior_sensitivity"        # <business>/prior_sensitivity/<engine>_<prior>/: the refits
RULE = ("a channel's posterior median switch-off ROI moving by more than 25% of the original "
        "fit's 90% interval width, in a refit with one prior loosened, caps identifiability at C; "
        "a refit that fails the convergence standard or doesn't run is not assessed and caps "
        "nothing (approved 2026-12-20)")
PRIORS = ("roi", "carryover", "saturation")
ENGINES = ("hb", "pymc")
CONCENTRATION = 4.0                 # a + b of a loosened carryover Beta
BETA_FLOOR = 1.0
# Business F's acceptance check failed on 2026-12-21 (online video wasn't
# flagged: no judged refit moved it more than 7% of its range), so, as
# approved beforehand, the check ships in 0.12.1 as a note: findings are
# listed with the grades and cap nothing. Nothing was retuned. DECISIONS.md.
CAPS_GRADE = False
NOTE_ONLY = "a note, not a cap: the check failed its acceptance test on business F (2026-12-21)"
PRIOR_WORDS = {"roi": "the ROI prior", "carryover": "the carryover prior",
               "saturation": "the saturation prior"}


def loosened_beta(a: float, b: float) -> tuple[float, float]:
    """Beta(a, b) with its mean kept and a + b = 4, neither below 1."""
    m = a / (a + b)
    na, nb = CONCENTRATION * m, CONCENTRATION * (1 - m)
    if na < BETA_FLOOR:
        na, nb = BETA_FLOOR, CONCENTRATION - BETA_FLOOR
    elif nb < BETA_FLOOR:
        na, nb = CONCENTRATION - BETA_FLOOR, BETA_FLOOR
    return round(na, 2), round(nb, 2)


def loosened_gamma(shape: float, rate: float) -> tuple[float, float]:
    """Gamma(shape, rate) with its mean kept and its standard deviation
    doubled: shape / 4, rate / 4."""
    return shape / 4, rate / 4


def refit_config(config: Mapping, engine: str, prior: str, channels: list[str]) -> dict:
    """The fit config with one prior loosened; everything else unchanged
    except the prior gate, which is recorded rather than enforced."""
    from .priors import PYMC_ALPHA_DEFAULT, PYMC_LAM_PRIOR, ROI_PRIOR

    if engine not in ENGINES or prior not in PRIORS:
        raise UserValueError(
            what=f"no prior sensitivity refit for engine {engine!r} and prior {prior!r}.",
            why=f"the refits are for engines {', '.join(ENGINES)} and priors {', '.join(PRIORS)}.",
            next_step="pick an engine and a prior from those lists.")
    c = copy.deepcopy(dict(config))
    ms = c.setdefault("model_spec", {})
    _check_it_loosens(ms, engine, prior)
    if prior == "roi":
        ms["roi_prior_sigma"] = 2 * float(ms.get("roi_prior_sigma", ROI_PRIOR[1]))
    elif prior == "carryover":
        from .hb_export import HB_ADSTOCK_DEFAULT
        default = HB_ADSTOCK_DEFAULT if engine == "hb" else PYMC_ALPHA_DEFAULT
        given = ms.get("adstock_prior") or {}
        old = {ch: tuple(map(float, given.get(ch, default))) for ch in channels}
        ms["adstock_prior"] = {ch: list(loosened_beta(*old[ch])) for ch in channels}
        same = [ch for ch in channels if tuple(ms["adstock_prior"][ch]) == old[ch]
                or sum(old[ch]) <= CONCENTRATION]
        if same:
            raise UserValueError(
                what=(f"the carryover refit wouldn't loosen {', '.join(same)}'s prior "
                      f"({', '.join(f'Beta{old[ch]}' for ch in same)})."),
                why=(f"loosening keeps the mean and cuts a + b to {CONCENTRATION:g}; a prior already "
                     "that wide would be left as it is or tightened, and the refit would then read "
                     "as the return holding when the prior is loosened."),
                next_step=("leave the carryover refit out for this fit (the check stays not run "
                           "for it), or set a tighter model_spec.adstock_prior for these channels."))
    elif engine == "hb":
        from .hb_export import HALF_SAT_SDLOG
        ms["half_saturation_sdlog"] = 2 * float(ms.get("half_saturation_sdlog", HALF_SAT_SDLOG))
    else:
        ms["lam_prior"] = list(loosened_gamma(*map(float, ms.get("lam_prior", PYMC_LAM_PRIOR))))
    # The export still writes prior_check.json, so the gate is recorded.
    c["prior_gate"] = False
    return c


def _check_it_loosens(ms: Mapping, engine: str, prior: str) -> None:
    """Refuse a refit whose setting the model wouldn't read: it would fit
    the original model again, and read as the return holding."""
    problem = None
    if prior == "roi" and ms.get("effect_prior", "default") != "roi":
        problem = ("the fit doesn't use the ROI-scaled effect prior (model_spec.effect_prior is "
                   f"{ms.get('effect_prior', 'default')!r}), so a wider ROI prior changes nothing",
                   "the ROI refit")
    elif prior == "saturation" and engine == "hb" and (
            ms.get("saturation", "logistic") != "logistic"
            or ms.get("saturation_prior", "half_saturation") != "half_saturation"):
        problem = ("hb's saturation refit widens the half-saturation prior, which this fit doesn't "
                   "use (it needs logistic saturation with saturation_prior half_saturation)",
                   "the saturation refit")
    if problem:
        raise UserValueError(
            what=f"{problem[1]} wouldn't loosen anything in this fit.",
            why=problem[0] + "; the refit would be the original fit again.",
            next_step=f"leave {problem[1]} out for this fit; the check stays not run for it.")


RETUNE = {"tune": 3000, "target_accept": 0.99}      # hb on business C's rule (2026-12-13)


def retune(config: Mapping) -> dict:
    """A refit at REVIEW is rerun once with more tuning and the same seed
    (decided 2026-12-21); it is judged only if the rerun passes."""
    c = copy.deepcopy(dict(config))
    c["sampling"] = {**(c.get("sampling") or {}), **RETUNE}
    return c


# ------------------------------------------------------------------ judging

def _summary(draws) -> dict:
    import numpy as np
    x = np.asarray(draws, float)
    lo, hi = np.quantile(x, [0.05, 0.95])
    return {"median": float(np.median(x)), "ci": [float(lo), float(hi)], "draws": int(x.size)}


def roi_draws(export_dir: str | Path) -> dict[str, list[float]]:
    """Each channel's posterior switch-off ROI draws: the export's 1,000
    prior-block draws when present (the contraction check's), else the
    export's own draws."""
    from .results import MMMResults
    r = MMMResults.load(export_dir)
    block = json.loads((Path(export_dir) / "model_info.json").read_text(encoding="utf-8")) \
        .get("prior_roi") or {}
    post = block.get("posterior") or {}
    return {ch: list(post.get(ch) or r.roi_draws(ch)) for ch in r.channels}


def judge(original: Mapping[str, list[float]], refit: Mapping[str, list[float]] | None,
          health: str | None, prior: str) -> dict:
    """One refit against the original fit, per channel. ``health`` is the
    refit's status on the repo's standard (PASS, REVIEW, FAIL) or None when
    it didn't run. Only PASS is judged."""
    if refit is None or health is None:
        return {"assessed": False, "reason": f"the refit loosening {PRIOR_WORDS[prior]} didn't run"}
    if health != "PASS":
        return {"assessed": False,
                "reason": f"the refit loosening {PRIOR_WORDS[prior]} didn't converge (health {health})"}
    out = {}
    for ch, d in original.items():
        if ch not in refit:
            out[ch] = {"assessed": False, "reason": f"{ch} isn't in the refit"}
            continue
        o, w = _summary(d), _summary(refit[ch])
        width = o["ci"][1] - o["ci"][0]
        move = w["median"] - o["median"]
        # A missing number is never a pass: NaN draws or a zero-width range
        # leave the channel not assessed (a NaN comparison is False).
        if not (math.isfinite(move) and math.isfinite(width) and width > 0):
            out[ch] = {"assessed": False, "original": o, "refit": w,
                       "reason": f"{ch}'s ROI draws give no finite median or range"}
            continue
        share = abs(move) / width
        out[ch] = {"original": o, "refit": w, "move": move, "share_of_range": share,
                   "fired": bool(sensitivity_capped(o["median"], w["median"], width))}
    return {"assessed": True, "health": health, "channels": out}


def reason(prior: str, row: Mapping) -> str:
    """The cap's reason, e.g. "the return moves 0.41, 38% of its range, when
    the carryover prior is loosened"."""
    return (f"the return moves {abs(row['move']):.2f}, {row['share_of_range']:.0%} of its range, "
            f"when {PRIOR_WORDS[prior]} is loosened")


def channel_verdict(summary: Mapping | None, ch: str) -> dict:
    """For grading: {"status": "not run" | "not assessed" | "capped" | "passed",
    "reason": ...}. Capped when any assessed refit fired; not assessed lists
    the refits that couldn't be judged."""
    if not summary:
        return {"status": "not run", "reason": "prior sensitivity not run"}
    fired, skipped, judged = [], [], []
    for prior in PRIORS:
        r = (summary.get("refits") or {}).get(prior)
        if r is None:
            skipped.append(f"the refit loosening {PRIOR_WORDS[prior]} wasn't run")
            continue
        if not r.get("assessed"):
            skipped.append(r.get("reason") or f"{PRIOR_WORDS[prior]}: not assessed")
            continue
        row = r["channels"].get(ch)
        if not row or "move" not in row:
            skipped.append((row or {}).get("reason") or f"{ch} isn't in the refit")
            continue
        judged.append(prior)
        if row["fired"]:
            fired.append(reason(prior, row))
    if fired:
        return {"status": "capped", "reason": "; ".join(fired), "not_assessed": skipped}
    if not judged:
        return {"status": "not assessed",
                "reason": "prior sensitivity not assessed: " + "; ".join(skipped)}
    # "each" only when every refit was judged; otherwise name the ones that were.
    short = {"roi": "ROI", "carryover": "carryover", "saturation": "saturation"}
    held = ("each prior is" if not skipped else
            f"{PRIOR_WORDS[judged[0]]} is" if len(judged) == 1 else
            f"the {' and '.join(short[p] for p in judged)} priors are")
    note = f"prior sensitivity: the return holds when {held} loosened"
    if skipped:
        note += "; not assessed: " + "; ".join(skipped)
    return {"status": "passed", "reason": note, "not_assessed": skipped}


def not_assessed_note(summaries: Mapping[str, Mapping | None]) -> str:
    """The grades' "Not assessed" line: per model, the refits that couldn't
    be judged, or "not run"."""
    parts = []
    for m, s in summaries.items():
        if s is None:
            parts.append(f"{m}: not run")
            continue
        why = [r.get("reason") for p, r in (s.get("refits") or {}).items() if not r.get("assessed")]
        why += [f"the refit loosening {PRIOR_WORDS[p]} wasn't run"
                for p in PRIORS if p not in (s.get("refits") or {})]
        if why:
            parts.append(f"{m}: " + "; ".join(why))
    return "; ".join(parts) if parts else "every refit was judged"


def read(export_dir: str | Path) -> dict | None:
    p = Path(export_dir) / FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
