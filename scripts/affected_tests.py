"""List every test file a change can reach, following imports between modules.

Usage (from the repo root):
    python scripts/affected_tests.py                 # changes vs origin/main, plus uncommitted
    python scripts/affected_tests.py --base main     # another base
    python scripts/affected_tests.py --run           # run pytest on the list

A test is affected when it imports a changed module directly, or imports any
module that (through any chain of imports) imports a changed module. A change
to a test file selects that test file. A change outside src/ and tests/
(pyproject, conftest, CI) selects the full suite, because the reach can't be
traced.
"""
from __future__ import annotations

import argparse
import ast
import subprocess
import sys
from pathlib import Path

PACKAGE = "rapid_mmm"
SRC = Path("src") / PACKAGE
TESTS = Path("tests")
# Changes here can't be traced through imports, so they mean "run everything".
FULL_SUITE_TRIGGERS = ("pyproject.toml", "tests/conftest.py", "setup.cfg", "pytest.ini")


def module_name(path: Path) -> str:
    rel = path.relative_to(SRC.parent).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def imports_of(path: Path, own_module: str | None) -> set[str]:
    """Package modules imported by a file, including relative imports."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError):
        return set()
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level and own_module:
                pkg = own_module.split(".")
                if not path.name == "__init__.py":
                    pkg = pkg[:-1]
                pkg = pkg[: len(pkg) - (node.level - 1)]
                base = ".".join(pkg + ([base] if base else []))
            found.add(base)
            # "from rapid_mmm import x" may import the submodule x
            for alias in node.names:
                found.add(f"{base}.{alias.name}")
    # keep only our package, and every parent package of each name
    out: set[str] = set()
    for name in found:
        if name == PACKAGE or name.startswith(PACKAGE + "."):
            parts = name.split(".")
            for i in range(1, len(parts) + 1):
                out.add(".".join(parts[:i]))
    return out


def changed_files(base: str) -> list[str]:
    def git(*args: str) -> list[str]:
        res = subprocess.run(["git", *args], capture_output=True, text=True)
        if res.returncode != 0:
            sys.exit(f"git {' '.join(args)} failed: {res.stderr.strip()}")
        return [line.strip() for line in res.stdout.splitlines() if line.strip()]

    merge_base = git("merge-base", base, "HEAD")[0]
    names = set(git("diff", "--name-only", merge_base))          # committed + working tree
    names |= set(git("ls-files", "--others", "--exclude-standard"))  # new, untracked
    return sorted(n.replace("\\", "/") for n in names)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--run", action="store_true", help="run pytest on the selected files")
    args = ap.parse_args(argv)

    if not SRC.is_dir() or not TESTS.is_dir():
        sys.exit("Run this from the repo root (src/rapid_mmm and tests/ must exist).")

    changed = changed_files(args.base)
    if not changed:
        print("No changes against", args.base)
        return 0

    full = [c for c in changed if c in FULL_SUITE_TRIGGERS or c.startswith(".github/")]
    if full:
        print("Full suite: these changes can't be traced through imports:", ", ".join(full))
        return run(["tests"]) if args.run else 0

    # module -> modules it imports, within the package
    src_files = {module_name(p): p for p in SRC.rglob("*.py")}
    graph = {m: imports_of(p, m) & set(src_files) for m, p in src_files.items()}

    changed_mods = {module_name(Path(c)) for c in changed
                    if c.startswith(SRC.as_posix() + "/") and c.endswith(".py") and Path(c).exists()}
    # Deleted modules: anything that imported them is affected too.
    changed_mods |= {".".join(Path(c).with_suffix("").parts[1:]) for c in changed
                     if c.startswith(SRC.as_posix() + "/") and c.endswith(".py") and not Path(c).exists()}

    # every module that reaches a changed module through imports
    reach = set(changed_mods)
    grew = True
    while grew:
        grew = False
        for mod, deps in graph.items():
            if mod not in reach and deps & reach:
                reach.add(mod)
                grew = True
    # importing a package runs its __init__; a changed __init__ reaches its submodules' importers
    reach |= {m for m in src_files if any(m.startswith(r + ".") for r in changed_mods
                                          if src_files.get(r, Path()).name == "__init__.py")}

    # Tests (and the helper modules beside them) that name a changed file by path,
    # e.g. frozen records that hash their inputs, can't be traced through imports.
    changed_names = [c for c in changed if c.startswith(SRC.as_posix() + "/")]
    helpers = [p for p in TESTS.rglob("*.py") if not p.name.startswith("test_")]
    helpers += [p for p in Path("scripts").rglob("*.py")] if Path("scripts").is_dir() else []

    def names_a_changed_file(p: Path) -> bool:
        try:
            text = p.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            return False
        return any(c in text or Path(c).name in text for c in changed_names)

    hashing_helpers = {h.stem for h in helpers if names_a_changed_file(h)}

    selected = set()
    for t in sorted(TESTS.rglob("test_*.py")):
        if t.as_posix() in changed or imports_of(t, None) & reach:
            selected.add(t.as_posix())
        elif names_a_changed_file(t):
            selected.add(t.as_posix())
        elif hashing_helpers and any(h in t.read_text(encoding="utf-8-sig") for h in hashing_helpers):
            selected.add(t.as_posix())

    other = [c for c in changed if not (c.startswith(SRC.as_posix() + "/") or c.startswith(TESTS.as_posix() + "/"))]
    print(f"Changed modules: {', '.join(sorted(changed_mods)) or 'none'}")
    print(f"Modules that reach them: {len(reach)}")
    if other:
        print("Not traced (check by hand if they matter to tests):", ", ".join(other))
    print(f"\n{len(selected)} test files:")
    for s in sorted(selected):
        print("  ", s)
    if not selected:
        return 0
    return run(sorted(selected)) if args.run else 0


def run(targets: list[str]) -> int:
    cmd = [sys.executable, "-m", "pytest", "-q", *targets]
    print("\n" + " ".join(cmd))
    return subprocess.call(cmd)


if __name__ == "__main__":
    sys.exit(main())
