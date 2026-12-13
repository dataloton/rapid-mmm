"""The planted check that hb's in-model experiment is wired (v0.11 plan,
phase 2, "Before any refit"; pytest -m hb; needs PyMC).

Fixed 2026-12-11, before any fit, and not tuned to the results:

- Data: scripts/generate_hb_data.simulate with seed 14 (new, unused by
  any other check), 4 geos, 104 weeks, noise_sd 0.25 (sample business B's
  realistic noise, so search's curve is only weakly identified), no
  synergy and no interaction declared; the simulator's default 8-week
  holdout.
- The test: search in north, a cut from the week at index 40 for 6 weeks,
  measured over 9 (its 4-week adstock fully inside), with weekly
  delta_x = -0.5 x north's mean search spend over those 6 weeks. The data's
  spend is the spend with the cut; the model simulates the test as the data
  less the change.
- Measured lift: the simulator's own noise-free lift for that test (its
  adstock and logistic with the true parameters, never hb's code); sigma
  2% of it.
- Sampling, the same for both fits: 4 chains, 500 draws, 500 tuning,
  target_accept 0.9, seed 1.
- Pass: with the experiment, the posterior median of the fit's prediction
  of the test is within 1 sigma of the measured lift. Must fail: without
  it, the same median is more than 1 sigma away.

Its result on record is the run at target_accept 0.9, hb's code default
then. The default became 0.95 on 2026-12-11 (DECISIONS.md, "Planted checks
sample at each engine's product default"). This check keeps 0.9 so it
reproduces the recorded run; the seed-15 check runs at 0.95.

Reproduction, 2026-12-11, same settings, with sampler statistics saved
(the record above is unchanged): without the experiment, median -66,591,
miss 32.04 sigma, 24 divergences of 2,000 (1.2%), R-hat 1.012; with it,
median -40,586, miss 0.00 sigma, 58 divergences (2.9%), R-hat 1.021. Both
fail the shared convergence standard, which this check didn't assert at
the time. The chains run in parallel, so it isn't bit-identical to the
record.

Run at the product default, 2026-12-11, target_accept 0.95, everything
else the same (run from this fixture with only target_accept and the save
folder changed): met all three criteria. Without the experiment: median
-70,017, miss 36.26 sigma, no divergences, R-hat 1.006, PASS. With it:
median -40,602, miss 0.02 sigma, no divergences, R-hat 1.012, REVIEW.
"""

from __future__ import annotations

import datetime
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.hb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

if importlib.util.find_spec("pymc") is None:  # pragma: no cover
    pytest.skip("needs PyMC (pip install -e '.[hb]')", allow_module_level=True)

import numpy as np  # noqa: E402

import generate_hb_data as gen  # noqa: E402

from rapid_mmm import hb_export  # noqa: E402

SEED, N_GEOS, NOISE = 14, 4, 0.25
GEO, T0, WEEKS, MEASURED, CUT = "north", 40, 6, 9, 0.5
SAMPLING = {"chains": 4, "draws": 500, "tune": 500, "target_accept": 0.9, "seed": 1}
SIGMA_SHARE = 0.02
# Runs at 0.9 reproduce the run on record (see the docstring).
KEEP = (ROOT / "results" / "planted" / "seed14" / "hb" / "reproduction-ta0.9"
        / datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))


def _true_lift(ds: dict, dx: float) -> float:
    """The simulator's lift for the planted test: north's search effect with
    the data's spend less the same with the cut undone, over the measured
    weeks (no synergy in this dataset)."""
    inn = ds["internal"]
    g = gen.GEO_NAMES.index(GEO)
    actual = np.array([r["search_spend"] for r in ds["rows"] if r["region"] == GEO])
    cf = actual.copy()
    cf[T0:T0 + WEEKS] -= dx
    scale = actual.mean()

    def sat(x):
        return gen.logistic(gen.adstock(x[None, :], inn["alpha"]["search"]) / scale,
                            inn["lam"]["search"])[0]

    w = slice(T0, T0 + MEASURED)
    return float(inn["size"][g] * inn["beta_g"]["search"][g] * (sat(actual) - sat(cf))[w].sum())


@pytest.fixture(scope="module")
def planted(tmp_path_factory):
    folder = tmp_path_factory.mktemp("planted")
    ds = gen.simulate(SEED, n_geos=N_GEOS, synergy=0.0, noise_sd=NOISE)
    cfg = gen.write_dataset(ds, folder / "data", sampling=SAMPLING, interactions=())
    actual = np.array([r["search_spend"] for r in ds["rows"] if r["region"] == GEO])
    dx = -CUT * float(actual[T0:T0 + WEEKS].mean())
    lift = _true_lift(ds, dx)
    test = {"channel": "search", "start_date": ds["dates"][T0], "weeks": WEEKS,
            "measured_weeks": MEASURED, "delta_x": {GEO: dx}, "lift": lift,
            "sigma": SIGMA_SHARE * abs(lift), "experiment": "planted"}
    medians = {}
    for arm, extra in (("off", {}), ("on", {"experiment_calibration": [test]})):
        model = hb_export.fit({**cfg, **extra}, folder / arm, folder / "data")
        data, post, meta, spec = hb_export.load_saved(model)
        # The same prediction for both arms, from the same test.
        data["experiment_calibration"] = [test]
        data["experiments"] = hb_export.experiment_arrays([test], data)
        n = len(next(iter(post.values())))
        medians[arm] = float(np.median(hb_export.predict_experiments(data, post, range(n))[0]))
        medians[arm + "_diagnostics"] = meta["diagnostics"]
        # The saved fit (posterior and sampler statistics) goes to a
        # git-ignored folder, so divergences can be diagnosed without refitting.
        shutil.copytree(model, KEEP / arm)
    shutil.copytree(folder / "data", KEEP / "data")   # so the saved fits load
    (KEEP / "summary.json").write_text(json.dumps(
        {"measured": test["lift"], "sigma": test["sigma"], "sampling": SAMPLING,
         "medians": medians}, indent=2, default=str) + "\n", encoding="utf-8")
    return test, medians


def test_the_model_observes_the_experiment():
    """No sampling: on sample business B (tv x search declared, so the
    synergy path builds too) an experiment adds one observed term."""
    import json
    cfg = json.loads((ROOT / "data" / "hb" / "hb_config.json").read_text(encoding="utf-8"))
    cfg["experiment_calibration"] = [{"channel": "search", "start_date": "2024-09-16", "weeks": 4,
                                      "measured_weeks": 7, "delta_x": {"north": -100.0},
                                      "lift": -5000.0, "sigma": 1000.0}]
    spec = hb_export.parse_hb_config(cfg, ROOT / "data" / "hb")
    model = hb_export.build_model(hb_export.prepare(spec, hb_export.read_panel(spec)))
    assert [v.name for v in model.observed_RVs] == ["obs", "experiment_0"]


def test_the_experiment_pulls_the_prediction_to_the_measured_lift(planted):
    test, med = planted
    print(f"measured {test['lift']:.1f}, sigma {test['sigma']:.1f}; "
          f"median prediction without {med['off']:.1f}, with {med['on']:.1f}")
    assert abs(med["on"] - test["lift"]) <= test["sigma"]


def test_without_the_experiment_the_check_fails(planted):
    test, med = planted
    assert abs(med["off"] - test["lift"]) > test["sigma"]
