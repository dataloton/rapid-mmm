"""The package version, the citation file and the CHANGELOG's latest
released section must name the same version.

v0.11.0 was tagged with ``pyproject.toml`` still at 0.10.1, so both live
dashboard pages said "Built with rapid-mmm 0.10.1". The version is set in
three files by hand (docs/RELEASING.md, section 2); this test catches a
release that dates the CHANGELOG but forgets one of them.
"""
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


def test_latest_released_skips_unreleased_headings():
    text = ("## [Unreleased]\n\n## [0.12.0] - Unreleased\n\n"
            "## [0.11.0] - 2026-12-13\n\n## [0.10.1] - 2026-12-11\n")
    assert latest_released(text) == "0.11.0"


def test_latest_released_reads_a_post_release():
    text = "## [Unreleased]\n\n## [0.12.0.post1] - 2026-12-21\n\n## [0.12.0] - 2026-12-20\n"
    assert latest_released(text) == "0.12.0.post1"
