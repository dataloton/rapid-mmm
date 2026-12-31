"""Deliberate breaks for the layout of slides 10, 12 and 16.
Each one must make a test fail. Run it from the root of a fresh clone, never in
a working copy: it changes a source file, runs the tests and puts it back.

    python scripts/break_layouts.py              all of them
    python scripts/break_layouts.py 3 17         these ones
    python scripts/break_layouts.py --count      only check that each one still applies

Needs the dev and report extras. Prints one line for each, then the total."""
import pathlib, subprocess, sys, os, time
root = pathlib.Path.cwd().resolve(); only = {int(x) for x in sys.argv[1:] if x.isdigit()}; count = "--count" in sys.argv
dirty = subprocess.run(["git", "status", "--porcelain", "src"], cwd=root, capture_output=True, text=True).stdout
if dirty and not count: sys.exit("src/ has changes of its own: use a fresh clone")
R = "src/rapid_mmm/report/"; LA, AP, DA, DR, BU = (R + x for x in ("layout.py", "appendix.py", "draw_appendix.py", "draw.py", "business.py"))
FR = "src/rapid_mmm/locales/fr.json"
T = "tests/test_slide_layout.py"
M = [
 # slide 10: no heading with nothing under it
 (BU, "*([[t(\"map.so_what\"), seq(*so)]] if so else [])", "*([[t(\"map.so_what\"), seq(*so)]] if so or not f.missing else [])", "slide_10", T),
 (BU, "*([[t(\"map.so_what\"), seq(*so)]] if so else [])", "*([])", "slide_10", T),
 # slide 12: a note of two lines, and the last figure under the axis
 (DR, "gy0, gy1 = top + 70, top + h - 90 - more", "gy0, gy1 = top + 70, top + h - 90", "slide_12", T),
 (DR, "more = max(Canvas()", "more = min(Canvas()", "slide_12", T),
 (DR, "w - 36, note, 16, lh=1.35) for note in notes) - 16 * 1.35", "w - 36, note, 16, lh=1.35) for note in notes)", "slide_12", T),
 (DR, "\"end\" if v == X else \"middle\")", "\"middle\")", "slide_12", T),
 (DR, "gy1 + 54, w - 36, notes[i], 16, lh=1.35)", "gy1 + 54, w - 36, notes[0], 16, lh=1.35)", "slide_12", T),
 (DR, "gy1 + 54, w - 36, notes[i], 16, lh=1.35)", "gy1 + 54, w - 36, notes[i], 14, lh=1.35)", "slide_12", T),
 # slide 16: a card for each region
 (DA, "    if cols > 4 or not all(", "    if False and not all(", "every_region", T),
 (DA, "    if cols > 4 or not all(", "    if cols > 3 or not all(", "stay_as_they_were", T),
 (DA, "        cols = 3\n    rows", "        cols = 4\n    rows", "every_region", T),
 (DA, "    if low:                 #", "    if False:               #", "every_region", T),
 (DA, "(rows - 1) * gap + (below + note if note else 0) > bottom - y", "(rows - 1) * gap > bottom - y", "missing_model", T),
 (DA, "- (rows - 1) * gap - (below + note if note else 0)\n", "- (rows - 1) * gap\n", "missing_model", T),
 (DA, "fits = rh >= 74 + more", "fits = True", "sooner or missing_model", T),
 (DA, "fits = rh >= 74 + more", "fits = rh >= 74", "sooner", T),
 (DA, "sub_x, sub_y = left + text_width(share, \"dxb\", 40) + 12, base", "sub_x, sub_y = left, base", "every_region", T),
 (DA, "ry + (rh - more) / 2 - 16,", "ry + rh / 2 - 16,", "room_for_two", T),
 (DA, "c.text(left, base, share, 40, \"dxb\", TEAL)", "c.text(left, base, share, 34, \"dxb\", TEAL)", "every_region", T),
 (DA, "        c.text(left, base, share, 40, \"dxb\", TEAL)\n", "        c.text(sub_x, sub_y, sub, 14, \"r\", MUTED)\n        c.text(left, base, share, 40, \"dxb\", TEAL)\n", "stay_as_they_were", T),
 (DA, "return y + rows * (rh + gap) - gap + below, fits", "return y + rows * (rh + gap) - gap, fits", "missing_model", T),
 # a name on two lines
 (DA, "more = 20 if any(len(name) > 1 for name in lines) else 0", "more = 0", "room_for_two", T),
 (DA, "sub_x, sub_y = left, ry + 120 + more", "sub_x, sub_y = left, ry + 120", "row_of_four", T),
 (DA, "c.text(left, name_y + 20 * k, line, 17,", "c.text(left, name_y, line, 17,", "room_for_two", T),
 (DA, "or not all(two_lines(name, \"b\", 17, width(cols, gap) - 36) for name in names)", "or False", "row_of_four", T),
 (LA, "re.finditer(\"[ …-]\", s)", "re.finditer(\"[ …]\", s)", "takes_two_lines", T),
 (LA, "re.finditer(\"[ …-]\", s)", "re.finditer(\"[…-]\", s)", "takes_two_lines", T),
 (LA, "key=lambda h: max(text_width(part, w, size) for part in h)", "key=lambda h: -text_width(h[0], w, size)", "takes_two_lines", T),
 (LA, "return list(best) if best and all(text_width(part, w, size) <= width for part in best) else None", "return list(best) if best else None", "too_long", T),
 # the shared card
 (AP, "REGION_CARDS = 18 ", "REGION_CARDS = 15 ", "every_region", T),
 (AP, "for most in range(REGION_CARDS, 2, -3):", "for most in range(REGION_CARDS, 2, -20):", "sooner", T),
 (AP, "[most - 1:] if len(totals) > most else []", "[most:] if len(totals) > most else []", "shared_card", T),
 (AP, "key=lambda g: (-totals[g][1], g)", "key=lambda g: (totals[g][1], g)", "shared_card", T),
 (AP, "sum(totals[g][0] for g in small), sum(totals[g][1] for g in small)))", "sum(totals[g][0] / totals[g][1] for g in small) / len(small) * sum(totals[g][1] for g in small), sum(totals[g][1] for g in small)))", "divides_the_totals or real_run", T),
 (AP, "t(\"a1.other_regions\", n=len(small))", "t(\"a1.other_regions\", n=len(small) - 1)", "shared_card", T),
 (FR, " autres régions\"", " régions\"", "real_run", T),
 # a name too long for two lines
 (LA, "or mine in shown.values() or", "or False or", "read_the_same or told_apart", T),
 (LA, "mine in [cut(j, step) for j in long if j != i]", "False", "read_the_same", T),
 (LA, "most = len(name) - 1 - (0 if last else len(end))", "most = len(name) - 1", "own_letters", T),
 (LA, "f\" {i + 1}\"]", "\"\"]", "told_apart", T),
]
if count:
    bad = [(i, f, (root / f).read_text(encoding="utf-8").count(old), old[:90]) for i, (f, old, new, k, _) in enumerate(M) if (root / f).read_text(encoding="utf-8").count(old) != 1]
    print(len(M), "mutations; not found once:", *bad, sep="\n"); sys.exit()
