"""The package version, the citation file and the CHANGELOG's latest
released section must name the same version.

v0.11.0 was tagged with ``pyproject.toml`` still at 0.10.1, so both live
dashboard pages said "Built with rapid-mmm 0.10.1". The version is set in
three files by hand (docs/RELEASING.md, section 2); this test catches a
release that dates the CHANGELOG but forgets one of them.
"""
import json
import re
import tomllib
from pathlib import Path

import rapid_mmm

ROOT = Path(__file__).resolve().parents[1]
# A post-release (0.12.0.post1) is a release too.
RELEASED = re.compile(r"^## \[(\d+\.\d+\.\d+(?:\.post\d+)?)\] - (\d{4}-\d{2}-\d{2})\s*$", re.M)


def latest_released(changelog: str) -> str:
    """The version of the first dated ``## [X.Y.Z] - YYYY-MM-DD`` heading.
    ``## [Unreleased]`` and an undated ``## [X.Y.Z] - Unreleased`` are
    skipped: they haven't been released."""
    m = RELEASED.search(changelog)
    if m is None:
        raise ValueError("CHANGELOG has no dated release heading")
    return m.group(1)


def versions() -> dict[str, str]:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    cff = re.search(r'^version:\s*"?([^"\s]+)"?\s*$',
                    (ROOT / "CITATION.cff").read_text(encoding="utf-8"), re.M)
    return {"pyproject.toml": pyproject["project"]["version"],
            "rapid_mmm.__version__": rapid_mmm.__version__,
            "CITATION.cff": cff.group(1) if cff else "missing"}


def test_package_version_matches_the_latest_released_changelog_section():
    released = latest_released((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    wrong = {k: v for k, v in versions().items() if v != released}
    assert not wrong, (f"CHANGELOG's latest release is {released}, but {wrong}; "
                       "bump them together (docs/RELEASING.md, section 2)")


def server_json_versions(server: dict) -> dict[str, str]:
    """Every version in the MCP Registry's server.json: the server's own and
    each package's."""
    found = {"server.json version": server.get("version", "missing")}
    for i, pkg in enumerate(server.get("packages") or []):
        found[f"server.json packages[{i}].version"] = pkg.get("version", "missing")
    return found


def test_server_json_names_the_package_version():
    """The registry entry points at a PyPI release by version, so a release
    whose bump forgets server.json would list the previous release
    (docs/design/adoption_checklist.md, section 3)."""
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    found = server_json_versions(server)
    assert len(found) >= 2, f"server.json lists no package: {found}"
    wrong = {k: v for k, v in found.items() if v != rapid_mmm.__version__}
    assert not wrong, (f"rapid_mmm.__version__ is {rapid_mmm.__version__}, but {wrong}; "
                       "the release's version bump updates server.json too "
                       "(docs/design/adoption_checklist.md, section 3)")


def test_server_json_versions_reads_every_package():
    server = {"version": "1.0.0",
              "packages": [{"version": "1.0.0"}, {"version": "0.9.0"}]}
    assert server_json_versions(server) == {"server.json version": "1.0.0",
                                            "server.json packages[0].version": "1.0.0",
                                            "server.json packages[1].version": "0.9.0"}


def test_latest_released_skips_unreleased_headings():
    text = ("## [Unreleased]\n\n## [0.12.0] - Unreleased\n\n"
            "## [0.11.0] - 2026-12-13\n\n## [0.10.1] - 2026-12-11\n")
    assert latest_released(text) == "0.11.0"


def test_latest_released_reads_a_post_release():
    text = "## [Unreleased]\n\n## [0.12.0.post1] - 2026-12-21\n\n## [0.12.0] - 2026-12-20\n"
    assert latest_released(text) == "0.12.0.post1"
    # A release above a post-release is the latest one.
    assert latest_released("## [0.12.1] - 2026-12-22\n\n" + text) == "0.12.1"
    # Only .postN: a pre-release or a typo isn't a release heading.
    assert latest_released("## [0.12.1rc1] - 2026-12-22\n\n" + text) == "0.12.0.post1"
