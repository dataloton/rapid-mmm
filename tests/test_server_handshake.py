"""The MCP handshake names the server "rapid-mmm" and gives the package version.

Directories such as Glama show the name and version a server reports when a
client connects. Until v0.10.1 it reported the old name "meridian-mmm" with
an empty version. This runs the real server over stdio, as a client would.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import rapid_mmm

SRC = Path(__file__).resolve().parents[1] / "src"

REQUESTS = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize",
     "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"}}},
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
]


def _handshake() -> dict:
    env = dict(os.environ)
    # Run this checkout's code, whatever the environment has installed.
    env["PYTHONPATH"] = os.pathsep.join(
        p for p in (str(SRC), env.get("PYTHONPATH", "")) if p)
    stdin = "".join(json.dumps(r) + "\n" for r in REQUESTS)
    out = subprocess.run(
        [sys.executable, "-m", "rapid_mmm.server"], input=stdin, env=env,
        capture_output=True, text=True, timeout=120, check=True)
    for line in out.stdout.splitlines():
        msg = json.loads(line)
        if msg.get("id") == 1:
            return msg["result"]["serverInfo"]
    raise AssertionError(f"no initialize response; stderr: {out.stderr[-500:]}")


def test_the_handshake_names_rapid_mmm_and_its_version():
    info = _handshake()
    assert info["name"] == "rapid-mmm"
    assert info["version"] == rapid_mmm.__version__
    assert info["version"] != ""


def test_the_old_command_name_still_starts_the_same_server():
    import tomllib
    pyproject = tomllib.loads((SRC.parent / "pyproject.toml").read_text(encoding="utf-8"))
    scripts = pyproject["project"]["scripts"]
    # v0.12: both go through the error boundary in rapid_mmm.commands.
    assert scripts["meridian-mcp"] == scripts["rapid-mmm-server"] == "rapid_mmm.commands:server"
