"""A real MCP client sees each tool error's actual message, not "Error executing tool".

MCP SDK 2.3 passes a tool's error text to the client only from a ToolError.
Any other exception reaches the client as the bare "Error executing tool
<name>". So the server registers every tool behind `errors.mcp_guard`, and
these tests start the real server over stdio and read what the client gets.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import tempfile
import warnings
from pathlib import Path

import pytest

from rapid_mmm import errors, server
from rapid_mmm.models import DEFAULT_DATA_DIR

ROOT = Path(__file__).resolve().parents[1]
BARE = "Error executing tool"


def _env(home: Path, **extra: str) -> dict:
    """The test's environment: no model settings, logs into `home`."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MMM_", "RAPID_MMM_"))}
    env["RAPID_MMM_HOME"] = str(home / "rapid-mmm-home")
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), env.get("PYTHONPATH", "")])
    env.update(extra)
    return env


ANSWER_WITHIN = 60       # seconds for one answer, the server's start included (normally under 5)
ALL_WITHIN = 180         # seconds for one server's whole conversation


def _call(calls: list[tuple[str, dict]], env: dict, cwd: Path, prelude: str = "",
          answer_within: float = ANSWER_WITHIN) -> list:
    """Start the server over stdio and make `calls`; (is_error, text) for each.

    The t_dict case of the move-message test failed once in a full run
    (2026-12-23) and its error wasn't kept. It didn't fail again in 40 runs,
    20 of them four at a time, so its cause isn't known. Since then every wait
    has a limit, a failure carries the server's own standard error, and an
    error while the server stops, after every answer came, is a warning."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    code = prelude + "from rapid_mmm.server import main; main()"
    params = StdioServerParameters(command=sys.executable, args=["-c", code], env=env, cwd=str(cwd))
    out: list = []

    async def go(errlog):
        async with asyncio.timeout(ALL_WITHIN):
            async with stdio_client(params, errlog=errlog) as (r, w):
                async with ClientSession(r, w, read_timeout_seconds=answer_within) as s:
                    await s.initialize()
                    for name, args in calls:
                        res = await s.call_tool(name, args)
                        text = " ".join(getattr(c, "text", "") for c in res.content)
                        out.append((res.is_error, text))

    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as errlog:
        try:
            asyncio.run(go(errlog))
        except Exception as exc:
            errlog.seek(0)
            told = (f"{exc!r} after {len(out)} of {len(calls)} answers: {out}\n"
                    f"The server's standard error:\n{errlog.read()[-4000:]}")
            if len(out) < len(calls):
                raise AssertionError(told) from exc
            warnings.warn(f"the server answered every call, then failed to stop cleanly: {told}")
    return out


def _assert_explained(is_error: bool, text: str, *needles: str) -> None:
    assert is_error, text
    assert text.strip() != BARE and not text.rstrip().endswith(tuple(f"tool {t}" for t in TOOLS)), text
    for part in ("What happened:", "Why:", "What to do:"):
        assert part in text, text
    for needle in needles:
        assert needle in text, text
    assert "internal error" not in text, text   # expected failures aren't reported as bugs


TOOLS = [t.name for t in server.mcp._tool_manager.list_tools()]


def test_every_tool_is_registered_behind_the_guard():
    for t in server.mcp._tool_manager.list_tools():
        assert getattr(t.fn, "__wrapped__", None) is getattr(server, t.name), t.name


def test_an_unknown_channel_reaches_the_client_with_the_known_channels(tmp_path):
    [(err, text)] = _call([("get_channel_roi", {"channel": "nope"})], _env(tmp_path), tmp_path)
    _assert_explained(err, text, "nope", "search, social, tv")


def test_a_bad_model_folder_reaches_the_client(tmp_path):
    missing = tmp_path / "no_such_folder"
    [(err, text)] = _call([("list_models", {})], _env(tmp_path, MMM_DATA_DIR=str(missing)), tmp_path)
    _assert_explained(err, text, "no_such_folder")


def test_design_without_geo_data_says_what_is_missing(tmp_path):
    """F06: designing a test needs weekly geo data; without it the client must
    be told so, not get a bare error or a timeout."""
    models = tmp_path / "models"
    models.mkdir()
    listed = json.loads((DEFAULT_DATA_DIR / "models.json").read_text(encoding="utf-8"))
    shutil.copy(DEFAULT_DATA_DIR / "models.json", models)
    for folder in listed.values():         # the sample's model folders, without its geo data
        shutil.copytree(DEFAULT_DATA_DIR / folder, models / folder)
    assert not (models / "workspace.json").exists()
    calls = [("design_experiment", {"channel": "tv"}), ("recommend_next_measurement", {})]
    for err, text in _call(calls, _env(tmp_path, MMM_DATA_DIR=str(models)), tmp_path):
        _assert_explained(err, text, "workspace.json")


def test_the_geo_tools_succeed_on_the_sample(tmp_path):
    """F06 fixed by data: the sample now carries weekly geo data, so with no
    settings at all a client gets a design, not the missing-geo-data error."""
    calls = [("design_experiment", {"channel": "tv"}), ("recommend_next_measurement", {})]
    (err1, design), (err2, ranked) = _call(calls, _env(tmp_path), tmp_path)
    assert not err1, design
    assert not err2, ranked
    assert json.loads(design)["geos"]["treatment"] and json.loads(ranked)["candidates"]


def test_the_registry_move_message_reaches_the_client_in_the_tool_result(tmp_path):
    """Gate 11: a registry an earlier version wrote inside the installed
    package moves to the user folder once, and the tool call that moved it
    carries the message in its result (stderr never reaches the client)."""
    samples = tmp_path / "site-packages" / "rapid_mmm" / "sample_data"
    samples.mkdir(parents=True)
    listed = json.loads((DEFAULT_DATA_DIR / "models.json").read_text(encoding="utf-8"))
    shutil.copy(DEFAULT_DATA_DIR / "models.json", samples)
    for folder in listed.values():
        shutil.copytree(DEFAULT_DATA_DIR / folder, samples / folder)
    record = ROOT / "data" / "business_e" / "experiments" / "e-search-pause-west.json"
    (samples / "experiments").mkdir()
    shutil.copy(record, samples / "experiments")
    prelude = ("import rapid_mmm.models as m; from pathlib import Path; "
               f"m.PACKAGED_SAMPLES = Path({str(samples)!r}).resolve()\n")
    calls = [("list_experiments", {}), ("list_experiments", {})]
    [(err1, first), (err2, second)] = _call(calls, _env(tmp_path, MMM_DATA_DIR=str(samples)), tmp_path,
                                            prelude=prelude)
    assert not err1 and not err2, (first, second)
    out = json.loads(first)
    new = tmp_path / "rapid-mmm-home" / "experiments"
    [note] = out["notices"]
    for part in ("What happened:", "Why:", "What to do:", "moved 1 registry file", str(new)):
        assert part in note, note
    assert [e["id"] for e in out["experiments"]] == ["e-search-pause-west"]
    assert "notices" not in json.loads(second), "shown once"
    assert (new / "e-search-pause-west.json").read_bytes() == record.read_bytes()
    assert not (samples / "experiments").exists()


NOTICE_TOOLS = '''
from mcp.server.mcpserver.exceptions import ToolError
from rapid_mmm import registry, server
from rapid_mmm.errors import Notice, UserValueError

def _leave_a_notice():
    registry._MOVE_NOTES.append(Notice(what="MOVED-MARKER: the registry moved.", why="a test.",
                                       next_step="nothing."))

@server.tool()
def t_dict() -> dict:
    """returns a dict"""
    _leave_a_notice(); return {"ok": 1}

@server.tool()
def t_list() -> list[str]:
    """returns a list"""
    _leave_a_notice(); return ["first", "second"]

@server.tool()
def t_tool_error() -> dict:
    """raises a ToolError itself"""
    _leave_a_notice(); raise ToolError("TOOL-OWN-TEXT")

@server.tool()
def t_user_error() -> dict:
    """a user-caused error"""
    _leave_a_notice(); raise UserValueError(what="USER-WHAT.", why="why.", next_step="next.")

@server.tool()
def t_bug() -> dict:
    """an internal bug"""
    _leave_a_notice(); return {}["missing"]
'''


@pytest.mark.parametrize("tool, is_error, own_text", [
    ("t_dict", False, '"ok"'), ("t_list", False, "second"), ("t_tool_error", True, "TOOL-OWN-TEXT"),
    ("t_user_error", True, "USER-WHAT."), ("t_bug", True, "Something went wrong inside Rapid MMM.")])
def test_a_move_message_goes_out_with_its_own_call_and_never_with_the_next(tmp_path, tool, is_error,
                                                                           own_text):
    """On every path (a dict, any other result, a ToolError the tool raised,
    a user-caused error, a bug) the call that left the message carries it,
    once, and the next, unrelated call doesn't."""
    calls = [(tool, {}), ("list_models", {}), ("t_dict", {}), ("list_models", {})]
    (err, text), (err2, after), (_, again), (_, after2) = _call(calls, _env(tmp_path), tmp_path,
                                                                prelude=NOTICE_TOOLS)
    assert err is is_error, text
    assert own_text in text, text
    assert text.count("MOVED-MARKER") == 1, text
    assert not err2 and "MOVED-MARKER" not in after, after
    assert again.count("MOVED-MARKER") == 1, again
    assert "MOVED-MARKER" not in after2, after2


