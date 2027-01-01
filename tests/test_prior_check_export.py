"""Exporters write prior_check.json, so grading runs the "priors imply an
absurd media share" check instead of listing it as not assessed (0.12.1
item 1d). The check is the fit gate's own prior predictive calculation
(rapid_mmm.priors), run on the data and the fit config: no posterior, no
refit. A PyMC-Marketing model whose priors its config doesn't give (a
national one, or another adstock or saturation) is checked from its
export's own prior draws (0.12.4). A saved model decides which of the two
it is, since the config passed with it may have changed since the fit.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import types
from pathlib import Path

import pytest

pytest.importorskip("numpy")
pytest.importorskip("pandas")

from engine_commands import GEOS, saved_pymc

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"
HB = ROOT / "data" / "hb"
HAS_PMM = importlib.util.find_spec("pymc_marketing") is not None
needs_pmm = pytest.mark.skipif(not HAS_PMM, reason="needs pymc-marketing")


def _ci(path: Path) -> list[float]:
    return json.loads(path.read_text(encoding="utf-8"))["gate"]["media_share"]["ci"]


def test_the_hb_exporter_writes_the_prior_check(tmp_path):
    from rapid_mmm import hb_export as hb
    spec = hb.parse_hb_config(json.loads((HB / "hb_config.json").read_text(encoding="utf-8")), HB)
    data = hb.prepare(spec, hb.read_panel(spec))
    out = hb.write_prior_check(data, spec, tmp_path)
    assert out == tmp_path / "prior_check.json"
    lo, hi = _ci(out)
    assert 0 <= lo < hi


def test_an_hb_model_the_check_cant_read_writes_nothing_and_says_why(tmp_path, capsys):
    """The check covers the half-saturation logistic model only: a Hill model's
    export must still succeed, without the file."""
    from rapid_mmm import hb_export as hb
    cfg = json.loads((HB / "hb_config.json").read_text(encoding="utf-8"))
    cfg.setdefault("model_spec", {})["saturation"] = "hill"
    spec = hb.parse_hb_config(cfg, HB)
    data = hb.prepare(spec, hb.read_panel(spec))
    assert hb.write_prior_check(data, spec, tmp_path) is None
    assert not (tmp_path / "prior_check.json").exists()
    assert "prior_check.json not written" in capsys.readouterr().out


@needs_pmm
def test_the_pymc_exporter_writes_the_prior_check(tmp_path, monkeypatch):
    from rapid_mmm import pymc_export as px
    monkeypatch.chdir(ROOT)                # PyMC-Marketing resolves csv_path against the working folder
    cfg = json.loads((F / "configs" / "pymc.json").read_text(encoding="utf-8"))
    out = px.write_prior_check(cfg, tmp_path)
    assert out == tmp_path / "prior_check.json"
    lo, hi = _ci(out)
    assert 0.01 <= lo < hi <= 0.30           # F's fit passed this gate before sampling


# A PyMC-Marketing model whose priors the config doesn't give, from its own
# prior draws. Nothing here needs PyMC: the draws are in the export.

F_CONFIG = json.loads((F / "configs" / "pymc.json").read_text(encoding="utf-8"))
NO_REGIONS = {k: v for k, v in F_CONFIG.items() if k != "geo_column"}
SPEC = F_CONFIG["model_spec"]


def _f_with(*without: str, **more) -> dict:
    """Business F's config with another model_spec: less ``without``, which
    the fit refuses in some kinds of model, and with ``more``."""
    return {**F_CONFIG, "model_spec": {k: v for k, v in SPEC.items() if k not in without} | more}


OTHER_MODELS = {
    "national": {**NO_REGIONS, "model_spec": {k: SPEC[k] for k in ("adstock", "l_max", "saturation")}},
    "national, no model_spec": {k: v for k, v in NO_REGIONS.items() if k != "model_spec"},
    "regions, not pooled": _f_with("geo_pooling", "effect_prior"),
    "weibull adstock": _f_with("adstock_prior", adstock="weibull_cdf"),
    "hill saturation": _f_with(saturation="hill"),
}


def _export_with(folder: Path, roi: dict | None, spend: dict | None = None, outcome: float = 1000.0, **prior) -> Path:
    """The two files of an export that the check reads. ``prior``: what else its ``prior_roi`` holds."""
    folder.mkdir(parents=True, exist_ok=True)
    spend = spend or {"tv": 100.0, "search": 50.0}
    info = {"model_name": "m", "total_outcome": outcome, "period": "2024-01-01/2025-12-29",
            **({"prior_roi": {"channels": roi, **prior}} if roi is not None else {})}
    (folder / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    (folder / "channel_summary.csv").write_text(
        "channel,spend\n" + "".join(f"{c},{s}\n" for c, s in spend.items()), encoding="utf-8")
    return folder


def _written(folder: Path) -> dict:
    return json.loads((folder / "prior_check.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("model", OTHER_MODELS)
def test_a_model_the_config_doesnt_describe_is_checked_from_its_own_draws(tmp_path, model):
    """Business F's export, as if one of these configs had made it. Media's
    share, draw by draw: each channel's return times its spend, over the
    outcome."""
    import csv

    import numpy as np

    from rapid_mmm import pymc_export as px
    export = tmp_path / "pymc"
    shutil.copytree(F / "pymc_fit", export, ignore=shutil.ignore_patterns("*.nc", "prior_check.json"))
    assert px.write_prior_check(OTHER_MODELS[model], export) == export / "prior_check.json"
    got, info = _written(export), json.loads((export / "model_info.json").read_text(encoding="utf-8"))
    with open(export / "channel_summary.csv", encoding="utf-8", newline="") as f:
        spend = {r["channel"]: float(r["spend"]) for r in csv.DictReader(f)}
    draws = info["prior_roi"]["channels"]
    share = [sum(draws[c][i] * spend[c] for c in spend) / info["total_outcome"] for i in range(1000)]
    assert got["gate"]["media_share"]["ci"] == pytest.approx(np.quantile(share, [0.05, 0.95]))
    assert got["gate"]["media_share"]["median"] == pytest.approx(np.median(share))
    assert got["gate"]["passed"] is True and got["draws"] == 1000 and got["engine"] == "pymc"
    assert got["method"] == "prior draws"
    assert "not from the fit config" in got["method_note"] and "(2023-01-02 to 2025-12-22)" in got["method_note"]
    assert got["gate"]["rule"] == json.loads((F / "pymc_fit" / "prior_check.json").read_text(encoding="utf-8"))["gate"]["rule"]
    assert set(got["implied_roi_prior"]["by_channel"]) == set(spend)


def test_a_draw_is_the_same_draw_in_every_channel(tmp_path):
    """tv is high where search is low, so every draw gives the same share."""
    from rapid_mmm import pymc_export as px
    n = 100
    roi = {"tv": [i / n for i in range(n)], "search": [2 * (1 - i / n) for i in range(n)]}
    share = px.check_from_export(_export_with(tmp_path, roi))["gate"]["media_share"]
    assert share["ci"] == pytest.approx([0.1, 0.1]) and share["median"] == pytest.approx(0.1)


@pytest.mark.parametrize("returns,passed", [
    ([0.05] * 40, False), ([0.08] * 40, True), ([1.99] * 40, True), ([2.05] * 40, False),
    ([0.5] * 36 + [4.0] * 4, False), ([0.5] * 36 + [0.01] * 4, False), ([0.5] * 39 + [4.0], True)])
def test_the_limits_are_the_ones_of_the_other_way(tmp_path, returns, passed):
    """Spend is 15% of the outcome, so the first four returns give shares of
    0.75%, 1.2%, 29.9% and 30.8%. The 90% interval is judged: a tenth of the
    draws outside the limits fails, and one draw in forty doesn't."""
    from rapid_mmm import pymc_export as px
    got = px.check_from_export(_export_with(tmp_path, {"tv": returns, "search": returns}))
    assert got["gate"]["passed"] is passed


def test_a_channel_that_never_spent_has_no_draws_and_no_share(tmp_path):
    from rapid_mmm import pymc_export as px
    export = _export_with(tmp_path, {"tv": [1.0] * 40, "search": []}, {"tv": 100.0, "search": 0.0})
    got = px.check_from_export(export)
    assert got["gate"]["media_share"]["ci"] == pytest.approx([0.1, 0.1])
    assert list(got["implied_roi_prior"]["by_channel"]) == ["tv"]


