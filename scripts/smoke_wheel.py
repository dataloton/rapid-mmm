"""Smoke-test an installed rapid-mmm with no checkout around it.

Run it with the Python of a fresh environment that has the wheel (or the
PyPI release) installed with the report and diagnose extras, from an empty
folder:

    python smoke_wheel.py [--version X.Y.Z] [--base-wheel path/to/the.whl]

It checks that rapid_mmm is imported from site-packages, every console
command answers --help, the server answers list_models over stdio with the
bundled samples, the dashboard builds from them, the report builds HTML and
PDF from the bundled sample run, the samples' experiment registry is in
rapid-mmm's user folder, and no check wrote a file inside the package.
With --base-wheel it also installs that wheel with no extras, twice: with
pip in a new environment, and as a uv tool. It checks that the report and
an engine command print the exact install command for their extra in each
(this Python's pip with its full path; `uv tool install --python X.Y`), with
no traceback.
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

COMMANDS = ["rapid-mmm", "rapid-mmm-server", "meridian-mcp", "rapid-mmm-fit", "rapid-mmm-export",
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


def run(args: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600, env=env)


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
        # The sample's weekly geo data ships too, so a test can be designed.
        send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
              "params": {"name": "design_experiment", "arguments": {"channel": "tv"}}})
        res = json.loads(p.stdout.readline())["result"]
        assert not res.get("isError"), res
        assert json.loads(res["content"][0]["text"])["geos"]["treatment"], res
        return f"{info['name']} {info['version']}: {', '.join(map(str, names))}; design_experiment works"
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


def package_files() -> dict[str, int]:
    import rapid_mmm
    root = Path(rapid_mmm.__file__).resolve().parent
    return {p.relative_to(root).as_posix(): p.stat().st_size for p in root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts}


def check_registry_outside_package(home: Path) -> str:
    """The samples' registry is in the user folder, never the package."""
    import rapid_mmm
    from rapid_mmm import models, registry
    root = Path(rapid_mmm.__file__).resolve().parent
    # v0.12: each packaged sample has its own registry in the user folder:
    # the default (business F) in business_f/experiments, business C in
    # business_c/experiments, sample A in experiments as in 0.11.
    want = {"default sample": (models.workspace_dir({}), home / "business_f" / "experiments"),
            "business C": (models.BUSINESS_C_DIR, home / "business_c" / "experiments"),
            "sample A": (models.SAMPLE_A_DIR, home / "experiments")}
    for name, (workspace, expected) in want.items():
        folder = registry.registry_dir(env={}, workspace=workspace)
        assert root not in folder.resolve().parents, f"{name}'s registry is inside the package: {folder}"
        assert folder.resolve() == expected.resolve(), (
            f"{name}'s registry is {folder}, not {expected} in the user folder")
    return "each sample's registry in the user folder"


def check_package_unchanged(before: dict[str, int]) -> str:
    after = package_files()
    added = sorted(set(after) - set(before))
    changed = sorted(k for k in before if after.get(k) != before[k])
    assert not added and not changed, f"written inside the package: added {added[:5]}, changed {changed[:5]}"
    return f"{len(after)} package files unchanged"


# (command, an argument it would read, the extra it needs). The extra is
# checked before the argument is read, so the argument needn't exist.
NEEDS_EXTRA = [("rapid-mmm-report", "report.json", "report"),
               ("rapid-mmm-fit-hb", "hb_config.json", "hb")]


def _expect_install_command(bindir: Path, cwd: Path, want, route: str, env: dict | None = None) -> None:
    for name, arg, extra in NEEDS_EXTRA:
        found = shutil.which(name, path=str(bindir))
        assert found, f"{name} isn't installed ({route})"
        r = run([found, arg], cwd, env)
        out = r.stdout + r.stderr
        assert r.returncode == 1, f"{name} without the {extra} extra ({route}) exited {r.returncode}: {out[-500:]}"
        assert "Traceback" not in out, f"{name} ({route}) printed a traceback:\n{out[-1500:]}"
        assert want(extra) in out, f"{name} ({route}) doesn't print {want(extra)}:\n{out[-800:]}"


