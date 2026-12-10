"""Evidence grades on real exports (Phase 3): build each component's input
from committed outputs and grade every model x channel with ``grades``.

Reads, per dataset: each model's export (``model_info.json`` health and
per-chain block, ROI and its interval), ``diagnose_data`` on the dataset's
diagnosis config (identifiability, collinearity, confounding with Shapley
mediator shares, readout checks), the experiment registry, and the
knowledge-base entries' ``grade_cap``. It never reads ``truth.json`` or
``test_truth.json``: grades must be computable for a real client. The truth
is used only afterwards, by ``scripts/validate_grades.py``.

The rules and thresholds are in docs/fitting_plans/phase3_evidence.md
(approved 2026-12-10).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Mapping

from . import grades, knowledge, registry
from .health_rules import sampler_checks

RULES = "docs/fitting_plans/phase3_evidence.md (approved 2026-12-10)"
MEDIATOR_SHARE = 0.20            # decision 10
_ORDER = {"PASS": 0, "REVIEW": 1, "FAIL": 2}


def _comp(level, reason: str, **value) -> dict:
    return {"level": level, "reason": reason, **({"value": value} if value else {})}


def raw_health(results) -> dict:
    """Health on the repo's one convergence standard (an export's own
    ``status`` is not used: Meridian's says PASS above R-hat 1.01)."""
    h = results.health or {}
    checks = sampler_checks(h)
    status = max((c["status"] for c in checks), key=_ORDER.get) if checks else None
    verdict = results.model_health().get("verdict")
    return {"status": status, "verdict": verdict,
            "failed": status == "FAIL" or verdict == "Not reliable",
            "max_r_hat": h.get("max_r_hat"), "divergences": h.get("divergences"),
            "draws": h.get("draws"), "min_ess_bulk": h.get("min_ess_bulk"),
            "identified_r_hat": h.get("identified_r_hat"),
            "checks": {c["name"]: c["status"] for c in checks}}


def _check(diag: Mapping, name: str) -> dict:
    return next((c for c in diag["checks"] if c["check"] == name), {"details": {}, "status": None})


def data_flags(diag: Mapping) -> dict:
    """Per channel, what diagnose_data flagged, and the KB entries (with
    their grade caps) that name it."""
    d = lambda n: _check(diag, n).get("details") or {}
    pairs = d("collinearity.pairs").get("pairs") or []
    vif_pairs = "vif-passes-but-pairs-are-inseparable" in (_check(diag, "collinearity.pairs").get("entries") or [])
    out: dict[str, dict] = {}
    for ch in diag["data"]["channels"]:
        partners = sorted({q["b"] if q["a"] == ch else q["a"] for q in pairs if ch in (q["a"], q["b"])})
        cv = d("identifiability.within_region").get("within_geo_cv", {}).get(ch)
        out[ch] = {"on_air_share": d("identifiability.weeks_on_air").get("on_air_share", {}).get(ch),
                   "within_geo_cv": None if cv is None or cv != cv else cv,
                   "pairs": partners,
                   "curve_identifiable": ch not in d("identifiability.spend_levels").get("flagged", []),
                   "entries": []}
        if ch in d("identifiability.flight_timing").get("flagged", []):
            out[ch]["entries"].append(("flighted-channels-run-in-high-weeks", "flights in high-sales weeks"))
        if partners:
            out[ch]["entries"].append(("collinear-channels-swap-a-brand-effect",
                                       "moves with " + ", ".join(partners)))
            if vif_pairs:
                out[ch]["entries"].append(("vif-passes-but-pairs-are-inseparable",
                                           "VIF passes but the pair is inseparable"))
        if ch in d("confounding.demand_following").get("flagged", []):
            out[ch]["entries"].append(("demand-following-channel-over-credited", "spend follows demand"))
    return out


def mediator_entries(diag: Mapping, model_controls) -> dict[str, list]:
    """Channels explaining at least 20% of a flagged control's explained
    variance (Shapley), for controls this model uses (decision 10)."""
    det = _check(diag, "confounding.mediators").get("details") or {}
    out: dict[str, list] = {}
    for ctrl, sh in (det.get("mediator_shares") or {}).items():
        if ctrl not in model_controls:
            continue
        for ch, s in sh["share"].items():
            if s >= MEDIATOR_SHARE:
                out.setdefault(ch, []).append(
                    ("control-is-a-mediator", f"{s:.0%} of {ctrl}'s explained variance ({sh['method']})"))
    return out


Z90 = 1.6448536269514722


