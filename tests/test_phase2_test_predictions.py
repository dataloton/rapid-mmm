"""The committed phase 2 baseline (data/business_e/phase2/baseline_predictions.json)
is held to scripts/phase2_test_predictions.py:

- it records no absolute local path and nothing that names or locates the
  saved models; every recorded path is a committed file or folder of the
  repository;
- rebuilt by the script from its own stored prediction draws and hand
  checks, it is unchanged (floats to rel 1e-9);
- each engine's hand check (one draw from the model's full mean) agrees
  with the shared prediction function;
- where the saved models are present (git-ignored, beside the exports in
  data/business_e/), the predictions recomputed from them equal the stored
  draws; elsewhere (CI, fresh clones) that test skips with the reason.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "data" / "business_e" / "phase2" / "baseline_predictions.json"
SAVED = {"hb": ROOT / "data" / "business_e" / "hb_fit" / "hb_model",
         "pymc": ROOT / "data" / "business_e" / "pymc_fit" / "pymc_model.nc"}
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import phase2_test_predictions as p2  # noqa: E402
from test_portable_paths import LOCAL_PATH  # noqa: E402  (the committed-data scan's rule)

SAVED_MODEL_MARKERS = ("hb_model", "pymc_model", ".npz", ".nc", "posterior", "flagship")
PATH_KEYS = ("path", "roi_path", "source", "export", "predicted_from")


def _doc(path: Path = BASELINE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _strings(x, key=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _strings(v, k)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v, key)
    elif isinstance(x, str):
        yield key, x


def _absolute(s: str) -> bool:
    return bool(PureWindowsPath(s).drive or PureWindowsPath(s).is_absolute()
                or PurePosixPath(s).is_absolute() or LOCAL_PATH.search(s))


def _close(a, b, where=""):
    if isinstance(a, dict):
        assert isinstance(b, dict) and sorted(a) == sorted(b), where
        for k in a:
            _close(a[k], b[k], f"{where}.{k}")
    elif isinstance(a, list):
        assert isinstance(b, list) and len(a) == len(b), where
        for i, (u, v) in enumerate(zip(a, b)):
            _close(u, v, f"{where}[{i}]")
    elif isinstance(a, float):
        assert b == pytest.approx(a, rel=1e-9, abs=1e-9), where
    else:
        assert a == b, where


def path_problems(doc: dict, tracked: set[str]) -> list[str]:
    """Every string that is an absolute path, names the saved models, or
    sits under a path key without being a committed file or folder."""
    folders = {Path(t).parent.as_posix() for t in tracked}
    out = []
    for key, s in _strings(doc):
        if _absolute(s):
            out.append(f"{key}: absolute path")
        if any(m in s.lower() for m in SAVED_MODEL_MARKERS):
            out.append(f"{key}: names the saved models")
        if key in PATH_KEYS and s not in tracked and s not in folders:
            out.append(f"{key}: not a committed file or folder")
    return out


def _tracked() -> set[str]:
    return set(subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.split())


def test_the_baseline_records_no_local_or_saved_model_path():
    assert path_problems(_doc(), _tracked()) == []


def test_the_path_check_catches_a_local_or_saved_model_path():
    tracked = _tracked()
    for bad in ("C:" + "/x/hb_fit", "/" + "srv/fits/e", "data/business_e/hb_fit/hb_model",
                "data/business_e/pymc_fit/pymc_model.nc", "data/business_e/nowhere.json"):
        doc = _doc()
        doc["engines"]["hb"]["roi"]["export"] = bad
        assert path_problems(doc, tracked), bad


def test_the_baseline_is_what_the_script_builds_from_its_draws():
    doc = _doc()
    preds = {e: v["prediction_draws"] for e, v in doc["engines"].items()}
    hand = {e: v["hand_check"] for e, v in doc["engines"].items()}
    _close(doc, p2.build(doc["arm"], preds, hand))


def test_each_hand_check_agrees_with_the_shared_function():
    doc = _doc()
    assert sorted(doc["engines"]) == ["hb", "pymc"]
    for eng, e in doc["engines"].items():
        h = e["hand_check"]
        assert h["shared"] == e["prediction_draws"][h["draw"]], eng
        assert abs(h["shared"] - h["full_mean"]) <= 1e-9 * abs(h["full_mean"]), eng
        assert h["rel_diff"] <= 1e-9, eng


def _watch_truth_reads(monkeypatch) -> list[str]:
    """Record every file opened whose name contains "truth"."""
    import builtins
    import io

    seen: list[str] = []
    real_open, real_io_open = builtins.open, io.open
    real_text, real_bytes = Path.read_text, Path.read_bytes

    def note(p):
        if "truth" in Path(str(p)).name:
            seen.append(str(p))

    monkeypatch.setattr(builtins, "open", lambda f, *a, **k: (note(f), real_open(f, *a, **k))[1])
    monkeypatch.setattr(io, "open", lambda f, *a, **k: (note(f), real_io_open(f, *a, **k))[1])
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (note(self),
                                                                  real_text(self, *a, **k))[1])
    monkeypatch.setattr(Path, "read_bytes", lambda self: (note(self), real_bytes(self))[1])
    return seen


def test_the_truth_watch_sees_a_truth_read(monkeypatch):
    seen = _watch_truth_reads(monkeypatch)
    p2.load_json(p2.TEST_TRUTH)
    assert seen


@pytest.mark.parametrize("engine", ["hb", "pymc"])
def test_the_predictions_recompute_from_the_saved_models(engine, monkeypatch):
    """...and computing them opens no truth file (truth is read only in
    build, the final comparison step)."""
    if not SAVED[engine].exists():
        pytest.skip(f"the saved {engine} fit for business E is git-ignored and not in this "
                    "checkout")
    np = pytest.importorskip("numpy")
    pytest.importorskip("pymc")
    seen = _watch_truth_reads(monkeypatch)
    test = p2.record_test(p2.load_json(p2.RECORD))
    if engine == "hb":
        draws, data, post = p2.hb_prediction(SAVED[engine], test)
        p2.hb_hand_check(data, post, test, 0)
    else:
        draws, mmm = p2.pymc_prediction(SAVED[engine], test)
        p2.pymc_hand_check(mmm, test, 0)
    assert seen == []
    monkeypatch.undo()
    stored = _doc()["engines"][engine]["prediction_draws"]
    np.testing.assert_allclose(np.asarray(draws), np.asarray(stored), rtol=1e-9)