def check_missing_extras(wheel: Path, cwd: Path) -> str:
    """The base wheel alone, with no extras: a command that needs an extra
    prints the exact install command for how it was installed, and no
    traceback. Two routes: pip in a new environment, and a uv tool."""
    wheel = wheel.resolve()
    env_dir = cwd / "base-env"
    r = run([sys.executable, "-m", "venv", str(env_dir)], cwd)
    assert r.returncode == 0, r.stderr[-500:]
    bindir = env_dir / ("Scripts" if os.name == "nt" else "bin")
    py = next(p for p in (bindir / "python.exe", bindir / "python") if p.exists())
    r = run([str(py), "-m", "pip", "install", "--quiet", str(wheel)], cwd)
    assert r.returncode == 0, f"installing the base wheel: {r.stderr[-800:]}"
    exe = run([str(py), "-c", "import sys; print(sys.executable)"], cwd).stdout.strip()
    _expect_install_command(bindir, cwd, lambda e: f'"{exe}" -m pip install "rapid-mmm[{e}]"', "pip")

    # A uv tool, in tool folders of its own. uv comes from PyPI into the base
    # environment, so the runner needs nothing more.
    r = run([str(py), "-m", "pip", "install", "--quiet", "uv"], cwd)
    assert r.returncode == 0, f"installing uv: {r.stderr[-800:]}"
    uv = shutil.which("uv", path=str(bindir))
    assert uv, "uv isn't installed in the base environment"
    env = {**os.environ, "UV_TOOL_DIR": str(cwd / "uv-tools"), "UV_TOOL_BIN_DIR": str(cwd / "uv-bin"),
           "UV_PYTHON_DOWNLOADS": "never"}
    r = run([uv, "tool", "install", "--python", sys.executable, str(wheel)], cwd, env)
    assert r.returncode == 0, f"uv tool install of the base wheel: {r.stderr[-800:]}"
    xy = f"{sys.version_info.major}.{sys.version_info.minor}"
    _expect_install_command(cwd / "uv-bin", cwd,
                            lambda e: f'uv tool install --python {xy} "rapid-mmm[{e}]"', "uv tool", env)
    return (f"{', '.join(n for n, _, _ in NEEDS_EXTRA)} print the install command "
            "(pip and uv tool)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", help="the version the installed package must report")
    ap.add_argument("--base-wheel", type=Path,
                    help="the wheel file: also install it with no extras in a new environment "
                         "and check that commands needing an extra print the install command")
    args = ap.parse_args(argv)
    if args.base_wheel:                    # the checks run in a temporary folder
        args.base_wheel = args.base_wheel.resolve()
        if not args.base_wheel.is_file():
            ap.error(f"--base-wheel {args.base_wheel} doesn't exist; give the path to the built .whl.")
    for k in ("PYTHONPATH", "MMM_MODELS", "MMM_DATA_DIR", "MMM_EXPERIMENTS", "MMM_RUNS", "RAPID_MMM_HOME"):
        os.environ.pop(k, None)
    failed = 0
    before = package_files()
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp)
        os.chdir(cwd)
        home = cwd / "rapid-mmm-home"              # rapid-mmm's user folder, for this run only
        os.environ["RAPID_MMM_HOME"] = str(home)
        checks = [("import", lambda: check_import(args.version)), ("commands", lambda: check_help(cwd)),
                  ("server", lambda: check_server(cwd)), ("dashboard", lambda: check_dashboard(cwd)),
                  ("report", lambda: check_report(cwd)),
                  ("registry outside the package", lambda: check_registry_outside_package(home))]
        if args.base_wheel:
            checks.append(("missing extras", lambda: check_missing_extras(args.base_wheel, cwd)))
        checks.append(("nothing written inside the package", lambda: check_package_unchanged(before)))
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
