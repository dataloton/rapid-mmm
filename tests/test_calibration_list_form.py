"""An export's calibration record as a list (older exports) reads as one
with those tests used, everywhere it is read (v0.12).

``calibration_experiments`` is a list of the registry tests a fit used in
older exports, a dict with ``used``, ``notes`` and ``registry`` in newer
ones. Loading such an export (``calibrate.converted_channels``) and the
dashboard's calibration status and register (``dashboard.calibration_payload``,
``register_payload``) called ``.get`` on it. They now read it through
``export_common.calibration_tests``: a non-empty list counts as calibrated
on its tests, with the registry searched.
"""

from __future__ import annotations

import json
import shutil

import pytest

pytest.importorskip("pandas")

from dashboard_helpers import E  # noqa: E402
from rapid_mmm.dashboard import build_payload, load_run  # noqa: E402
from rapid_mmm.models import ModelSet  # noqa: E402
from rapid_mmm.results import MMMResults  # noqa: E402

MODEL = "pymc_likelihood"        # business E's in-model fit calibrated on TV's go-dark
TEST = "e-tv-go-dark-atlantic"


@pytest.fixture(scope="module")
def as_list(tmp_path_factory):
    out = tmp_path_factory.mktemp("list") / MODEL
    shutil.copytree(E / MODEL, out)
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    used = info["calibration_experiments"]["used"]
    assert [u["id"] for u in used] == [TEST] and "calibration" in info     # what the test relies on
    info["calibration_experiments"] = [{"id": u["id"], "revision": u["revision"]} for u in used]
    (out / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    return out


def test_an_export_with_a_list_record_loads(as_list):
    r = MMMResults.load(as_list)
    assert r.calibration_experiments


def test_the_dashboard_reads_a_list_record_as_calibrated_on_its_tests(as_list):
    r = MMMResults.load(as_list)
    payload = build_payload(ModelSet({MODEL: r}), {MODEL: "PyMC-Marketing"}, load_run(E / "report.json"))
    cal = payload["calibration"][MODEL]
    assert cal["registry"] == "searched"
    assert cal["channels"]["tv"]["status"] == "calibrated"
    assert not any(c["status"] == "calibration off" for c in cal["channels"].values())
    row = next(x for x in payload["register"]["rows"] if x["id"] == TEST)
    assert row["calibrated"] == ["PyMC-Marketing"]


def test_the_run_history_records_a_list_records_tests(as_list):
    from rapid_mmm.history import build_record

    rec = build_record(as_list, engine="pymc", timestamp="2026-12-14T00:00:00Z")
    assert [u["id"] for u in rec["calibration_experiments"]] == [TEST]
