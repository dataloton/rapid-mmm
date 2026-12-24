"""One convergence standard for every MCMC engine's health check.

Approved 2026-12-08 (criteria decisions, made after seeing results; it
replaces Meridian's ConvergenceConfig limits of 1.2 / 10 that results.py and
the PyMC-Marketing exporter used, and the hb exporter's own ESS limits are
kept as the shared ones):

- R-hat (max over parameters): at most 1.01 passes, up to 1.05 needs review,
  above 1.05 fails.
- Divergent transitions, as a share of post-warmup draws: none passes, up to
  1% needs review, more fails (any divergence indicates possible bias). Set
  knowing that it makes hb on business C (2.3%) "Not reliable".
- Minimum bulk effective sample size: at least 400 passes, 100 to 400 needs
  review, below 100 fails.

The exporters write these checks, and model_health re-applies them to any
export that carries the numbers, so older exports are judged the same way.
Robyn has no MCMC: its "Convergence" check is Nevergrad's and isn't covered.
Standard library only at import; ``rhat_summary`` imports numpy and ArviZ
when called (exporters only).
"""

from __future__ import annotations

RHAT_PASS = 1.01
RHAT_REVIEW = 1.05
DIVERGENCE_REVIEW = 0.01      # share of draws; 0 passes
ESS_PASS = 400
ESS_REVIEW = 100

STANDARD = (f"R-hat <= {RHAT_PASS} pass, <= {RHAT_REVIEW} review, above fail; divergences "
            f"none pass, <= {DIVERGENCE_REVIEW:.0%} of draws review, above fail; minimum "
            f"bulk ESS >= {ESS_PASS} pass, >= {ESS_REVIEW} review, below fail.")


def holdout_label(health: dict) -> str | None:
    """The export's ``holdout_leak`` as compare and grading print it. The
    train-only sentence says what was fixed and reads as good news on its
    own, so the verdict goes before it; every other label already says it."""
    leak = health.get("holdout_leak")
    if leak and health.get("kpi_scaling_train_only") is True:
        return f"Not a clean holdout. {leak}"
    return leak


def rhat_summary(arrays: dict) -> dict:
    """The largest R-hat over sampled parameters, element by element, from
    ``{name: array with chain and draw as its first two axes}``. Shared by
    the hb and PyMC-Marketing exporters (2026-12-11).

    An element constant across every draw has no R-hat (NaN) and is left
    out, listed in ``r_hat_constant``. A NaN R-hat on an element that
    varies (one chain, or a chain that didn't move) is not left out: it is
    listed in ``r_hat_undefined``, and ``sampler_checks`` fails it.
    ``max_r_hat`` is absent when no element has a finite R-hat."""
    import warnings

    import arviz as az
    import numpy as np

    best, constant, undefined = None, [], []
    for name, arr in arrays.items():
        vals = np.asarray(arr, dtype=float)
        shape = vals.shape[2:]
        flat = vals.reshape(vals.shape[0], vals.shape[1], -1)
        for j, idx in enumerate(np.ndindex(shape) if shape else [()]):
            x = flat[:, :, j]
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)   # NaN for one chain
                rh = float(np.asarray(az.rhat(x)))
            label = name + (str(list(idx)) if idx else "")
            if np.isnan(rh):
                (constant if x.max() == x.min() else undefined).append(label)
            elif best is None or rh > best[0]:
                best = (rh, name)
    out: dict = {"r_hat_constant": constant}
    if best:
        out["max_r_hat"], out["max_r_hat_parameter"] = best
    if undefined:
        out["r_hat_undefined"] = undefined
    return out


def ess_summary(arrays: dict) -> dict:
    """The smallest bulk effective sample size over sampled parameters,
    element by element, from ``{name: array with chain and draw as its first
    two axes}``: hb's rule, shared with the PyMC-Marketing and Meridian
    exporters (v0.12, so their fits can reach PASS). An element with no
    finite ESS (constant across draws) is left out; ``{}`` when none has
    one, so the check reads "not assessed"."""
    import math
    import warnings

    import arviz as az
    import numpy as np

    worst, where = math.inf, None
    for name, arr in arrays.items():
        vals = np.asarray(arr, dtype=float)
        flat = vals.reshape(vals.shape[0], vals.shape[1], -1)
        for j in range(flat.shape[2]):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                e = float(np.asarray(az.ess(flat[:, :, j], method="bulk")))
            if math.isfinite(e) and e < worst:
                worst, where = e, name
    return {"min_ess_bulk": worst, "min_ess_parameter": where} if where else {}


def posterior_arrays(posterior, names=None) -> dict:
    """``{name: array}`` with chain and draw first, from an xarray posterior
    (every variable, or ``names``)."""
    names = [n for n in (names or posterior.data_vars) if n in posterior]
    return {n: posterior[n].transpose("chain", "draw", ...).values for n in names}


