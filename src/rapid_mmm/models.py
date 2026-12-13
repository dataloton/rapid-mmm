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
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path

from .evidence import Benchmark, MTAEvidence, folder_kind, health_with_benchmarks
from .results import MMMResults

PACKAGED_SAMPLES = Path(__file__).resolve().parent / "sample_data"


def default_data_dir(package_dir: Path | None = None) -> Path:
    """The samples a wheel ships (``sample_data``, written only by the
    build: pyproject's force-include), else the checkout's ``data/``. Under
    a wheel, ``parents[2] / "data"`` is ``site-packages/../data``, which
    doesn't exist, so the server found no models with no configuration."""
    here = Path(package_dir) if package_dir else Path(__file__).resolve().parent
    packaged = here / "sample_data"
    return packaged if packaged.is_dir() else here.parent.parent / "data"


DEFAULT_DATA_DIR = default_data_dir()


def is_packaged_samples(folder: str | Path) -> bool:
    """True for a folder inside the installed package's samples, which
    nothing may write to."""
    try:
        Path(folder).resolve().relative_to(PACKAGED_SAMPLES)
        return True
    except ValueError:
        return False


def read_models_json(path: str | Path) -> dict[str, Path]:
    path = Path(path)
    mapping = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError(f"{path} must map model name to export folder, e.g. "
                         '{"meridian": "meridian_sample"}')
    return {str(name): path.parent / folder for name, folder in mapping.items()}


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
            raise ValueError(
                f"MMM_MODELS must be a path to models.json or name=folder pairs "
                f"separated by commas; can't read {p!r}")
        if name.strip() in out:
            raise ValueError(f"MMM_MODELS names model {name.strip()!r} twice")
        out[name.strip()] = Path(folder.strip())
    if not out:
        raise ValueError("MMM_MODELS is empty")
    return out


def model_folders(env: Mapping[str, str] | None = None) -> dict[str, Path]:
    env = os.environ if env is None else env
    if env.get("MMM_MODELS"):
        return parse_models_spec(env["MMM_MODELS"])
    folder = Path(env.get("MMM_DATA_DIR") or DEFAULT_DATA_DIR)
    if (folder / "model_info.json").exists():
        return {_single_name(folder): folder}
    if (folder / "models.json").exists():
        return read_models_json(folder / "models.json")
    raise FileNotFoundError(
        f"{folder} has neither model_info.json (one model) nor models.json "
        "(several models)")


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


class ModelSet:
    """Named model exports; the first MMM is the default.

    Folders whose model_info.json says ``"kind": "benchmark"`` or
    ``"kind": "mta"`` are evidence, not MMMs: they are listed, but channel
    tools, agreement verdicts, ranking and the optimiser never use them.
    """

    def __init__(self, models: dict[str, MMMResults], evidence: dict | None = None):
        if not models:
            raise ValueError("no MMMs loaded (benchmark and MTA folders are evidence, "
                             "not models)")
        self.models = dict(models)
        self.evidence = dict(evidence or {})

    @classmethod
    def load(cls, folders: dict[str, Path]) -> "ModelSet":
        models, evidence = {}, {}
        for name, folder in folders.items():
            try:
                kind = folder_kind(folder)
                if kind == "mmm":
                    models[name] = MMMResults.load(folder)
                else:
                    evidence[name] = (Benchmark if kind == "benchmark"
                                      else MTAEvidence).load(folder)
            except FileNotFoundError as e:
                raise FileNotFoundError(f"model {name!r}: {e}") from None
        return cls(models, evidence)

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
            raise ValueError(f"{name!r} is {what}, not an MMM, so it has no channel "
                             f"results; see {tool}. MMMs: {', '.join(self.names)}")
        try:
            return self.models[name]
        except KeyError:
            raise KeyError(f"Unknown model {name!r}. Loaded models: "
                           f"{', '.join(self.names)}") from None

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
