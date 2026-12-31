"""Deliberate breaks for the dashboard of a model with no return above zero, after the fifth commit.
Each one must make a test fail. Run it from the root of a fresh clone, never in
a working copy: it changes a source file, runs the tests and puts it back.

    python scripts/break_dashboard.py              all of them
    python scripts/break_dashboard.py 3 17         these ones
    python scripts/break_dashboard.py --count      only check that each one still applies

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
T = G
M = [
 # the dashboard of a model with nothing above zero
 (D, 'for m, x in best.items() if x["roi"] > 0}', 'for m, x in best.items()}', "none_is_above", G),
 (D, 'for m, x in best.items() if x["roi"] > 0}', 'for m, x in best.items() if x["roi"] >= 0}', "none_is_above", G),
 (D, 'for m, x in best.items() if x["roi"] > 0}', 'for m, x in best.items() if x["roi"] > 1.5}', "one_channel", G),
 (D, 'part = bool(tops and none)', 'part = False', "beside_the_others", G),
 (D, 'part = bool(tops and none)', 'part = bool(none)', "none_is_above", G),
 (D, 'n=len(tops), part=part, models=J(tops))', 'n=len(tops), part=part, models=J(names))', "beside_the_others", G),
 (D, 'if top["incremental_outcome"] <= 0 else t(', 'if top["incremental_outcome"] < 0 else t(', "none_is_above", G),
 (D, 'if top["incremental_outcome"] <= 0 else t(', 'if top["incremental_outcome"] == 0 else t(', "none_is_above", G),
 (D, 't("dash.no_contribution", named=len(names) > 1,', 't("dash.no_contribution", named=False,', "beside_the_others", G),
 (D, 'model=L(m), outcome=called(m)) \\', 'model=L(m), outcome=word("revenue")) \\', "own_name", G),
 (D, 'or not o["optimizer"]["unallocated"]', 'or True', "none_is_above", G),
 (D, 'add["scenario_spend"] > add["current_spend"] * (1 + 1e-6) or', 'False or', "one_channel", G),
 (D, 'unspent=money(o["optimizer"]["unallocated"], cur)', 'unspent=money(delta, cur)', "none_is_above", G),
 (FR, "n'augmenterait aucun canal et laisserait {unspent}", "n'augmenterait aucun canal et laisserait {moved}", "both_languages", G),
 (D, 'pm[m]["roi"].items() if x["roi"] > 0}', 'pm[m]["roi"].items()}', "none_is_above", G),
 (D, 'pm[m]["roi"].items() if x["roi"] > 0}', 'pm[m]["roi"].items() if x["roi"] >= 0}', "one_channel", G),
 (D, 'pm[m]["roi"].items() if x["roi"] > 0}', 'pm[m]["roi"].items() if m in tops}', "left_out_of", G),
 (D, 'for n, x in rois.items() if x.get("curve_shape")', 'for n, x in pm[m]["roi"].items() if x.get("curve_shape")', "left_out_of", G),
 (D, 'ratio = {n: x["mroi"] / x["roi"] for n, x in rois.items()', 'ratio = {n: x["mroi"] / x["roi"] for n, x in pm[m]["roi"].items() if x["roi"]', "left_out_of", G),
 (D, 'for m in none], "or")', 'for m in none])', "beside_the_others", G),
 (D, 'i18n.join([L(m) for m in none], "or")', 'i18n.join([L(m) for m in names], "or")', "beside_the_others", G),
 (D, 't("dash.top_none", n=len(none),', 't("dash.top_none", n=2,', "several_models", G),
 (D, 't("dash.top_none", n=len(none),', 't("dash.top_none", n=1,', "several_models", G),
 (EN, "=2 {either model} other {any model}", "=2 {both models} other {every model}", "several_models", G),
 (FR, ", quel que soit le modèle", " dans tous les modèles", "several_models", G),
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