UNUSABLE = {
    "none": (None, {}, "this export has no prior draws."),
    "all empty": ({"tv": [], "search": []}, {}, "this export has no prior draws."),
    "nothing spent": ({"tv": [], "search": []}, {"spend": {"tv": 0.0, "search": 0.0}}, "this export has no prior draws."),
    "one channel without": ({"tv": [1.0] * 40}, {}, "this export has no prior draws for search."),
    "different numbers": ({"tv": [1.0] * 40, "search": [1.0] * 39}, {},
                          "this export's channels don't have the same number of prior draws."),
    "not finite": ({"tv": [1.0] * 40, "search": [1.0] * 39 + [float("nan")]}, {},
                   "some prior draws for search aren't finite numbers."),
    "no outcome": ({"tv": [1.0] * 40, "search": [1.0] * 40}, {"outcome": 0.0}, "the outcome adds up to 0"),
}


@pytest.mark.parametrize("case", UNUSABLE)
def test_without_usable_draws_nothing_is_written_and_it_says_why(tmp_path, capsys, case):
    from rapid_mmm import pymc_export as px
    roi, more, why = UNUSABLE[case]
    export = _export_with(tmp_path, roi, **more)
    assert px.write_prior_check(OTHER_MODELS["national"], export) is None
    assert not (export / "prior_check.json").exists()
    said = capsys.readouterr().out
    assert said.startswith(f"Note: prior_check.json not written: {why}")
    assert "The check adds up what every channel would bring" in said


def test_returns_that_dont_add_up_arent_added_up(tmp_path, capsys):
    """With a log link the channels' effects multiply. PyMC-Marketing says
    that they don't sum to media's own, so their sum says nothing here."""
    from rapid_mmm import pymc_export as px
    export = _export_with(tmp_path, {"tv": [1.0] * 40, "search": [1.0] * 40}, link="log")
    assert px.write_prior_check(OTHER_MODELS["national"], export) is None
    assert not (export / "prior_check.json").exists()
    assert capsys.readouterr().out == (
        "Note: prior_check.json not written: this model has a log link. Its channels' effects multiply, so their "
        "returns don't add up to what media brings.\n")


def _reexport(px, monkeypatch, tmp_path, export: Path, *config: str, fitted: dict | None = None, draws: bool = True,
              own_code: bool = False, hole: str | None = None) -> list:
    """rapid-mmm-export-pymc on the saved model of the config ``fitted`` (a
    national one unless given), or on the same model from someone's own code,
    or fitted on data with a ``hole``. Its export is a stand-in, whose prior
    draws put media at 45%, or without draws. Returns the trials it recorded."""
    fitted, trials = fitted or OTHER_MODELS["national"], []
    rows = _own_rows(px, monkeypatch, fitted, None if "geo_column" in fitted else _national(tmp_path / "fitted"), hole)
    saved = saved_pymc(fitted, rows=rows)
    if own_code:
        saved.idata.attrs.clear()
    monkeypatch.setenv("MMM_RUNS", "off")
    monkeypatch.setattr(px, "require_extra", lambda *a: None)
    monkeypatch.setattr(px, "load_model", lambda path: saved)
    monkeypatch.setattr(px, "_build", saved_pymc)
    monkeypatch.setattr(px, "fitted_regions", lambda *a: GEOS if "geo_column" in fitted else [])
    monkeypatch.setattr(px, "_record_trial", lambda *a: trials.append(a))

    def exports(mmm, args, fit_seed=None):
        (export / "prior_check.json").unlink(missing_ok=True)      # as write_export does
        _export_with(export, {"tv": [3.0] * 40, "search": [3.0] * 40} if draws else None)
    monkeypatch.setattr(px, "_export", exports)
    px.main_export(["--model", str(tmp_path / "m.nc"), "--out", str(export), *config])
    return trials


def _own_rows(px, monkeypatch, config: dict, data: str | None = None, hole: str | None = None):
    """The data PyMC-Marketing keeps with a model of this config: business F's, unless given."""
    rows = px._read_frame({**config, "csv_path": data or str(F / "weekly.csv")})[0]
    rows = _with_a_hole(rows, hole) if hole else rows
    monkeypatch.setattr(px, "_fit_frame", lambda mmm: rows)
    return rows


HOLES = ["a blank spend cell", "a blank outcome cell", "a region that starts later"]


def _with_a_hole(rows, hole: str, value: float = float("nan")):
    """Business F's rows as PyMC-Marketing keeps them when the file had a
    hole, or with ``value`` there. The reader refuses one since 0.12.4."""
    late = hole == "a region that starts later"
    where = (rows["geo"] == "ab_calgary") & (rows["date"] < "2023-03-01" if late else rows["date"] == "2023-06-05")
    columns = [*COLUMNS.values(), "revenue"] if late else ["tv" if hole == "a blank spend cell" else "revenue"]
    assert where.any()
    return rows.assign(**{c: rows[c].astype(float).mask(where, value) for c in columns})


def _national(tmp_path, **more) -> str:
    """Business F's national totals, with any column ``more`` names."""
    import pandas as pd
    tmp_path.mkdir(exist_ok=True)
    totals = pd.read_csv(F / "weekly.csv").groupby("date", as_index=False).sum(numeric_only=True).assign(**more)
    totals.to_csv(tmp_path / "national.csv", index=False)
    return str(tmp_path / "national.csv")


def _given(tmp_path, config: dict, data: str = str(F / "weekly.csv")) -> list[str]:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({**config, "csv_path": data}), encoding="utf-8")
    return ["--config", str(path)]


FIT = {"config_sha256": "a" * 64, "data_fingerprint": {"sha256": "d" * 64, "file": "weekly.csv"}}