def posterior_sampler_numbers(posterior, need_rhat: bool) -> dict:
    """Bulk ESS (and R-hat when ``need_rhat``) from an xarray posterior,
    every variable: Meridian's exporter, which can't name its free
    parameters the way PyMC-Marketing can."""
    arrays = posterior_arrays(posterior)
    return {**(rhat_summary(arrays) if need_rhat else {}), **ess_summary(arrays)}


def rhat_status(h: dict) -> str:
    """R-hat's own status for a health block or a result row: FAIL when an
    element's R-hat is undefined or no finite R-hat was recorded (absent
    ``max_r_hat`` means undefined, never "not checked"), else the
    thresholds. A record from before 2026-12-11 always has ``max_r_hat``
    and gets the status it had."""
    if h.get("r_hat_undefined") or h.get("max_r_hat") is None:
        return "FAIL"
    return rhat_check(float(h["max_r_hat"]))["status"]


def rhat_text(rhat: float) -> str:
    """R-hat to 3 decimals, with more only when 3 would print a threshold
    the value is above: 1.0103 is "1.0103", never "1.010" beside REVIEW. One
    formatter for the standard's message, the dashboard and the report."""
    rhat = float(rhat)
    for nd in range(3, 16):
        s = f"{rhat:.{nd}f}"
        if not any(rhat > t and float(s) <= t for t in (RHAT_PASS, RHAT_REVIEW)):
            return s
    return repr(rhat)


def rhat_check(rhat: float, parameter: str | None = None) -> dict:
    st = "PASS" if rhat <= RHAT_PASS else "REVIEW" if rhat <= RHAT_REVIEW else "FAIL"
    where = f" ({parameter})" if parameter else ""
    msg = f"Max R-hat is {rhat_text(rhat)}{where}"
    msg += {"PASS": f", at most {RHAT_PASS}.",
            "REVIEW": f": above {RHAT_PASS}, so the chains aren't fully converged; run "
                      "longer chains before trusting the intervals.",
            "FAIL": f": above {RHAT_REVIEW}, so the chains did not converge; the results "
                    "are unreliable."}[st]
    return {"name": "Convergence", "status": st, "channels": [], "message": msg}


def divergence_check(n: int, draws: int) -> dict:
    share = n / max(draws, 1)
    st = "PASS" if n == 0 else "REVIEW" if share <= DIVERGENCE_REVIEW else "FAIL"
    msg = ("No divergent transitions." if n == 0 else
           f"{n} divergent transitions ({share:.1%} of draws)"
           + (": the sampler struggled in part of the posterior, so treat intervals with "
              "care." if st == "REVIEW" else
              f": above {DIVERGENCE_REVIEW:.0%}, so the posterior is not reliably explored."))
    return {"name": "Divergences", "status": st, "channels": [], "message": msg}


def ess_check(ess: float, parameter: str | None = None) -> dict:
    st = "PASS" if ess >= ESS_PASS else "REVIEW" if ess >= ESS_REVIEW else "FAIL"
    where = f" ({parameter})" if parameter else ""
    msg = f"Minimum bulk ESS is {ess:.0f}{where}" + (
        "." if st == "PASS" else f"; below {ESS_PASS if st == 'REVIEW' else ESS_REVIEW}, so "
        "draw more samples before trusting the intervals.")
    return {"name": "Effective sample size", "status": st, "channels": [], "message": msg}


SAMPLER_KEYS = ("max_r_hat", "r_hat_undefined", "divergences", "draws", "min_ess_bulk")
NOT_ASSESSED_STATUS = "REVIEW"     # a check that can't be done caps; it never passes


def sampled(h: dict) -> bool:
    """Whether a health block comes from an MCMC fit: its exporter marks it
    (``mcmc``, v0.12) or it carries any sampler number. Robyn and ARIMA
    blocks carry none and are judged by their own checks."""
    return bool(h.get("mcmc")) or any(h.get(k) is not None for k in SAMPLER_KEYS)


def not_assessed_check(name: str, why: str) -> dict:
    """A check the export can't support: "not assessed", held at REVIEW."""
    return {"name": name, "status": NOT_ASSESSED_STATUS, "assessed": False, "channels": [],
            "message": f"{name} not assessed: {why}. The status is held at "
                       f"{NOT_ASSESSED_STATUS} until it can be checked."}