os.environ.update(PYTHONPATH=str(root / "src"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
sys.dont_write_bytecode = True
os.chdir(root); sys.path[:0] = [str(root / "src"), str(root / "tests"), str(root / "scripts")]
import contextlib, importlib, io, pytest

class Names:
    """What failed, by name, and how many passed."""
    def __init__(self): self.failed, self.passed = [], 0
    def pytest_runtest_logreport(self, report):
        if report.failed: self.failed.append(report.nodeid.split("::", 1)[-1])
        elif report.when == "call" and report.passed: self.passed += 1
    def pytest_collectreport(self, report):
        if report.failed: self.failed.append("COLLECTION " + str(report.longrepr)[-200:])

def go(tests, k):
    """One pytest run in this process, with the package read again from disk."""
    for m in [m for m, v in list(sys.modules.items()) if m.split(".")[0] in ("rapid_mmm", "meridian_mcp", "conftest")
              or str(getattr(v, "__file__", "") or "").startswith(str(root))]:
        del sys.modules[m]
    importlib.invalidate_caches()
    names = Names()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        pytest.main([*tests.split(), "-q", "-x", "-p", "no:cacheprovider", "--tb=no", *(["-k", k] if k else [])], plugins=[names])
    import rapid_mmm
    assert str(root) in rapid_mmm.__file__, rapid_mmm.__file__
    return names.failed, names.passed

def unbroken(when):
    failed, passed = go(T, "")
    print(f"unbroken copy {when}: {T}: {passed} passed", f"FAILED {failed}" if failed or not passed else "", flush=True)
    return failed or not passed

start, tally = time.time(), {}
FIRST = {}
if unbroken("before"): sys.exit("the unbroken copy fails, so no mutation was run")
for i, (f, old, new, k, T1) in enumerate(M):
    k = FIRST.get(i, k)
    if only and i not in only: continue
    p = root / f; t = p.read_text(encoding="utf-8"); n = t.count(old)
    if n != 1: print(f"{i} SKIPPED, found {n}: {f} {old[:60]!r}", flush=True); tally["skipped"] = tally.get("skipped", 0) + 1; continue
    try:
        p.write_text(t.replace(old, new), encoding="utf-8", newline="\n"); failed, passed = go(T1, k)
        if not failed: failed, more = go(T1, f"not ({k})"); passed += more      # then the rest of the file
    finally:
        p.write_text(t, encoding="utf-8", newline="\n")
    what = "SURVIVED" if not failed else "caught"
    tally[what] = tally.get(what, 0) + 1
    print(i, what, f.split("/")[-1], repr(new.strip()[:62]), "| by", failed[0][:120] if failed else f"nothing, {passed} passed", flush=True)
unbroken("after")
print(tally, f"{time.time() - start:.0f}s", flush=True)
