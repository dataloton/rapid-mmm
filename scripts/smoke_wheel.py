"""Smoke-test an installed rapid-mmm with no checkout around it.

Run it with the Python of a fresh environment that has the wheel (or the
PyPI release) installed with the report and diagnose extras, from an empty
folder:

    python smoke_wheel.py [--version X.Y.Z]

It checks that rapid_mmm is imported from site-packages, every console
command answers --help, the server answers list_models over stdio with the
bundled samples, the dashboard builds from them, the report builds HTML and
PDF from the bundled sample run, and the bundled samples refuse a write.
It exits 1 if any check fails. Standard library only, plus the package.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

COMMANDS = ["rapid-mmm-server", "meridian-mcp", "rapid-mmm-fit", "rapid-mmm-export",
            "rapid-mmm-fit-pymc", "rapid-mmm-export-pymc", "rapid-mmm-fit-robyn",
            "rapid-mmm-export-robyn", "rapid-mmm-fit-hb", "rapid-mmm-export-hb",
            "rapid-mmm-benchmark-arima", "rapid-mmm-import-mta", "rapid-mmm-dashboard",
            "rapid-mmm-analyze-experiment", "rapid-mmm-diagnose", "rapid-mmm-report"]
# The server speaks MCP on stdio and has no --help.
NO_HELP = {"rapid-mmm-server", "meridian-mcp"}


def command(name: str) -> str:
    found = shutil.which(name, path=str(Path(sys.executable).parent))
    if not found:
        raise FileNotFoundError(f"{name} isn't installed next to {sys.executable}")
    return found


def run(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600)


def check_import(version: str | None) -> str:
    import rapid_mmm
    where = Path(rapid_mmm.__file__).resolve()
    assert "site-packages" in where.parts, f"rapid_mmm imported from {where}, not site-packages"
    if version:
        assert rapid_mmm.__version__ == version, f"version {rapid_mmm.__version__}, expected {version}"
    return f"{rapid_mmm.__version__} from {where.parent}"


def check_help(cwd: Path) -> str:
    for name in COMMANDS:
        exe = command(name)
        if name in NO_HELP:
            continue
        r = run([exe, "--help"], cwd)
        assert r.returncode == 0, f"{name} --help: {r.stderr.strip().splitlines()[-1:]}"
    return f"{len(COMMANDS)} commands installed"


def check_server(cwd: Path) -> str:
    p = subprocess.Popen([command("rapid-mmm-server")], cwd=cwd, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    try:
        def send(msg: dict) -> None:
            p.stdin.write(json.dumps(msg) + "\n")
            p.stdin.flush()
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                         "clientInfo": {"name": "smoke", "version": "0"}}})
        info = json.loads(p.stdout.readline())["result"]["serverInfo"]
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
              "params": {"name": "list_models", "arguments": {}}})
        res = json.loads(p.stdout.readline())["result"]
        assert not res.get("isError"), res
        names = [json.loads(c["text"]).get("model") for c in res["content"]]
        assert names, "no models"
        return f"{info['name']} {info['version']}: {', '.join(map(str, names))}"
    finally:
        p.kill()


def check_dashboard(cwd: Path) -> str:
    r = run([command("rapid-mmm-dashboard"), "--out", "site"], cwd)
    assert r.returncode == 0 and (cwd / "site" / "index.html").stat().st_size > 0, r.stderr[-500:]
    return "site/index.html"


def check_report(cwd: Path) -> str:
    from rapid_mmm.models import PACKAGED_SAMPLES
    run_file = PACKAGED_SAMPLES / "report.json"
    assert run_file.is_file(), f"{run_file} isn't in the package"
    r = run([command("rapid-mmm-report"), str(run_file), "--out", "report", "--formats", "html,pdf"], cwd)
    assert r.returncode == 0, r.stderr[-800:]
    made = sorted(p.suffix for p in (cwd / "report").iterdir() if p.suffix in (".html", ".pdf"))
    assert made == [".html", ".pdf"], made
    assert not any(PACKAGED_SAMPLES.rglob("*.pdf")), "the report wrote into the package"
    return "HTML and PDF"


def check_read_only() -> str:
    from rapid_mmm import models, registry
    folder = registry.registry_dir(env={}, workspace=models.workspace_dir({}))
    try:
        registry.register(folder, {"id": "smoke"})
    except ValueError as e:
        assert "read-only" in str(e), e
        assert not folder.exists()
        return "register refused"
    raise AssertionError(f"registered a test in {folder}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", help="the version the installed package must report")
    args = ap.parse_args(argv)
    for k in ("PYTHONPATH", "MMM_MODELS", "MMM_DATA_DIR", "MMM_EXPERIMENTS", "MMM_RUNS"):
        os.environ.pop(k, None)
    failed = 0
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp)
        os.chdir(cwd)
        checks = [("import", lambda: check_import(args.version)), ("commands", lambda: check_help(cwd)),
                  ("server", lambda: check_server(cwd)), ("dashboard", lambda: check_dashboard(cwd)),
                  ("report", lambda: check_report(cwd)), ("samples read-only", check_read_only)]
        for name, fn in checks:
            try:
                print(f"PASS {name}: {fn()}")
            except Exception as e:      # report every check, then fail
                failed += 1
                print(f"FAIL {name}: {type(e).__name__}: {e}")
        os.chdir(Path.home())
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