def prior_part(results, model_info: Mapping, ch: str, *, robyn: bool = False) -> dict:
    """Identifiability's prior part: log-scale contraction of the channel's
    ROI from the export's ``prior_roi`` block (approved 2026-12-10). The
    prior width comes from the LogNormal sigma where the export records the
    ROI prior as LogNormal, else from the prior draws. A posterior median
    outside the prior's central 90% is a note only."""
    if robyn:
        return {"level": None, "reason": "Robyn has no prior"}
    block = model_info.get("prior_roi")
    if not block:
        return {"level": None, "reason": "no prior ROI draws in this export"}
    post = results.roi_draws(ch)
    lognormal = (block.get("roi_prior") or {}).get(ch)
    draws = (block.get("channels") or {}).get(ch) or []
    try:
        if lognormal and lognormal.get("distribution") == "LogNormal":
            c = grades.log_contraction(post, prior_log_sigma=float(lognormal["sigma"]))
            lo = math.exp(lognormal["mu"] - Z90 * lognormal["sigma"])
            hi = math.exp(lognormal["mu"] + Z90 * lognormal["sigma"])
            width_from = "the LogNormal prior's sigma"
        else:
            c = grades.log_contraction(post, prior=draws)
            lo, hi = grades._quantile(draws, 0.05), grades._quantile(draws, 0.95)
            width_from = f"{len(draws)} prior draws"
    except ValueError as e:
        return {"level": None, "reason": f"contraction not computable: {e}"}
    med = grades._quantile(post, 0.5)
    out = {"level": grades.contraction_level(c), "contraction": round(c, 4),
           "prior_width_from": width_from, "prior_90": [lo, hi], "posterior_median": med,
           "posterior_draws": len(post), "prior_draws": len(draws)}
    if not lo <= med <= hi:
        out["note"] = "the data disagree with the prior: the posterior median is outside its central 90%"
    return out


def readout_checks(diag: Mapping) -> dict[str, dict]:
    return {c["check"].split(".", 1)[1]: c for c in diag["checks"] if c["check"].startswith("experiments.")}


def experiment_component(results, model_info: Mapping, ch: str, records, checks: Mapping,
                         weekly_csv: str | Path | None, geo_col: str, date_col: str) -> tuple[dict, bool]:
    """Experiment backing for one channel (decisions 11 and 14). Returns the
    component and whether a validated readout contradicts the model."""
    from . import converted_prior

    recs = [r for r in records if r.get("channel") == ch and r.get("design_type") != "factorial"
            and not r.get("exclude_from_calibration")]
    excluded = [r["id"] for r in records if r.get("channel") == ch and r.get("exclude_from_calibration")]
    if not recs:
        why = "no experiment on the channel" + (f" (excluded from calibration: {', '.join(excluded)})"
                                                 if excluded else "")
        return _comp(None, why), False
    used = {u.get("id") for u in (model_info.get("calibration_experiments") or {}).get("used") or []}
    rows, level, contradicted = [], None, False
    for rec in recs:
        chk = checks.get(rec["id"], {})
        validated = chk.get("status") == "pass"
        try:
            hist = converted_prior.region_history(weekly_csv, ch, rec["geos"]["treatment"],
                                                  period=results.period, geo_col=geo_col, date_col=date_col)
            pred = converted_prior.predict_experiment(results, rec, hist)
        except (ValueError, KeyError, OSError) as e:
            rows.append({"id": rec["id"], "level": None, "reason": f"no prediction: {e}"})
            continue
        lift = rec["lift"]
        test = grades.contradiction(float(lift["estimate"]), float(lift["se"]), pred)
        lv = grades.experiment_level(validated=validated, contradicts=test["contradicts"])
        contradicted |= validated and test["contradicts"]
        rows.append({"id": rec["id"], "level": lv, "validated": validated,
                     "readout_check": chk.get("status"), "estimate": lift["estimate"], "se": lift["se"],
                     "predicted_q05_q95": [grades._quantile(pred, 0.05), grades._quantile(pred, 0.95)],
                     "difference_90": test["interval"], "contradicts": test["contradicts"],
                     "used_in_calibration": rec["id"] in used})
        level = grades.worst([level, lv]) if lv else level
    if level is None:
        reasons = "; ".join(r.get("reason") or "a flagged readout outside the prediction can't contradict"
                            for r in rows)
        return _comp(None, reasons, records=rows), contradicted
    reason = ("validated readout" if any(r.get("validated") for r in rows) else "readout flagged for review") \
        + ("; the model was calibrated on it, so the match is not independent"
           if any(r.get("used_in_calibration") for r in rows) else "")
    return _comp(level, reason, records=rows), contradicted


