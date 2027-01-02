"""Start the wizard as a user would and go through its five screens.

    python breaks/mac_wizard.py OUT_FOLDER

It writes its own small data file, prints what each screen says, and keeps a
picture of each. Needs playwright with Chromium."""
import csv, datetime, math, os, pathlib, random, re, subprocess, sys, threading, time
from playwright.sync_api import sync_playwright

out = pathlib.Path(sys.argv[1]).resolve(); desk = out / "desk"; desk.mkdir(parents=True, exist_ok=True)
rng = random.Random(7); day = datetime.date(2024, 7, 15)
with open(desk / "shop.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["week", "region", "paid_search_spend", "tv_spend", "revenue", "promo"])
    for i in range(112):
        promo = int(rng.random() < .15)
        for region, size in (("north", 1.0), ("south", .7), ("west", 1.3), ("east", .9)):
            s, t = 2500 * size * rng.uniform(.5, 1.5), 4000 * size * rng.uniform(.2, 1.8)
            y = 60000 * size * (1 + .1 * math.sin(i / 52 * 6.28)) + 9 * s ** .8 + 7 * t ** .8 + 4000 * promo + rng.gauss(0, 1500)
            w.writerow([day + datetime.timedelta(7 * i), region, round(s, 2), round(t, 2), round(y, 2), promo])
env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
run = subprocess.Popen([sys.executable, "-m", "rapid_mmm.cli", "wizard"] if os.environ.get("AS_MODULE") else ["rapid-mmm", "wizard"],
                       cwd=desk, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
said = []; threading.Thread(target=lambda: [said.append(x) for x in run.stdout], daemon=True).start()
found = None
for _ in range(120):
    found = re.search(r"http://127\.0\.0\.1:\d+/\S*", "".join(said))
    if found or run.poll() is not None: break
    time.sleep(1)
print("TERMINAL\n" + re.sub(r"key=\S+", "key=...", "".join(said)), flush=True)
if not found: run.kill(); sys.exit("NO ADDRESS: the wizard printed no address within 2 minutes")
ok = False
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    def screen(n):
        pg.screenshot(path=out / f"screen{n}.png", full_page=True); print(f"\n=== SCREEN {n}\n" + pg.inner_text("main")[:1800], flush=True)
    def press(name, first=False, wait=300):
        at = pg.get_by_role("button", name=name); at = at.first if first else at
        at.wait_for(timeout=wait * 1000); at.click()
    try:
        pg.goto(found.group(0)); pg.locator("#name").wait_for(timeout=60000); screen(1)
        pg.fill("#name", "Test Person"); press("Check this computer")
        pg.get_by_role("button", name="Continue").wait_for(timeout=400000); screen(2); press("Continue")
        pg.get_by_role("button", name="Choose a file").wait_for(timeout=60000)
        with pg.expect_file_chooser() as fc: pg.get_by_role("button", name="Choose a file").click()
        fc.value.set_files(str(desk / "shop.csv")); pg.get_by_role("button", name="Save and check the data").wait_for(timeout=120000)
        for _ in range(12):        # the page is drawn again after each answer
            left = [x for x in pg.evaluate("[...document.querySelectorAll('main select')].map((s, i) => [i, s.value, (s.name || '') + (s.id || '')])")
                    if x[1] == ""]
            if not left: break
            i, _v, what = left[0]
            pg.locator("main select").nth(i).select_option("CAD" if "cur" in what else "control"); pg.wait_for_timeout(700)
        screen(3); press("Save and check the data")
        pg.get_by_role("button", name="Continue").first.wait_for(timeout=400000); screen(4); press("Continue", first=True)
        pg.wait_for_timeout(60000); screen(5)
        ok = not errs
    except Exception as e:
        print("STOPPED:", str(e)[:600]); screen("stopped")
    print("\nerrors on the page:", errs); b.close()
run.terminate()
try: run.wait(20)
except subprocess.TimeoutExpired: run.kill(); print("the wizard didn't stop when asked")
print("files written:", sorted(str(x.relative_to(desk)) for x in desk.rglob("*") if x.is_file()))
print("RESULT:", "all five screens" if ok else "NOT COMPLETE"); sys.exit(0 if ok else 1)
