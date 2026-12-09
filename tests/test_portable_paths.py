"""Saved models and committed data must work on any machine: no absolute
local paths (CI runs in another folder, on another OS)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HB_MODEL = ROOT / "data" / "business_c" / "hb_before" / "hb_model"

# Windows user folders (raw or JSON-escaped, either slash), macOS and Linux homes.
LOCAL_PATH = re.compile(r"[A-Za-z]:(\\\\|\\|/)Users(\\\\|\\|/)|/Users/|/home/", re.IGNORECASE)


def _copy_business_c_hb(tmp_path: Path) -> Path:
    """The parts of business C an hb load reads, copied under a temp folder
    in the same layout: data/business_c/{weekly.csv, configs/, hb_before/hb_model/}."""
    bc = tmp_path / "elsewhere" / "data" / "business_c"
    (bc / "configs").mkdir(parents=True)
    shutil.copy(ROOT / "data" / "business_c" / "weekly.csv", bc / "weekly.csv")
    model = bc / "hb_before" / "hb_model"
    shutil.copytree(HB_MODEL, model)
    return model


def test_saved_hb_model_loads_from_a_copy_in_another_folder(tmp_path):
    pytest.importorskip("numpy")
    from rapid_mmm.hb_export import load_saved

    model = _copy_business_c_hb(tmp_path)
    data, post, meta, spec = load_saved(model)
    assert Path(spec["csv_path"]).resolve() == (model.parents[1] / "weekly.csv").resolve()
    assert data["y"].shape[0] == len(data["geos"]) and post["alpha"].shape[0] > 0


def test_an_old_save_with_another_machines_absolute_path_falls_back(tmp_path):
    pytest.importorskip("numpy")
    from rapid_mmm.hb_export import load_saved

    model = _copy_business_c_hb(tmp_path)
    meta_path = model / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["base_dir"] = r"Q:\Nobody\old-checkout\data\business_c\configs"
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    _, _, meta2, spec = load_saved(model)
    assert Path(meta2["base_dir"]).resolve() == (model.parents[1] / "configs").resolve()
    assert Path(spec["csv_path"]).resolve() == (model.parents[1] / "weekly.csv").resolve()


def test_new_hb_saves_store_base_dir_relative_to_the_model_folder(tmp_path):
    from rapid_mmm.hb_export import relative_base_dir, resolve_base_dir

    model = tmp_path / "data" / "x" / "fit" / "hb_model"
    configs = tmp_path / "data" / "x" / "configs"
    configs.mkdir(parents=True)
    saved = relative_base_dir(configs, model)
    assert saved == "../../configs"
    assert resolve_base_dir(saved, model) == configs.resolve()


def test_robyn_saves_lose_local_paths(tmp_path):
    from rapid_mmm.robyn_export import scrub_local_paths

    (tmp_path / "job.json").write_text(json.dumps(
        {"model_dir": "out/robyn_model", "python": r"C:\Users\someone\.venv\Scripts\python.exe"}),
        encoding="utf-8")
    (tmp_path / "RobynModel-1_2_3.json").write_text(json.dumps(
        {"ModelsCollect": {"seed": [0], "plot_folder": ["C:/Users/someone/repo/Robyn_2026_init/"]},
         "ExportedModel": {"select_model": ["1_2_3"]}}), encoding="utf-8")
    scrub_local_paths(tmp_path)
    job = json.loads((tmp_path / "job.json").read_text(encoding="utf-8"))
    model = json.loads((tmp_path / "RobynModel-1_2_3.json").read_text(encoding="utf-8"))
    assert job == {"model_dir": "out/robyn_model", "python": ""}
    assert model["ModelsCollect"]["plot_folder"] == ["Robyn_2026_init/"]
    assert model["ExportedModel"] == {"select_model": ["1_2_3"]}


def _committed_data_files() -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files", "-z", "data"], cwd=ROOT, capture_output=True,
                             check=True).stdout.decode("utf-8")
        return [ROOT / p for p in out.split("\0") if p]
    except (OSError, subprocess.CalledProcessError):  # no git: scan the folder
        return [p for p in (ROOT / "data").rglob("*") if p.is_file()]


def test_committed_data_has_no_absolute_local_paths():
    hits = []
    for path in _committed_data_files():
        raw = path.read_bytes() if path.exists() else b""
        if b"\0" in raw[:8192]:  # binary (npz, binpb): not text
            continue
        for n, line in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
            if LOCAL_PATH.search(line):
                hits.append(f"{path.relative_to(ROOT).as_posix()}:{n}")
    assert not hits, "absolute local paths in committed data:\n" + "\n".join(hits[:20])
