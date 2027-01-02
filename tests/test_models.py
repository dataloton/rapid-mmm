"""Loading several models, and staying compatible with one."""

import asyncio
import json
import shutil
from pathlib import Path

import pytest

from rapid_mmm.models import ModelSet, model_folders, parse_models_spec

DATA = Path(__file__).resolve().parent.parent / "data"
MERIDIAN = DATA / "meridian_sample"
PYMC = DATA / "pymc_sample"


def test_bundled_samples_load_in_order():
    # Sample A (v0.12: no longer the default; test_default_sample covers C).
    ms = ModelSet.from_env({"MMM_DATA_DIR": str(DATA)})
    assert ms.names == ["meridian", "pymc", "robyn"]
    assert ms.default == "meridian"
    assert ms.get().model_name == "sample-meridian-mmm"
    assert ms.get("pymc").model_name == "sample-pymc-mmm"
    assert ms.get("robyn").model_name == "sample-robyn-mmm"
    assert ms.get("robyn").uncertainty_kind == "model_selection"


def test_the_default_samples_run_file_is_there():
    from rapid_mmm.dashboard import load_run
    from rapid_mmm.models import DEFAULT_DATA_DIR, sample_run
    assert sample_run().parent == DEFAULT_DATA_DIR and load_run(sample_run())


def test_single_export_folder_still_works():
    """MMM_DATA_DIR pointing at one export, as before v0.4."""
    ms = ModelSet.from_env({"MMM_DATA_DIR": str(MERIDIAN)})
    assert ms.names == ["sample-meridian-mmm"]
    assert ms.get().channel_roi("search")["roi"] == pytest.approx(3.8)  # switch-off ROI since v0.9: own 3.5 + supplied tv x search synergy 30,000 / 100,000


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
    with pytest.raises(KeyError, match="Loaded models: hb_fit, pymc_fit"):     # the default sample, business F
        ms.get("lightweight")
    with pytest.raises(FileNotFoundError, match="model 'gone'"):
        ModelSet.from_env({"MMM_MODELS": f"gone={tmp_path / 'nope'}"})
    with pytest.raises(FileNotFoundError, match="neither"):
        ModelSet.from_env({"MMM_DATA_DIR": str(tmp_path)})


def test_describe():
    rows = ModelSet.from_env({"MMM_DATA_DIR": str(DATA)}).describe()   # sample A
    assert [r["default"] for r in rows] == [True, False, False, False, False]
    assert [r["kind"] for r in rows] == ["mmm", "mmm", "mmm", "benchmark", "mta"]
    # v0.12: pymc_sample records no bulk ESS, so it reads REVIEW (was Healthy).
    assert rows[1]["health_verdict"] == "Usable with caution"
    assert rows[0]["calibrated_channels"] == ["search"]


# ------------------------------------------------------------------ server

def test_tools_default_to_first_model_and_accept_model(monkeypatch):
    from rapid_mmm import server
    monkeypatch.setenv("MMM_DATA_DIR", str(DATA))     # sample A (v0.12: no longer the default)
    server.get_models.cache_clear()

    roi = server.get_channel_roi("search")
    assert roi["model"] == "meridian" and roi["roi"] == pytest.approx(3.8)  # switch-off ROI since v0.9: own 3.5 + supplied tv x search synergy 30,000 / 100,000
    assert server.get_channel_roi("tv", model="pymc")["roi"] == 2.8
    assert server.optimize_budget(max_change_pct=0.3, model="pymc")["model"] == "pymc"
    assert [m["model"] for m in server.list_models()] == ["meridian", "pymc", "robyn",
                                                         "arima", "mta"]
    robyn_tv = server.get_channel_roi("tv", model="robyn")
    assert robyn_tv["models_with_roi_above_1"]["text"] == "12 of 15 models"
    assert "probability_roi_above_1" not in robyn_tv
    assert "not a posterior" in robyn_tv["uncertainty"]
    with pytest.raises(KeyError):
        server.get_model_health(model="lightweight")


def test_models_a_test_loaded_dont_reach_the_next_one():
    """The test above leaves sample A in the server's cache; tests/conftest.py empties it."""
    from rapid_mmm import server
    assert server.get_models.cache_info().currsize == 0


def test_single_model_answers_have_no_model_field(monkeypatch):
    from rapid_mmm import server

    monkeypatch.setenv("MMM_DATA_DIR", str(MERIDIAN))
    monkeypatch.delenv("MMM_MODELS", raising=False)
    server.get_models.cache_clear()
    try:
        roi = server.get_channel_roi("search")
        assert "model" not in roi and roi["roi"] == pytest.approx(3.8)  # switch-off ROI since v0.9: own 3.5 + supplied tv x search synergy 30,000 / 100,000
        with pytest.raises(ValueError, match="at least two models"):
            server.compare_models()
    finally:
        server.get_models.cache_clear()


def test_tool_schemas_make_model_optional():
    from rapid_mmm import server

    for tool in asyncio.run(server.mcp.list_tools()):
        props = tool.input_schema.get("properties", {})
        if "model" in props:
            assert "model" not in tool.input_schema.get("required", []), tool.name