def test_a_server_that_never_answers_fails_in_time_with_its_own_error_text(tmp_path):
    prelude = "import sys, time; print('STUCK-MARKER', file=sys.stderr, flush=True); time.sleep(100)\n"
    with pytest.raises(AssertionError) as caught:
        _call([("list_models", {})], _env(tmp_path), tmp_path, prelude, answer_within=5)
    assert "after 0 of 1 answers" in str(caught.value) and "STUCK-MARKER" in str(caught.value)


def test_an_error_while_the_server_stops_keeps_its_answers(tmp_path, monkeypatch):
    from contextlib import asynccontextmanager

    from mcp.client import stdio

    real = stdio.stdio_client

    @asynccontextmanager
    async def fails_to_stop(*args, **kwargs):
        async with real(*args, **kwargs) as streams:
            yield streams
        raise OSError("STOP-MARKER")

    monkeypatch.setattr(stdio, "stdio_client", fails_to_stop)
    with pytest.warns(UserWarning, match="STOP-MARKER"):
        [(err, text)] = _call([("list_models", {})], _env(tmp_path), tmp_path)
    assert not err and "models" in text, text


def test_a_missing_package_names_the_extra_and_the_install_command(tmp_path):
    """numpy blocked, as on a base install: diagnose_data must name the extra."""
    prelude = "import sys; sys.modules['numpy'] = None; sys.modules['pandas'] = None\n"
    [(err, text)] = _call([("diagnose_data", {"config": "config.json"})], _env(tmp_path), tmp_path, prelude)
    _assert_explained(err, text, "diagnose", "rapid-mmm[diagnose]")


def test_a_plain_exception_is_never_reduced_to_the_bare_text(tmp_path, monkeypatch):
    from mcp.server.mcpserver.exceptions import ToolError

    monkeypatch.setenv("RAPID_MMM_HOME", str(tmp_path))   # the bug log goes here

    for exc in (KeyError("a detail for the bug report"), errors.InternalError("a detail for the bug report")):
        def boom(exc=exc):
            raise exc

        with pytest.raises(ToolError) as caught:
            errors.mcp_guard(boom)()
        text = str(caught.value)
        assert "Something went wrong inside Rapid MMM. This is a bug" in text
        assert errors.ISSUES in text and "a detail for the bug report" in text
        assert list((tmp_path / "logs").glob("error-*.txt")), "the full traceback is written to a log"
