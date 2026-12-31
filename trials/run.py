"""Trial fits for two settings: Meridian's knots, and the sampler's target_accept.

    python trials/run.py list                 the names of all trials
    python trials/run.py NAME [NAME ...]      these trials, one after the other
    python trials/run.py knots | accept       every trial of one kind
    python trials/run.py --config FILE        the trials for a config that rapid-mmm init wrote
    python trials/run.py table FILE ...       the results in those files as one table
    add --small for very few draws, only to see that it runs

Each trial starts from the config `rapid-mmm init` writes and changes only the setting in its name.
A trial's result is one line starting with RESULT, also kept in trials/results.jsonl. The exports go to
a new temporary folder. The health limits are the product's own.
"""

from __future__ import annotations

import contextlib
import csv
import io
import json
import re
import sys
import tempfile
import time
import traceback
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
CONTROLS = {"c": ["promo"], "d": ["price", "promo_acv", "distribution_acv", "holiday", "temperature"],
            "f": ["price", "holiday"]}
ACCEPT = {"0.95": {}, "0.98": {"target_accept": 0.98}, "0.99": {"target_accept": 0.99},
          "0.99-tune3000": {"target_accept": 0.99, "tune": 3000}}
KNOTS = {"4weeks": 4, "10weeks": 10, "2weeks": 2}
HERE = Path(tempfile.mkdtemp(prefix="trials_"))


def names() -> dict[str, list[str]]:
    return {"knots": [*(f"meridian-c-{k}" for k in KNOTS), "meridian-d-asis", *(f"meridian-dnat-{k}" for k in KNOTS)],
            "accept": [f"{e}-{b}-{a}" for e, b in (("hb", "c"), ("hb", "d"), ("hb", "f"), ("pymc", "cnat"),
                                                   ("pymc", "dnat"), ("pymc", "fnat")) for a in ACCEPT]}


def quietly(what, *args) -> str | None:
    """None when it worked, or everything it printed with the error at the end."""
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = what(*args)
    except SystemExit as e:
        code = e.code
    except Exception:
        return said.getvalue() + traceback.format_exc()
    return said.getvalue() if code else None


