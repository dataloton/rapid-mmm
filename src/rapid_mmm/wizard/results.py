"""The wizard's last screen: the models fitted so far, the commands for the
rest, how to ask an AI app about them, and the two dashboards it opens.

Each answer is a command's own: ``init`` says which engines wait for a fit and
how to run it, ``connect`` how an app is connected, and ``dashboard`` writes
the pages.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from .. import models, outcomes, robyn_export
from ..cli import connect, doctor, init
from ..errors import UserFacingError, explain


def made_from(out: Path) -> tuple:
    """The list of models and their fits, each file with its date and size:
    once one has changed, they are read again and so is the dashboard."""
    listed = out / "models.json"
    try:
        folders = models.read_models_json(listed).values()
    except (OSError, ValueError):
        folders = []                      # `fitted` says what is wrong with it
    files = [listed, *(Path(folder) / "model_info.json" for folder in folders)]
    return tuple((str(file), file.stat().st_mtime_ns, file.stat().st_size) for file in files if file.is_file())


def fitted(out: Path) -> tuple[list[str], UserFacingError | None]:
    """The models with a fit, by name, or what keeps them from loading."""
    try:
        listed = models.read_models_json(out / "models.json")
        return models.ModelSet.load(listed).names if models.fitted(listed) else [], None
    except Exception as exc:
        return [], explain(exc, "rapid-mmm wizard")


def for_page(out: Path, outcome: str, names: list[str], ready: dict[str, str | None] | None) -> dict:
    """What the page shows besides the dashboards. ``outcome``: what the fit
    commands give as ``--outcome``. ``names``: the models fitted. ``ready``:
    the engines the system check found ready, each with the environment of its
    own that it is in, or None while that isn't known."""
    configs = out / "configs"
    waiting = init.to_fit(out)
    settings = {engine: outcomes.json_or_none(configs / f"{engine}.json") or {} for engine in init.ENGINES}

    def fit(engine: str) -> dict:
        env = Path.cwd() / ready[engine] if ready[engine] else None
        wrong, right = [], ""
        if engine == "robyn":
            wrong, right = robyn_export.names_to_change(robyn_export.columns_read(settings[engine]))
        # A fit that would stop at a name isn't offered (dashboard.js shows the names instead).
        return {"command": None if wrong else init.fit_line(engine, configs / f"{engine}.json", out / engine, outcome, env),
                "wrong_names": wrong, "for_example": right}

    def place(name: str) -> int:
        return doctor.SUMMARY_ORDER.index(name) if name in doctor.SUMMARY_ORDER else len(doctor.SUMMARY_ORDER)

    return {
        "models": [doctor.SHORT_NAMES.get(name, name) for name in sorted(names, key=place)],
        "ready": None if ready is None else len(ready),
        "to_fit": len(waiting),
        "fits": None if ready is None else [fit(name) for name in doctor.SUMMARY_ORDER if name in waiting and name in ready],
        "configs": str(configs),
        "holds_back": any(config.get("holdout") for config in settings.values()),
        "connect": {app: {"name": name, "command": connect.command(app, out if names else None)}
                    for app, name in connect.APPS.items()},
    }


def build(out: Path | None) -> tuple[bytes, list[str]]:
    """The dashboard of the models in this folder, or of the example
    business, and what the command would say about it in the terminal. It is
    one file with every language in it."""
    from .. import dashboard

    told: list[str] = []
    with tempfile.TemporaryDirectory(prefix="rapid-mmm-") as folder:
        page = (dashboard.build(str(out), folder, told=told) if out else
                dashboard.build(None, folder, run=models.sample_run(), told=told))
        return page.read_bytes(), told
