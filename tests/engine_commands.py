"""Each engine's own fit and export commands, with only its modelling library
stood in for: the fit, the saved model and the figures taken from it. Shared
by the tests of what an export says about its amounts: their currency
(test_currencies) and whether the outcome is a count (test_outcomes)."""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from rapid_mmm import (arima_benchmark, data_check, export_common, hb_export, meridian_export, outcomes, pymc_export,
                       robyn_export)
from weekly_files import as_csv, config, meridian_config, regional

ENGINES = {"hb": hb_export, "pymc": pymc_export, "meridian": meridian_export, "robyn": robyn_export}
FITS = {**{engine: module.main_fit for engine, module in ENGINES.items()}, "arima": arima_benchmark.main}
ROBYN = Path(__file__).parent / "fixtures" / "robyn_3_12_1"
GEOS = sorted({r["geo"] for r in regional()})


def project(folder: Path, engine: str, column: str = "revenue", **named) -> Path:
    """Business F's file and an engine's config: the outcome's column under
    the name ``column``, and the config's other keys as ``named`` gives them."""
    folder.mkdir(parents=True, exist_ok=True)
    rows = [{column if k == "revenue" else k: v for k, v in r.items()} for r in regional()]
    (folder / "weekly.csv").write_text(as_csv(rows), encoding="utf-8")
    made = (meridian_config if engine == "meridian" else config)(folder / "weekly.csv", True)
    del made["currency"]
    if engine == "meridian":
        made["coord_to_columns"]["kpi"] = column
    else:
        made["target_column"] = column
    path = folder / "fit.json"
    path.write_text(json.dumps({**made, **named}), encoding="utf-8")
    return path


class Curve:
    """A PyMC-Marketing curve, told apart by its class and its settings."""
    def __init__(self, **settings):
        self.settings = settings

    def to_dict(self) -> dict:
        return self.settings


CURVES = {name: type(name, (Curve,), {}) for name in (
    "GeometricAdstock", "WeibullCDFAdstock", "LogisticSaturation", "HillSaturation")}


def saved_pymc(config: dict, channels: list[str] | None = None, rows=None) -> SimpleNamespace:
    """The PyMC-Marketing model a fit config gives, as far as
    rapid-mmm-export-pymc reads it to choose how its priors are checked, with
    the seed its fit records. With effect_prior roi, they also follow the
    ``rows`` it is fitted on. test_prior_check_export compares it with models
    the library built."""
    channels = channels or list(config["channel_columns"].values())
    spec = config.get("model_spec") or {}
    pooling, effect = spec.get("geo_pooling"), spec.get("effect_prior", "default")
    dims = ["channel"] if pooling is not None or "geo_column" not in config else ["geo", "channel"]
    adstock = {"geometric": "GeometricAdstock", "weibull_cdf": "WeibullCDFAdstock"}[spec.get("adstock", "geometric")]
    saturation = {"logistic": "LogisticSaturation", "hill": "HillSaturation"}[spec.get("saturation", "logistic")]
    centres = None if rows is None or effect != "roi" else [
        float(rows[c].max()) for c in (*channels, config["target_column"])]
    seed = {"seed": (config.get("sampling") or {}).get("seed", 0)}
    return SimpleNamespace(
        date_column=config["date_column"], target_column=config["target_column"], channel_columns=channels,
        adstock=CURVES[adstock](dims=dims, l_max=spec.get("l_max", 8), alpha=spec.get("adstock_prior")),
        saturation=CURVES[saturation](
            dims=dims, sd=None if pooling is None else pooling.get("sd", 0.2), lam=spec.get("lam_prior", [3, 1]),
            effect=effect, centres=centres, roi_sigma=spec.get("roi_prior_sigma", 0.9) if effect == "roi" else None),
        idata=SimpleNamespace(attrs={pymc_export.ATTR_SAMPLER: json.dumps(seed)}, posterior={
            "saturation_beta": 0, **({} if pooling is None else {"saturation_beta_raw_sigma": 0})}))


def numbers(csv_path, currency: str = "", model_name: str = "m", outcome: str = "revenue", **_) -> dict:
    """An export with the currency, name and outcome its engine's `extract` was given."""
    row = {"channel": "tv", "spend": 1.0, "incremental_outcome": 1.0, "roi": 1.0, "mroi": 1.0}
    return {"model_info": {"model_name": model_name, "engine": "e", "outcome": outcome, "currency": currency,
                           "period": "2025-01-06/2025-12-29", "baseline_outcome": 1.0, "total_outcome": 2.0,
                           "data_fingerprint": export_common.data_fingerprint(csv_path)},
            "channel_summary": [row],
            "response_curves": [{"channel": "tv", "spend": s, "incremental_outcome": s} for s in (0.0, 1.0)]}