def model_entries(name: str, results, model_info: Mapping, channels, uncalibrated=None) -> dict[str, list]:
    """KB entries read from the model's own outputs, per channel."""
    from .knowledge import signals

    out: dict[str, list] = {}
    sc = signals.split_chains(model_info)
    if sc["fired"]:
        named = list((sc["values"].get("roi_by_chain") or {})) or list(channels)
        for ch in named:
            out.setdefault(ch, []).append(("stuck-chain-or-competing-modes", sc["detail"]))
    cal = model_info.get("calibration_experiments")
    ct = signals.calibration_targets_switch_off(cal)
    if ct["fired"]:
        for conv in cal.get("converted") or []:
            if conv.get("experiment") in ct["values"]["go_dark_experiments"]:
                out.setdefault(conv["channel"], []).append(("calibration-must-target-the-experiment", ct["detail"]))
    if uncalibrated is not None and cal and cal.get("converted"):
        import math
        shifts = {c["channel"]: {"before": uncalibrated.channel_roi(c["channel"])["roi"],
                                 "after": results.channel_roi(c["channel"])["roi"],
                                 "prior_median": math.exp(c["prior"]["mu"])}
                  for c in cal["converted"] if c.get("prior", {}).get("distribution") == "LogNormal"}
        po = signals.prior_overridden(shifts)
        if po["fired"]:
            for ch, m in po["values"]["move_share"].items():
                if m < 0.25:
                    out.setdefault(ch, []).append(("prior-cant-override-confounded-evidence", po["detail"]))
    return out


