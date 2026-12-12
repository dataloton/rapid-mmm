"""Vendor the Inter typeface into the report package.

    python scripts/vendor_inter.py --zip <path to Inter-4.1.zip>

The zip is the official release from github.com/rsms/inter (v4.1). The
script checks its sha256 against the one recorded here, extracts the six
weights the report uses and the OFL licence into
src/rapid_mmm/report/fonts/, and writes SHA256SUMS beside them. The test
tests/test_report_fonts.py checks the vendored files against that list.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "src" / "rapid_mmm" / "report" / "fonts"
RELEASE = "https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip"
ZIP_SHA256 = "9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e"
MEMBERS = {
    "extras/ttf/Inter-Regular.ttf": "Inter-Regular.ttf",
    "extras/ttf/Inter-SemiBold.ttf": "Inter-SemiBold.ttf",
    "extras/ttf/Inter-Bold.ttf": "Inter-Bold.ttf",
    "extras/ttf/Inter-ExtraBold.ttf": "Inter-ExtraBold.ttf",
    "extras/ttf/InterDisplay-Bold.ttf": "InterDisplay-Bold.ttf",
    "extras/ttf/InterDisplay-ExtraBold.ttf": "InterDisplay-ExtraBold.ttf",
    "LICENSE.txt": "OFL.txt",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--zip", type=Path, required=True, help=f"the release zip ({RELEASE})")
    a = p.parse_args(argv)
    got = sha256(a.zip.read_bytes())
    if got != ZIP_SHA256:
        sys.exit(f"Stopped: {a.zip} has sha256 {got}, not the v4.1 release's {ZIP_SHA256}")
    FONTS.mkdir(parents=True, exist_ok=True)
    lines = []
    with zipfile.ZipFile(a.zip) as z:
        for member, name in MEMBERS.items():
            data = z.read(member)
            (FONTS / name).write_bytes(data)
            lines.append(f"{sha256(data)}  {name}")
    lines.append(f"# from {RELEASE} (sha256 {ZIP_SHA256})")
    (FONTS / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {len(MEMBERS)} files to {FONTS.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