def data(business: str, kind: str) -> Path:
    """A sample's weekly file in the temporary folder. `flat` gives business D's holiday each week's most
    common value in every region; `national` adds the regions up."""
    path = HERE / f"{business}_{kind}.csv"
    rows = list(csv.DictReader(open(ROOT / "data" / f"business_{business}" / "weekly.csv", encoding="utf-8", newline="")))
    if kind == "flat":
        weeks: dict[str, Counter] = {}
        for r in rows:
            weeks.setdefault(r["date"], Counter())[r["holiday"]] += 1
        for r in rows:
            r["holiday"] = weeks[r["date"]].most_common(1)[0][0]
    if kind == "national":
        summed = ["revenue", *(c for c in rows[0] if c.endswith("_spend"))]
        weeks_rows: dict[str, list] = {}
        for r in rows:
            weeks_rows.setdefault(r["date"], []).append(r)
        rows = [{"date": w, **{c: sum(float(r[c]) for r in g) for c in summed},
                 **{c: sum(float(r[c]) for r in g) / len(g) for c in CONTROLS[business]}} for w, g in weeks_rows.items()]
    with open(path, "w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, list(rows[0]))
        out.writeheader()
        out.writerows(rows)
    return path


def initial(engine: str, business: str, kind: str) -> dict:
    """The config init writes for this data."""
    from rapid_mmm import cli
    out = HERE / f"models_{business}_{kind}"
    if not out.exists():
        path = data(business, kind)
        header = path.read_text(encoding="utf-8").split("\n")[0].strip().split(",")
        failed = quietly(cli.main, ["init", str(path), "--date", "date", "--outcome", "revenue", "--channels",
                                    *(c for c in header if c.endswith("_spend")), "--controls", *CONTROLS[business],
                                    *([] if kind == "national" else ["--geo", "geo"]), "--currency", "CAD", "--out", str(out)])
        assert not failed, failed
    return json.loads((out / "configs" / f"{engine}.json").read_text(encoding="utf-8"))


def weeks_in(config: dict) -> int:
    from rapid_mmm import data_file
    date = config["coord_to_columns"]["time"]
    return len({r[date] for r in data_file.records(config["csv_path"], date)})


def fit(name: str, engine: str, config: dict, change: dict, small: bool) -> bool:
    from rapid_mmm import hb_export, meridian_export, pymc_export
    from rapid_mmm.results import MMMResults
    if small:
        change = {**change, **({"n_prior": 20, "n_chains": 2, "n_adapt": 30, "n_burnin": 10, "n_keep": 20}
                               if engine == "meridian" else {"draws": 20, "tune": 30, "chains": 2, "cores": 1})}
    config = {**config, "sampling": {**(config.get("sampling") or {}), **change}}
    path, out = HERE / f"{name}.json", HERE / name
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    run = {"meridian": meridian_export, "pymc": pymc_export, "hb": hb_export}[engine].main_fit
    print(f"{name}: started", flush=True)
    t = time.time()
    failed = quietly(run, ["--config", str(path), "--out", str(out)])
    result = {"trial": name, "small": small, "seconds": round(time.time() - t), "sampling": config["sampling"],
              "knots": (config.get("model_spec") or {}).get("knots")}
    if failed:
        result["stopped"] = failed[-2500:]
    else:
        r = MMMResults.load(out)
        health = r.model_health()
        result |= {"verdict": health["verdict"], "warnings": health["warnings"],
                   "health": json.loads((out / "model_info.json").read_text(encoding="utf-8")).get("health"),
                   "returns": {c: [r.channel_roi(c)["roi"], *r.channel_roi(c)["roi_ci"]] for c in r.list_channels()}}
    line = json.dumps(result)
    with open(ROOT / "trials" / "results.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")
    print("RESULT " + line, flush=True)
    return not failed


def sample_trial(name: str, small: bool) -> bool:
    engine, business, arm = name.split("-", 2)
    if engine != "meridian":
        kind = "national" if business.endswith("nat") else "regional"
        return fit(name, engine, initial(engine, business[0], kind), ACCEPT[arm], small)
    config = initial(engine, business[0], "flat" if business == "dnat" else "regional")
    if arm != "asis":
        config["model_spec"] = {"knots": weeks_in(config) // KNOTS[arm]}
    return fit(name, engine, config, {}, small)


def own_trials(path: Path, small: bool) -> bool:
    config = json.loads(path.read_text(encoding="utf-8"))
    stem = re.sub(r"[^A-Za-z0-9]+", "_", path.resolve().parent.parent.name) or "own"
    if "coord_to_columns" in config:
        spec = config.get("model_spec") or {}
        every = [fit(f"meridian-{stem}-{k}", "meridian", {**config, "model_spec": {**spec, "knots": weeks_in(config) // n}},
                     {}, small) for k, n in KNOTS.items()]
    else:
        engine = path.stem
        assert engine in ("hb", "pymc"), "name the file hb.json or pymc.json, as init does"
        every = [fit(f"{engine}-{stem}-{a}", engine, config, change, small) for a, change in ACCEPT.items()]
    return all(every)


def table(files: list[Path]) -> None:
    rows = [json.loads(x) for f in files for x in f.read_text(encoding="utf-8").splitlines()]
    print("| Trial | Knots | Verdict | Divergent | Draws | R-hat | Bulk ESS | Minutes |\n|---|---|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda r: r["trial"]):
        h = r.get("health") or {}
        cells = [r["trial"], r["knots"] or "", r.get("verdict", "stopped"), h.get("divergences"), h.get("draws"),
                 h.get("max_r_hat"), h.get("min_ess_bulk"), round(r["seconds"] / 60)]
        print("| " + " | ".join("" if c is None else str(c) for c in cells) + " |")
    channels = {r["trial"]: r["returns"] for r in rows if "returns" in r}
    for name, returns in sorted(channels.items()):
        print(f"\n{name}: " + ", ".join(f"{c} {v[0]:.2f} ({v[1]:.2f} to {v[2]:.2f})" for c, v in returns.items()))


def main() -> int:
    asked = [a for a in sys.argv[1:] if a != "--small"]
    small, known = "--small" in sys.argv, names()
    if asked[:1] == ["--config"] and len(asked) == 2:
        print(f"files in {HERE}", flush=True)
        return 0 if own_trials(Path(asked[1]).resolve(), small) else 1
    if not asked or asked == ["list"]:
        print("\n".join(n for group in known.values() for n in group))
        return 0
    if asked[0] == "pick":                       # for GitHub: one job per trial
        print("trials=" + json.dumps([n for a in asked[1:] for n in known.get(a, [a])]))
        return 0
    if asked[0] == "table":
        table([Path(a) for a in asked[1:]])
        return 0
    chosen = [n for a in asked for n in known.get(a, [a])]
    unknown = [n for n in chosen if n not in sum(known.values(), [])]
    if unknown:
        print(f"no such trial: {', '.join(unknown)}")
        return 2
    print(f"files in {HERE}", flush=True)
    return 0 if all([sample_trial(n, small) for n in chosen]) else 1


if __name__ == "__main__":
    sys.exit(main())