def grade_dataset(diagnosis_config: str | Path, models: Mapping[str, Mapping], *,
                  diagnosis: Mapping | None = None) -> dict:
    """``models``: name -> {"export": folder, "config": fit config,
    optional "uncalibrated": the export a calibrated fit was converted from}."""
    from .compare import _channel_row, channel_verdict
    from .diagnose import diagnose
    from .results import MMMResults

    diag = diagnosis or diagnose(str(diagnosis_config))
    dcfg = json.loads(Path(diagnosis_config).read_text(encoding="utf-8"))
    base = Path(diagnosis_config).parent
    weekly = (base / dcfg["csv_path"]).resolve() if "csv_path" in dcfg else None
    cols = dcfg.get("coord_to_columns") or {}
    geo_col, date_col = cols.get("geo", dcfg.get("geo_column", "geo")), cols.get("time", dcfg.get("date_column", "date"))
    exp_dir = diag["data"].get("experiments")
    records = registry.load_all(exp_dir) if exp_dir else []
    checks = readout_checks(diag)
    flags = data_flags(diag)
    caps = {e["id"]: (e["grade_cap"], e["shared_blind_spot"]) for e in knowledge.entries()}

    loaded, info, health = {}, {}, {}
    for m, spec in models.items():
        loaded[m] = MMMResults.load(spec["export"])
        info[m] = json.loads((Path(spec["export"]) / "model_info.json").read_text(encoding="utf-8"))
        health[m] = raw_health(loaded[m])
    healthy = [m for m in models if not health[m]["failed"]]

    out_models: dict = {}
    channels = list(diag["data"]["channels"])
    for m, spec in models.items():
        r, mi = loaded[m], info[m]
        fit_cfg = json.loads(Path(spec["config"]).read_text(encoding="utf-8"))
        controls = fit_cfg.get("control_columns") or (fit_cfg.get("coord_to_columns") or {}).get("controls") or []
        unc = MMMResults.load(spec["uncalibrated"]) if spec.get("uncalibrated") else None
        med = mediator_entries(diag, controls)
        own = model_entries(m, r, mi, r.channels, unc)
        robyn = "robyn" in (r.engine or "").lower()
        hf = health[m]
        per: dict = {}
        for ch in r.channels:
            if ch not in flags:
                continue
            f = flags[ch]
            conv = _comp(grades.convergence_level(hf["status"],
                                                  stuck_chains=any(e[0] == "stuck-chain-or-competing-modes"
                                                                   for e in own.get(ch, []))),
                         f"health {hf['status']} on the repo's standard (raw R-hat {hf['max_r_hat']})",
                         identified_r_hat=hf["identified_r_hat"])
            if robyn:
                conv = _comp(None, "Robyn has no posterior")
            data_lv = grades.data_level(on_air_share=f["on_air_share"] if f["on_air_share"] is not None else 1.0,
                                        within_geo_cv=f["within_geo_cv"], in_flagged_pair=bool(f["pairs"]))
            prior = prior_part(r, mi, ch, robyn=robyn)
            ident_lv = grades.worst([data_lv, prior["level"]]) if prior["level"] else data_lv
            ident = _comp(ident_lv,
                          ("lower of the data part and the prior part" if prior["level"] else
                           f"data part only: prior part not assessed ({prior['reason']})")
                          + "; prior sensitivity not run",
                          on_air_share=f["on_air_share"], within_geo_cv=f["within_geo_cv"], pairs=f["pairs"],
                          data_part=data_lv, prior_part=prior)
            if m in healthy and len(healthy) >= 2:
                rows = {h: _channel_row(loaded[h], ch) for h in healthy if ch in loaded[h].channels}
                v = channel_verdict(rows) if len(rows) >= 2 else {}
                verdict = v.get("verdict")
                if verdict == "disagree" and v.get("outlier"):
                    verdict = "outlier"
                agree = _comp(grades.agreement_level(verdict, len(rows)),
                              v.get("reason", "one healthy engine"), verdict=verdict,
                              outlier=v.get("outlier"), models=list(rows))
            else:
                agree = _comp(None, "the model failed health" if m not in healthy else "one healthy engine")
            exp, contradicted = experiment_component(r, mi, ch, records, checks, weekly, geo_col, date_col)
            fired = [*f["entries"], *med.get(ch, []), *own.get(ch, [])]
            if ch in {rec.get("channel") for rec in records}:
                for rid, c in checks.items():
                    rec = next((x for x in records if x["id"] == rid), {})
                    if rec.get("channel") == ch and "experiment-readout-confounded" in (c.get("entries") or []):
                        fired.append(("experiment-readout-confounded", f"readout {rid} flagged"))
            kb_caps = [caps[e][0] for e, _ in fired if caps.get(e, (None,))[0]]
            kb = _comp(grades.kb_level(kb_caps), "lowest grade_cap among the entries firing" if kb_caps
                       else "no capping entry fires",
                       entries=[{"id": e, "grade_cap": caps.get(e, (None,))[0], "why": w} for e, w in fired])
            shared = any(caps.get(e, (None, False))[1] for e, _ in fired)
            comps = {"convergence": conv, "identifiability": ident, "agreement": agree,
                     "experiment": exp, "kb": kb}
            g = grades.grade_channel({k: c["level"] for k, c in comps.items()}, contradicted=contradicted,
                                     shared_blind_spot=shared, ppc_failed=False, robyn=robyn,
                                     health_failed=hf["failed"], curve_identifiable=f["curve_identifiable"])
            roi = r.channel_roi(ch)
            per[ch] = {"roi_grade": g["roi_grade"], "curve_grade": g["curve_grade"], "set_by": g["set_by"],
                       "curve_identifiable": f["curve_identifiable"], "shared_blind_spot": shared,
                       "roi": roi["roi"], "roi_ci": roi.get("roi_ci"), "components": comps}
        out_models[m] = {"export": str(spec["export"]).replace("\\", "/"), "engine": r.engine, "health": hf,
                         "predictive_check": {"level": None,
                                              "reason": "not assessed: the export has no holdout"
                                              if not (r.model_health().get("holdout")) else
                                              "not assessed: the export has no holdout predictive interval"},
                         "channels": per}
    headline = {}
    for ch in channels:
        per_model = {m: out_models[m]["channels"][ch] for m in models if ch in out_models[m]["channels"]}
        h = grades.headline(per_model, [m for m in healthy if m in per_model])
        if h.get("roi_grade"):
            worst_m = [m for m in h["models"] if per_model[m]["roi_grade"] == h["roi_grade"]]
            h["set_by"] = {m: per_model[m]["set_by"] for m in worst_m}
        headline[ch] = h
    refs = [x["id"] for x in records if x.get("design_type") not in ("go_dark", "factorial")
            and not x.get("exclude_from_calibration")]
    not_assessed = {
        "prior_contraction": sorted(m for m in models if not info[m].get("prior_roi")),
        "prior_contraction_reason": "these exports have no prior ROI draws (prior_roi) yet: "
                                    "re-export them (decision 4)",
        "prior_sensitivity": "not run",
        "predictive_check": sorted(m for m in models if out_models[m]["predictive_check"]["level"] is None),
        "priors_imply_absurd_media_share": "prior_check.json is not committed for any fit",
        "converged_but_wrong": (
            "no registry record usable as a reference (go-darks measure the experiment, not switch-off "
            "ROI; the others are excluded from calibration or absent)" if not refs else
            "reference records exist (" + ", ".join(refs) + ") but the ROI reference isn't built: not assessed"),
    }
    return {"dataset": diag["data"]["config"], "rules": RULES, "reads_truth": False,
            "healthy_models": healthy, "not_assessed": not_assessed, "models": out_models,
            "headline": headline}
