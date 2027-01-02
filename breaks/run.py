"""Mutation checks for the changes on this branch. Run it in a clone, from its root.

    python breaks/run.py                          every break of every change
    python breaks/run.py server screens           only these parts
    python breaks/run.py --part 1/8               an eighth of them, for eight clones side by side
    python breaks/run.py --dry                    does every break fit the code? Runs no test
    python breaks/run.py --only 145.22 screens.3  just these, by the names it prints

It first runs the test files on the code as it is, and stops if one fails. Then, for each break,
it changes one place under src/rapid_mmm, runs the tests that should notice, and puts the file back.
breaks.json lists them, by issue, or as server and screens for the setup wizard. Numbers stay the same
from one run to the next, so a break whose code is gone is marked there and left out of the run.
A break that no test notices reads NOT NOTICED, and is repeated at the end.
Some breaks of the wizard leave a test waiting for ever: after 300 seconds that counts as noticed.

Never run two at once in the same clone. Afterwards `git status --short` should show nothing.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "src" / "rapid_mmm"
MINUTES = 30                # a break can also keep a test from ending
ENV = {**{k: v for k, v in os.environ.items() if k not in ("MMM_MODELS", "MMM_DATA_DIR", "RAPID_MMM_HOME")},
       "PYTHONPATH": "src", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "REQUIRE_NODE": "1"}


def text_of(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def tests(spec: str, stop_early: bool = True, seconds: int = MINUTES * 60) -> tuple[int, str]:
    """(pytest's exit code, its output) for "file" or "file|words in the tests' names"."""
    file, _, words = spec.partition("|")
    cmd = [sys.executable, "-m", "pytest", f"tests/{file}.py", "-q", "--tb=line", "-p", "no:cacheprovider",
           *(["-x"] if stop_early else []), *(["-k", words] if words else [])]
    try:
        p = subprocess.run(cmd, cwd=ROOT, env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=seconds)
    except subprocess.TimeoutExpired:
        return -1, f"no answer after {seconds} seconds"
    return p.returncode, p.stdout.decode("utf-8", errors="replace")


def noticed(b: dict) -> str | None:
    """The first test that fails on the changed code, or None. The nearest tests run first, then the whole files."""
    path = CODE / b["file"]
    kept = path.read_bytes()
    path.write_bytes(text_of(path).replace(b["old"], b["new"]).encode("utf-8"))
    try:
        for spec in [*b["nearest"], *b["then"]]:
            code, out = tests(spec, seconds=b.get("seconds", MINUTES * 60))
            if code == -1 and "seconds" in b:
                return f"{spec}: {out}"
            if code == 5:                                   # no test has these words in its name
                return f"?? no test for {spec}"
            if code:
                return next((x for x in out.splitlines() if x.startswith(("FAILED", "ERROR"))),
                            f"?? {spec}: exit {code}, {out.strip()[-200:]}")[:200]
        return None
    finally:
        path.write_bytes(kept)


def files_of(breaks: list[dict]) -> list[str]:
    return sorted({spec.split("|")[0] for b in breaks for spec in [*b["nearest"], *b["then"]]})


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("issues", nargs="*", help="for example 145, server or screens; none means all of them")
    p.add_argument("--part", default="1/1", help="which part of how many, for example 2/4")
    p.add_argument("--only", nargs="+", help="just these breaks, for example 145.3 screens.120")
    p.add_argument("--dry", action="store_true", help="only check that each break fits the code")
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")      # also when it goes to a file on Windows
    lists = json.loads((ROOT / "breaks" / "breaks.json").read_text(encoding="utf-8"))
    every = [{"name": f"{issue}.{n}", **b} for issue in args.issues or lists for n, b in enumerate(lists[issue], 1)
             if "gone" not in b]

    wrong = [f"{b['name']} fits {n} times: {b['what']}" for b in every
             if (n := text_of(CODE / b["file"]).count(b["old"])) != 1]
    wrong += [f"no file tests/{f}.py" for f in files_of(every) if not (ROOT / "tests" / f"{f}.py").is_file()]
    print("\n".join([*wrong, f"{len(every)} breaks, {len(wrong)} problems"]), flush=True)
    if args.dry or wrong:
        return bool(wrong)

    part, of = (int(x) for x in args.part.split("/"))
    mine = [b for b in every if b["name"] in args.only] if args.only else every[part - 1::of]
    has_pymc = importlib.util.find_spec("pymc_marketing") is not None
    left_out = [b for b in mine if b.get("needs") == "pymc-marketing" and not has_pymc]
    mine = [b for b in mine if b not in left_out]
    for file in files_of(mine):
        t = time.time()
        code, out = tests(file, stop_early=False)
        print(f"as it is: {file}: {out.strip().splitlines()[-1]} [{time.time() - t:.0f} s]", flush=True)
        if code:
            print(out[-3000:])
            return 1

    missed, unclear = [], []
    for b in mine:
        t = time.time()
        by = noticed(b)
        said = "NOT NOTICED" if by is None else "UNCLEAR" if by.startswith("??") else "noticed"
        (missed if by is None else unclear if by.startswith("??") else []).append(b)
        print(f"{b['name']:10} {said} {time.time() - t:4.0f} s  {b['what']}{f'  <- {by}' if by else ''}", flush=True)
    print(f"\n{'These' if args.only else 'Part ' + args.part}: {len(mine) - len(missed) - len(unclear)} of {len(mine)} noticed.")
    if left_out:
        print(f"{len(left_out)} not run, since they need PyMC-Marketing: {', '.join(b['name'] for b in left_out)}.")
    for title, some in (("NOT NOTICED", missed), ("UNCLEAR", unclear)):
        for b in some:
            print(f"{title} {b['name']} ({b['file']}): {b['what']}")
    return bool(missed or unclear)


if __name__ == "__main__":
    sys.exit(main())
