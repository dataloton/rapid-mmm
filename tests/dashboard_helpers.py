"""Shared helpers for the dashboard's page tests: find Node, and read a built
page as a reader sees it (tests/js/page_text.js).

Test modules import from here, never from each other. Node is found through
the NODE environment variable, then PATH. Without it the page tests skip,
unless REQUIRE_NODE=1 (set in CI), where they fail instead.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
READER = ROOT / "tests" / "js" / "page_text.js"
E = ROOT / "data" / "business_e"


def find_node() -> str | None:
    node = os.environ.get("NODE") or shutil.which("node")
    if not node:
        default = Path("C:/Program Files/nodejs/node.exe")
        node = str(default) if default.exists() else None
    return node


@pytest.fixture(scope="module")
def node():
    found = find_node()
    if not found:
        if os.environ.get("REQUIRE_NODE") == "1":
            pytest.fail("REQUIRE_NODE=1 but Node was not found (set NODE or add node to PATH)")
        pytest.skip("Node not found; set NODE or add node to PATH")
    return found


def read_page(node: str, page: Path, query: str = "", charts: bool = True, narrow: bool = False,
              slide: dict[str, float] | None = None) -> dict:
    """`slide` moves channels' sliders in the scenario planner before it is read."""
    # Node writes UTF-8; decode it as that, never the console's code page
    # (Windows runners default to cp1252 and would garble R² and −).
    cmd = ([node, str(READER), str(page), query] + ([] if charts else ["--no-charts"])
           + (["--narrow"] if narrow else []) + [f"--slide={c}={v}" for c, v in (slide or {}).items()])
    out = subprocess.run(cmd, capture_output=True, encoding="utf-8", check=True)
    got = json.loads(out.stdout)
    assert got["errors"] == [], got["errors"]
    return got


def embedded(page: Path) -> dict:
    """The JSON payload a built page carries."""
    text = page.read_text(encoding="utf-8")
    start = text.index('id="mmm-data">') + len('id="mmm-data">')
    return json.loads(text[start:text.index("</script>", start)])