@pytest.fixture
def engine_free(tmp_path, monkeypatch):
    """The modelling libraries' part of each command: the fit, the saved
    model and the figures taken from it. The rest is the commands' own, less
    the data check, which only records here the currency it was given."""
    csv_path, checked = tmp_path / "weekly.csv", []
    monkeypatch.setattr(data_check, "before_fit", lambda *a, **k: checked.append(k["currency"]))
    monkeypatch.setenv("MMM_RUNS", "off")
    monkeypatch.setattr("rapid_mmm.checkout.require_checkout", lambda *a: None)
    monkeypatch.setattr("rapid_mmm.priors.record_trial", lambda *a, **k: None)
    mmm = SimpleNamespace(input_data=SimpleNamespace(geo=SimpleNamespace(values=GEOS)), idata=SimpleNamespace(attrs={}))

    def library_fit(cfg):
        """PyMC-Marketing keeps its target column's name. Meridian doesn't,
        and it takes a count with a price per unit as revenue."""
        mmm.target_column = cfg.get("target_column")
        priced = "revenue_per_kpi" in cfg.get("coord_to_columns", {})
        mmm.outcome = "kpi" if outcomes.of_kpi_type(cfg.get("kpi_type")) == "count" and not priced else "revenue"
        return mmm

    def saved(mmm, out):
        path = Path(out) / "model.file"
        path.write_bytes(b"x")
        return path

    def hb_fit(cfg, model_dir, base):
        Path(model_dir).mkdir(parents=True)
        (Path(model_dir) / "meta.json").write_text(json.dumps({"config": cfg}), encoding="utf-8")

    def robyn_fit(cfg, model_dir, multipliers, outcome, *a):
        shutil.copytree(ROBYN, model_dir)
        job = json.loads((ROBYN / "job.json").read_text(encoding="utf-8"))
        job.update(dep_var=cfg["target_column"], dep_var_type="revenue" if outcome == "revenue" else "conversion")
        (Path(model_dir) / "job.json").write_text(json.dumps(job), encoding="utf-8")
        return robyn_export.load_saved(model_dir)
    for module in (hb_export, pymc_export, meridian_export):
        monkeypatch.setattr(module, "require_extra", lambda *a: None)
    for module in (hb_export, pymc_export):
        monkeypatch.setattr(module, "extract", lambda *a, **k: numbers(csv_path, **k))
    monkeypatch.setattr(meridian_export, "extract", lambda *a, **k: numbers(csv_path, outcome=mmm.outcome, **k))
    for module in (pymc_export, meridian_export):
        monkeypatch.setattr(module, "fit", library_fit)
        monkeypatch.setattr(module, "save_model", saved)
        monkeypatch.setattr(module, "load_model", lambda path: mmm)
    monkeypatch.setattr(pymc_export, "fitted_regions", lambda *a: GEOS)
    for name in ("write_prior_check", "prior_check_report", "check_from_export", "_config_kind", "_save_prior_check",
                 "_record_trial"):
        monkeypatch.setattr(pymc_export, name, lambda *a: None)
    monkeypatch.setattr(pymc_export, "_read_frame", lambda cfg: (None, []))
    monkeypatch.setattr(pymc_export, "_is_its_config", lambda *a: True)
    monkeypatch.setattr(hb_export, "fit", hb_fit)
    monkeypatch.setattr(hb_export, "load_saved", lambda d: ({}, None, json.loads(
        (Path(d) / "meta.json").read_text(encoding="utf-8")), {}))
    monkeypatch.setattr(hb_export, "prior_roi", lambda *a: {})
    monkeypatch.setattr(hb_export, "write_prior_check", lambda *a: None)
    monkeypatch.setattr(robyn_export, "fit", robyn_fit)
    monkeypatch.setattr(arima_benchmark, "_sm", lambda: (None, None, None, "0"))
    monkeypatch.setattr(arima_benchmark, "fit_forecast", lambda series, use_exog: {
        "label": "ARIMA", "exog": [], "order": [1, 0, 0], "seasonal_order": [0, 0, 0, 0], "aic": 1.0, "n_fits": 1,
        "n_failed": 0, "train_fitted": series["y"][:series["n_train"]],
        **{k: series["y"][series["n_train"]:] for k in ("forecast", "lower", "upper")}})
    return checked


def info(out: Path) -> dict:
    return json.loads((out / "model_info.json").read_text(encoding="utf-8"))


def model_of(engine: str, out: Path) -> Path:
    return out / {"hb": "hb_model", "robyn": "robyn_model"}.get(engine, "model.file")
