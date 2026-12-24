"""Fit Meridian on business F and export it with rapid-mmm's exporter.

Run where Meridian runs (it needs AVX2; see docs/engines.md), with a Python
that has rapid-mmm and one Meridian version installed. The Colab notebook
beside this file does that for 2.2 and 2.3.

    python examples/meridian_business_f/fit_meridian_f.py --label meridian_fit
    python examples/meridian_business_f/fit_meridian_f.py --label meridian_2_3
    python examples/meridian_business_f/fit_meridian_f.py --label meridian_2_3_leaky --leaky
    python examples/meridian_business_f/fit_meridian_f.py --label meridian_2_3_knots26 --knots 26
    python examples/meridian_business_f/fit_meridian_f.py --label meridian_fit \
        --export-only data/business_f/meridian_fit/model.binpb

Where the export goes: ``--label meridian_fit`` (the Meridian 2.2 fit) writes
to data/business_f/meridian_fit/, beside hb_fit and pymc_fit, to be
committed: install "google-meridian[schema]==2.2.2" for it, since the
package's meridian extra now installs 2.3. Any other label writes to
examples/meridian_business_f/outputs/<label>/, which is git-ignored.

What it does, in order:

1. Writes outputs/meridian_weekly.csv, which is weekly.csv with
   population = 1 (Meridian's geo models need a population; F has none).
   It uses the step the same-data check reruns (rapid_mmm.derived_data).
2. Sets the baseline's knots inside the 144 training weeks, so none falls in
   the holdout: the config's 13, or --knots N spread the same way.
3. Unless --leaky, makes Meridian's KPI scaling use the training weeks only.
   Meridian's holdout masks only the likelihood. Its KpiTransformer takes the
   mean and standard deviation of revenue over every geo and week, held-out
   weeks included (docs/learnings/holdout-leakage.md). The fix patches the
   transformer's class in this process only: after Meridian computes its two
   numbers, they are replaced by the same numbers over the training weeks.
   The exporter reads the record of it (step 7) and says it was applied.
4. Checks the fix before any sampling, and stops if a check fails:
   a. without the fix, numpy reproduces Meridian's own mean and stdev, so
      the patch replaces the right numbers;
   b. with the fix, the model's mean and stdev are the training weeks';
   c. with the fix, changing only held-out revenue leaves them unchanged
      (the test that is a strict xfail in tests/test_meridian_fit.py);
   d. the transformer's forward() uses the new numbers, and inverse() undoes it;
   e. the weeks the fix treats as held out are the weeks Meridian's own
      holdout masks.
5. Fits with the config's fixed seeds (meridian_f.json) and saves the model.
   Then it exports with rapid_mmm.meridian_export, as rapid-mmm-fit does, to
   the folder above. The model is saved before the export, so a
   failed export (export_error.txt) still leaves a model to re-export.
6. After the export, it compares the exported ROIs with Meridian's own
   Analyzer.roi() and measures how flat the baseline is across the held-out
   weeks. Neither stops the run; both are recorded.
7. Writes two files beside the export. data_derivation_<date>.json lets the
   export count as fitted on weekly.csv. train_only_scaling.json records
   what the fix changed and every check's result; it is first written before
   the export, which reads it, and completed here.

The export folder isn't added to models.json. That is done by hand when the
outputs are brought back.

A saved model must be re-exported with the scaling it was fitted with
(--export-only, with --leaky for a leaky fit; the driver refuses a mismatch).
Meridian rebuilds the transformer from the data when it loads a model, and
the posterior read on the other scale would be off by the scales' difference.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import inspect
import io
import json
import os
import platform
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
F = ROOT / "data" / "business_f"
OUTPUTS = HERE / "outputs"            # git-ignored (.gitignore beside this file)
COMMITTED_LABEL = "meridian_fit"      # the Meridian 2.2 fit: data/business_f/meridian_fit/
CONFIG = HERE / "meridian_f.json"
POPULATION = {"kind": "add_constant_column", "column": "population", "value": 1}
PERTURB = 1.5            # check c: held-out revenue multiplied by this
REL_TOL = 1e-6           # Meridian computes in float32 or float64 depending on the backend
ROI_PARITY = 0.01        # exported ROI against Analyzer.roi(): recorded, flagged beyond 1%


class FixError(RuntimeError):
    """The train-only scaling fix can't be applied or didn't check out."""


# ------------------------------------------------------------ data

def write_meridian_csv() -> Path:
    from rapid_mmm.derived_data import rebuild

    OUTPUTS.mkdir(exist_ok=True)
    dst = OUTPUTS / "meridian_weekly.csv"
    dst.write_bytes(rebuild((F / "weekly.csv").read_bytes(), POPULATION))
    return dst


def load_config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def week_dates(csv_path: Path) -> list[str]:
    with Path(csv_path).open(encoding="utf-8-sig", newline="") as fh:
        return sorted({row["date"] for row in csv.DictReader(fh)})


def train_mask(dates: list[str], holdout: dict) -> list[bool]:
    """True for a training week: outside every held-out date range (ends included)."""
    ranges = holdout["dates"]
    return [not any(start <= d <= end for start, end in ranges) for d in dates]


def training_knots(n: int, mask: list[bool]) -> list[int]:
    """``n`` knot positions (0-based week indices) spread evenly from the
    first week to the last training week, so none falls in a holdout at the end."""
    last = max(i for i, keep in enumerate(mask) if keep)
    if n < 2 or n > last + 1:
        raise SystemExit(f"--knots must be between 2 and {last + 1}; got {n}.")
    return [round(i * last / (n - 1)) for i in range(n)]


def knots_in_holdout(knots, mask: list[bool]) -> list[int]:
    return [k for k in knots if not mask[k]]


def perturbed_copy(src: Path, holdout: dict, folder: Path) -> Path:
    """``src`` with revenue × PERTURB in the held-out weeks only."""
    folder.mkdir(parents=True, exist_ok=True)
    with Path(src).open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    fields = list(rows[0])
    changed = 0
    for row in rows:
        if not train_mask([row["date"]], holdout)[0]:
            row["revenue"] = repr(float(row["revenue"]) * PERTURB)
            changed += 1
    out = io.StringIO(newline="")
    w = csv.DictWriter(out, fields, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    dst = folder / Path(src).name
    dst.write_text(out.getvalue(), encoding="utf-8", newline="\n")
    if not changed:
        raise FixError("check c: no held-out rows to perturb; the holdout dates don't match the data.")
    return dst


# ------------------------------------------------------------ the scaling fix

def _on_model(mmm, name):
    v = getattr(mmm, name, None)
    if v is None and hasattr(mmm, "model_context"):
        v = getattr(mmm.model_context, name, None)
    return v


def transformer(mmm):
    kt = _on_model(mmm, "kpi_transformer")
    if kt is None:
        raise FixError("This Meridian version has no kpi_transformer on the model or its "
                       "model_context, so the train-only scaling fix can't be applied.")
    return kt


def scaled_stats(kt) -> tuple[float, float]:
    import numpy as np
    return (float(np.asarray(kt.population_scaled_mean)),
            float(np.asarray(kt.population_scaled_stdev)))


def numpy_stats(kpi, population, mask=None) -> tuple[float, float]:
    import numpy as np
    k = np.asarray(kpi, dtype=float)
    p = np.asarray(population, dtype=float)
    ps = k / p[:, None]
    if mask is not None:
        ps = ps[:, np.asarray(mask, dtype=bool)]
    return float(ps.mean()), float(ps.std())


def close(a: float, b: float, tol: float = REL_TOL) -> bool:
    return abs(a - b) <= tol * max(abs(a), abs(b), 1e-300)


def install_train_only_scaling(cls, mask: list[bool]) -> dict:
    """Patch ``cls.__init__`` (Meridian's KpiTransformer) so that, after
    Meridian sets its population-scaled mean and stdev, they are replaced by
    the training weeks' values. Returns a record of where they live."""
    import numpy as np

    orig = cls.__init__
    sig = inspect.signature(orig)
    if not {"kpi", "population"} <= set(sig.parameters):
        raise FixError(f"{cls.__module__}.{cls.__name__}({', '.join(sig.parameters)}) has no "
                       "kpi and population arguments, so the train-only fix can't be applied.")
    found: dict = {}

    def patched(self, *args, **kwargs):
        orig(self, *args, **kwargs)
        bound = sig.bind(self, *args, **kwargs)
        kpi, pop = bound.arguments["kpi"], bound.arguments["population"]
        if np.asarray(kpi).shape[-1] != len(mask):
            raise FixError(f"Meridian built a KPI transformer over {np.asarray(kpi).shape[-1]} weeks, "
                           f"the holdout mask has {len(mask)}: the train-only fix can't line them up.")
        full_mean, full_sd = scaled_stats(self)
        new_mean, new_sd = numpy_stats(kpi, pop, mask)
        # The private attributes that hold the two numbers, found by value, so
        # a renamed attribute stops the fit instead of being missed.
        names = {}
        for name, value in vars(self).items():
            try:
                v = float(np.asarray(value))
            except (TypeError, ValueError):
                continue
            if "mean" not in names and close(v, full_mean) and "mean" in name:
                names["mean"] = name
            elif "sd" not in names and close(v, full_sd) and ("std" in name or "sd" in name):
                names["sd"] = name
        if set(names) != {"mean", "sd"}:
            raise FixError(f"Couldn't find where {cls.__name__} keeps its mean and stdev "
                           f"(attributes: {', '.join(vars(self))}); the fix wasn't applied.")
        for key, new in (("mean", new_mean), ("sd", new_sd)):
            old = getattr(self, names[key])
            setattr(self, names[key], _like(old, new))
        if not found:                     # the first build is the real data's (check c perturbs later)
            found.update(attributes=names, full=(full_mean, full_sd), train=(new_mean, new_sd))

    cls.__init__ = patched
    return found


def _like(old, value: float):
    """``value`` as the same kind of tensor as ``old``."""
    import numpy as np
    try:
        from meridian import backend
        return backend.to_tensor(value, dtype=old.dtype)
    except Exception:                                          # noqa: BLE001
        return np.asarray(value, dtype=getattr(old, "dtype", float))


def meridian_held_out_weeks(mmm) -> list[bool] | None:
    """Per week, whether Meridian's own holdout masks it in any geo; None
    when this version doesn't expose the mask."""
    import numpy as np
    h = _on_model(mmm, "holdout_id")
    if h is None:
        return None
    h = np.asarray(h, dtype=bool)
    return [bool(x) for x in (h.any(axis=0) if h.ndim == 2 else h)]


def check_fix(config: dict, mask: list[bool], scratch: Path) -> dict:
    """Checks a to e (module docstring). Installs the fix and leaves it on."""
    import numpy as np
    from rapid_mmm import meridian_export as mx

    checks: dict = {}
    # a. Meridian's own numbers, reproduced by numpy, before the fix.
    mmm = mx.build_model(config)
    dates = [str(t)[:10] for t in mmm.input_data.time.values]
    if dates != week_dates(Path(config["csv_path"])):
        raise FixError("Meridian's weeks aren't the CSV's sorted dates; the holdout mask "
                       "would land on the wrong weeks.")
    kt = transformer(mmm)
    kpi = mmm.input_data.kpi.values
    pop = mmm.input_data.population.values
    mer = scaled_stats(kt)
    npy = numpy_stats(kpi, pop)
    checks["a_numpy_reproduces_meridian"] = {"meridian": mer, "numpy": npy,
                                             "passed": close(mer[0], npy[0]) and close(mer[1], npy[1])}
    if not checks["a_numpy_reproduces_meridian"]["passed"]:
        raise FixError(f"check a failed: Meridian's scaling {mer} isn't numpy's {npy}, so the "
                       "fix would replace numbers it doesn't understand.")

    # e. The fix's held-out weeks are Meridian's.
    held = meridian_held_out_weeks(mmm)
    want = [not m for m in mask]
    checks["e_same_held_out_weeks_as_meridian"] = {
        "meridian_held_out_weeks": None if held is None else sum(held),
        "fix_held_out_weeks": sum(want),
        "passed": held == want,
        **({} if held is not None else {"note": "this Meridian version exposes no holdout_id"})}

    # b. With the fix, the training weeks' numbers.
    found = install_train_only_scaling(type(kt), mask)
    mmm = mx.build_model(config)
    kt = transformer(mmm)
    fixed = scaled_stats(kt)
    train = numpy_stats(kpi, pop, mask)
    checks["b_training_weeks_only"] = {"model": fixed, "training_weeks": train,
                                       "passed": close(fixed[0], train[0]) and close(fixed[1], train[1])}

    # c. Held-out revenue changed: scaling unchanged.
    pert = dict(config, csv_path=str(perturbed_copy(Path(config["csv_path"]),
                                                    config["holdout"], scratch)))
    other = scaled_stats(transformer(mx.build_model(pert)))
    checks["c_holdout_revenue_ignored"] = {"perturbed_by": PERTURB, "model": other,
                                           "passed": close(other[0], fixed[0]) and close(other[1], fixed[1])}

    # d. forward() uses the new numbers; inverse() undoes it.
    try:
        from meridian import backend
        t = backend.to_tensor(kpi, dtype=kt.population_scaled_mean.dtype)
        fwd = kt.forward(t)
        back = np.asarray(kt.inverse(fwd))
        fwd = np.asarray(fwd)
    except Exception as e:                                    # noqa: BLE001
        raise FixError(f"check d couldn't run the transformer's forward and inverse ({e}).") from e
    expect = (np.asarray(kpi, float) / np.asarray(pop, float)[:, None] - train[0]) / train[1]
    err = float(np.max(np.abs(fwd - expect)))
    round_trip = float(np.max(np.abs(back - kpi)) / np.max(np.abs(kpi)))
    checks["d_forward_and_inverse"] = {"forward_max_abs_error": err,
                                       "inverse_round_trip_rel_error": round_trip,
                                       "passed": err <= 1e-4 and round_trip <= 1e-5}

    failed = [k for k, v in checks.items() if not v["passed"]]
    if failed:
        raise FixError(f"train-only scaling checks failed: {', '.join(failed)}\n"
                       + json.dumps(checks, indent=2))
    return {"patched": f"{type(kt).__module__}.{type(kt).__name__}.__init__",
            "attributes": found.get("attributes"),
            "full_data": {"mean": found["full"][0], "stdev": found["full"][1]},
            "training_weeks": {"mean": found["train"][0], "stdev": found["train"][1]},
            "checks": checks}


# ------------------------------------------------------------ after the fit

def roi_parity(mmm, out: Path) -> dict:
    """Exported national ROIs against Meridian's own Analyzer.roi() (posterior mean)."""
    import numpy as np
    from meridian.analysis import analyzer

    roi = np.asarray(analyzer.Analyzer(mmm).roi())
    means = roi.reshape(-1, roi.shape[-1]).mean(axis=0)
    channels = [str(c) for c in mmm.input_data.media_channel.values]
    with (out / "channel_summary.csv").open(encoding="utf-8-sig", newline="") as fh:
        exported = {r["channel"]: float(r["roi"]) for r in csv.DictReader(fh) if not r.get("geo")}
    rows = {}
    for ch, m in zip(channels, means):
        e = exported.get(ch)
        rows[ch] = {"meridian": float(m), "exported": e,
                    "rel_diff": None if e is None else abs(e - float(m)) / abs(float(m))}
    worst = max((r["rel_diff"] for r in rows.values() if r["rel_diff"] is not None), default=None)
    return {"channels": rows, "max_rel_diff": worst,
            "within_1_percent": worst is not None and worst <= ROI_PARITY}


def baseline_in_holdout(mmm, mask: list[bool]) -> dict:
    """How far the posterior-mean baseline (mu_t) moves across the held-out
    weeks, against the last training week."""
    import numpy as np

    mu = np.asarray(mmm.inference_data.posterior["mu_t"])
    mu = mu.reshape(-1, mu.shape[-1]).mean(axis=0)
    last = max(i for i, keep in enumerate(mask) if keep)
    held = [i for i, keep in enumerate(mask) if not keep]
    return {"mu_t_last_training_week": float(mu[last]),
            "mu_t_held_out_min": float(mu[held].min()), "mu_t_held_out_max": float(mu[held].max()),
            "max_abs_change_from_last_training_week": float(np.max(np.abs(mu[held] - mu[last]))),
            "training_weeks_sd_of_mu_t": float(np.std(mu[: last + 1]))}


def environment() -> dict:
    from importlib import metadata

    env = {"python": platform.python_version(), "platform": platform.platform(),
           "processor": platform.processor()}
    for name in ("google-meridian", "tensorflow", "tensorflow-probability", "jax", "jaxlib",
                 "arviz", "numpy", "pandas", "rapid-mmm"):
        try:
            env[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            env[name] = None
    try:
        import tensorflow as tf
        env["tensorflow_gpus"] = [d.name for d in tf.config.list_physical_devices("GPU")]
    except Exception:                                          # noqa: BLE001
        env["tensorflow_gpus"] = None
    return env


def derivation_note(out: Path, csv_path: Path, pairs: int = 0) -> None:
    from rapid_mmm.derived_data import sha256
    from rapid_mmm.textfiles import write_text

    today = dt.date.today().isoformat()
    note = {
        "about": ("Meridian needs a population column, so this fit read meridian_weekly.csv: "
                  "weekly.csv with population = 1 added to every row, every other value "
                  "unchanged. Written beside the export (which is not rewritten); rapid-mmm "
                  "rebuilds the file from weekly.csv and checks both fingerprints before "
                  "treating this fit as fitted on weekly.csv."
                  + (f" Meridian also got {pairs} yearly Fourier pairs as controls, computed from the "
                     "dates (seasonal_controls); they aren't in either file." if pairs else "")),
        "date": today,
        "fitted_on": {"file": csv_path.name, "sha256": sha256(csv_path.read_bytes())},
        # From the repository's root, wherever the export goes: a path relative to
        # `out` can't be written when the two are on different Windows drives.
        "derived_from": {"file": "weekly.csv",
                         "path": (F / "weekly.csv").relative_to(ROOT).as_posix(),
                         "sha256": sha256((F / "weekly.csv").read_bytes())},
        "step": POPULATION,
        "script": ("examples/meridian_business_f/fit_meridian_f.py (write_meridian_csv), "
                   "through rapid_mmm.derived_data.add_constant_column"),
    }
    write_text(out / f"data_derivation_{today}.json", json.dumps(note, indent=2) + "\n")


def _export_args(out: Path, model_name: str):
    from rapid_mmm import meridian_export as mx
    return argparse.Namespace(draws=200, multipliers=mx.DEFAULT_MULTIPLIERS, ci_level=0.9,
                              currency="CAD", model_name=model_name, interactions=None,
                              out=str(out))


# ------------------------------------------------------------ fit and export

def file_sha256(path) -> str:
    """Of the raw bytes: a saved model is binary (derived_data.sha256 is for text)."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def set_sampling(config: dict, args) -> None:
    """--target-accept and --tune over the config's sampling settings; one
    that isn't given leaves the config as it is."""
    s = config.setdefault("sampling", {})
    if args.target_accept is not None:
        s["target_accept"] = args.target_accept
    if args.tune is not None:
        s["n_adapt"] = args.tune


def set_seasonal_controls(config: dict, args) -> None:
    """--seasonal-controls over the config's number of yearly Fourier pairs."""
    if args.seasonal_controls is not None:
        config["seasonal_controls"] = args.seasonal_controls


def run(args) -> int:
    from rapid_mmm import meridian_export as mx
    from rapid_mmm.checkout import require_checkout
    from rapid_mmm.textfiles import write_text

    os.chdir(ROOT)                    # the config's csv_path is relative to the checkout's root
    require_checkout(CONFIG)
    csv_path = write_meridian_csv()
    config = load_config()
    set_sampling(config, args)
    set_seasonal_controls(config, args)
    mask = train_mask(week_dates(csv_path), config["holdout"])
    spec = config.setdefault("model_spec", {})
    if args.knots:
        spec["knots"] = training_knots(args.knots, mask)
    inside = knots_in_holdout(spec["knots"], mask)
    if inside:
        raise SystemExit(f"knots {inside} fall in the holdout; the baseline knots must sit in "
                         "the training weeks.")
    # Recorded in the fit record (record_fit_identity hashes the config), so a
    # fixed and a leaky fit never count as the same fit.
    config["kpi_scaling"] = "meridian_default_all_weeks" if args.leaky else "training_weeks_only"

    out = F / args.label if args.label == COMMITTED_LABEL else OUTPUTS / args.label
    out.mkdir(parents=True, exist_ok=True)
    (out / "export_error.txt").unlink(missing_ok=True)
    record = {"label": args.label, "leaky": args.leaky, "config": str(CONFIG.relative_to(ROOT)),
              "knots": spec["knots"], "training_weeks": sum(mask),
              "held_out_weeks": len(mask) - sum(mask), "environment": environment()}
    if args.export_only:
        fitted = out / "train_only_scaling.json"
        if fitted.exists():
            was_leaky = json.loads(fitted.read_text(encoding="utf-8")).get("leaky")
            if was_leaky != args.leaky:
                raise SystemExit(
                    f"{args.label} was fitted {'without' if was_leaky else 'with'} the train-only "
                    f"scaling fix; re-export it {'with --leaky' if was_leaky else 'without --leaky'}, "
                    "or its posterior is read on the other scale.")
            # The fix is installed before the model loads, so any model then
            # scales like the file says: only the fingerprint tells them apart.
            if json.loads(fitted.read_text(encoding="utf-8")).get("model_sha256") != file_sha256(args.export_only):
                raise SystemExit(
                    f"{args.export_only} isn't known to be the model {fitted.name} in {args.label} is about: "
                    "its fingerprint isn't the model_sha256 recorded there, so its scaling can't be told. "
                    "Pass the model saved by that fit, or refit.")
    if args.leaky:
        record["scaling"] = ("Meridian's own KPI scaling, over every week: held-out weeks "
                             "included (the leak), for comparison with the fixed fit.")
    else:
        with tempfile.TemporaryDirectory() as scratch:
            record["scaling"] = check_fix(config, mask, Path(scratch))
        print("Train-only scaling checks passed:",
              json.dumps(record["scaling"]["checks"], indent=2))
    # meridian-f beside hb-f and pymc-f; the others say what they are.
    model_name = ("meridian-f" if args.label == COMMITTED_LABEL
                  else f"{args.label.replace('_', '-')}-f")

    if args.export_only:
        # As meridian_export.main_export does: check the data, export, then keep
        # what only the fit knew, from the same fit only.
        previous = mx.read_info(out)
        new_fp = mx.data_fingerprint(config["csv_path"])
        if previous and mx.fingerprints_differ(previous.get("data_fingerprint"), new_fp):
            raise SystemExit(f"{config['csv_path']} isn't the data the export in {out} was fitted "
                             "on (its fingerprint differs); nothing was written.")
        profile = mx.same_fit_file(out, args.export_only, mx.PROFILE)      # before the export clears it
        t0 = time.perf_counter()
        mmm = mx.load_model(args.export_only)
        mx._export(mmm, _export_args(out, model_name))
        old_fp = (previous or {}).get("data_fingerprint") or {}
        same_data = bool(old_fp.get("sha256") and old_fp["sha256"] == new_fp["sha256"])
        mx.say(mx.carry_forward(out, previous, args.export_only, same_data=same_data, profile=profile)[1])
        if not (mx.read_info(out) or {}).get("data_fingerprint"):
            mx.stamp_fingerprint(out, config["csv_path"])
        mx.stamp_spend_range(out, config)
        mx.record_run(out, engine="meridian", action="export")
        record["export_seconds"] = round(time.perf_counter() - t0, 1)
        record["export"] = "written"
    else:
        config, registry_cal = mx.pull_for_fit("meridian", config, CONFIG, out)
        for note in registry_cal["notes"]:
            print(f"Note: {note}")
        record["sampling"] = config["sampling"]
        record["seasonal_controls"] = config.get("seasonal_controls", 0)
        data = mx.read_data(config)
        t0 = time.perf_counter()
        mmm = mx.fit(config)
        record["fit_seconds"] = round(time.perf_counter() - t0, 1)
        saved = mx.save_model(mmm, out)           # before the export, so a failed export keeps the fit
        record["model_sha256"] = file_sha256(saved)
        # Before the export, which reads it to say how the KPI was scaled;
        # it also replaces an earlier fit's file. Completed at the end.
        write_text(out / "train_only_scaling.json",
                   json.dumps({**record, "export": "not finished"}, indent=2, default=str) + "\n")
        print(f"Saved fitted model to {saved}")
        try:
            mx._export(mmm, _export_args(out, model_name),
                       calibration_tests=mx.parse_calibration(config.get("calibration")))
            mx.stamp(out, registry_cal)
            mx.stamp_fingerprint(out, config["csv_path"])
            mx.stamp_spend_range(out, config)
            mx.record_fit_identity(out, saved, config)
            mx.write_profile(out, config, data)
            mx.record_run(out, engine="meridian", config=config, action="fit")
            record["export"] = "written"
        except Exception:                                      # noqa: BLE001
            write_text(out / "export_error.txt", traceback.format_exc())
            record["export"] = "failed: see export_error.txt"
            print(traceback.format_exc())
    if record["export"] == "written":
        # A re-export doesn't know the config: the fit's own record says how many pairs it had.
        fit = json.loads((out / "train_only_scaling.json").read_text(encoding="utf-8")) \
            if (out / "train_only_scaling.json").exists() else {}
        derivation_note(out, csv_path, fit.get("seasonal_controls") or 0)
        for key, step in (("roi_parity", lambda: roi_parity(mmm, out)),
                          ("baseline_in_holdout", lambda: baseline_in_holdout(mmm, mask))):
            try:
                record[key] = step()
            except Exception as e:                             # noqa: BLE001
                record[key] = {"not_run": f"{type(e).__name__}: {e}"}
        info = mx.read_info(out) or {}
        record["health_checks_present"] = bool((info.get("health") or {}).get("checks"))
    name = "train_only_scaling_reexport.json" if args.export_only else "train_only_scaling.json"
    write_text(out / name, json.dumps(record, indent=2, default=str) + "\n")
    return 0 if record["export"] == "written" else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--label", required=True,
                   help=("export folder name: meridian_fit (data/business_f/meridian_fit/, the "
                         "2.2 fit to commit) or any other name (outputs/<label>/, ignored)"))
    p.add_argument("--leaky", action="store_true",
                   help="leave Meridian's scaling as it is (held-out weeks included), for comparison")
    p.add_argument("--knots", type=int,
                   help="this many baseline knots over the training weeks, instead of the config's 13")
    p.add_argument("--target-accept", type=float,
                   help="the sampler's target acceptance rate, between 0 and 1, instead of Meridian's 0.85")
    p.add_argument("--tune", type=int,
                   help="adaptation draws per chain (Meridian's n_adapt), instead of the config's 500")
    p.add_argument("--seasonal-controls", type=int, metavar="PAIRS",
                   help="yearly Fourier pairs added as controls, instead of the config's 0 (hb and "
                        "PyMC-Marketing use 2 on business F)")
    p.add_argument("--export-only", metavar="MODEL",
                   help="re-export a saved model (model.binpb) instead of fitting")
    args = p.parse_args(argv)
    if args.target_accept is not None and not 0 < args.target_accept < 1:
        p.error(f"--target-accept must be between 0 and 1, such as 0.95; got {args.target_accept:g}.")
    if args.tune is not None and args.tune < 1:
        p.error(f"--tune must be at least 1; got {args.tune}.")
    if args.seasonal_controls is not None and not 0 <= args.seasonal_controls <= 26:
        p.error(f"--seasonal-controls must be from 0 to 26; got {args.seasonal_controls}.")
    if args.export_only and not (args.target_accept is args.tune is args.seasonal_controls is None):
        p.error("--target-accept, --tune and --seasonal-controls change a fit; --export-only doesn't fit.")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
