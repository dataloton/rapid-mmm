"""Load one or several model exports for the server.

Where models come from, first match wins:

1. ``MMM_MODELS``: a path to a ``models.json`` file, or inline
   ``name=folder,name=folder``.
2. ``MMM_DATA_DIR``: a folder holding one export (``model_info.json``), or a
   folder with a ``models.json`` listing several.
3. The bundled sample models: ``data/`` in a checkout; in an installed
   wheel, ``rapid_mmm/sample_data`` (the same folders, copied in at build
   time and read-only).

``models.json`` maps model name to export folder, relative to the file:

    {"meridian": "meridian_sample", "pymc": "pymc_sample"}

Order matters: the first MMM is the default for every tool, so a setup
with one model behaves exactly as before. Folders of kind "benchmark"
(rapid-mmm-benchmark-arima) or "mta" (rapid-mmm-import-mta) can be listed
too: they load as evidence, never as models.

``rapid-mmm init`` lists its four engines before any is fitted. The ones
still to fit are named (``unfitted``) and don't stop the others.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path

from .errors import (UserFacingError, UserFileNotFoundError, UserKeyError, UserValueError,
                     engines_this_python_cant_run)
from .evidence import Benchmark, MTAEvidence, folder_kind, health_with_benchmarks
from .results import MMMResults, RepeatedChannel

PACKAGED_SAMPLES = Path(__file__).resolve().parent / "sample_data"


def default_data_dir(package_dir: Path | None = None) -> Path:
    """The samples a wheel ships (``sample_data``, written only by the
    build: pyproject's force-include), else the checkout's ``data/``. Under
    a wheel, ``parents[2] / "data"`` is ``site-packages/../data``, which
    doesn't exist, so the server found no models with no configuration."""
    here = Path(package_dir) if package_dir else Path(__file__).resolve().parent
    packaged = here / "sample_data"
    return packaged if packaged.is_dir() else here.parent.parent / "data"


# Sample business A: generated exports (made to illustrate one story, not
# fitted on data), the default until v0.11. Reached through MMM_DATA_DIR.
SAMPLE_A_DIR = default_data_dir()
# The default from v0.12: business F, hb, PyMC-Marketing and (from v0.12.2)
# Meridian fitted on one data file. Business C (four engines on messier
# data) stays packaged as a named example, beside it.
DEFAULT_DATA_DIR = SAMPLE_A_DIR / "business_f"
BUSINESS_C_DIR = SAMPLE_A_DIR / "business_c"


def sample_run() -> Path:
    """The default sample's run file, which its workspace.json names."""
    workspace = json.loads((DEFAULT_DATA_DIR / "workspace.json").read_text(encoding="utf-8"))
    return DEFAULT_DATA_DIR / workspace["report_run"]


def is_packaged_samples(folder: str | Path) -> bool:
    """True for a folder inside the installed package's samples, which
    nothing may write to."""
    try:
        Path(folder).resolve().relative_to(PACKAGED_SAMPLES)
        return True
    except ValueError:
        return False


class Listed(dict):
    """{model name: folder}, and what lists them, for a message that says
    where to take one out. ``configs``: the folder ``rapid-mmm init`` writes
    the fit configs in, beside its models.json."""

    def __init__(self, folders: Mapping[str, Path], where: str, configs: Path | None = None):
        super().__init__(folders)
        self.where, self.configs = where, configs


SETTING = "the models setting (MMM_MODELS, or the dashboard's --models)"


def read_models_json(path: str | Path) -> dict[str, Path]:
    path = Path(path)
    mapping = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(mapping, dict) or not mapping:
        raise UserValueError(
            what=f"{path} doesn't list any models.",
            why=f"{path.name} must map model name to export folder, e.g. "
                '{"meridian": "meridian_sample"}.',
            next_step=("write one \"name\": \"folder\" pair per model, with each folder relative to "
                       f"{path.name}; the first model listed is the default."))
    return Listed({str(name): path.parent / folder for name, folder in mapping.items()}, path.name,
                  path.parent / "configs")


def parse_models_spec(spec: str) -> dict[str, Path]:
    """``MMM_MODELS``: a models.json path, or ``name=folder,name=folder``."""
    spec = spec.strip()
    if Path(spec).is_file():
        return read_models_json(spec)
    pairs = [p.strip() for p in spec.split(",") if p.strip()]
    out: dict[str, Path] = {}
    for p in pairs:
        name, sep, folder = p.partition("=")
        if not sep or not name.strip() or not folder.strip():
            raise UserValueError(
                what=f"the models setting can't be read: {p!r} isn't a name=folder pair.",
                why=("the models setting (MMM_MODELS, or the dashboard's --models) must be a path to "
                     "an existing models.json, an existing folder, or name=folder pairs separated by commas."),
                next_step=("check the path exists, or write the models as pairs, e.g. "
                           "meridian=meridian_sample,pymc=pymc_sample."))
        if name.strip() in out:
            raise UserValueError(
                what=f"the models setting names model {name.strip()!r} twice.",
                why="each model name must be unique, since tools pick a model by its name.",
                next_step=f"rename or remove one of the two {name.strip()!r} entries.")
        out[name.strip()] = Path(folder.strip())
    if not out:
        raise UserValueError(
            what="the models setting is empty.",
            why="it must name at least one model folder.",
            next_step=("give a models.json path or name=folder pairs, or unset MMM_MODELS to use "
                       "MMM_DATA_DIR or the bundled sample models."))
    return Listed(out, SETTING)


def model_folders(env: Mapping[str, str] | None = None) -> dict[str, Path]:
    env = os.environ if env is None else env
    if env.get("MMM_MODELS"):
        return parse_models_spec(env["MMM_MODELS"])
    folder = Path(env.get("MMM_DATA_DIR") or DEFAULT_DATA_DIR)
    if (folder / "model_info.json").exists():
        return {_single_name(folder): folder}
    if (folder / "models.json").exists():
        return read_models_json(folder / "models.json")
    where = ("the model folder" if env.get("MMM_DATA_DIR")
             else "the bundled sample models folder")
    must = ("a model folder must hold model_info.json (one model: the folder a fit or export "
            "command wrote) or models.json (several models: a file listing such folders).")
    if not folder.is_dir():
        raise UserFileNotFoundError(
            what=f"{where}, {folder}, doesn't exist.",
            why=f"the models are read from there, and {must}",
            next_step=("check the folder's spelling, or point the model folder (MMM_DATA_DIR, or the "
                       "dashboard's --models) at a folder a fit or export command wrote."))
    raise UserFileNotFoundError(
        what=(f"{where}, {folder}, has neither model_info.json (one model) nor models.json "
              "(several models)."),
        why=must,
        next_step=("point the model folder at a folder a fit or export command wrote, or add a "
                   'models.json there, e.g. {"meridian": "meridian_sample"}.'))


def workspace_dir(env: Mapping[str, str] | None = None) -> Path:
    """The folder that holds the models' shared records: ``experiments/``
    (the registry), ``runs/`` (run history) and an optional
    ``workspace.json`` (geo data for experiment design).

    It is the folder of the ``models.json`` in use; for a single export
    folder, or inline ``name=folder`` pairs, the export folder's parent
    (where the exporters write run history by default).
    """
    env = os.environ if env is None else env
    spec = (env.get("MMM_MODELS") or "").strip()
    if spec:
        if Path(spec).is_file():
            return Path(spec).resolve().parent
        first = next(iter(parse_models_spec(spec).values()))
        return Path(first).resolve().parent
    folder = Path(env.get("MMM_DATA_DIR") or DEFAULT_DATA_DIR)
    if (folder / "model_info.json").exists() and not (folder / "models.json").exists():
        return folder.resolve().parent
    return folder.resolve()


def _single_name(folder: Path) -> str:
    info = json.loads((folder / "model_info.json").read_text(encoding="utf-8"))
    return str(info.get("model_name") or folder.name)


def _is_mmm(folder: Path) -> bool:
    try:
        return folder_kind(folder) == "mmm"
    except (OSError, ValueError):
        return False


def fitted(folders: Mapping[str, Path]) -> list[str]:
    """The models listed that have a fit, also one that can't be read: loading them says why."""
    def has_a_fit(folder: Path) -> bool:
        try:
            return folder_kind(folder) == "mmm"
        except FileNotFoundError:
            return False
        except (OSError, ValueError):
            return True

    return [name for name, folder in folders.items() if has_a_fit(folder)]


def unfitted(folders: Mapping[str, Path]) -> dict[str, str]:
    """The models listed that are still to be fitted, each with its fit
    command: ``configs/`` beside the models.json has a config of that name,
    and the model's folder has no export."""
    configs = getattr(folders, "configs", None)
    if configs is None:
        return {}
    config = {name: Path(configs) / f"{name}.json" for name in folders}
    waiting = [name for name, folder in folders.items()
               if config[name].is_file() and not (Path(folder) / "model_info.json").is_file()]
    if not waiting:
        return {}
    from .cli.init import fit_line, outcome_kept
    outcome = outcome_kept(Path(configs))
    return {name: fit_line(name, config[name].resolve(), Path(folders[name]).resolve(), outcome)
            for name in waiting}


def left_out(waiting: Mapping[str, str]) -> list[str]:
    """What a command that read the fitted models says of the others."""
    from .cli.init import CANT_RUN
    cant = engines_this_python_cant_run() if waiting else {}
    return [f"{name}, not fitted yet. To fit it: {command}{CANT_RUN if name in cant else ''}"
            for name, command in waiting.items()]


class ModelSet:
    """Named model exports; the first MMM is the default.

    Folders whose model_info.json says ``"kind": "benchmark"`` or
    ``"kind": "mta"`` are evidence, not MMMs: they are listed, but channel
    tools, agreement verdicts, ranking and the optimiser never use them.
    ``unfitted``: the models listed that had no fit when these were loaded,
    each with its fit command.
    """

    def __init__(self, models: dict[str, MMMResults], evidence: dict | None = None,
                 unfitted: Mapping[str, str] | None = None):
        if not models:
            raise UserValueError(
                what="no MMMs loaded: every folder listed is a benchmark or MTA folder.",
                why="benchmark and MTA folders are evidence, not models; the tools need at least one MMM.",
                next_step=("add an MMM's export folder (one a fit or export command wrote) to the "
                           "models setting or models.json, listed first to make it the default."))
        self.models = dict(models)
        self.evidence = dict(evidence or {})
        self.unfitted = dict(unfitted or {})

    @classmethod
    def load(cls, folders: dict[str, Path]) -> "ModelSet":
        models, evidence = {}, {}
        waiting = unfitted(folders)
        for name, folder in folders.items():
            if name in waiting:
                continue
            try:
                kind = folder_kind(folder)
                if kind == "mmm":
                    models[name] = MMMResults.load(folder)
                else:
                    evidence[name] = (Benchmark if kind == "benchmark"
                                      else MTAEvidence).load(folder)
            except RepeatedChannel as e:
                where = getattr(folders, "where", None)
                if not where or not any(_is_mmm(f) for n, f in folders.items() if n != name):
                    raise
                raise RepeatedChannel(what=e.what, why=e.why, next_step=(
                    f"{e.next_step} To load the other models meanwhile, take {name} out of {where}.")) from None
            except FileNotFoundError as e:
                if isinstance(e, UserFacingError):
                    raise UserFileNotFoundError(what=f"model {name!r}: {e.what}", why=e.why,
                                                next_step=e.next_step) from None
                if not Path(folder).is_dir():
                    what = f"model {name!r}: its folder {folder} doesn't exist."
                else:
                    missing = Path(e.filename).name if e.filename else str(e)
                    what = f"model {name!r}: {folder} has no {missing}."
                raise UserFileNotFoundError(
                    what=what,
                    why=("each model listed must be a folder a fit or export command wrote, with "
                         "its model_info.json; folders in models.json are relative to that file."),
                    next_step=(f"fix the folder given for {name!r}, re-export the model there, or "
                               "remove it from the list.")) from None
        if waiting and not models:
            cant = engines_this_python_cant_run()
            first = next((name for name in waiting if name not in cant), next(iter(waiting)))
            raise UserFileNotFoundError(
                what=f"none of the models listed in {folders.where} is fitted yet: {', '.join(waiting)}.",
                why="a fit writes each model's results to its folder, and these have a config but no results.",
                next_step=f"fit at least one of them. For {first}: {waiting[first]}")
        return cls(models, evidence, waiting)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "ModelSet":
        return cls.load(model_folders(env))

    @property
    def names(self) -> list[str]:
        return list(self.models)

    @property
    def default(self) -> str:
        return self.names[0]

    @property
    def benchmarks(self) -> dict[str, Benchmark]:
        return {n: e for n, e in self.evidence.items() if e.kind == "benchmark"}

    @property
    def mta(self) -> dict[str, MTAEvidence]:
        return {n: e for n, e in self.evidence.items() if e.kind == "mta"}

    def get(self, name: str | None = None) -> MMMResults:
        if name is None:
            return self.models[self.default]
        if name in self.evidence:
            e = self.evidence[name]
            what = ("a no-media forecast benchmark" if e.kind == "benchmark"
                    else "multi-touch attribution evidence")
            tool = ("get_model_health or compare_models" if e.kind == "benchmark"
                    else "get_mta_crosscheck")
            raise UserValueError(
                what=f"{name!r} is {what}, not an MMM, so it has no channel results.",
                why="benchmark and MTA folders are evidence that MMMs are checked against.",
                next_step=(f"see {tool} for {name!r}, or ask again with one of the MMMs: "
                           f"{', '.join(self.names)}."))
        if name in self.unfitted:
            raise UserValueError(
                what=f"{name!r} isn't fitted yet, so it has no results.",
                why="it has a config, and its folder had no results when the models were loaded.",
                next_step=(f"ask again with one of the models loaded ({', '.join(self.names)}), or fit it, then "
                           f"restart any app connected to rapid-mmm. To fit it: {self.unfitted[name]}"))
        try:
            return self.models[name]
        except KeyError:
            raise UserKeyError(
                what=f"Unknown model {name!r}. Loaded models: {', '.join(self.names)}.",
                why="a model is named as it is in the models setting or models.json.",
                next_step="ask again with one of those model names, or leave the model out for the default.") from None

    def model_health(self, name: str | None = None) -> dict:
        """The model's health, plus "what media adds" against each benchmark.

        An MMM that doesn't beat the no-media forecast gets a warning, and a
        "Healthy" verdict drops to "Usable with caution".
        """
        r = self.get(name)
        return health_with_benchmarks(name or self.default, r, self.benchmarks)

    def describe(self) -> list[dict]:
        out = []
        for i, (name, r) in enumerate(self.models.items()):
            row = {
                "model": name,
                "kind": "mmm",
                "default": i == 0,
                "model_name": r.model_name,
                "engine": r.engine or None,
                "outcome": r.outcome,
                "currency": r.currency,
                "period": r.period,
                "channels": r.list_channels(),
                "health_verdict": self.model_health(name)["verdict"],
                "posterior_draws": 0 if r.model_selection else r.n_draws,
                "uncertainty_kind": r.uncertainty_kind,
            }
            if r.model_selection:
                row["pareto_models"] = r.n_draws
            if r.calibration_recorded:
                row["calibrated_channels"] = sorted(r.calibration)
            if r.geos:
                row["geos"] = r.list_geos()
            if r.creatives:
                row["creatives"] = len(r.creatives)
            if r.interactions:
                row["synergies"] = [{"channels": [i.channel_a, i.channel_b],
                                     "source": i.source} for i in r.interactions]
            out.append(row)
        for name, e in self.evidence.items():
            out.append({"model": name, "default": False, **e.describe()})
        return out
