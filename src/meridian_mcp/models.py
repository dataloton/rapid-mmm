"""Load one or several model exports for the server.

Where models come from, first match wins:

1. ``MMM_MODELS``: a path to a ``models.json`` file, or inline
   ``name=folder,name=folder``.
2. ``MMM_DATA_DIR``: a folder holding one export (``model_info.json``), or a
   folder with a ``models.json`` listing several.
3. The bundled sample models in ``data/``.

``models.json`` maps model name to export folder, relative to the file:

    {"meridian": "meridian_sample", "pymc": "pymc_sample"}

Order matters: the first model is the default for every tool, so a setup
with one model behaves exactly as before.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path

from .results import MMMResults

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"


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


def _single_name(folder: Path) -> str:
    info = json.loads((folder / "model_info.json").read_text(encoding="utf-8"))
    return str(info.get("model_name") or folder.name)


class ModelSet:
    """Named model exports; the first is the default."""

    def __init__(self, models: dict[str, MMMResults]):
        if not models:
            raise ValueError("no models loaded")
        self.models = dict(models)

    @classmethod
    def load(cls, folders: dict[str, Path]) -> "ModelSet":
        models = {}
        for name, folder in folders.items():
            try:
                models[name] = MMMResults.load(folder)
            except FileNotFoundError as e:
                raise FileNotFoundError(f"model {name!r}: {e}") from None
        return cls(models)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "ModelSet":
        return cls.load(model_folders(env))

    @property
    def names(self) -> list[str]:
        return list(self.models)

    @property
    def default(self) -> str:
        return self.names[0]

    def get(self, name: str | None = None) -> MMMResults:
        if name is None:
            return self.models[self.default]
        try:
            return self.models[name]
        except KeyError:
            raise KeyError(f"Unknown model {name!r}. Loaded models: "
                           f"{', '.join(self.names)}") from None

    def describe(self) -> list[dict]:
        out = []
        for i, (name, r) in enumerate(self.models.items()):
            row = {
                "model": name,
                "default": i == 0,
                "model_name": r.model_name,
                "engine": r.engine or None,
                "outcome": r.outcome,
                "currency": r.currency,
                "period": r.period,
                "channels": r.list_channels(),
                "health_verdict": r.model_health()["verdict"],
                "posterior_draws": 0 if r.model_selection else r.n_draws,
                "uncertainty_kind": r.uncertainty_kind,
            }
            if r.model_selection:
                row["pareto_models"] = r.n_draws
            if r.calibration_recorded:
                row["calibrated_channels"] = sorted(r.calibration)
            out.append(row)
        return out
