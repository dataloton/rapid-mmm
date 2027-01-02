"""Deliberate breaks for the statements a client sees (0.12.4).
Each one must make a test fail. Run it from the root of a fresh clone, never in
a working copy: it changes a source file, runs the tests and puts it back.

    python scripts/break_statements.py              all of them
    python scripts/break_statements.py 3 17         these ones
    python scripts/break_statements.py --count      only check that each one still applies

Needs the dev and report extras, and Node for the dashboard's. Prints one line for each, then the total."""
import pathlib, subprocess, sys, os, time
root = pathlib.Path.cwd().resolve(); only = {int(x) for x in sys.argv[1:] if x.isdigit()}; count = "--count" in sys.argv
dirty = subprocess.run(["git", "status", "--porcelain", "src"], cwd=root, capture_output=True, text=True).stdout
if dirty and not count: sys.exit("src/ has changes of its own: use a fresh clone")
R = "src/rapid_mmm/report/"; AP, DA, DR, BU, RD, RI = (R + x for x in ("appendix.py", "draw_appendix.py", "draw.py", "business.py", "data.py", "__init__.py"))
EN, FR = ("src/rapid_mmm/locales/%s.json" % x for x in ("en", "fr"))
D = "src/rapid_mmm/dashboard.py"; HT = "src/rapid_mmm/dashboard_assets/template.html"; CJ = "src/rapid_mmm/dashboard_assets/chartjs/chart.umd.min.js"
Z, W, N = "tests/test_zero_return.py", "tests/test_prepared_by.py", "tests/test_dashboard_offline.py"
G = "tests/test_dashboard_zero_return.py"
C, E, SH, XP = ("tests/test_%s.py" % x for x in ("client_statements", "dashboard_evidence", "shape_identification", "extrapolation"))
RES, HB, IN, CO = ("src/rapid_mmm/%s.py" % x for x in ("results", "hb_export", "i18n", "compare"))
JS = "src/rapid_mmm/dashboard_assets/app.js"
T = " ".join((C, E, SH, XP))
M = [
 # 1. the date column
 (RD, 'date_column = config["date_column"]', 'pass', "date_column", C),
 (RD, 'parse_dates=[c for c in header if c == date_column]', 'parse_dates=[date_column]', "date_column_the_file_lacks", C),
 # 2. slide 12
 (BU, '*([big] if big and big != best else [])', '*([big] if big else [])', "each_channel_once", C),
 # 3. why a channel can't be read
 (BU, 'if weakest.get("level") not in ("C", "D"):', 'if weakest.get("level") not in ("D",):', "", C),
 (BU, 'return {grades.IDENT_PRIOR: "barely"', 'return {grades.IDENT_PRIOR: "unknown"', "agree", C),
 (BU, 'return (idv.get("value") or {}).get("data_part") == "D"', 'return False', "gives_the_reason", C),
 (BU, 'key = why.pop() if len(why) == 1 else "other"', 'key = "barely"', "gives_the_reason", C),
 (BU, 'abs(self.weeks - 52 * years) <= 2', 'True', "whole_years", C),
 (BU, 'abs(self.weeks - 52 * years) <= 2', 'self.weeks == 52 * years', "whole_years", C),
 (AP, 'moves if pairs else None, f.narrowing(c))', 'moves if pairs else None)', "agree", C),
 (AP, '    if narrowing == "barely":\n        text = seq(text, t("dive.barely"))\n', '', "agree", C),
 (AP, 'if c not in named and f.narrowing(c) == "barely"]', 'if False]', "agree", C),
 (AP, 'if limits["barely"] else "")])', 'if any(f.narrowing(c) == "barely" for c in f.every) else "")])', "only_with_that_part", C),
 (EN, "=1 {, one year} other {, {years, spell} years}}", "other {, {years, spell} years}}", "whole_years", C),
 # 4. one measure
 (RD, 'x = at_median(r.channel_roi(c))', 'x = r.channel_roi(c)', "same_returns", C),
 (RES, 'out["mroi_median"] = quantile([m for _, m in pairs], 0.5)', 'out["mroi_median"] = mroi', "middle_of_the_draws", C),
 (RES, 'out["roi_median"] = quantile([v / c.spend for v in inc], 0.5)', 'out["roi_median"] = c.roi', "middle_of_the_draws", C),
 (RES, 'for k in ("roi", "mroi")\n', 'for k in ("roi",)\n', "middle_of_the_draws", C),
 (RES, 'if f"{k}_median" in row and row.get(k) is not None}}', 'if f"{k}_median" in row}}', "no_marginal_roi_isnt", "tests/test_dashboard_counts.py"),
 (RES, 'return [quantile([c.predict(s, d) for d in range(self.n_draws)], 0.5) for s in spend]', 'return [c.predict(s) for s in spend]', "uses_the_median", C),
 (BU, 'ys = m.results.middle_curve(c, xs)', 'ys = [m.results.channels[c].predict(x) for x in xs]', "uses_the_median", C),
 (AP, 'pts = list(zip((x for x, _ in pts), m.results.middle_curve(c, [x for x, _ in pts])))', 'pts = list(pts)', "uses_the_median", C),
 (AP, 'at_median(hb.results.for_geo(g).channel_roi(c))["roi"] for c in f.every} for g in geos}', 'hb.results.for_geo(g).channel_roi(c)["roi"] for c in f.every} for g in geos}', "uses_the_median", C),
 (AP, 'at_median(hb.results.for_geo(geo).channel_roi(c))["roi"]', 'hb.results.for_geo(geo).channel_roi(c)["roi"]', "uses_the_median", C),
 (D, '"roi": {n: at_median(r.channel_roi(n)) for', '"roi": {n: r.channel_roi(n) for', "todays_split_stays", C),
 (D, 'r.middle_curve(name, [c.spend])[0] if r.n_draws else c.incremental_outcome', 'c.incremental_outcome', "middle_of_the_draws", C),
 (CO, 'for c in channels], median=True)', 'for c in channels])', "ranks_and_quotes", E),
 (CO, 'shown = at_median if median else dict\n    names', 'shown = dict\n    names', "ranks_and_quotes", E),
 (JS, 'x.roi_median === undefined ? x.roi : x.roi_median', 'x.roi', "ranks_and_quotes", E),
 # 5. a plan that keeps today's split
 (D, 'if not free:', 'if False:', "moves_nothing", C),
 (D, 'if len(free) == 1:', 'if False:', "moves_nothing", C),
 (D, 'if key == GRADE_LIMIT:\n        by', 'if True:\n        by', "flat_limit", C),
 (D, 'still = _nothing_moves(o, key)', 'still = None', "todays_split_stays", C),
 (D, 'if still and c and not plans_differ(plans):', 'if False:', "todays_split_stays", C),
 # 6. slide 10 and names
 (DR, 'e, y = min(spots, key=covered)', 'e, y = spots[0]', "area_name", C),
 (DR, 'placed.append((e - w, y - 14, e, y + 4))', 'pass', "area_name", C),
 (IN, 'words = [ACRONYMS.get(w, w) for w in', 'words = [w for w in', "acronym", C),
 # 7. does media pay back
 (BU, 'share > 0.5 and', 'share >= 0.5 and', "half_the_spend", C),
 (BU, 'if self.grade[c] in ("C", "D"))', 'if self.grade[c] == "D")', "", C),
 (BU, 'if self.grade[c] in ("C", "D"))', 'if self.grade[c] not in ("A", "B"))', "without_grades", C),
 (BU, 'verdict = "weak" if f.weak_share() else', 'verdict =', "weak_grades", C),
 (BU, 'if weak := f.weak_share():', 'if weak := None:', "weak_grades", C),
 (BU, 'weak=bool(f.weak_share())', 'weak=False', "weak_grades", C),
 # the curve-shape check
 (RES, 'info.update({k: shape_texts(info[k])', 'info.update({k: info[k]', "todays_text", C),
 (RES, '     "large changes in spend rely partly on assumptions. This check', '     "returns near current spend are reliable. This check', "calls_a_return", C),
 (HB, 'large changes in spend "\n                       "rely', 'returns near current spend "\n                       "are reliable; large moves rely', "calls_a_return", C),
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
        if not failed and k: failed, more = go(T1, f"not ({k})"); passed += more      # then the rest of the file
    finally:
        p.write_text(t, encoding="utf-8", newline="\n")
    what = "SURVIVED" if not failed else "caught"
    tally[what] = tally.get(what, 0) + 1
    print(i, what, f.split("/")[-1], repr(new.strip()[:62]), "| by", failed[0][:120] if failed else f"nothing, {passed} passed", flush=True)
unbroken("after")
print(tally, f"{time.time() - start:.0f}s", flush=True)
