"""Loading several models, and staying compatible with one."""

import asyncio
import json
import shutil
from pathlib import Path

import pytest

from meridian_mcp.models import ModelSet, model_folders, parse_models_spec

DATA = Path(__file__).resolve().parent.parent / "data"
MERIDIAN = DATA / "meridian_sample"
PYMC = DATA / "pymc_sample"


def test_bundled_samples_load_in_order():
    ms = ModelSet.from_env({})
    assert ms.names == ["meridian", "pymc"]
    assert ms.default == "meridian"
    assert ms.get().model_name == "sample-meridian-mmm"
    assert ms.get("pymc").model_name == "sample-pymc-mmm"


def test_single_export_folder_still_works():
    """MMM_DATA_DIR pointing at one export, as before v0.4."""
    ms = ModelSet.from_env({"MMM_DATA_DIR": str(MERIDIAN)})
    assert ms.names == ["sample-meridian-mmm"]
    assert ms.get().channel_roi("search")["roi"] == 3.5


def test_data_dir_with_models_json(tmp_path):
    shutil.copytree(MERIDIAN, tmp_path / "a")
    shutil.copytree(PYMC, tmp_path / "b")
    (tmp_path / "models.json").write_text('{"second": "b", "first": "a"}', encoding="utf-8")
    ms = ModelSet.from_env({"MMM_DATA_DIR": str(tmp_path)})
    assert ms.names == ["second", "first"]  # file order, not alphabetical
    assert ms.get().model_name == "sample-pymc-mmm"


def test_mmm_models_inline_and_path(tmp_path):
    inline = f"m={MERIDIAN}, p={PYMC}"
    assert list(parse_models_spec(inline)) == ["m", "p"]
    f = tmp_path / "models.json"
    f.write_text(json.dumps({"x": str(PYMC)}), encoding="utf-8")
    assert ModelSet.from_env({"MMM_MODELS": str(f)}).names == ["x"]
    # MMM_MODELS wins over MMM_DATA_DIR.
    assert list(model_folders({"MMM_MODELS": inline, "MMM_DATA_DIR": str(MERIDIAN)})) == ["m", "p"]


@pytest.mark.parametrize("bad", ["", "justaname", "a=", "=folder", "a=x,a=y"])
def test_bad_mmm_models(bad):
    with pytest.raises(ValueError):
        parse_models_spec(bad)


def test_unknown_model_and_missing_folder(tmp_path):
    ms = ModelSet.from_env({})
    with pytest.raises(KeyError, match="Loaded models: meridian, pymc"):
        ms.get("robyn")
    with pytest.raises(FileNotFoundError, match="model 'gone'"):
        ModelSet.from_env({"MMM_MODELS": f"gone={tmp_path / 'nope'}"})
    with pytest.raises(FileNotFoundError, match="neither"):
        ModelSet.from_env({"MMM_DATA_DIR": str(tmp_path)})


def test_describe():
    rows = ModelSet.from_env({}).describe()
    assert [r["default"] for r in rows] == [True, False]
    assert rows[1]["health_verdict"] == "Healthy"
    assert rows[0]["calibrated_channels"] == ["search"]


# ------------------------------------------------------------------ server

def test_tools_default_to_first_model_and_accept_model():
    from meridian_mcp import server

    roi = server.get_channel_roi("search")
    assert roi["model"] == "meridian" and roi["roi"] == 3.5
    assert server.get_channel_roi("tv", model="pymc")["roi"] == 2.8
    assert server.optimize_budget(max_change_pct=0.3, model="pymc")["model"] == "pymc"
    assert [m["model"] for m in server.list_models()] == ["meridian", "pymc"]
    with pytest.raises(KeyError):
        server.get_model_health(model="robyn")


def test_single_model_answers_have_no_model_field(monkeypatch):
    from meridian_mcp import server

    monkeypatch.setenv("MMM_DATA_DIR", str(MERIDIAN))
    monkeypatch.delenv("MMM_MODELS", raising=False)
    server.get_models.cache_clear()
    try:
        roi = server.get_channel_roi("search")
        assert "model" not in roi and roi["roi"] == 3.5
        with pytest.raises(ValueError, match="at least two models"):
            server.compare_models()
    finally:
        server.get_models.cache_clear()


def test_tool_schemas_make_model_optional():
    from meridian_mcp import server

    for tool in asyncio.run(server.mcp.list_tools()):
        props = tool.input_schema.get("properties", {})
        if "model" in props:
            assert "model" not in tool.input_schema.get("required", []), tool.name