def _older_check(tmp_path, export: Path, whose: str) -> dict:
    """A check already in the export's folder, with the record of the fit it came from."""
    old = {"gate": {"media_share": {"ci": [0.05, 0.2], "median": 0.1}, "passed": True},
           "fit_identity": FIT if whose == "the same fit's" else {**FIT, "config_sha256": "b" * 64}}
    (export / "prior_check.json").write_text(json.dumps(old), encoding="utf-8")
    info = json.loads((export / "model_info.json").read_text(encoding="utf-8")) | {"fit_identity": FIT}
    (export / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    (tmp_path / "m.nc.fit_identity.json").write_text(json.dumps(FIT), encoding="utf-8")
    return old


ANOTHER = ("Note: this config doesn't describe the saved model: the outcome, the region column, a channel, a curve or "
           "a prior is different. So prior_check.json isn't worked out from it. To use this config, fit the model again "
           "with it.\n")


@pytest.mark.parametrize("with_config", [True, False])
@pytest.mark.parametrize("older", [None, "another fit's", "the same fit's"])
def test_a_reexport_checks_the_model_from_its_own_draws(tmp_path, monkeypatch, capsys, with_config, older):
    """With --config and without, no refit. Another fit's file is never
    reused; the same fit's is kept when there is no config to work from."""
    from rapid_mmm import pymc_export as px
    export = _export_with(tmp_path / "pymc", None)
    old = _older_check(tmp_path, export, older) if older else None
    config = _given(tmp_path, OTHER_MODELS["national"], _national(tmp_path)) if with_config else []
    trials = _reexport(px, monkeypatch, tmp_path, export, *config)
    got, said = _written(export), capsys.readouterr().out
    assert "not written" not in said and ANOTHER not in said
    assert len(trials) == with_config
    if older == "the same fit's" and not with_config:
        assert got == old and "Kept prior_check.json" in said
    else:
        assert got["method"] == "prior draws" and got["gate"]["passed"] is False
        assert got["gate"]["media_share"]["ci"] == pytest.approx([0.45, 0.45])
        # Whether the settings that init writes would pass takes the data, which only a config describes.
        with_them = got.get("with_effect_prior_roi") or {}
        assert (with_them.get("in_use"), with_them.get("passed")) == ((False, True) if with_config else (None, None))
        assert got.get("fit_identity") == (FIT if with_config and older else None)     # none beside the saved model: none to give
    if with_config and older:                           # kept, or the next export without --config would lose the answer
        _reexport(px, monkeypatch, tmp_path, export)
        assert _written(export) == got and "Kept prior_check.json" in capsys.readouterr().out


def test_a_reexport_without_draws_says_that_the_older_file_goes(tmp_path, monkeypatch, capsys):
    from rapid_mmm import pymc_export as px
    export = _export_with(tmp_path / "pymc", None)
    (export / "prior_check.json").write_text(json.dumps({"gate": {"passed": True}}), encoding="utf-8")
    _reexport(px, monkeypatch, tmp_path, export, draws=False)
    assert not (export / "prior_check.json").exists()
    said = capsys.readouterr().out
    assert "this export has no prior draws." in said
    assert "The one in this folder is removed: it has no record that it came from this fit." in said


@pytest.mark.parametrize("ci", [[float("nan")] * 2, [0.05, float("inf")]])
def test_a_fits_own_file_without_a_number_isnt_kept(tmp_path, monkeypatch, capsys, ci):
    """What a pooled fit wrote before 0.12.4 when its data had a blank."""
    from rapid_mmm import grading
    from rapid_mmm import pymc_export as px
    export = _export_with(tmp_path / "pymc", None)
    old = _older_check(tmp_path, export, "the same fit's")
    old["gate"]["media_share"]["ci"] = ci
    (export / "prior_check.json").write_text(json.dumps(old), encoding="utf-8")
    assert grading.prior_check(export) is None                       # 0.12.1 to 0.12.3 read it as a pass
    _reexport(px, monkeypatch, tmp_path, export, fitted=F_CONFIG)
    said = capsys.readouterr().out
    assert not (export / "prior_check.json").exists() and "Kept" not in said
    assert "pass --config to write it. The one in this folder is removed: media's share in it isn't a number." in said


FITTED = {**OTHER_MODELS, "business F's": F_CONFIG, "adstock after saturation": _f_with(adstock_first=False),
          "national, pooled": NO_REGIONS}


@pytest.mark.parametrize("model", FITTED)
def test_a_saved_model_and_its_config_agree_on_how_it_is_checked(model):
    """Or one model would have two answers, with --config and without."""
    from rapid_mmm import pymc_export as px
    config = FITTED[model]
    assert px._config_kind(saved_pymc(config)) is px.config_gives_priors(config) is (model not in OTHER_MODELS)


COLUMNS = F_CONFIG["channel_columns"]
# What was changed in business F's config since the fit, and whether it still gives that model's own priors.
CHANGES = {
    "nothing": (F_CONFIG, True),
    "the season": (_f_with(yearly_seasonality=4), True),
    "the sampling": ({**F_CONFIG, "sampling": {"chains": 2}}, True),
    "the channels' order": ({**F_CONFIG, "channel_columns": dict(reversed(COLUMNS.items()))}, True),
    "a default, now written out": (_f_with(lam_prior=[3, 1]), True),
    "effect_prior": (_f_with("effect_prior"), False),
    "roi_prior_sigma": (_f_with(roi_prior_sigma=0.5), False),
    "geo_pooling's sd": (_f_with(geo_pooling={"sd": 0.5}), False),
    "lam_prior": (_f_with(lam_prior=[2, 1]), False),
    "adstock_prior": (_f_with("adstock_prior"), False),
    "l_max": (_f_with(l_max=6), False),
    "a channel less": ({**_f_with("adstock_prior"), "channel_columns": dict(list(COLUMNS.items())[:-1])}, False),
    "the outcome": ({**F_CONFIG, "target_column": "price", "control_columns": ["holiday"]}, False),
    "no pooling": (OTHER_MODELS["regions, not pooled"], False),
    "the adstock": (OTHER_MODELS["weibull adstock"], False),
    "the saturation": (OTHER_MODELS["hill saturation"], False),
    "a value it can't have": (_f_with(effect_prior="ROI"), False),
    "a value of the wrong kind": (_f_with(geo_pooling=True), False),
}


@pytest.mark.parametrize("change", CHANGES)
def test_a_config_is_the_models_own_when_it_gives_the_same_priors(monkeypatch, change):
    """With the library stood in for. The next test asks PyMC-Marketing."""
    from rapid_mmm import pymc_export as px
    monkeypatch.setattr(px, "_build", saved_pymc)
    saved = saved_pymc(F_CONFIG, rows=_own_rows(px, monkeypatch, F_CONFIG))
    given, its_own = CHANGES[change]
    assert px._is_its_config(saved, given) is its_own


@needs_pmm
def test_pymc_marketing_says_the_same_of_every_change(monkeypatch):
    from rapid_mmm import pymc_export as px
    saved = px._build(F_CONFIG, list(COLUMNS.values()), _own_rows(px, monkeypatch, F_CONFIG))
    said = {change: px._is_its_config(saved, given) for change, (given, _) in CHANGES.items()}
    assert said == {change: its_own for change, (_, its_own) in CHANGES.items()}


@pytest.mark.parametrize("library", [False, pytest.param(True, marks=needs_pmm)])
def test_another_channel_or_outcome_is_another_model_with_the_same_priors(monkeypatch, library):
    """Default priors name neither, so both are compared by themselves."""
    from rapid_mmm import pymc_export as px
    if not library:
        monkeypatch.setattr(px, "_build", saved_pymc)
    config = _f_with("adstock_prior", "effect_prior")
    less = {**config, "channel_columns": dict(list(COLUMNS.items())[:-1])}
    price = {**config, "target_column": "price", "control_columns": ["holiday"]}
    rows = _own_rows(px, monkeypatch, config)
    for own, other in ((config, less), (less, config), (config, price), (price, config)):
        saved = px._build(own, list(own["channel_columns"].values()), rows)
        assert px._is_its_config(saved, own) and not px._is_its_config(saved, other)


@pytest.mark.parametrize("change", ["renamed", "another one of the file's"])
def test_a_config_with_another_date_column_is_still_the_models_own(monkeypatch, change):
    from rapid_mmm import pymc_export as px
    monkeypatch.setattr(px, "_build", saved_pymc)
    monkeypatch.setattr(px, "require_extra", lambda *a: None)
    rows = _own_rows(px, monkeypatch, F_CONFIG)
    if change != "renamed":
        rows["week"] = [f"the week of {d:%Y-%m-%d}" for d in rows["date"]]
    saved, given = saved_pymc(F_CONFIG, rows=rows), {**F_CONFIG, "date_column": "week"}
    assert px._is_its_config(saved, given)
    assert px.prior_check_report(given, saved)["gate"]["media_share"]["ci"] == pytest.approx(_committed_range())


def test_figures_from_the_data_may_differ_in_their_last_digits():
    """The centres of a return-based prior are worked out from the data, and
    another computer can round them differently."""
    from rapid_mmm import pymc_export as px

    def curve(*mu, dims=("channel",), **more) -> dict:
        return {"priors": {"beta": {"kwargs": {"mu": list(mu)}, "dims": dims}}, **more}
    assert px._alike(curve(0.1 + 0.2, 0.0), curve(0.3, 1e-17, dims=["channel"]))
    for other in (curve(0.3001, 0.0), curve(0.3, 0.001), curve(0.3), curve(0.3, 0.0, dims=("geo",)),
                  curve(0.3, 0.0, l_max=8)):
        assert not px._alike(curve(0.3, 0.0), other) and not px._alike(other, curve(0.3, 0.0))


@needs_pmm
@pytest.mark.parametrize("model", FITTED)
def test_the_stand_in_reads_as_the_librarys_own_model(tmp_path, monkeypatch, model):
    from rapid_mmm import pymc_export as px
    config, stand_in = FITTED[model], saved_pymc(FITTED[model])
    frame = _own_rows(px, monkeypatch, config, None if "geo_column" in config else _national(tmp_path))
    own, frame = px.one_region(config, frame)
    built = px._build(own, stand_in.channel_columns, frame)
    built.build_model(frame.drop(columns=["revenue"]), frame["revenue"])
    assert type(built.adstock).__name__ == type(stand_in.adstock).__name__
    assert type(built.saturation).__name__ == type(stand_in.saturation).__name__
    for name in ("date_column", "target_column", "channel_columns"):
        assert getattr(built, name) == getattr(stand_in, name)
    held = {n for n in ("saturation_beta_raw_sigma", "saturation_beta") if n in built.model.named_vars}
    assert held == set(stand_in.idata.posterior)
    assert built.link.value == "identity"
    assert px._is_its_config(built, config)


def _committed_range() -> list[float]:
    return _ci(F / "pymc_fit" / "prior_check.json")


@pytest.mark.parametrize("own_code", [False, True])
@pytest.mark.parametrize("older", [None, "the same fit's"])
def test_a_pooled_model_with_its_own_config_keeps_the_configs_check(tmp_path, monkeypatch, capsys, own_code, older):
    """Whoever built it: PyMC-Marketing keeps a model's priors with it."""
    from rapid_mmm import pymc_export as px
    export = _export_with(tmp_path / "pymc", None)
    if older:
        _older_check(tmp_path, export, older)
    trials = _reexport(px, monkeypatch, tmp_path, export, *_given(tmp_path, F_CONFIG), fitted=F_CONFIG, own_code=own_code)
    got = _written(export)
    assert "method" not in got and got["gate"]["passed"] is True
    assert got["gate"]["media_share"]["ci"] == pytest.approx(_committed_range())
    assert ANOTHER not in capsys.readouterr().out and len(trials) == 1
    assert got.get("fit_identity") == (FIT if older else None)          # none beside the saved model: none to give
    _reexport(px, monkeypatch, tmp_path, export, fitted=F_CONFIG, own_code=own_code)
    said = capsys.readouterr().out
    if older:                              # 0.12.3 removed it here, and a D could go with it
        assert _written(export) == got and "Kept prior_check.json from the previous export (the same fit)." in said
    else:
        assert "Kept" not in said


@pytest.mark.parametrize("change", ["three earlier years without recorded spend", "twice the revenue"])
def test_a_data_file_changed_since_the_fit_doesnt_change_the_check(tmp_path, monkeypatch, capsys, change):
    """Both halve what the priors give media. The model wasn't fitted on
    them: PyMC-Marketing keeps a model's data with it, and the comparison
    with the config, the check and the trial read those."""
    import pandas as pd
    from rapid_mmm import pymc_export as px
    now = pd.read_csv(F / "weekly.csv", parse_dates=["date"])
    before = now.assign(date=now["date"] - pd.Timedelta(weeks=now["date"].nunique()), **dict.fromkeys(COLUMNS, 0.0))
    file = now.assign(revenue=2 * now["revenue"]) if change == "twice the revenue" else pd.concat([before, now])
    file.to_csv(tmp_path / "changed.csv", index=False)
    export, given = _export_with(tmp_path / "pymc", None), _given(tmp_path, F_CONFIG, str(tmp_path / "changed.csv"))
    trials = _reexport(px, monkeypatch, tmp_path, export, *given, fitted=F_CONFIG)
    said = capsys.readouterr().out
    assert _ci(export / "prior_check.json") == pytest.approx(_committed_range()) and ANOTHER not in said
    config, _, mmm = trials[0]
    monkeypatch.setattr(px, "prior_sales", lambda rows, *a: float(rows["revenue"].sum()))
    assert px._trial_block(config, mmm) == pytest.approx(now["revenue"].sum())
    # What the file on disk would have said instead.
    assert px._trial_block(config) == pytest.approx(2 * now["revenue"].sum())
    assert px.prior_check_report(config)["gate"]["media_share"]["ci"][1] < 0.6 * _committed_range()[1]


@pytest.mark.parametrize("own_code", [False, True])
def test_a_seed_changed_since_the_fit_doesnt_change_the_check(tmp_path, monkeypatch, capsys, own_code):
    """Near a limit, another seed can pass a model that fails. A model from
    someone's own code records none, so the config's is all there is."""
    from rapid_mmm import pymc_export as px
    given = {**F_CONFIG, "csv_path": str(F / "weekly.csv"), "sampling": {**F_CONFIG["sampling"], "seed": 6}}
    export = _export_with(tmp_path / "pymc", None)
    _reexport(px, monkeypatch, tmp_path, export, *_given(tmp_path, given), fitted=F_CONFIG, own_code=own_code)
    other = px.prior_check_report(given)["gate"]["media_share"]["ci"]
    assert other != pytest.approx(_committed_range(), rel=1e-3)
    assert _ci(export / "prior_check.json") == pytest.approx(other if own_code else _committed_range())
    assert ANOTHER not in capsys.readouterr().out


@pytest.mark.parametrize("hole", HOLES)
def test_a_hole_in_the_fits_data_is_checked_as_it_was_fitted(tmp_path, monkeypatch, hole):
    """As 0. A blank would leave no number, which a grade reads as a pass."""
    from rapid_mmm import grading
    from rapid_mmm import pymc_export as px
    config, export = _f_with("effect_prior"), _export_with(tmp_path / "pymc", None)
    _reexport(px, monkeypatch, tmp_path, export, *_given(tmp_path, config), fitted=config, hole=hole)
    zero = _with_a_hole(px._read_frame({**config, "csv_path": str(F / "weekly.csv")})[0], hole, 0.0)
    fitted, settings = (px.pymc_prior_check_for(zero, c, list(COLUMNS.values())) for c in (config, F_CONFIG))
    assert _ci(export / "prior_check.json") == pytest.approx(fitted["gate"]["media_share"]["ci"])
    with_them = _written(export)["with_effect_prior_roi"]
    assert with_them["media_share"]["ci"] == pytest.approx(settings["gate"]["media_share"]["ci"])
    assert (with_them["in_use"], with_them["passed"]) == (False, True)
    assert grading.prior_check(export)["fired"] is True


@needs_pmm
@pytest.mark.parametrize("hole", HOLES)
def test_pymc_marketing_fits_a_hole_as_zero(monkeypatch, hole):
    """And keeps it blank with the model. With effect_prior roi the priors'
    centres came from the blank too, so the config gives others today."""
    import numpy as np

    from rapid_mmm import pymc_export as px
    channels = list(COLUMNS.values())
    rows = _own_rows(px, monkeypatch, F_CONFIG, hole=hole).dropna(subset=[*channels, "revenue"], how="all")
    X, y = rows.drop(columns=["revenue"]), rows["revenue"]
    built = px._build(F_CONFIG, channels, rows)
    built.build_model(X, y)
    kept = built.create_fit_data(X, y).to_dataframe().reset_index()
    assert kept[[*channels, "revenue"]].isna().any(axis=None)
    monkeypatch.setattr(px, "_fit_frame", lambda mmm: kept)
    spend, outcome, geos, _ = px._panel(px._rows(F_CONFIG, built)[0], F_CONFIG, channels)
    fitted = built.xarray_dataset.sel(geo=geos, channel=channels)
    np.testing.assert_array_equal(spend, fitted["_channel"].transpose("channel", "geo", "date").values)
    np.testing.assert_array_equal(outcome, fitted["_target"].transpose("geo", "date").values)
    assert not px._is_its_config(built, F_CONFIG)


@pytest.mark.parametrize("own_code", [False, True])
def test_a_pooled_model_without_its_config(tmp_path, monkeypatch, capsys, own_code):
    """Its check is the config's own, so the command says what to pass. A
    model from someone's own code has no config to ask for: its own draws
    are read."""
    from rapid_mmm import pymc_export as px
    export = _export_with(tmp_path / "pymc", None)
    _reexport(px, monkeypatch, tmp_path, export, fitted=F_CONFIG, own_code=own_code)
    asked = "the prior check needs the fit's config; pass --config to write it." in capsys.readouterr().out
    assert asked is not own_code and (export / "prior_check.json").exists() is own_code
    if own_code:
        assert _written(export)["method"] == "prior draws"


# Someone follows the advice for a model that fails, changes its config and exports the old model again: business F's
# config passes. Or changes one setting of F's, or of a national model's, or writes one that gives no model.
ANOTHERS = [(m, F_CONFIG) for m in OTHER_MODELS] + [
    ("business F's", CHANGES[c][0]) for c in ("roi_prior_sigma", "a channel less", "the saturation", "a value it can't have",
                                              "a value of the wrong kind")] + [
    ("national", {**OTHER_MODELS["national"], "model_spec": {"saturation": "hill"}})]


@pytest.mark.parametrize("fitted,given", ANOTHERS)
def test_a_config_changed_since_the_fit_doesnt_decide_the_check(tmp_path, monkeypatch, capsys, fitted, given):
    """The model is checked from its own draws, and the command says that
    the config isn't its own."""
    from rapid_mmm import pymc_export as px
    data = _national(tmp_path, geo="all") if fitted.startswith("national") else str(F / "weekly.csv")
    export = _export_with(tmp_path / "pymc", None)
    trials = _reexport(px, monkeypatch, tmp_path, export, *_given(tmp_path, given, data), fitted=FITTED[fitted])
    got = _written(export)
    assert got["method"] == "prior draws" and got["gate"]["passed"] is False and "with_effect_prior_roi" not in got
    said = capsys.readouterr().out
    assert said.count(ANOTHER) == 1 and "not written" not in said
    assert trials == []                             # the trial simulates from the config's priors


@pytest.mark.parametrize("fitted", ["business F's", "national"])
def test_a_changed_config_doesnt_replace_the_fits_own_check(tmp_path, monkeypatch, capsys, fitted):
    """The file from the draws holds no record of the fit, so the next export
    without a config would remove it, and a D with it."""
    from rapid_mmm import pymc_export as px
    data = _national(tmp_path, geo="all") if fitted == "national" else str(F / "weekly.csv")
    export = _export_with(tmp_path / "pymc", None)
    old = _older_check(tmp_path, export, "the same fit's")
    _reexport(px, monkeypatch, tmp_path, export, *_given(tmp_path, _f_with(l_max=6), data), fitted=FITTED[fitted])
    said = capsys.readouterr().out
    assert _written(export) == old and "Kept prior_check.json" in said and ANOTHER in said


def test_a_changed_config_and_no_draws(tmp_path, monkeypatch, capsys):
    """No file, and nothing says that there is one."""
    from rapid_mmm import pymc_export as px
    export = _export_with(tmp_path / "pymc", None)
    _reexport(px, monkeypatch, tmp_path, export, *_given(tmp_path, F_CONFIG), fitted=OTHER_MODELS["regions, not pooled"],
              draws=False)
    said = capsys.readouterr().out
    assert not (export / "prior_check.json").exists()
    assert "prior_check.json not written: this export has no prior draws." in said and ANOTHER in said


@pytest.mark.parametrize("model", OTHER_MODELS)
def test_prior_gate_still_refuses_what_it_cant_check_before_the_fit(model):
    from rapid_mmm import pymc_export as px
    from rapid_mmm.errors import UserValueError
    with pytest.raises(UserValueError, match="prior_gate can't check this model_spec before the fit") as e:
        px.pymc_prior_gate(None, OTHER_MODELS[model], ["tv"])
    assert "checked after its fit, from its own prior draws" in e.value.why


@needs_pmm
def test_a_pooled_models_file_says_nothing_new(tmp_path, monkeypatch):
    """Geo-pooled geometric/logistic models keep today's calculation and
    today's file: the same keys, and no other way of working it out."""
    from rapid_mmm import pymc_export as px
    monkeypatch.chdir(ROOT)
    px.write_prior_check(F_CONFIG, tmp_path)
    committed = json.loads((F / "pymc_fit" / "prior_check.json").read_text(encoding="utf-8"))
    got = _written(tmp_path)
    assert list(got) == [k for k in committed if k not in ("prior_predictive_trial", "fit_identity")]
    assert "method" not in got and got["gate"]["rule"] == committed["gate"]["rule"]


# Business F's saved models are git-ignored: these re-exports run where they are.
SAVED = ROOT.parent / "rapid-mmm-grading-amend" / "data" / "business_f"


def _saved_fit(engine: str, path: Path) -> None:
    """Skip in the wording conftest's ALLOWED_SKIPS accepts (as
    test_phase2_test_predictions does) when the git-ignored fit is absent."""
    if not path.exists():
        pytest.skip(f"the saved {engine} fit for business F is git-ignored and not in this "
                    "checkout")


def test_an_hb_export_of_a_saved_fit_writes_the_prior_check(tmp_path):
    pytest.importorskip("pymc")
    _saved_fit("hb", SAVED / "hb_fit" / "hb_model" / "posterior.npz")
    from rapid_mmm import hb_export as hb
    args = types.SimpleNamespace(out=str(tmp_path), draws=20, currency="CAD", model_name="hb-f",
                                 outcome="revenue")
    hb._export(str(SAVED / "hb_fit" / "hb_model"), args)
    lo, hi = _ci(tmp_path / "prior_check.json")
    assert 0.01 <= lo < hi <= 0.30


def test_a_pymc_export_of_a_saved_fit_writes_the_prior_check(tmp_path, monkeypatch):
    pytest.importorskip("pymc")
    pytest.importorskip("pymc_marketing")
    _saved_fit("PyMC-Marketing", SAVED / "pymc_fit" / "pymc_model.nc")
    from rapid_mmm import pymc_export as px
    monkeypatch.chdir(ROOT)
    px.main_export(["--model", str(SAVED / "pymc_fit" / "pymc_model.nc"),
                    "--config", str(F / "configs" / "pymc.json"), "--out", str(tmp_path),
                    "--draws", "20", "--currency", "CAD", "--model-name", "pymc-f"])
    lo, hi = _ci(tmp_path / "prior_check.json")
    assert 0.01 <= lo < hi <= 0.30


def _with_inits_config(out, monkeypatch, engine, weekly, date, geo, outcome, channels):
    """checked(without="", seed=0, **more): prior_check.json as the exporter
    writes it under the config that init writes for these rows, less one
    setting or with more of them."""
    from rapid_mmm import hb_export as hb
    from rapid_mmm import pymc_export as px
    from rapid_mmm.cli import init
    monkeypatch.setattr(px, "require_extra", lambda *a: None)          # the calculation needs numpy alone
    weekly.to_csv(out / "weekly.csv", index=False)
    init.create(out / "weekly.csv", {"date": date, "outcome": outcome, "geo": geo, "channels": channels}, out / "models")
    configs = out / "models" / "configs"
    config = json.loads((configs / f"{engine}.json").read_text(encoding="utf-8"))

    def checked(without: str = "", seed: int = 0, **more) -> dict:
        given = {**config, "model_spec": {k: v for k, v in config["model_spec"].items() if k != without} | more,
                 "sampling": {"seed": seed}}
        if engine == "pymc":
            px.write_prior_check(given, out)
        else:
            spec = hb.parse_hb_config(given, configs)
            hb.write_prior_check(hb.prepare(spec, hb.read_panel(spec)), spec, out)
        return _written(out)
    return checked


def _with_them(checked: dict, in_use: bool, own_spreads: bool = False) -> dict:
    """What a check that fails says of the recommended settings: ``checked`` is the one with them."""
    return {"in_use": in_use, "own_spreads": own_spreads, **{k: checked["gate"][k] for k in ("media_share", "passed")}}


CHANNELS_F = ["tv_spend", "olv_spend", "search_spend", "social_spend"]


def _business_f():
    import pandas as pd
    return pd.read_csv(F / "weekly.csv")[["date", "geo", "revenue", *CHANNELS_F]]


@pytest.mark.parametrize("by_region", [True, False], ids=["by region", "national"])
@pytest.mark.parametrize("business,passes", [("business_e", True), ("business_f", True), ("business_c", False)])
@pytest.mark.parametrize("engine", ["hb", "pymc"])
def test_inits_configs_pass_the_check_on_starting_assumptions(tmp_path, monkeypatch, engine, business, passes, by_region):
    """A new user's config, not a sample's own (issue 175). Business C spends
    11% of its revenue on media, and is over the limit with the settings too.
    A check that fails says what they give, which a grade's next step reads."""
    import pandas as pd
    folder = ROOT / "data" / business
    own = json.loads(next(iter(sorted((folder / "configs").glob("hb*.json")))).read_text(encoding="utf-8"))
    date, geo, outcome, channels = own["date_column"], own["geo_column"], own["target_column"], list(own["channel_columns"])
    weekly = pd.read_csv(folder / "weekly.csv")[[date, geo, outcome, *channels]]
    if not by_region:
        weekly = weekly.drop(columns=geo).groupby(date, as_index=False).sum()
    checked = _with_inits_config(tmp_path, monkeypatch, engine, weekly, date, geo if by_region else None, outcome, channels)
    settings = checked()
    assert settings["gate"]["passed"] is passes
    assert settings.get("with_effect_prior_roi") == (None if passes else _with_them(settings, in_use=True))
    own = checked(without="effect_prior")                              # the engine's: every channel would get D
    assert own["gate"]["passed"] is False and own["with_effect_prior_roi"] == _with_them(settings, in_use=False)


def _named(step: str) -> dict:
    """The settings that a grade's next step says to set, with their values."""
    said = dict(re.findall(r'"(\w+)" to "?([\w.]*\w)', step))
    return {"effect_prior": said.pop("effect_prior"), **{"geo_pooling": {name: float(v)} for name, v in said.items()}}


@pytest.mark.parametrize("engine,own,step", [
    ("hb", {}, "FIX_START"), ("hb", {"geo_pooling_sd": 0.6}, None),
    ("hb", {"roi_prior_sigma": 1.8, "half_saturation_sdlog": 1.4}, None),
    ("pymc", {}, "FIX_START_PYMC"), ("pymc", {"geo_pooling": {"sd": 0.6}}, "FIX_START_PYMC"),
    ("pymc", {"geo_pooling": {"sd": 0.2}, "roi_prior_sigma": 1.8}, None),
    ("pymc", {"geo_pooling": {"sd": 0.2}, "lam_prior": [8.0, 1.0]}, None)])
def test_a_named_step_is_enough_to_pass_the_check(tmp_path, monkeypatch, engine, own, step):
    """Business F by region fails without the settings and passes with them.
    For a model with spreads of its own they aren't enough: whoever set them
    would get the same D, and "The model already has the recommended starting
    assumptions" would be false."""
    from rapid_mmm import grades, grading
    checked = _with_inits_config(tmp_path, monkeypatch, engine, _business_f(), "date", "geo", "revenue", CHANNELS_F)
    settings = checked()
    assert settings["gate"]["passed"] is True
    before = checked("effect_prior", **own)
    assert before["gate"]["passed"] is False
    assert before["with_effect_prior_roi"] == _with_them(settings, in_use=False, own_spreads=step is None)
    model = types.SimpleNamespace(outcome="revenue", outcome_column="revenue", outcome_from="config", money_outcome=True,
                                  engine={"hb": "rapid-mmm hb (PyMC 6.4.0)", "pymc": "PyMC-Marketing 1.5.0"}[engine])
    plan = {"effect_prior": "default"} | ({"adstock": "geometric", "saturation": "logistic"} if engine == "pymc" else {})
    assert grading.start_fix(model, {"notes": {"plan_options": plan}}, tmp_path) == (step and getattr(grades, step))
    after = checked(**own | _named({"hb": grades.FIX_START, "pymc": grades.FIX_START_PYMC}[engine]))
    assert after["gate"]["passed"] is (step is not None)
    if step is None:
        assert after["with_effect_prior_roi"] == _with_them(settings, in_use=False, own_spreads=True)


@pytest.mark.parametrize("engine", ["hb", "pymc"])
def test_the_second_result_changes_the_settings_and_nothing_else(tmp_path, monkeypatch, engine):
    """What someone gets who follows the step: their own seed and carryover stay."""
    checked = _with_inits_config(tmp_path, monkeypatch, engine, _business_f(), "date", "geo", "revenue", CHANNELS_F)
    plain, own = checked(), {"adstock_prior": {"tv": [6.0, 2.0]}, "seed": 3}
    settings, got = checked(**own), checked("effect_prior", **own)
    assert settings["gate"]["media_share"] != plain["gate"]["media_share"] != checked(seed=3)["gate"]["media_share"]
    assert got["gate"]["passed"] is False and got["with_effect_prior_roi"] == _with_them(settings, in_use=False)


def test_the_second_result_of_a_model_with_creatives(tmp_path):
    """Business B as its config has it, with creatives, a synergy, held-out weeks and seed 1."""
    from rapid_mmm import hb_export as hb
    config = json.loads((HB / "hb_config.json").read_text(encoding="utf-8"))

    def checked(**more) -> dict:
        spec = hb.parse_hb_config({**config, "model_spec": {**config["model_spec"], **more}}, HB)
        hb.write_prior_check(hb.prepare(spec, hb.read_panel(spec)), spec, tmp_path)
        return _written(tmp_path)
    settings = checked(effect_prior="roi")
    assert checked()["with_effect_prior_roi"] == _with_them(settings, in_use=False)
    assert settings["with_effect_prior_roi"] == _with_them(settings, in_use=True)


@pytest.mark.parametrize("seed", [None, [5, 6]], ids=["none", "one per chain"])
def test_a_fit_without_one_seed_is_checked_with_seed_0(tmp_path, monkeypatch, seed):
    """PyMC takes both. The check stopped on them after the sampling, before the model was saved."""
    from rapid_mmm import pymc_export as px
    monkeypatch.setattr(px, "require_extra", lambda *a: None)
    config = {**F_CONFIG, "csv_path": str(F / "weekly.csv")}
    got, zero = (px.prior_check_report({**config, "sampling": {"seed": s}}) for s in (seed, 0))
    assert got == zero


def test_a_second_calculation_that_stops_leaves_its_answer_open(tmp_path, monkeypatch, capsys):
    """The fit's draws may not be saved yet, so it can't stop the fit. A grade then names no settings."""
    from rapid_mmm import pymc_export as px
    export = _export_with(tmp_path, {"tv": [9.0] * 40, "search": [9.0] * 40})

    def stops(*a):
        raise MemoryError("no room")
    monkeypatch.setattr(px, "prior_check_report", stops)
    px.write_prior_check(OTHER_MODELS["national"], export)
    got = _written(export)
    assert got["gate"]["passed"] is False
    assert got["with_effect_prior_roi"] == {"in_use": None, "own_spreads": False, "media_share": None, "passed": None}
    assert capsys.readouterr().out == ("Note: couldn't work out whether the recommended starting assumptions would pass the "
                                       "prior check (MemoryError: no room).\n")


def test_a_model_with_curves_the_settings_arent_for_says_nothing_of_them(tmp_path, monkeypatch):
    from rapid_mmm import pymc_export as px
    monkeypatch.setattr(px, "require_extra", lambda *a: None)
    export = _export_with(tmp_path, {"tv": [9.0] * 40, "search": [9.0] * 40})
    config = {"csv_path": _national(tmp_path), "date_column": "date", "target_column": "revenue"}
    for curve in ({"adstock": "weibull_cdf"}, {"saturation": "hill"}):
        px.write_prior_check({**config, "model_spec": curve}, export)
        assert _written(export)["gate"]["passed"] is False and "with_effect_prior_roi" not in _written(export)


@pytest.mark.parametrize("engine", ["hb", "pymc"])
def test_a_small_budget_fails_the_check_with_inits_configs_too(tmp_path, monkeypatch, engine):
    """The range moves with spend over revenue, and its low end needs 1%: the
    changelog and the guide give the budgets between which a model passes."""
    import pandas as pd
    channels = ["tv_spend", "search_spend"]
    weekly = pd.read_csv(ROOT / "data" / "business_f" / "weekly.csv")[["date", "revenue", *channels]]
    weekly = weekly.groupby("date", as_index=False).sum()
    spent = weekly[channels].to_numpy().sum() / weekly["revenue"].sum()
    for share, passes in ((.02, False), (.05, True), (.08, False)):
        out = tmp_path / f"{share:.0%}"
        out.mkdir()
        checked = _with_inits_config(out, monkeypatch, engine, weekly.assign(revenue=weekly["revenue"] * spent / share),
                                     "date", None, "revenue", channels)()
        assert checked["gate"]["passed"] is passes, share


def test_only_national_data_that_pools_gets_a_region_of_its_own():
    """PyMC-Marketing needs one for geo_pooling (issue 175). The caller's config and rows keep none."""
    import pandas as pd
    from rapid_mmm import pymc_export as px
    config, rows = {"model_spec": {"geo_pooling": {"sd": 0.2}}}, pd.DataFrame({"date": ["a", "b"], "tv": [3.0, 4.0]})
    own, given, no_tests = px.one_region(config, rows, None)
    assert own == {**config, "geo_column": px.ONE_REGION} and no_tests is None
    assert set(given.pop(px.ONE_REGION)) == {px.ONE_REGION} and given.equals(rows)
    assert "geo_column" not in config and list(rows) == ["date", "tv"]
    for other in ({}, {"model_spec": {"effect_prior": "default"}}, {"model_spec": {"geo_pooling": None}},
                  {**config, "geo_column": "geo"}):
        same, given = px.one_region(other, rows)
        assert same is other and given is rows


def test_weeks_left_out_of_a_region_still_need_a_region_column(tmp_path, monkeypatch):
    """On national data too the region has to be the file's own."""
    from rapid_mmm import pymc_export as px
    from rapid_mmm.errors import UserValueError
    monkeypatch.setattr(px, "require_extra", lambda *a: None)
    config = {**NO_REGIONS, "csv_path": _national(tmp_path)}
    said = []
    for more in ({}, {"model_spec": {"geo_pooling": {"sd": 0.2}}}):
        with pytest.raises(UserValueError) as e:
            px.fit({**config, "model_spec": {}, **more, "exclude_geo_weeks": [["on_toronto", "2024-07-01"]]})
        said.append(str(e.value))
    assert said[0] == said[1] and px.ONE_REGION not in said[0]


# ------------------------------------------------------------------ grading

def _copy_f(dst: Path) -> Path:
    """Business F's grading inputs, without truth.json or saved models: the
    two engines whose exporters write prior_check.json (Meridian's doesn't)."""
    out = dst / "business_f"
    out.mkdir(parents=True)
    shutil.copy2(F / "weekly.csv", out / "weekly.csv")
    manifest = json.loads((F / "grading.json").read_text(encoding="utf-8"))
    manifest["models"] = {m: manifest["models"][m] for m in ("hb_fit", "pymc_fit")}
    (out / "grading.json").write_text(json.dumps(manifest), encoding="utf-8")
    for folder in ("diagnosis", "configs", "hb_fit", "pymc_fit"):
        shutil.copytree(F / folder, out / folder, ignore=shutil.ignore_patterns("prior_check.json"))
    return out


# What the file of a check that fails says of the recommended settings: whether the model has them, whether they pass,
# and whether it has spreads of its own. STOPPED: that second calculation didn't end.
KEPT, FAIL, PASS, STOPPED = (True, False, False), (False, False, False), (False, True, False), (None, None, False)
OWN, OWN_FAIL = (False, True, True), (False, False, True)


def _gate(ci: list[float], with_them: tuple[bool | None, ...] | None = None) -> str:
    """The check's file."""
    return json.dumps({"gate": {"media_share": {"ci": ci, "median": sum(ci) / 2}},
                       **({"with_effect_prior_roi": dict(zip(("in_use", "passed", "own_spreads"), with_them))} if with_them else {})})


def _fails(folder: Path, model: str, with_them: tuple[bool, ...] = PASS, **changed) -> None:
    """The model's check fails. ``changed``: what else its export says ("plan": what it started from)."""
    (folder / model / "prior_check.json").write_text(_gate([0.49, 1.46], with_them), encoding="utf-8")
    path = folder / model / "model_info.json"
    info = json.loads(path.read_text(encoding="utf-8"))
    info["notes"]["plan_options"] = {**(info["notes"].get("plan_options") or {}), **changed.pop("plan", {})}
    path.write_text(json.dumps({**info, **changed}), encoding="utf-8")


@pytest.fixture(scope="module")
def graded(tmp_path_factory):
    from rapid_mmm import grading
    base = tmp_path_factory.mktemp("prior_check")
    none_ = _copy_f(base / "none")
    passes = _copy_f(base / "passes")
    fires = _copy_f(base / "fires")
    one = _copy_f(base / "one")
    (one / "hb_fit" / "prior_check.json").write_text(_gate([0.04, 0.19]), encoding="utf-8")
    blank, blanks = _copy_f(base / "blank"), _copy_f(base / "blanks")
    (blank / "hb_fit" / "prior_check.json").write_text(_gate([0.04, 0.19]), encoding="utf-8")
    for d, m in ((blank, "pymc_fit"), (blanks, "pymc_fit"), (blanks, "hb_fit")):
        (d / m / "prior_check.json").write_text(_gate([float("nan")] * 2), encoding="utf-8")
    for m in ("hb_fit", "pymc_fit"):
        (passes / m / "prior_check.json").write_text(_gate([0.04, 0.19]), encoding="utf-8")
    _fails(fires, "hb_fit", plan={"effect_prior": "default"})          # as a fit without the setting records it
    (fires / "pymc_fit" / "prior_check.json").write_text(_gate([0.04, 0.19]), encoding="utf-8")
    kept, orders = _copy_f(base / "kept"), _copy_f(base / "orders")
    _fails(kept, "hb_fit", KEPT, plan={"effect_prior": "roi"})
    _fails(kept, "pymc_fit", plan={"adstock": "geometric", "saturation": "logistic", "geo_pooling": False,
                                   "effect_prior": "default"})
    for m in ("hb_fit", "pymc_fit"):
        _fails(orders, m, outcome="kpi")
    return {k: json.loads((grading.grade_models(dataset=str(d), out_dir=str(base / f"{k}_out")) and
                           (base / f"{k}_out" / "grades.json")).read_text(encoding="utf-8"))
            for k, d in (("none", none_), ("passes", passes), ("fires", fires), ("one", one), ("blank", blank),
                         ("blanks", blanks), ("kept", kept), ("orders", orders))}


def test_without_prior_check_json_the_check_is_not_assessed(graded):
    na = graded["none"]["not_assessed"]["priors_imply_absurd_media_share"]
    assert na == "prior_check.json is not committed for any fit"       # the wording committed grades carry
    assert "prior_check" not in graded["none"]["models"]["hb_fit"]     # committed grades stay as they were
    one = graded["one"]["not_assessed"]["priors_imply_absurd_media_share"]
    assert "pymc_fit" in one and "hb_fit" not in one                   # only the model without the file


def test_a_check_without_a_number_is_not_assessed(graded):
    """What a PyMC-Marketing fit wrote from 0.12.1 to 0.12.3 when its data
    had a gap. The grades said that it passed, at nan% to nan%."""
    both = "prior_check.json beside the export for {} gives no number for media's share (re-export with --config to add it)"
    for case, names in (("blank", "pymc_fit"), ("blanks", "hb_fit, pymc_fit")):
        g = graded[case]
        assert g["not_assessed"]["priors_imply_absurd_media_share"] == both.format(names)
        assert not re.search(r"\bnan\b", json.dumps(g), re.IGNORECASE)
        assert "prior_check" not in g["models"]["pymc_fit"]
        assert {c: h["roi_grade"] for c, h in g["headline"].items()} == \
            {c: h["roi_grade"] for c, h in graded["none"]["headline"].items()}
    assert graded["blank"]["models"]["hb_fit"]["prior_check"]["fired"] is False


def test_with_prior_check_json_the_check_runs_and_isnt_listed(graded):
    g = graded["passes"]
    assert "priors_imply_absurd_media_share" not in g["not_assessed"]
    for m in ("hb_fit", "pymc_fit"):
        pc = g["models"][m]["prior_check"]
        expected = {"file": "prior_check.json", "media_share_ci": [0.04, 0.19], "low": 0.01, "high": 0.3,
                    "fired": False}
        assert {k: pc[k] for k in expected} == expected and "4% to 19%" in pc["detail"]
    assert {c: h["roi_grade"] for c, h in g["headline"].items()} == \
        {c: h["roi_grade"] for c, h in graded["none"]["headline"].items()}


def test_a_prior_that_implies_media_is_most_of_revenue_fires_and_caps_at_d(graded):
    hb = graded["fires"]["models"]["hb_fit"]
    assert hb["prior_check"]["fired"] is True
    for ch, c in hb["channels"].items():
        assert c["roi_grade"] == "D", ch
        assert "priors-imply-absurd-media-share" in json.dumps(c["components"]["kb"]), ch
        assert "effect_prior" in c["questions"]["checks"]["fix"], ch   # the setting this fit went without (issue 175)
    assert all(c["roi_grade"] != "D" for c in graded["fires"]["models"]["pymc_fit"]["channels"].values())
    assert all("fix the model or data first" in h["buying"]["text"] for h in graded["fires"]["headline"].values())


def test_a_d_that_no_setting_lifts_has_no_next_step_yet(graded):
    """hb fails with the recommended settings, and PyMC-Marketing without
    them. A channel's grade is the lower of the two, so the settings that the
    second one lacks don't raise it. A model of orders has none to add."""
    from rapid_mmm import grades
    kept, orders = graded["kept"], graded["orders"]
    assert {m: {c["questions"]["checks"]["fix"] for c in x["channels"].values()} for m, x in kept["models"].items()} == {
        "hb_fit": {grades.FIX_START_KEPT}, "pymc_fit": {grades.FIX_START_PYMC}}
    for g, why in ((kept, grades.FIX_START_KEPT), (orders, grades.FIX_START_COUNT)):
        for ch, h in g["headline"].items():
            assert h["roi_grade"] == "D" and h["buying"]["action"] == "Don't use this model's figure for budget.", ch
            assert {h["questions"]["checks"]["fix"], h["next_step"], h["raise_grade"]["action"]} == {why}, ch
        assert {r["action"] for r in g["raise_ranking"]} == {why}


def test_a_national_models_own_draws_can_take_a_grade_from_c_to_d(tmp_path, monkeypatch):
    """Graded on its own, a model gets C at most. PyMC-Marketing's default
    priors put media far above 30% of the outcome, and the file its export
    now writes caps every channel at D."""
    from rapid_mmm import grades, grading
    from rapid_mmm import pymc_export as px
    d = _copy_f(tmp_path)
    manifest = json.loads((d / "grading.json").read_text(encoding="utf-8"))
    manifest["models"] = {"pymc_fit": manifest["models"]["pymc_fit"]}
    (d / "grading.json").write_text(json.dumps(manifest), encoding="utf-8")

    def graded_alone() -> dict:
        grading.grade_models(dataset=str(d), out_dir=str(tmp_path / "out"))
        return json.loads((tmp_path / "out" / "grades.json").read_text(encoding="utf-8"))["models"]["pymc_fit"]
    before = graded_alone()
    assert "prior_check" not in before and {x["roi_grade"] for x in before["channels"].values()} == {"C"}
    path = d / "pymc_fit" / "model_info.json"
    info = json.loads(path.read_text(encoding="utf-8"))
    info["prior_roi"]["channels"] = {c: [10 * x for x in v] for c, v in info["prior_roi"]["channels"].items()}
    info["notes"]["plan_options"] = {"adstock": "geometric", "saturation": "logistic", "geo_pooling": False,
                                     "effect_prior": "default"}
    path.write_text(json.dumps(info), encoding="utf-8")
    monkeypatch.setattr(px, "require_extra", lambda *a: None)          # the other calculation, with the settings
    px.write_prior_check({**OTHER_MODELS["national"], "csv_path": _national(tmp_path / "data")}, d / "pymc_fit")
    with_them = _written(d / "pymc_fit")["with_effect_prior_roi"]
    assert (with_them["in_use"], with_them["passed"]) == (False, True)
    after = graded_alone()
    assert after["prior_check"]["fired"] is True
    assert {c: x["roi_grade"] for c, x in after["channels"].items()} == dict.fromkeys(before["channels"], "D")
    assert {x["questions"]["checks"]["fix"] for x in after["channels"].values()} == {grades.FIX_START_PYMC}


def test_an_export_says_what_its_fit_started_from():
    """Only there can a grade read which settings are missing."""
    from rapid_mmm import pymc_export as px

    def said(kept, **spec):
        saved = saved_pymc({**F_CONFIG, "model_spec": spec})
        saved.idata.attrs |= {} if kept is None else {px.ATTR_PLAN: json.dumps(kept)}
        return px.plan_options(saved)
    default = {"adstock": "geometric", "saturation": "logistic", "geo_pooling": False, "effect_prior": "default"}
    assert said({"effect_prior": "default"}) == said({}) == default
    assert said({"effect_prior": "roi"}, geo_pooling={"sd": 0.2}) == {**default, "geo_pooling": True, "effect_prior": "roi"}
    assert said({}, adstock="weibull_cdf", saturation="hill") == {**default, "adstock": "weibull_cdf", "saturation": "hill"}
    assert said(None) is None                                               # a model from someone's own code


@pytest.mark.parametrize("engine,plan,more,fix", [
    ("hb", {"effect_prior": "default"}, {"with_them": PASS}, "FIX_START"),
    ("hb", {"effect_prior": "default"}, {}, "FIX_START"),                   # a check from before 0.12.4 doesn't say
    ("hb", {"effect_prior": "default"}, {"with_them": FAIL}, "FIX_START_EITHER"),
    ("hb", {"effect_prior": "default"}, {"with_them": OWN}, None),          # the step doesn't name its spreads
    ("hb", {"effect_prior": "default"}, {"with_them": OWN_FAIL}, None),     # narrower ones can pass where these fail
    ("hb", {"effect_prior": "default"}, {"with_them": STOPPED}, None),
    ("hb", {"effect_prior": "roi"}, {"with_them": KEPT}, "FIX_START_KEPT"),
    ("hb", {"effect_prior": "roi"}, {"with_them": OWN}, None),
    ("hb", {"effect_prior": "roi"}, {"with_them": FAIL}, "FIX_START_EITHER"),
    ("hb", {"effect_prior": "roi"}, {}, None),
    ("hb", {"effect_prior": "default"}, {"outcome": "kpi", "with_them": PASS}, "FIX_START_COUNT"),
    ("hb", {"effect_prior": "roi"}, {"outcome": "kpi", "with_them": KEPT}, "FIX_START_COUNT"),
    ("hb", {"effect_prior": "default"}, {"outcome": "sales", "with_them": PASS}, None),     # money, or units sold
    ("hb", {"effect_prior": "roi"}, {"outcome": "sales", "with_them": KEPT}, None),
    ("hb", {"effect_prior": "default"}, {"curve": "hill"}, None),           # hb refuses the setting there
    ("pymc", {"effect_prior": "default", "geo_pooling": False}, {"with_them": PASS}, "FIX_START_PYMC"),
    ("pymc", {"effect_prior": "default", "geo_pooling": True}, {"with_them": PASS}, "FIX_START_PYMC"),
    ("pymc", {"effect_prior": "default", "geo_pooling": True}, {"with_them": OWN}, None),
    ("pymc", {"effect_prior": "default", "geo_pooling": True}, {"with_them": OWN_FAIL}, None),
    ("pymc", {"effect_prior": "default", "geo_pooling": True}, {"with_them": STOPPED}, None),
    ("pymc", {"effect_prior": "default", "geo_pooling": False}, {}, None),  # exported without its fit's config
    ("pymc", {"effect_prior": "roi", "geo_pooling": True}, {"with_them": PASS}, None),      # its regions pool less
    ("pymc", {"effect_prior": "default", "geo_pooling": False}, {"with_them": FAIL}, "FIX_START_EITHER"),
    ("pymc", {"effect_prior": "roi", "geo_pooling": True}, {"with_them": KEPT}, "FIX_START_KEPT"),
    ("pymc", {"effect_prior": "default", "geo_pooling": False}, {"outcome": "kpi", "with_them": FAIL}, "FIX_START_COUNT"),
    ("pymc", {"effect_prior": "default", "geo_pooling": True, "saturation": "hill"}, {}, None),
    ("pymc", {"effect_prior": "default", "geo_pooling": True, "adstock": "weibull_cdf"}, {}, None),
    ("pymc", None, {}, None),                                               # exported before 0.12.4, or someone's own code
    ("pymc", None, {"outcome": "kpi"}, "FIX_START_COUNT"),
    ("meridian", None, {}, None)])
def test_the_advice_names_the_settings_only_where_they_help(tmp_path, engine, plan, more, fix):
    from rapid_mmm import grades, grading
    (tmp_path / "prior_check.json").write_text(_gate([0.49, 1.46], more.get("with_them")), encoding="utf-8")
    names = {"hb": "rapid-mmm hb (PyMC 6.4.0)", "pymc": "PyMC-Marketing 1.5.0", "meridian": "Google Meridian 2.2.2"}
    notes = {"model_version": {"parameterisation": more.get("curve", "half_saturation")}} if engine == "hb" else {}
    if plan is not None:
        notes["plan_options"] = {**({"adstock": "geometric", "saturation": "logistic"} if engine == "pymc" else {}), **plan}
    label = more.get("outcome", "revenue")
    model = types.SimpleNamespace(outcome=label, outcome_column="y", outcome_from="option", engine=names[engine],
                                  money_outcome=label == "revenue")
    assert grading.start_fix(model, {"notes": notes}, tmp_path) == (fix and getattr(grades, fix))