def sampler_checks(h: dict) -> list[dict]:
    """The shared checks for an MCMC export's health block (none for a block
    that isn't sampled). A number the export doesn't carry gives a "not
    assessed" check held at REVIEW (v0.12), never a silent pass."""
    if not sampled(h):
        return []
    out = []
    if h.get("r_hat_undefined"):
        bad = h["r_hat_undefined"]
        # Its own name: apply_standard keys checks by name, and the finite
        # R-hat check below is "Convergence".
        out.append({"name": "Convergence (undefined R-hat)", "status": "FAIL", "channels": [],
                    "message": f"R-hat is undefined for {len(bad)} varying parameter "
                               f"element(s) (e.g. {bad[0]}): one chain, or a chain that "
                               "didn't move, can't be judged."})
    if h.get("max_r_hat") is not None:
        out.append(rhat_check(float(h["max_r_hat"]), h.get("max_r_hat_parameter")))
    elif not h.get("r_hat_undefined"):
        out.append(not_assessed_check("Convergence", "the export records no R-hat"))
    if h.get("divergences") is not None and h.get("draws"):
        out.append(divergence_check(int(h["divergences"]), int(h["draws"])))
    else:
        out.append(not_assessed_check(
            "Divergences", "the export records no divergence count" if h.get("divergences") is None
            else "the export records divergences but not the number of draws"))
    if h.get("min_ess_bulk") is not None:
        out.append(ess_check(float(h["min_ess_bulk"]), h.get("min_ess_parameter")))
    else:
        out.append(not_assessed_check("Effective sample size",
                                      "the export records no bulk effective sample size"))
    return out


HOLDOUT_MAPE_REVIEW = 0.20


def fit_checks(h: dict) -> list[dict]:
    """The sampler checks plus goodness of fit (holdout when there is one,
    else in-sample), as hb and PyMC-Marketing exports carry them."""
    checks = sampler_checks(h)
    fit = h.get("fit", {}).get("national", {})
    test, label = (fit.get("test"), "Holdout") if fit.get("test") else (fit.get("all"), "In-sample")
    if test:
        r2, mape = test.get("r_squared"), test.get("mape")
        bad = (r2 is not None and r2 < 0) or (mape is not None and mape > HOLDOUT_MAPE_REVIEW)
        checks.append({"name": "Goodness of fit", "status": "REVIEW" if bad else "PASS",
                       "channels": [],
                       "message": f"{label} R² {r2:.2f}, MAPE {mape:.1%}." if r2 is not None
                       and mape is not None else f"{label} fit metrics incomplete."})
    return checks


ORDER = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
ENGINE_REVIEW = "Engine review"
STANDARD_NOTE = ("The status follows the shared convergence standard (health_rules); the "
                 "engine's own review was more lenient and is kept as engine_status.")


def apply_standard(health: dict) -> dict:
    """An export's health block with its status on the shared standard.

    Each shared check replaces the engine's check of the same name (keeping
    the engine's status as ``engine_status`` where it differs), missing ones
    are added, and ``status`` becomes the worst of the engine's own status
    and the shared checks. The engine's status, if more lenient, is kept as
    ``engine_status``, explained in ``status_standard``. An MCMC block with no
    status of its own never starts as PASS (v0.12): the engine's review is a
    "not assessed" check held at REVIEW. Pure and idempotent; a block that
    isn't sampled (Robyn, ARIMA) comes back unchanged."""
    shared = sampler_checks(health)
    if not shared:
        return health
    out = dict(health)
    own = (health["engine_status"] if "engine_status" in health else health.get("status"))
    own = own.upper() if own else None
    if own is None and not any(c.get("name") == ENGINE_REVIEW for c in health.get("checks") or []):
        shared = shared + [not_assessed_check(ENGINE_REVIEW, "the export records no status of "
                                                             "the engine's own")]
    by = {c["name"]: c for c in shared}
    checks = []
    for c in health.get("checks") or []:
        s = by.pop(c.get("name"), None)
        if s is None:
            checks.append(c)
            continue
        own_c = c.get("engine_status", c.get("status"))
        checks.append(dict(s, engine_status=own_c) if own_c and own_c != s["status"] else s)
    out["checks"] = checks + list(by.values())
    judged = shared + [c for c in health.get("checks") or [] if c.get("name") == ENGINE_REVIEW]
    worst = max(([own] if own else []) + [c["status"] for c in judged], key=lambda s: ORDER.get(s, 0))
    if worst != own:
        # Not in health["notes"]: those are the exporter's own (parts that
        # failed, and Robyn's values near an end of their search range).
        out["engine_status"] = own
        out["status"] = worst
        out["status_standard"] = STANDARD_NOTE
        # The engine's own summary would contradict the status (R36).
        engine_summary = health.get("engine_summary", health.get("summary"))
        why = "; ".join(c["message"].rstrip(".") for c in judged if c["status"] == worst)
        out["summary"] = (f"{worst} on the shared convergence standard ({why})."
                          + (f" The engine's own summary: {engine_summary}" if engine_summary else ""))
        out["engine_summary"] = engine_summary      # None too, so a second pass doesn't nest
    return out
