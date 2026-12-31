"""Deliberate breaks for the zero return, the "prepared by" line and the offline dashboard.
Each one must make a test fail. Run it from the root of a fresh clone, never in
a working copy: it changes a source file, runs the tests and puts it back.

    python scripts/break_cover.py              all of them
    python scripts/break_cover.py 3 17         these ones
    python scripts/break_cover.py --count      only check that each one still applies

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
T = Z + " " + W + " " + N + " " + G
M = [
 # a return of zero or less: slide 10
 (BU, "if f.roi_mid[c] < 0.05]", "if f.roi_mid[c] < 0]", "bottom_edge", Z),
 (BU, "if f.roi_mid[c] < 0.05]", "if f.roi_mid[c] <= 0.1]", "small_return", Z),
 (BU, "for c in f.channels if c not in edge)])", "for c in f.channels)])", "bottom_edge", Z),
 (BU, "*([[\"\", t(\"map.off_scale\", names=f.lows(edge), n=len(edge))]] if edge else []),", "", "bottom_edge", Z),
 (BU, "names=f.lows(edge), n=len(edge))", "names=f.lows(edge), n=1)", "bottom_edge", Z),
 # the stop
 (BU, "if f.channels and max(f.roi_mid.values()) <= 0:", "if f.channels and max(f.roi_mid.values()) == 0:", "stops", Z),
 (BU, "if f.channels and max(f.roi_mid.values()) <= 0:", "if f.channels and max(f.roi_mid.values()) < 0:", "stops", Z),
 (BU, "if f.channels and max(f.roi_mid.values()) <= 0:", "if f.channels and min(f.roi_mid.values()) <= 0:", "enough", Z),
 # slide 12
 (BU, "\"ymax\": ymax if ymax or ymin else 1,", "\"ymax\": ymax,", "flat_line", Z),
 (BU, "**({\"ymin\": ymin} if ymin else {}),", "", "below_zero", Z),
 (BU, "ymax, ymin = max(ymax, max(ys)), min(ymin, min(ys))", "ymax, ymin = max(ymax, max(ys)), 0.0", "below_zero", Z),
 (BU, "if abs(v) > (ymax - ymin) / 20)],", "if True)],", "flat_line", Z),
 (DR, "return gy1 - (v - low) / (Y - low) * (gy1 - gy0)", "return gy1 - v / (Y - low) * (gy1 - gy0)", "below_zero", Z),
 (DR, "xmin=0.0, xmax=X, ymin=low, ymax=Y,", "xmin=0.0, xmax=X, ymin=0.0, ymax=Y,", "below_zero", Z),
 # the channel's page
 (AP, "\"dive.next_zero\" if max(nxt, avg) < 0.005 else", "\"dive.next_zero\" if max(nxt, avg) < 0 else", "room_to_grow", Z),
 (AP, "\"dive.next_zero\" if max(nxt, avg) < 0.005 else", "\"dive.next_zero\" if min(nxt, avg) < 5 else", "own_sentence", Z),
 (AP, "same=fmt.ratio(nxt) == fmt.ratio(avg),", "same=True,", "room_to_grow", Z),
 (AP, "or (0.0 if ymin else 1)", "or 1", "below_zero", Z),
 (AP, "curve[\"ymin\"] = ymin * 1.08", "curve[\"ymin\"] = 0.0", "below_zero", Z),
 (AP, "curve[\"yticks\"] += [[-x, fmt.tick(-x)]", "curve[\"yticks\"] += [[-x, fmt.tick(x)]", "below_zero", Z),
 (DA, "return gy1 - (max(low, v) - low) / (Y - low) * (gy1 - gy0)", "return gy1 - max(0.0, v) / (Y - low) * (gy1 - gy0)", "below_zero", Z),
 (DA, "\"y\": [max(low, v) for v in se[\"y\"]],", "\"y\": [max(0.0, v) for v in se[\"y\"]],", "below_zero", Z),
 (FR, "comme la moyenne} other {, contre {average} en moyenne}}", "comme la moyenne} other {, comme la moyenne}}", "room_to_grow", Z),
 # the "prepared by" line
 (RI, "    if who:\n", "    if who and who[\"email\"]:\n", "names_who", W),
 (RI, "    if unread:\n        notes.append(unread)\n", "", "cant_be_read", W),
 (RD, "return ({\"name\": name, \"email\": email} if name else None), \"\"", "return {\"name\": name, \"email\": email}, \"\"", "without_a_name", W),
 (RD, "return ({\"name\": name, \"email\": email} if name else None), \"\"", "return ({**saved, \"name\": name, \"email\": email} if name else None), \"\"", "nothing_else", W),
 (RD, "path.read_text(encoding=\"utf-8-sig\")", "path.read_text(encoding=\"utf-8\")", "byte_order", W),
 (RD, "\" \".join((saved.get(k) or \"\").split())", "(saved.get(k) or \"\")", "names_who", W),
 (RD, "    except FileNotFoundError:\n        return None, \"\"\n    except (OSError, ValueError, AttributeError):", "    except (OSError, ValueError, AttributeError):", "without_a_name", W),
 (RD, "except (OSError, ValueError, AttributeError):\n        return None, (f'the cover", "except (OSError, ValueError):\n        return None, (f'the cover", "cant_be_read", W),
 (DR, "if who[\"email\"] else []", "", "names_who", W),
 (DR, "c.runs(R, 64 + 25 + 11, CW,", "c.runs(R, 64 + 14, CW,", "long_name", W),
 (DR, "16, lh=1.4, anchor=\"end\")", "16, lh=1.4)", "long_name or every_format", W),
 (DR, "R - cw - text_width(\" \", \"r\", 16), 64 + 25,", "R - cw, 64 + 25,", "the_space", W),
 (FR, "\"text\": \"préparé par\"", "\"text\": \"prepared by\"", "names_who", W),
 # the dashboard contacts nobody
 (HT, "<script id=\"chart-js\">\n/*__CHART_JS__*/\n</script>", "<script src=\"https://cdn.jsdelivr.net/npm/chart.js@4.6.2/dist/chart.umd.min.js\"></script>", "network_blocked", N),
 (HT, "default-src 'none'; script-src 'unsafe-inline';", "default-src 'none'; connect-src *; script-src 'unsafe-inline';", "told_to_block", N),
 (HT, "/*__MMM_JS__*/", "/*__MMM_JS__*/\nnew Image().src = \"https://example.com/a.png\";", "network_blocked", N),
 (CJ, "Chart.js v4.6.2", "Chart.js v4.6.3", "released_file", N),
 (D, "for name in (\"chartjs\", \"kurkle-color\"))", "for name in (\"chartjs\",))", "released_file", N),
 # the dashboard of a model with nothing above zero
 (D, 'for m, x in best.items() if x["roi"] > 0}', 'for m, x in best.items()}', "none_is_above", G),
 (D, 'for m, x in best.items() if x["roi"] > 0}', 'for m, x in best.items() if x["roi"] >= 0}', "none_is_above", G),
 (D, 'for m, x in best.items() if x["roi"] > 0}', 'for m, x in best.items() if x["roi"] > 1.5}', "one_channel", G),
 (D, 'part = bool(tops and none)', 'part = False', "beside_the_others", G),
 (D, 'part = bool(tops and none)', 'part = bool(none)', "none_is_above", G),
 (D, 't("dash.top_none", n=len(none), part=part, models=J(none))', 't("dash.top_none", n=1, part=part, models=J(none))', "every_model", G),
 (D, 't("dash.top_none", n=len(none), part=part, models=J(none))', 't("dash.top_none", n=len(none), part=part, models=J(names))', "beside_the_others", G),
 (D, 'n=len(tops), part=part, models=J(tops))', 'n=len(tops), part=part, models=J(names))', "beside_the_others", G),
 (D, 'if top["incremental_outcome"] <= 0 else t(', 'if top["incremental_outcome"] < 0 else t(', "none_is_above", G),
 (D, 'if top["incremental_outcome"] <= 0 else t(', 'if top["incremental_outcome"] == 0 else t(', "none_is_above", G),
 (D, 't("dash.no_contribution", named=len(names) > 1,', 't("dash.no_contribution", named=False,', "beside_the_others", G),
 (D, 'model=L(m), outcome=called(m)) \\', 'model=L(m), outcome=word("revenue")) \\', "own_name", G),
 (D, 'if lines and m in tops:', 'if lines:', "none_is_above", G),
 (D, 'if lines and m in tops:', 'if lines and False:', "one_channel", G),
 (D, 'or not o["optimizer"]["unallocated"]', 'or True', "none_is_above", G),
 (D, 'add["scenario_spend"] > add["current_spend"] * (1 + 1e-6) or', 'False or', "one_channel", G),
 (D, 'unspent=money(o["optimizer"]["unallocated"], cur)', 'unspent=money(delta, cur)', "none_is_above", G),
 (FR, "n'augmenterait aucun canal et laisserait {unspent}", "n'augmenterait aucun canal et laisserait {moved}", "both_languages", G),
 (BU, ' If the result is right, show it on "\n                      "the dashboard instead.")', '")', "stop", Z),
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
