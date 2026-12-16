"""Import multi-touch attribution (MTA) as cross-check evidence for the MMMs.

    rapid-mmm-import-mta --paths paths.csv --spend spend.csv --mapping mapping.json --out exports/mta
    rapid-mmm-import-mta --attributed attributed.csv --mapping mapping.json --out exports/mta

Two inputs:

- **Raw paths** (``--paths``): one row per distinct path with columns
  ``path`` (channels separated by ``>``), ``conversions``, ``revenue`` and,
  optionally, ``non_conversions`` (journeys along that path that didn't
  convert). Attribution is computed here by four methods: last-click,
  linear, Markov-chain removal effect and Shapley. ``--spend`` (``channel,
  spend``) is required, since ROAS needs it.
- **Pre-attributed** (``--attributed``): ``channel, model,
  attributed_conversions, attributed_revenue, spend``, as exported by an
  analytics tool; ``model`` is the attribution method.

``--mapping`` (JSON) maps MTA channel names to MMM channels, e.g.
``{"google_ads": "search", "bing": "search", "meta": "social", "email":
null}``. Several MTA channels may map to one MMM channel; channels mapped to
null, or left out of a mapping, are listed as "not in the MMMs".

Methods, briefly:

- last-click: each conversion to the path's last channel.
- linear: each conversion split equally over the path's touchpoints.
- Markov: a first-order chain over start, channels, conversion and null
  (no conversion). A channel's removal effect is 1 - P(conversion with the
  channel removed) / P(conversion); conversions are shared in proportion to
  removal effects, and revenue by the same shares. Without non-converting
  paths every journey converts, so removal effects are inflated: the method
  is then named "markov (no non-converting paths — inflated)" wherever its
  numbers appear.
- Shapley: the coalition value v(S) is the conversion rate (or revenue per
  journey) of journeys that use only channels in S, so non-converting
  journeys count. Exact over every coalition, up to 12 channels. Values sum
  to the overall rate; times the number of journeys they share out the
  total. A channel with a negative value gets no credit (with a warning).
  Without non-converting journeys every rate is 1, so it falls back to v(S)
  = conversions of paths within S, named "Shapley (path-level, equivalent to
  deduplicated linear)": that game is a sum of one unanimity game per path,
  so each path's conversions are split equally over its distinct channels.

Standard library only. The output folder (``"kind": "mta"``) is evidence,
not an MMM: the server lists it and uses it in get_mta_crosscheck and
compare_models, never in agreement verdicts.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from .errors import InternalError, UserValueError
from .textfiles import open_text, write_text

LAST_CLICK, LINEAR, MARKOV, SHAPLEY = "last_click", "linear", "markov", "shapley"
MARKOV_INFLATED = "markov (no non-converting paths — inflated)"
SHAPLEY_PATH_LEVEL = "Shapley (path-level, equivalent to deduplicated linear)"
SHAPLEY_MAX_CHANNELS = 12
SEP = ">"


# ----------------------------------------------------------------- reading

def parse_path(text: str) -> tuple[str, ...]:
    steps = tuple(s.strip() for s in text.split(SEP))
    if not steps or any(not s for s in steps):
        raise UserValueError(
            what=f"can't read path {text!r}.",
            why=f"channels in a path are separated by '{SEP}', and every step needs a channel name.",
            next_step=f"write the path as channel names joined by '{SEP}', e.g. \"search{SEP}social\", "
                      "with no empty steps.")
    return steps


def _num(row: dict, col: str, where: str, default=None) -> float:
    v = row.get(col)
    if v in (None, ""):
        if default is not None:
            return default
        raise UserValueError(
            what=f"{where}: missing {col}.",
            why=f"every row needs a value for {col}.",
            next_step=f"fill in {col} on that line (0 if there were none).")
    try:
        x = float(v)
    except ValueError:
        raise UserValueError(
            what=f"{where}: {col} {v!r} isn't a number.",
            why=f"{col} is read as a number.",
            next_step=f"write {col} as a plain number on that line, without currency signs, "
                      "thousands separators or text.") from None
    if x < 0:
        raise UserValueError(
            what=f"{where}: {col} is negative.",
            why=f"{col} is a count or an amount, which can't be below 0.",
            next_step=f"correct {col} on that line to 0 or more.")
    return x


def _rows(path: str | Path) -> list[dict]:
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise UserValueError(
            what=f"{path} has no rows.",
            why="the MTA import reads its data from the rows below the header.",
            next_step="check you gave the right file, and that it was exported with its data.")
    return rows


def read_paths(path: str | Path) -> tuple[list[dict], bool]:
    """Rows of {path, conversions, revenue, non_conversions}; also whether
    the file has non-converting journeys at all."""
    raw = _rows(path)
    for col in ("path", "conversions", "revenue"):
        if col not in raw[0]:
            raise UserValueError(
                what=f"{path} has no {col!r} column.",
                why=f"{path} needs columns path, conversions, revenue "
                    f"(and optionally non_conversions); {col!r} is missing.",
                next_step=f"add or rename the column to {col!r} (columns now: {', '.join(raw[0])}).")
    has_null = "non_conversions" in raw[0]
    out = []
    for i, r in enumerate(raw, start=2):
        where = f"{path} line {i}"
        out.append({"path": parse_path(r["path"]),
                    "conversions": _num(r, "conversions", where),
                    "revenue": _num(r, "revenue", where),
                    "non_conversions": _num(r, "non_conversions", where, 0.0)
                    if has_null else 0.0})
    has_null = has_null and any(p["non_conversions"] > 0 for p in out)
    return out, has_null


def read_spend(path: str | Path) -> dict[str, float]:
    raw = _rows(path)
    if not {"channel", "spend"} <= set(raw[0]):
        raise UserValueError(
            what=f"{path} is missing a column: {path} needs columns channel, spend.",
            why="ROAS divides each channel's attributed revenue by its spend, read from these two columns.",
            next_step=f"name the columns channel and spend (columns now: {', '.join(raw[0])}).")
    out: dict[str, float] = defaultdict(float)
    for i, r in enumerate(raw, start=2):
        out[r["channel"].strip()] += _num(r, "spend", f"{path} line {i}")
    return dict(out)


def read_attributed(path: str | Path) -> dict[str, dict[str, dict]]:
    """method -> MTA channel -> {conversions, revenue, spend}."""
    raw = _rows(path)
    need = {"channel", "model", "attributed_conversions", "attributed_revenue", "spend"}
    if not need <= set(raw[0]):
        raise UserValueError(
            what=f"{path} is missing columns: {path} needs columns {', '.join(sorted(need))}.",
            why=f"it lacks {', '.join(sorted(need - set(raw[0])))}; a pre-attributed file gives "
                "each channel's result per attribution model, with its spend.",
            next_step=f"add or rename those columns (columns now: {', '.join(raw[0])}).")
    out: dict = defaultdict(dict)
    for i, r in enumerate(raw, start=2):
        where = f"{path} line {i}"
        m, ch = r["model"].strip(), r["channel"].strip()
        if ch in out[m]:
            raise UserValueError(
                what=f"{where}: {ch!r} appears twice for model {m!r}.",
                why="each channel has one row per attribution model, so a second row can't be told from the first.",
                next_step="remove the duplicate row, or add the two rows together into one.")
        out[m][ch] = {"conversions": _num(r, "attributed_conversions", where),
                      "revenue": _num(r, "attributed_revenue", where),
                      "spend": _num(r, "spend", where)}
    return dict(out)


def read_mapping(path: str | Path | None) -> dict | None:
    if path is None:
        return None
    m = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(m, dict) or not all(v is None or isinstance(v, str) for v in m.values()):
        raise UserValueError(
            what=f"{path} isn't a channel mapping.",
            why=f"{path} must map MTA channel names to MMM channel names (or null).",
            next_step='write it as one JSON object of names, e.g. {"google_ads": "search", "email": null}.')
    return m


# ---------------------------------------------------------------- methods

def last_click(paths: list[dict], key: str = "conversions") -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for p in paths:
        out[p["path"][-1]] += p[key]
    return dict(out)


def linear(paths: list[dict], key: str = "conversions") -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for p in paths:
        share = p[key] / len(p["path"])
        for ch in p["path"]:
            out[ch] += share
    return dict(out)


def shapley_path_level(paths: list[dict], key: str = "conversions") -> dict[str, float]:
    """Exact Shapley values of v(S) = sum of `key` over paths whose channel
    set is a subset of S. v is a sum of unanimity games (one per path), so
    each path's value is split equally over its distinct channels: linear
    attribution with repeat touches removed. The fallback when there are no
    non-converting journeys to give a conversion rate."""
    out: dict[str, float] = defaultdict(float)
    for p in paths:
        chans = set(p["path"])
        for ch in chans:
            out[ch] += p[key] / len(chans)
    return dict(out)


def shapley_brute_force(paths: list[dict], key: str = "conversions") -> dict[str, float]:
    """The Shapley formula over every coalition of the path-level game; for
    checking ``shapley_path_level``."""
    from itertools import combinations
    from math import factorial

    players = sorted({c for p in paths for c in p["path"]})
    n = len(players)
    sets = [(frozenset(p["path"]), p[key]) for p in paths]

    def v(s):
        return sum(val for chans, val in sets if chans <= s)

    out = {}
    for i in players:
        others = [c for c in players if c != i]
        total = 0.0
        for k in range(n):
            w = factorial(k) * factorial(n - k - 1) / factorial(n)
            for s in combinations(others, k):
                s = frozenset(s)
                total += w * (v(s | {i}) - v(s))
        out[i] = total
    return out


def shapley_rate_values(paths: list[dict], key: str = "conversions") -> dict[str, float]:
    """Exact Shapley values of v(S) = `key` per journey among journeys whose
    channels all lie in S (0 when there are none), over every coalition.
    They sum to v(all channels), the overall rate; they can be negative,
    when adding a channel to a coalition lowers its rate."""
    from math import factorial

    players = sorted({c for p in paths for c in p["path"]})
    n = len(players)
    if n > SHAPLEY_MAX_CHANNELS:
        raise UserValueError(
            what=f"the paths hold {n} channels, and exact Shapley over {n} channels is too slow.",
            why=f"Shapley values are computed over every group of channels; the limit is {SHAPLEY_MAX_CHANNELS}.",
            next_step="map channels into fewer groups first: merge small channels in the paths file "
                      f"so it names {SHAPLEY_MAX_CHANNELS} or fewer.")
    bit = {c: 1 << i for i, c in enumerate(players)}
    val = [0.0] * (1 << n)
    jour = [0.0] * (1 << n)
    for p in paths:
        m = 0
        for c in p["path"]:
            m |= bit[c]
        val[m] += p[key]
        jour[m] += p["conversions"] + p["non_conversions"]
    # Sum over subsets: totals of journeys whose channel set lies within S.
    for i in range(n):
        for m in range(1 << n):
            if m & (1 << i):
                val[m] += val[m ^ (1 << i)]
                jour[m] += jour[m ^ (1 << i)]
    v = [val[m] / jour[m] if jour[m] else 0.0 for m in range(1 << n)]
    weight = [factorial(k) * factorial(n - k - 1) / factorial(n) for k in range(n)]
    out = {}
    for c, b in bit.items():
        out[c] = sum(weight[bin(m).count("1")] * (v[m | b] - v[m])
                     for m in range(1 << n) if not m & b)
    return out


def shapley(paths: list[dict], key: str = "conversions") -> tuple[dict[str, float], list[str]]:
    """Shapley attribution on conversion rates: the coalition value is the
    conversion rate (or revenue per journey) of journeys using only channels
    in S, so non-converting journeys count. Values sum to the overall rate,
    and times the number of journeys to the total. A channel whose value is
    negative (its journeys convert worse) gets no credit, and the others are
    rescaled to the total; those channels are returned too."""
    phi = shapley_rate_values(paths, key)
    journeys = sum(p["conversions"] + p["non_conversions"] for p in paths)
    total = sum(p[key] for p in paths)
    credit = {c: max(0.0, v) * journeys for c, v in phi.items()}
    clipped = sorted(c for c, v in phi.items() if v < -1e-12)
    s = sum(credit.values())
    if clipped and s:
        credit = {c: v * total / s for c, v in credit.items()}
    return credit, clipped


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[piv][c]) < 1e-12:
            raise InternalError("Markov chain system is singular")
        m[c], m[piv] = m[piv], m[c]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c] / m[c][c]
                for k in range(c, n + 1):
                    m[r][k] -= f * m[c][k]
    return [m[i][n] / m[i][i] for i in range(n)]


def markov_chain(paths: list[dict]) -> tuple[list[str], dict]:
    """Transition counts of the first-order chain: (channels, counts) where
    counts[from][to] uses states "start", channels, "conv" and "null"."""
    counts: dict = defaultdict(lambda: defaultdict(float))
    for p in paths:
        n = p["conversions"] + p["non_conversions"]
        if n <= 0:
            continue
        steps = ("start",) + p["path"]
        for a, b in zip(steps, steps[1:]):
            counts[a][b] += n
        counts[steps[-1]]["conv"] += p["conversions"]
        counts[steps[-1]]["null"] += p["non_conversions"]
    channels = sorted({c for p in paths for c in p["path"]})
    return channels, counts


def p_conversion(channels: list[str], counts: dict, removed: str | None = None) -> float:
    """P(reaching conversion from start); a removed channel leads to null."""
    live = [c for c in channels if c != removed]
    idx = {c: i for i, c in enumerate(live)}

    def probs(state):
        row = counts.get(state) or {}
        tot = sum(row.values())
        return {t: v / tot for t, v in row.items()} if tot else {}

    a = [[0.0] * len(live) for _ in live]
    b = [0.0] * len(live)
    for c in live:
        i = idx[c]
        a[i][i] += 1.0
        for t, q in probs(c).items():
            if t == "conv":
                b[i] += q
            elif t in idx:
                a[i][idx[t]] -= q
    p = _solve(a, b) if live else []
    return sum(q * (1.0 if t == "conv" else p[idx[t]] if t in idx else 0.0)
               for t, q in probs("start").items())


def removal_effects(paths: list[dict]) -> dict[str, float]:
    channels, counts = markov_chain(paths)
    base = p_conversion(channels, counts)
    if base <= 0:
        return {c: 0.0 for c in channels}
    return {c: max(0.0, 1 - p_conversion(channels, counts, c) / base) for c in channels}


def markov(paths: list[dict], key: str = "conversions") -> dict[str, float]:
    """Total `key` shared in proportion to removal effects."""
    re = removal_effects(paths)
    tot = sum(re.values())
    total = sum(p[key] for p in paths)
    return {c: (total * v / tot if tot else 0.0) for c, v in re.items()}


METHODS = {LAST_CLICK: last_click, LINEAR: linear, MARKOV: markov}


def attribute_paths(paths: list[dict], has_null: bool) -> tuple[dict, list[str]]:
    """(method name -> MTA channel -> {conversions, revenue}, warnings).

    Without non-converting journeys, Markov is labelled inflated and Shapley
    falls back to the path-level game, labelled as such."""
    out, warnings = {}, []

    def put(label, conv, rev):
        out[label] = {c: {"conversions": conv.get(c, 0.0), "revenue": rev.get(c, 0.0)}
                      for c in sorted(set(conv) | set(rev))}

    for name, fn in METHODS.items():
        put(MARKOV_INFLATED if name == MARKOV and not has_null else name,
            fn(paths, "conversions"), fn(paths, "revenue"))
    if has_null:
        (conv, clipped), (rev, clipped_rev) = shapley(paths), shapley(paths, "revenue")
        put(SHAPLEY, conv, rev)
        gone = sorted(set(clipped) | set(clipped_rev))
        if gone:
            warnings.append(f"Shapley: journeys with {', '.join(gone)} convert worse than "
                            "those without, so their Shapley value is negative; they get no "
                            "credit and the other channels' credit is rescaled to the total.")
    else:
        put(SHAPLEY_PATH_LEVEL, shapley_path_level(paths), shapley_path_level(paths, "revenue"))
        warnings.append("No non-converting journeys, so Shapley can't use conversion rates; "
                        f"it falls back to {SHAPLEY_PATH_LEVEL!r}: each path's conversions "
                        "split equally over its distinct channels.")
    return out, warnings


# ---------------------------------------------------------------- mapping

def apply_mapping(by_method: dict, spend: dict[str, float] | None, mapping: dict | None):
    """Sum MTA channels into MMM channels. Returns (method -> MMM channel ->
    {conversions, revenue, spend}, not_in_mmm, warnings)."""
    mta_channels = sorted({c for m in by_method.values() for c in m}
                          | set(spend or ()))
    if mapping is None:
        target = {c: c for c in mta_channels}
    else:
        unknown = sorted(set(mapping) - set(mta_channels))
        if unknown:
            raise UserValueError(
                what=f"the mapping names channels the MTA data doesn't have: {', '.join(unknown)}.",
                why="each name on the left of the mapping must be a channel in the MTA data.",
                next_step=f"fix the spelling or remove those entries; the MTA channels are: "
                          f"{', '.join(mta_channels)}.")
        target = {c: mapping.get(c) for c in mta_channels}
    not_in = sorted(c for c, t in target.items() if not t)
    warnings = []
    out: dict = {}
    for method, chans in by_method.items():
        agg: dict = defaultdict(lambda: {"conversions": 0.0, "revenue": 0.0, "spend": 0.0})
        for c, v in chans.items():
            if target.get(c):
                agg[target[c]]["conversions"] += v["conversions"]
                agg[target[c]]["revenue"] += v["revenue"]
                if spend is None:
                    agg[target[c]]["spend"] += v.get("spend", 0.0)
        if spend is not None:
            for c, s in spend.items():
                if target.get(c):
                    agg[target[c]]["spend"] += s
        out[method] = dict(agg)
    if spend is not None:
        # Spend with no touchpoint in any journey (v0.12): the journeys can't
        # see the channel, so it gets no row, not revenue 0 and ROAS 0. One
        # seen only in journeys that didn't convert is in by_method, and its
        # zero is real.
        seen = {c for m in by_method.values() for c in m}
        unseen = sorted(c for c, s in spend.items() if s and target.get(c) and c not in seen)
        tracked = {target[c] for c in seen if target.get(c)}
        alone = [c for c in unseen if target[c] not in tracked]
        inside = [c for c in unseen if target[c] in tracked]
        for rows in out.values():
            for c in alone:
                rows.pop(target[c], None)
        if alone:
            warnings.append(f"Spend but no touchpoints in the journeys for {', '.join(alone)}: no ROAS is given, "
                            "since attribution can't see the channel. This isn't evidence of zero effect; if it "
                            "should be tracked, check that its name is spelled the same in both files.")
        if inside:
            warnings.append(f"Spend but no touchpoints in the journeys for {', '.join(inside)}: that spend is "
                            f"still counted in {', '.join(sorted({target[c] for c in inside}))}, whose ROAS "
                            "may be too low.")
        no_spend = sorted({c for m in by_method.values() for c in m
                           if target.get(c) and spend.get(c) is None})
        if no_spend:
            warnings.append(f"No spend for MTA channels {', '.join(no_spend)}: their MMM "
                            "channels' ROAS leaves that spend out.")
    return out, not_in, warnings


# ----------------------------------------------------------------- export

def build(by_method: dict, spend, mapping, source: str, period: str = "",
          currency: str = "", model_name: str = "mta", has_null: bool = True,
          totals: dict | None = None, note: str | None = None,
          method_warnings: list[str] | None = None) -> dict:
    mapped, not_in, warnings = apply_mapping(by_method, spend, mapping)
    warnings = list(method_warnings or []) + warnings
    if not has_null:
        warnings.insert(0, "The paths have no non-converting journeys, so Markov removal "
                           "effects are inflated (every journey converts); the method is "
                           f"named {MARKOV_INFLATED!r} wherever its numbers appear.")
    rows = [{"channel": ch, "method": m, "attributed_conversions": v["conversions"],
             "attributed_revenue": v["revenue"], "spend": v["spend"]}
            for m, chans in mapped.items() for ch, v in sorted(chans.items())]
    info = {"kind": "mta", "model_name": model_name, "source": source, "period": period,
            "currency": currency, "methods": list(mapped), "mapping": mapping or {},
            "not_in_mmm": not_in, "warnings": warnings,
            "notes": {"what": "Multi-touch attribution: digital cross-check evidence, not an "
                              "MMM. Correlational; over-credits lower-funnel channels; can't "
                              "see offline media."}}
    if totals:
        info["totals"] = totals
    if note:
        info["notes"]["data"] = note
    return {"model_info": info, "attribution": rows}


def write(export: dict, out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_text(out / "model_info.json", json.dumps(export["model_info"], indent=2, ensure_ascii=False))
    cols = ["channel", "method", "attributed_conversions", "attributed_revenue", "spend"]
    with open_text(out / "attribution.csv") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in export["attribution"]:
            w.writerow({k: (r[k] if isinstance(r[k], str) else round(r[k], 4)) for k in cols})
    return out


def import_mta(paths=None, attributed=None, spend=None, mapping=None, **kw) -> dict:
    if (paths is None) == (attributed is None):
        raise UserValueError(
            what="both or neither of --paths and --attributed were given.",
            why="the import reads one kind of MTA data at a time: raw paths, or results already attributed.",
            next_step="give either --paths or --attributed, not both.")
    mapping = read_mapping(mapping)
    if paths is not None:
        if spend is None:
            raise UserValueError(
                what="--paths was given without --spend.",
                why="--paths needs --spend (channel, spend): ROAS needs each channel's spend.",
                next_step="add --spend with a CSV of columns channel and spend.")
        rows, has_null = read_paths(paths)
        totals = {"journeys": sum(r["conversions"] + r["non_conversions"] for r in rows),
                  "conversions": sum(r["conversions"] for r in rows),
                  "revenue": sum(r["revenue"] for r in rows), "distinct_paths": len(rows)}
        by_method, method_warnings = attribute_paths(rows, has_null)
        return build(by_method, read_spend(spend), mapping, f"paths: {Path(paths).name}",
                     has_null=has_null, totals=totals, method_warnings=method_warnings, **kw)
    return build(read_attributed(attributed), None, mapping,
                 f"pre-attributed: {Path(attributed).name}", **kw)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        description="Import multi-touch attribution as cross-check evidence for rapid-mmm.")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--paths", help="CSV: path (a>b>c), conversions, revenue[, non_conversions]")
    src.add_argument("--attributed", help="CSV: channel, model, attributed_conversions, "
                                          "attributed_revenue, spend")
    p.add_argument("--spend", help="CSV: channel, spend (required with --paths)")
    p.add_argument("--mapping", help="JSON: MTA channel -> MMM channel (or null)")
    p.add_argument("--out", required=True)
    p.add_argument("--period", default="", help="e.g. 2026-01-01/2026-06-30, to match the MMMs")
    p.add_argument("--currency", default="")
    p.add_argument("--model-name", default="mta")
    p.add_argument("--note", help="free-text note stored with the data, e.g. its origin")
    a = p.parse_args(argv)
    export = import_mta(a.paths, a.attributed, a.spend, a.mapping, period=a.period,
                        currency=a.currency, model_name=a.model_name, note=a.note)
    out = write(export, a.out)
    for w in export["model_info"]["warnings"]:
        print(f"Warning: {w}")
    print(f"Wrote MTA evidence ({', '.join(export['model_info']['methods'])}) to {out}")


if __name__ == "__main__":
    main()
