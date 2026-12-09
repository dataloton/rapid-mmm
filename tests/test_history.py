"""Run history: records written by the exporters, drift flags, the tool."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from rapid_mmm import history

DATA = Path(__file__).resolve().parent.parent / "data"


def test_record_reads_the_export_as_the_tools_do(tmp_path):
    rec = history.build_record(DATA / "meridian_sample", engine="meridian",
                               config={"b": 1, "a": 2}, timestamp="2026-12-08T10:00:00Z")
    tv = rec["channels"]["tv"]
    assert tv["roi"] == pytest.approx(1.2)
    assert tv["roi_ci"] == pytest.approx([0.770, 1.826], abs=1e-3)
    assert rec["config_sha256"] == history.config_hash({"a": 2, "b": 1})  # key order ignored
    assert rec["health"]["verdict"] == "Usable with caution"
    assert rec["engine_version"].startswith("synthetic")
    path = history.write_record(rec, tmp_path)
    assert path.name.startswith("20261208T100000Z_sample-meridian-mmm_")
    assert b"\r\n" not in path.read_bytes()


def run(ts, roi, ci, mroi=0.5, data="aaa", config="c1"):
    return {"timestamp": ts, "model_name": "m", "engine": "hb", "config_sha256": config,
            "data_fingerprint": {"sha256": data},
            "channels": {"tv": {"roi": roi, "roi_ci": ci, "mroi": mroi, "mroi_ci": [0.4, 0.6]}}}


def test_drift_is_flagged_only_when_a_move_leaves_the_interval(tmp_path):
    for i, r in enumerate([run("2026-01-01T00:00:00Z", 1.2, [0.9, 1.5]),
                           run("2026-02-01T00:00:00Z", 1.4, [1.1, 1.7]),       # inside: fine
                           run("2026-03-01T00:00:00Z", 2.6, [2.3, 2.9], data="bbb")]):
        (tmp_path / f"{i}.json").write_text(json.dumps(r), encoding="utf-8")
    h = history.run_history(tmp_path)
    rows = h["models"]["m"]
    assert rows[1]["changes_since_previous"]["tv"]["roi"]["flagged"] is False
    third = rows[2]["changes_since_previous"]["tv"]["roi"]
    assert third["flagged"] is True and "outside the previous run's interval" in third["reason"]
    assert rows[2]["data_changed"] is True and "config_changed" not in rows[2]
    assert [f["timestamp"] for f in h["flags"]] == ["2026-03-01T00:00:00Z"]
    assert "1 estimate(s) moved" in h["summary"]
    assert history.run_history(tmp_path, channel="search")["flags"] == []


def test_record_run_can_be_turned_off_and_never_fails_the_export(tmp_path):
    assert history.record_run(DATA / "meridian_sample", engine="x", env={"MMM_RUNS": "off"}) is None
    with pytest.warns(UserWarning, match="not recorded"):
        assert history.record_run(tmp_path / "missing", engine="x",
                                  env={"MMM_RUNS": str(tmp_path / "runs")}) is None
    p = history.record_run(DATA / "meridian_sample", engine="meridian",
                           env={"MMM_RUNS": str(tmp_path / "runs")})
    assert p.parent == tmp_path / "runs"


@pytest.fixture
def workspace(tmp_path):
    (tmp_path / "models.json").write_text(json.dumps({"meridian": str(DATA / "meridian_sample")}),
                                          encoding="utf-8")
    from rapid_mmm import registry
    from test_registry import go_dark
    registry.register(tmp_path / "experiments", go_dark(), now="2026-12-08T10:00:00Z")
    for i, r in enumerate([run("2026-01-01T00:00:00Z", 1.2, [0.9, 1.5]),
                           run("2026-03-01T00:00:00Z", 2.6, [2.3, 2.9])]):
        (tmp_path / "runs").mkdir(exist_ok=True)
        (tmp_path / "runs" / f"{i}.json").write_text(json.dumps(r), encoding="utf-8")
    return tmp_path


def test_server_tools_read_the_workspace(workspace):
    code = ("import json, rapid_mmm.server as s; "
            "print(json.dumps([s.list_experiments(), s.get_experiment('c-tv-go-dark')['revision'], "
            "s.get_run_history(channel='tv')['flags']]))")
    env = {**os.environ, "MMM_MODELS": str(workspace / "models.json")}
    env.pop("MMM_EXPERIMENTS", None)
    env.pop("MMM_RUNS", None)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env,
                       timeout=120)
    assert r.returncode == 0, r.stderr
    listed, revision, flags = json.loads(r.stdout)
    assert [e["id"] for e in listed["experiments"]] == ["c-tv-go-dark"]
    assert listed["experiments"][0]["lift"]["estimate"] == -96000.0
    assert revision == 1
    assert len(flags) == 1 and flags[0]["channel"] == "tv"
