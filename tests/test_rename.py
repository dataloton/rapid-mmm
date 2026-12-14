"""The v0.9 rename: meridian_mcp -> rapid_mmm, meridian-mcp -> rapid-mmm-server.

Old imports and the old command must keep working, with a deprecation warning
for the imports.
"""

import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(code: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-W", "always::DeprecationWarning", "-c", code],
                          capture_output=True, text=True, cwd=ROOT, timeout=120)


def test_old_package_import_warns_and_aliases_the_new_modules():
    r = _run("import meridian_mcp, rapid_mmm; "
             "from meridian_mcp.results import MMMResults; "
             "import meridian_mcp.compare as c; import rapid_mmm.results as r; import rapid_mmm.compare as c2; "
             "assert MMMResults is r.MMMResults, 'class differs'; assert c is c2, 'module differs'; "
             "assert meridian_mcp.__version__ == rapid_mmm.__version__; print('ok')")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "ok"
    assert "meridian_mcp was renamed rapid_mmm" in r.stderr


def test_old_server_module_path_still_runs_the_tools():
    r = _run("import meridian_mcp.server as s; print(len(s.list_models()))")
    assert r.returncode == 0, r.stderr
    assert int(r.stdout.strip()) >= 1


def test_new_package_import_does_not_warn():
    r = _run("import rapid_mmm.server, rapid_mmm.results")
    assert r.returncode == 0, r.stderr
    assert "DeprecationWarning" not in r.stderr


def test_both_commands_point_at_the_same_server():
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    # v0.12: every command goes through the error boundary in rapid_mmm.commands.
    assert scripts["rapid-mmm-server"] == "rapid_mmm.commands:server"
    from rapid_mmm import commands
    assert commands.COMMANDS["rapid-mmm-server"][:2] == ("server", "main")
    assert scripts["meridian-mcp"] == scripts["rapid-mmm-server"]
    assert all(v.startswith("rapid_mmm.") for v in scripts.values())


def test_installed_old_command_exists_next_to_the_new_one():
    """Both commands are in the environment's scripts folder. That folder is
    sysconfig's "scripts" path: next to python on Linux and macOS, but
    Scripts\\ on Windows, where python.exe sits one level up (v0.12: looking
    next to python skipped this test on every Windows run)."""
    import sysconfig
    from importlib import metadata

    import pytest
    try:
        metadata.distribution("rapid-mmm")
    except metadata.PackageNotFoundError:   # a plain checkout: nothing installed
        pytest.skip("package scripts not installed in this environment")
    scripts_dir = Path(sysconfig.get_path("scripts"))
    names = {p.stem.lower() for p in scripts_dir.iterdir()}
    missing = {"rapid-mmm-server", "meridian-mcp"} - names
    assert not missing, f"{sorted(missing)} not in {scripts_dir}"
