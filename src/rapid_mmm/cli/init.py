"""rapid-mmm init: one CSV and its column roles in, four engine configs and
models.json out.

    rapid-mmm init weekly.csv --date date --outcome revenue --geo geo \\
        --channels tv_spend search_spend social_spend --controls promo

With no role flags, in a terminal, it shows the file's columns and asks for
each role, offering its guess. A generator only: it writes files and fits
nothing, and nothing is translated at fit time.

What it writes, in `--out` (default: rapid-mmm-models in this folder):

    configs/meridian.json, pymc.json, robyn.json, hb.json
    models.json                      the four models, by export folder
    meridian/meridian_<csv> and meridian/data_derivation_<date>.json
                                     only when Meridian needs them (below)
    data/<csv> and data/data_derivation_<date>.json
                                     only for a CSV with a byte-order mark
    workspace.json                   only with a language: the one reports
                                     and dashboards are written in

- **A byte-order mark** (Excel's "CSV UTF-8" writes one) is taken off in a
  copy, `data/<csv>`, as a recorded derivation with its note beside it, and
  all four configs read the copy: Robyn's reader would take the mark as
  part of the first column's name. The user's file is never changed.
- **One data file.** Every config names the CSV by its full path. hb reads
  a relative `csv_path` from the config's folder and the other engines from
  the working folder, so only a full path is read the same way by all four.
- **No sampler settings.** The configs carry no `sampling` or `model_spec`,
  so each engine's own defaults apply and can't drift from a copy here. One
  exception: hb and PyMC-Marketing start from each channel's return
  (`priors.RECOMMENDED`), for an outcome in money.
- **Meridian's population.** Meridian needs a population per region. With
  `--population COLUMN` it reads the same CSV. Without one, on regional
  data, init builds Meridian's file as the CSV plus `population` = 1 through
  `rapid_mmm.derived_data` (the step business C's Meridian fit used) and
  writes the derivation note beside it, in the folder the Meridian export
  goes to. The same-data check reruns that step, so a comparison can prove
  the four fits read the same data rather than assume it.
- **Never overwrites** a file that is there, unless `--force`. With it,
  every file an earlier init wrote is replaced or removed (the configs, and
  each derived data file with its note), so none survives a re-run it no
  longer belongs to. A fit's export and anyone else's notes in the same
  folders are left alone, and models.json keeps every entry it already has.

Standard library only.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .. import column_hints, competitors, currencies, data_file, derived_data, errors, number_columns, outcomes
from ..errors import UserFileNotFoundError, UserValueError
from ..i18n import LANGUAGES, resolve
from ..outcomes import plain
from ..priors import RECOMMENDED
from ..textfiles import write_text
from .common import DEFAULT_OUT, end_block, full_path, parser

ENGINES = ("meridian", "pymc", "robyn", "hb")
NAMES = {"hb": "hb", "pymc": "PyMC-Marketing"}
POPULATION = {"kind": "add_constant_column", "column": "population", "value": 1}
UNMARK = {"kind": "remove_byte_order_mark"}
MARK = b"\xef\xbb\xbf"
CANT_RUN = "  (can't run on this computer: rapid-mmm doctor says why)"
SCRIPT = "rapid-mmm init"                 # how init's own derivation notes are told from others
ENGINES_DOC = f"{errors.DOCS}/engines.md#all-four-engines-in-one-comparison-step-by-step"
GUESSES = {
    "date": ("date", "week", "week_start", "time", "period", "day"),
    "outcome": ("revenue", "sales", "kpi", "conversions", "orders", "outcome", "target"),
    "geo": ("geo", "region", "dma", "market", "state", "country"),
    "population": ("population", "pop", "people"),
}
SPEND_ENDINGS = ("_spend", "_cost", "_spent")
# The same in French, as `outcomes.plain` writes a name. Looked for after the English ones.
FRENCH = {
    "date": ("semaine", "debut de semaine", "debut semaine", "periode", "jour"),
    "outcome": (*outcomes.FRENCH_MONEY, "ventes", "commandes"),
    "geo": ("region", "marche", "province", "departement", "pays"),
    "population": ("habitants",),
}
# After one of those words: a rate ("Coût par clic") or a cost that isn't media ("Coût des ventes").
NO_CHANNEL = {"par", "pour", "de", "des", "du", "d", "en", "moyen", "unitaire"}
FRENCH_TOTAL = {"total", "totale", "totales", "totaux"}          # anywhere in it: "Dépenses média totales"


# ---------------------------------------------------------------- the CSV

def read_header(path: Path) -> list[str]:
    """The CSV's column names (a byte-order mark at the start is not part
    of the first one). Refuses a file that isn't there or has no rows."""
    if not path.is_file():
        raise UserFileNotFoundError(
            code="gone", values={"file": path.name, "folder": str(path.parent)},
            what=f"rapid-mmm init couldn't find the data file {path}.",
            why=("nothing exists at that path" if path.is_absolute() else
                 f"relative paths are read from the folder this was started in, {Path.cwd()}") + ".",
            next_step="check the spelling, or give the file's full path.")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UserValueError(
            code="text", values={"file": path.name},
            what=f"{path} isn't UTF-8 text.",
            why="the engines read the data file as UTF-8, and this one has bytes that aren't.",
            next_step="save it as a UTF-8 CSV (a spreadsheet's \"CSV\" export, not .xlsx) and try again.") from None
    rows = csv.reader(io.StringIO(text, newline=""))
    header = [h.strip() for h in next(rows, [])]
    if not any(header) or next(rows, None) is None:
        raise UserValueError(
            code="rows", values={"file": path.name},
            what=f"{path} has no rows of data under a header.",
            why="the engines fit weekly rows: one per week, or one per week and region.",
            next_step="point rapid-mmm init at the weekly data file (see docs/data_requirements.md).")
    return header


# ---------------------------------------------------------------- the roles

def interactive() -> bool:
    """Whether a person can be asked (a function, so a test can say so)."""
    return bool(sys.stdin and sys.stdin.isatty())


def ask(question: str) -> str:
    return input(question).strip()


def _french_channel(column: str) -> str | None:
    """The channel a French name for spend holds: Dépenses TV -> TV, tv_depenses -> tv."""
    for shape in (r"(?P<spend>[^\s_-]+)[\s_-]+(?P<name>.+)", r"(?P<name>.+)[\s_-]+(?P<spend>[^\s_-]+)"):
        m = re.fullmatch(shape, column.strip())
        words = plain(m["name"]).split() if m and plain(m["spend"]) in competitors.FRENCH_SPEND else []
        if words and words[0] not in NO_CHANNEL and FRENCH_TOTAL.isdisjoint(words):
            return m["name"]
    return None


def _is_spend(column: str) -> bool:
    return column.lower().endswith(SPEND_ENDINGS) or _french_channel(column) is not None


def _guess(role: str, columns: list[str]) -> str | None:
    lower, unaccented = {c.lower(): c for c in columns}, {plain(c): c for c in columns}
    return next((found[name] for found, names in ((lower, GUESSES[role]), (unaccented, FRENCH[role]))
                 for name in names if name in found), None)


def _guess_channels(columns: list[str]) -> list[str]:
    return [c for c in columns if _is_spend(c) and not competitors.is_competitor(c)]


def channel_name(column: str) -> str:
    """tv_spend -> tv, and Dépenses TV -> TV."""
    low = column.lower()
    for ending in SPEND_ENDINGS:
        if low.endswith(ending) and len(column) > len(ending):
            return column[:-len(ending)]
    return _french_channel(column) or column


def parse_channels(items: list[str] | dict[str, str]) -> dict[str, str]:
    """["tv_spend", "search_spend=paid_search"] -> {column: channel name}.
    A caller that has the names apart gives that dictionary itself: a
    column's own name can hold an "="."""
    if isinstance(items, dict):
        return dict(items)
    out = {}
    for item in items:
        column, sep, name = item.partition("=")
        column, name = column.strip(), name.strip()
        if column:
            out[column] = name if sep and name else channel_name(column)
    return out


def suggest_roles(columns: list[str]) -> dict:
    """A guess at each role from the columns' names, in the shape `create`
    takes: a column or None for each single role, a list for the channels.
    A competitor's columns are the only controls guessed: other outside
    factors are left for a person to name."""
    return {**{role: _guess(role, columns) for role in GUESSES},
            "channels": _guess_channels(columns),
            "controls": [c for c in columns if competitors.is_competitor(c)]}


def _split(answer: str) -> list[str]:
    return [x.strip() for x in answer.replace(";", ",").split(",") if x.strip()]


def ask_roles(columns: list[str], given: dict) -> dict:
    """Ask for each role not given as a flag. Enter takes the guess; an
    answer that isn't a column is asked again."""
    print(f"Columns in the file: {', '.join(columns)}")
    roles, guesses = dict(given), suggest_roles(columns)

    def one(role: str, question: str, optional: bool) -> str | None:
        guess = guesses[role]
        hint = f" [{guess}]" if guess else (" [none]" if optional else "")
        while True:
            answer = ask(f"{question}{hint}: ")
            if not answer:
                if guess or optional:
                    return guess
            elif optional and answer.lower() in ("none", "no", "-"):
                return None
            elif answer in columns:
                return answer
            print(f"  {answer or 'That'} isn't one of the columns. Columns: {', '.join(columns)}")

    def several(question: str, guess: list[str]) -> list[str]:
        hint = f" [{', '.join(guess)}]" if guess else " [none]"
        while True:
            answer = ask(f"{question}{hint}: ")
            items = guess if not answer else [] if answer.lower() in ("none", "no", "-") else _split(answer)
            unknown = [i for i in items if i.partition("=")[0].strip() not in columns]
            if not unknown:
                return items
            print(f"  Not columns: {', '.join(unknown)}. Columns: {', '.join(columns)}")

    if not roles.get("date"):
        roles["date"] = one("date", "Which column is the week's date?", False)
    if not roles.get("outcome"):
        roles["outcome"] = one("outcome", "Which column is the outcome (revenue or sales)?", False)
    if not roles.get("geo"):
        roles["geo"] = one("geo", "Which column is the region, if the data is by region? "
                                  "(\"none\" for national data)", True)
    if roles.get("geo") and not roles.get("population"):
        roles["population"] = one("population", "Which column is each region's population? "
                                                "(\"none\" to use 1 for every region)", True)
    if not roles.get("channels"):
        roles["channels"] = several("Which columns are media spend, separated by commas? "
                                    "(column=name renames a channel)", guesses["channels"])
    if roles.get("controls") is None:
        media = parse_channels(roles["channels"])        # one already named as media has its role
        roles["controls"] = several("Which columns are controls (promotions, price, holidays, competitors)?",
                                    [c for c in guesses["controls"] if c not in media])
    return roles


def ask_language() -> str | None:
    """The language for the reports and dashboards; None (Enter) for English."""
    while True:
        answer = ask(f"Which language should reports and dashboards be in? ({', '.join(LANGUAGES)}) [en]: ")
        if not answer:
            return None
        try:
            return resolve(answer)
        except UserValueError as e:
            print(f"  {e.what}")


def check_roles(path: Path, columns: list[str], roles: dict) -> dict:
    """The roles, checked against the file: {date, outcome, geo, population,
    channels: {column: name}, controls: [column]}."""
    channels = parse_channels(roles.get("channels") or [])
    controls = list(roles.get("controls") or [])
    single = {"--date": roles.get("date"), "--outcome": roles.get("outcome"),
              "--geo": roles.get("geo"), "--population": roles.get("population")}
    if not channels:
        raise UserValueError(
            what="rapid-mmm init was given no media spend columns.",
            why="a marketing mix model needs at least one channel's weekly spend.",
            next_step=f"name them with --channels. Columns in {path.name}: {', '.join(columns)}.")
    used: list[tuple[str, str]] = [(c, flag) for flag, c in single.items() if c]
    used += [(c, "--channels") for c in channels] + [(c, "--controls") for c in controls]
    for column, flag in used:
        if column not in columns:
            raise UserValueError(
                what=f"{path} has no column {column!r} ({flag}).",
                why="each role must name a column as it is spelt in the file's header.",
                next_step=f"use one of the file's columns: {', '.join(columns)}.")
    seen: dict[str, str] = {}
    for column, flag in used:
        if column in seen:
            both = flag if seen[column] == flag else f"{seen[column]} and {flag}"
            raise UserValueError(
                what=f"the column {column!r} is given two roles ({both}).",
                why=data_file.ONE_ROLE,
                next_step="give each column one role.")
        seen[column] = flag
    names: dict[str, str] = {}
    for column, name in channels.items():
        if name in names:
            raise UserValueError(
                what=f"two spend columns are both called channel {name!r}: {names[name]} and {column}.",
                why="each channel needs its own name; the tools ask for a channel by it.",
                next_step=f"rename one, e.g. --channels {names[name]}={name} {column}={name}_2.")
        names[name] = column
    for name, column in names.items():
        if name in controls:
            from .connect import shell_word

            renamed = f"{column}={data_file.free_name(name, {*names, *columns})}"
            raise UserValueError(
                what=data_file.shared_name(name, [column]), why=data_file.OWN_NAME,
                next_step=f"rename the channel, e.g. --channels {shell_word(renamed)}.")
    return {"date": roles["date"], "outcome": roles["outcome"], "geo": roles.get("geo") or None,
            "population": roles.get("population") or None, "channels": channels, "controls": controls}


# ---------------------------------------------------------------- the configs

def shared_config(csv_path: Path, roles: dict, currency: str | None = None) -> dict:
    """The config PyMC-Marketing, Robyn and hb all read."""
    out = {"csv_path": csv_path.as_posix(), "date_column": roles["date"],
           "target_column": roles["outcome"]}
    if currency:
        out["currency"] = currency
    if roles["geo"]:
        out["geo_column"] = roles["geo"]
    out["channel_columns"] = dict(roles["channels"])
    if roles["controls"]:
        out["control_columns"] = list(roles["controls"])
    return out


def meridian_config(csv_path: Path, roles: dict, population: str | None, kpi_type: str,
                    currency: str | None = None) -> dict:
    coords = {"time": roles["date"]}
    if roles["geo"]:
        coords["geo"] = roles["geo"]
    coords["kpi"] = roles["outcome"]
    if population:
        coords["population"] = population
    if roles["controls"]:
        coords["controls"] = list(roles["controls"])
    coords["media"] = coords["media_spend"] = list(roles["channels"])
    return {"csv_path": csv_path.as_posix(), "kpi_type": kpi_type,
            **({"currency": currency} if currency else {}), "coord_to_columns": coords,
            "media_to_channel": dict(roles["channels"]),
            "media_spend_to_channel": dict(roles["channels"])}


def derivation_note(source: Path, fitted: Path, raw: bytes, built: bytes, step: dict,
                    about: str, today: str) -> dict:
    """The note derived_data.check reads, beside the file it describes."""
    try:
        path = Path(os.path.relpath(source, fitted.parent)).as_posix()
    except ValueError:                     # another drive (Windows): no relative path exists
        path = source.as_posix()
    return {
        "about": (f"{about} rapid-mmm rebuilds {fitted.name} from {source.name} and checks both "
                  f"fingerprints before treating a fit on it as fitted on {source.name}."),
        "date": today,
        "fitted_on": {"file": fitted.name, "sha256": derived_data.sha256(built)},
        "derived_from": {"file": source.name, "path": path, "sha256": derived_data.sha256(raw)},
        "step": dict(step),
        "script": f"{SCRIPT}, through rapid_mmm.derived_data.{step['kind']}",
    }


def plan(source: Path, columns: list[str], roles: dict, out: Path, kpi_type: str,
         today: str, currency: str | None = None) -> tuple[dict[Path, str], dict]:
    """Every file to write, as {path: text}, and what was derived:
    {"data": the file the configs name, "unmarked": whether that is a copy
    without the source's byte-order mark, "population_1": whether Meridian
    reads a copy with population = 1}."""
    derived: dict[Path, str] = {}

    def derive(source: Path, raw: bytes, fitted: Path, step: dict, about: str) -> bytes:
        built = derived_data.rebuild(raw, step)
        derived[fitted] = built.decode("utf-8")
        note = derivation_note(source, fitted, raw, built, step, about, today)
        derived[fitted.parent / f"data_derivation_{today}.json"] = json.dumps(note, indent=2) + "\n"
        return built

    data, raw = source, source.read_bytes()
    unmarked = raw.startswith(MARK)
    if unmarked:
        data = out / "data" / source.name
        raw = derive(source, raw, data, UNMARK, (
            f"{source.name} starts with a byte-order mark (Excel's \"CSV UTF-8\" writes one), which "
            "one engine's reader takes as part of the first column's name. So rapid-mmm init wrote "
            f"this copy without the mark, every other character unchanged, for all four engines."))
    meridian_csv, population = data, roles["population"]
    population_1 = bool(roles["geo"] and not population)
    if population_1:
        population = POPULATION["column"]
        if population in columns:
            raise UserValueError(
                what=f"{source} already has a column called {population!r}, but no population column was named.",
                why="without --population, init adds a population column of 1s for Meridian, and the name is taken.",
                next_step=f"if that column is each region's population, add --population {population}; otherwise rename it.")
        meridian_csv = out / "meridian" / f"meridian_{source.name}"
        derive(data, raw, meridian_csv, POPULATION, (
            f"Meridian needs a population per region and {data.name} has none, so rapid-mmm init "
            f"wrote {meridian_csv.name}: {data.name} with population = 1 added to every row, every "
            "other value unchanged."))
    shared = shared_config(data, roles, currency)
    configs = {"meridian": meridian_config(meridian_csv, roles, population, kpi_type, currency),
               "pymc": shared, "robyn": shared, "hb": shared}
    if outcomes.of_kpi_type(kpi_type) != "count":
        configs |= {e: {**shared, "model_spec": spec} for e, spec in RECOMMENDED.items()}
    ordered = {out / "configs" / f"{e}.json": json.dumps(configs[e], indent=2) + "\n" for e in ENGINES}
    return ({**ordered, out / "models.json": "", **derived},
            {"data": data, "unmarked": unmarked, "population_1": population_1})


def managed(out: Path) -> list[Path]:
    """The files an earlier init wrote in ``out`` and may replace or remove:
    the four configs, and each derived data file with its note. A note is
    init's own only when it says so (``script``), so a fit's export and
    anyone else's notes in the same folder are never touched. models.json
    is kept and added to, never removed."""
    found = [out / "configs" / f"{e}.json" for e in ENGINES]
    for folder in (out / "data", out / "meridian"):
        for note in sorted(folder.glob(derived_data.NOTE_GLOB)):
            try:
                rec = json.loads(note.read_text(encoding="utf-8"))
                name = Path(str(rec["fitted_on"]["file"])).name
                own = str(rec["script"]).startswith(SCRIPT)
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if own:
                found += [note, folder / name]
    return [p for p in dict.fromkeys(found) if p.is_file()]


def clear(out: Path, files: list[Path]) -> None:
    """Remove an earlier run's files, and the two data folders if that empties them."""
    for path in files:
        path.unlink()
    for folder in (out / "data", out / "meridian"):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()


def _from_its_return(config) -> bool:
    spec = config.get("model_spec") if isinstance(config, dict) else None
    return isinstance(spec, dict) and spec.get("effect_prior") == "roi"


def restarted(out: Path, files: dict[Path, str]) -> list[str]:
    """The engines whose earlier config left the starting assumptions to the
    engine, and whose new one doesn't: their next fit is another model."""
    found = []
    for engine in RECOMMENDED:
        path = out / "configs" / f"{engine}.json"
        if not path.is_file() or not _from_its_return(json.loads(files[path])):
            continue
        try:
            before = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError:                      # no fit has read it either
            continue
        if not _from_its_return(before):
            found.append(engine)
    return found


def new_start(engines: list[str]) -> str:
    """What replacing those configs means for the next fits."""
    if len(engines) == 1:
        return (f"{NAMES[engines[0]]} now starts from each channel's return, so its next fit will differ from the "
                "last one.")
    return (f"{' and '.join(NAMES[e] for e in engines)} now start from each channel's return, so their next fits will "
            "differ from the last ones.")


def models_json(path: Path) -> str:
    """models.json with the four engines added; every entry already there is kept as it is."""
    listed: dict = {}
    if path.is_file():
        try:
            listed = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            listed = None
        if not isinstance(listed, dict):
            raise UserValueError(
                code="json", values={"file": path.name},
                what=f"{path} is there but isn't a models.json rapid-mmm can read.",
                why="it must be a JSON object of model name to export folder, and init adds to it, never replaces it.",
                next_step="fix or move that file, then run rapid-mmm init again.")
    return json.dumps({**listed, **{e: e for e in ENGINES if e not in listed}}, indent=2) + "\n"


def workspace_json(path: Path, lang: str) -> str:
    """workspace.json with the reports' language; everything already there is kept as it is."""
    held: dict = {}
    if path.is_file():
        try:
            held = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError:
            held = None
        if not isinstance(held, dict):
            raise UserValueError(
                code="json", values={"file": path.name},
                what=f"{path} is there but isn't a workspace.json rapid-mmm can read.",
                why="it must be a JSON object, and init adds the language to it, never replaces it.",
                next_step="fix or move that file, then run rapid-mmm init again.")
    return json.dumps({**held, "language": lang}, indent=2, ensure_ascii=False) + "\n"


def language_kept(out: Path) -> str | None:
    """The language workspace.json names, or None: the wizard opens in it."""
    try:
        return resolve(json.loads((out / "workspace.json").read_text(encoding="utf-8-sig"))["language"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


# ---------------------------------------------------------------- the command

def _q(path: Path) -> str:
    return f'"{path}"'


def outcome_type(column: str, given: str | None) -> tuple[str, str]:
    """(Meridian's kpi_type, the line init prints about it). An outcome of
    orders used to be written as revenue without a word, so every return
    and net figure read a count as money."""
    if given:
        count = outcomes.of_kpi_type(given) == "count"
        # Meridian's config can't show that someone chose revenue for such a name (outcomes.misread).
        rename = "" if count or not outcomes.misread(column) else (
            " If you fit Meridian, rename the column in the file and run this again first: its name looks like a count, "
            "and no client report is built until then.")
        return outcomes.meridian_type(given), (f"The outcome {column} is read as {'a count, not money' if count else 'money'}, "
                                               f"as --kpi-type {given} says.{rename}")
    kind = outcomes.kind(column)
    if kind == "count":
        return "non_revenue", (
            f"The outcome {column} is read as a count, not money, from its name, so Meridian's "
            "kpi_type is non_revenue and spend is never taken off it. If it is money, run this "
            "again with --kpi-type revenue.")
    if kind == "money":
        return "revenue", (f"The outcome {column} is read as money, from its name. If it is a count, "
                           "run this again with --kpi-type non-revenue.")
    return "revenue", (
        f"The name {column} doesn't say whether it is money or a count; it is read as money "
        "(revenue). If it counts things (orders, units, sign-ups), run this again with "
        "--kpi-type non-revenue, or every return and net figure will be wrong.")


def fit_line(engine: str, config: Path, out: Path, outcome: str = "", env: Path | None = None) -> str:
    """One engine's fit command. ``outcome``: what it gives as ``--outcome``
    (outcomes.to_give), or "" when the fit reads the same from the column's
    name. Meridian has its answer in its config. ``env``: the environment
    ``rapid-mmm setup`` made for the engine, when it is in one."""
    from .engine_setup import FIT, fit_command
    where = f"--config {_q(config)} --out {_q(out)}"
    if engine not in FIT:                        # a config init didn't write, under a name of its own
        return f"its engine's fit command, with {where}"
    if outcome and engine != "meridian":
        where += f" --outcome {outcome}"
    return fit_command(env, engine, where) if env else f"{FIT[engine]} {where}"


def fit_lines(out: Path, outcome: str = "") -> list[str]:
    """The fit command for each engine, with the engines this computer can't
    run marked."""
    cant = errors.engines_this_python_cant_run()
    return [f"  {e}: {fit_line(e, out / 'configs' / f'{e}.json', out / e, outcome)}{CANT_RUN if e in cant else ''}"
            for e in ENGINES]


def outcome_kept(configs: Path) -> str:
    """What the fit commands give as ``--outcome``: they follow the kind of
    outcome that `create` wrote for Meridian."""
    meridian = outcomes.json_or_none(configs / "meridian.json") or {}
    return outcomes.to_give(outcomes.of_config(meridian), meridian.get("kpi_type"))


def to_fit(out: Path) -> list[str]:
    """The engines with a config in this models folder and no fit since it was written."""
    def fitted(engine: str, config: Path) -> bool:
        info = out / engine / "model_info.json"
        return info.is_file() and info.stat().st_mtime_ns >= config.stat().st_mtime_ns
    configs = {engine: out / "configs" / f"{engine}.json" for engine in ENGINES}
    return [engine for engine, config in configs.items() if config.is_file() and not fitted(engine, config)]


def hb_config(out: Path) -> Path:
    """The config the data check reads."""
    return out / "configs" / "hb.json"


def roles_kept(out: Path) -> dict | None:
    """The roles in that config, as `create` was given them, or None when it
    isn't one that `init` wrote."""
    try:
        config = json.loads(hb_config(out).read_text(encoding="utf-8-sig"))
        if not isinstance(config["channel_columns"], dict):
            return None
        return {"date": config["date_column"], "outcome": config["target_column"], "geo": config.get("geo_column"),
                "population": None, "channels": config["channel_columns"], "controls": config.get("control_columns") or []}
    except (OSError, ValueError, KeyError, TypeError):
        return None


@dataclass(frozen=True)
class Created:
    """What `create` wrote, and what a caller needs to say about it."""
    out: Path                       # the models folder, in full
    columns: list[str]              # the CSV's columns
    roles: dict                     # as check_roles returns them
    kpi_type: str                   # Meridian's: "revenue" or "non_revenue"
    kpi_note: str                   # the line that says how the outcome is read, and why
    outcome: str                    # what the fit commands give as --outcome, or "" for nothing
    files: list[Path]               # every file written, in order
    data: Path                      # the file the configs name
    unmarked: bool                  # whether that is a copy without the byte-order mark
    population_1: bool              # whether Meridian reads a copy with population = 1
    competitor_note: str | None     # the warning when a competitor's column is set as media
    left_out: dict[str, str]        # each column given no role, and what its name suggests it is
    restarted: list[str]            # the engines whose next fit is another model (`restarted`)

    @property
    def hb_config(self) -> Path:
        return hb_config(self.out)


def create(csv_path: Path, given: dict, out: str | Path, kpi_type: str | None = None,
           lang: str | None = None, force: bool = False, currency: str | None = None) -> Created:
    """Check the roles and the file, then write the four configs, models.json
    and any derived data. Everything is checked before anything is written.

    `given` holds the roles as `suggest_roles` shapes them, the channels as
    `parse_channels` takes them. It prints and asks nothing, so `main` and any other caller
    make the same files. The data check is a separate call (`checked`), so a
    caller can still say what was written if the check fails.
    """
    lang = resolve(lang) if lang else None
    currency = None if currency is None else currencies.to_write(currency)
    csv_path = csv_path.resolve() if csv_path.is_file() else csv_path
    columns = read_header(csv_path)
    unnamed = [role for role in ("date", "outcome") if not given.get(role)]
    if unnamed:
        raise UserValueError(
            what=f"no column was named as the {' or the '.join(unnamed)}.",
            why="every engine needs each week's date and the outcome to explain.",
            next_step=f"name one. Columns in {csv_path.name}: {', '.join(columns)}.")
    roles = check_roles(csv_path, columns, given)
    # Before anything is written: numbers stored as text ("1,234.50") are
    # refused with the column and the first bad value, never converted.
    number_columns.check_file(csv_path, [roles["outcome"], *roles["channels"], *roles["controls"],
                                         *([roles["population"]] if roles["population"] else [])])

    out = Path(out).resolve()
    answered = bool(kpi_type)
    kpi_type, kpi_note = outcome_type(roles["outcome"], kpi_type)
    files, derived = plan(csv_path, columns, roles, out, kpi_type, date.today().isoformat(), currency)
    models_path = out / "models.json"
    files[models_path] = models_json(models_path)
    kept = {models_path}                             # added to, never replaced
    if lang:
        workspace = out / "workspace.json"
        files[workspace] = workspace_json(workspace, lang)
        kept.add(workspace)
    earlier = managed(out)
    if csv_path.resolve() in {p.resolve() for p in [*files, *earlier]}:
        raise UserValueError(
            code="own", values={"file": csv_path.name},
            what=f"the data file {csv_path.resolve()} is one of the files rapid-mmm init writes or removes in {out}.",
            why=("it is where init keeps its own copy of the data, or it is a copy an earlier run made, "
                 "so this run would overwrite or remove the file it reads."),
            next_step=("give init your original data file, not the copy in the models folder; or keep "
                       "this file and write somewhere else with --out."))
    there = list(dict.fromkeys([*earlier, *(f for f in files if f.exists() and f not in kept)]))
    if there and not force:
        raise UserValueError(
            code="exists", values={"files": [str(f.relative_to(out)) for f in there]},
            what=("rapid-mmm init found files from an earlier run that it would replace or remove: "
                  f"{', '.join(f.name for f in there)} in {out}."),
            why=("it never overwrites a config, which may hold settings added by hand, and it leaves "
                 "no data file from an earlier run beside the new ones."),
            next_step="choose another folder with --out, or add --force to replace them (models.json keeps its entries either way).")
    anew = restarted(out, files)
    clear(out, earlier)
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text(path, text)
    theirs = competitors.set_as_media(roles["channels"])
    used = {roles["date"], roles["outcome"], roles["geo"], roles["population"], *roles["channels"],
            *roles["controls"]}
    return Created(out=out, columns=columns, roles=roles, kpi_type=kpi_type, kpi_note=kpi_note,
                   outcome=outcomes.to_give(roles["outcome"], kpi_type, answered), files=list(files),
                   competitor_note=competitors.warning(theirs) if theirs else None,
                   left_out={c: column_hints.hint(c) for c in columns if c not in used}, restarted=anew,
                   **derived)


def main(argv: list[str] | None = None) -> int:
    p = parser("init", "From one CSV and its column roles, write the four engine configs and "
                       "models.json, all reading the same data. Fits nothing.",
               "rapid-mmm init weekly.csv --date date --outcome revenue --geo geo "
               "--channels tv_spend search_spend --controls promo")
    p.add_argument("csv", help="the weekly data: one row per week, or per week and region")
    p.add_argument("--date", help="the column with each week's date")
    p.add_argument("--outcome", help="the column to explain (revenue, sales, conversions)")
    p.add_argument("--geo", help="the region column, for data by region")
    p.add_argument("--channels", nargs="+", metavar="COLUMN[=NAME]",
                   help="the media spend columns; column=name names the channel (default: tv_spend -> tv)")
    p.add_argument("--controls", nargs="*", metavar="COLUMN", help="control columns (promotions, price, holidays)")
    p.add_argument("--population", metavar="COLUMN",
                   help="each region's population, for Meridian (default: 1 for every region)")
    p.add_argument("--kpi-type", choices=("revenue", "non-revenue"),
                   help="whether the outcome is money (revenue) or a count such as orders (non-revenue); "
                        "without it, read from the column's name and said")
    p.add_argument("--currency", metavar="CODE",
                   help="the currency of the amounts, such as EUR (written to the four configs, so every fit "
                        "and report uses it)")
    p.add_argument("--out", default=DEFAULT_OUT, help=f"the folder to write to (default: {DEFAULT_OUT})")
    p.add_argument("--force", action="store_true", help="replace configs that are already there")
    p.add_argument("--lang", help=f"the language of the reports and dashboards built from here: {', '.join(LANGUAGES)} "
                                  "(written to workspace.json; without it they are in English)")
    a = p.parse_args(argv)
    lang = resolve(a.lang) if a.lang else None       # an unknown code stops before anything is asked
    currency = None if a.currency is None else currencies.to_write(a.currency)

    csv_path = Path(a.csv).resolve() if Path(a.csv).is_file() else Path(a.csv)
    columns = read_header(csv_path)
    given = {"date": a.date, "outcome": a.outcome, "geo": a.geo, "population": a.population,
             "channels": a.channels, "controls": a.controls}
    if not (a.date and a.outcome and a.channels):
        asked = None
        if interactive():
            try:
                asked = ask_roles(columns, given)
                lang = lang or ask_language()
            except EOFError:        # Windows calls its null device a terminal
                print()
        if asked is None:
            raise UserValueError(
                what="rapid-mmm init wasn't told which columns are the date, the outcome and the media spend.",
                why="it asks for them in a terminal, and this isn't one (the command was started by another program).",
                next_step=("give them as flags, e.g. rapid-mmm init "
                           f"{_q(csv_path)} --date DATE --outcome OUTCOME --channels SPEND1 SPEND2 "
                           f"[--geo REGION] [--controls C1 C2]. Columns in the file: {', '.join(columns)}."))
        given = asked
    got = create(csv_path, given, a.out, kpi_type=a.kpi_type, lang=lang, force=a.force, currency=currency)

    roles, out, data = got.roles, got.out, got.data
    n = len(roles["channels"])
    print(f"Read {csv_path.name}: {len(got.columns)} columns; {n} channel{'s' if n != 1 else ''} "
          f"({', '.join(roles['channels'].values())}), "
          + (f"by region ({roles['geo']})" if roles["geo"] else "national") + ".")
    print(got.kpi_note)
    if got.competitor_note:                # said here too: the data check may not be installed
        print(got.competitor_note)
    if got.left_out:
        k = len(got.left_out)
        print(f"Left out of the model: {k} column{'s' if k != 1 else ''}. To use one, run this again with "
              "it in --controls or --channels, and --force.")
        for column, hint in got.left_out.items():
            print(f"  {column or '(no name)'}: {hint}")
    if got.unmarked:
        print(f"{csv_path.name} starts with a byte-order mark (Excel's \"CSV UTF-8\" writes one), "
              "which Robyn's reader would take as part of the first column's name. So all four "
              f"configs read a copy without it, {data}: every value is the same, your file is "
              "untouched, and the note beside the copy records the step so it can be checked. "
              f"If {csv_path.name} changes, run rapid-mmm init again with --force.")
    print(f"Every config names the data by its full path, {data}. If the file moves, run "
          "rapid-mmm init again.")
    if got.restarted:
        print(new_start(got.restarted))
    if got.population_1:
        print("Meridian needs a population per region and none was named, so population was set "
              "to 1 for every region, in a copy of the data that only Meridian reads. The note "
              "beside it records the step, so a comparison can check that all four engines fitted "
              "the same data. To give real populations, add the column to the CSV and run init "
              "again with --population COLUMN.")
    print()
    print("To fit, once the data check passes (each engine needs its extra; "
          f"{ENGINES_DOC} has the environments and the export steps):")
    print("\n".join(fit_lines(out, got.outcome)))
    print()
    labels = {**{out / "configs" / f"{e}.json": f"{e} config" for e in ENGINES},
              out / "models.json": "Model list", out / "workspace.json": "Language setting"}
    kinds = {"data": "Data without the mark", "meridian": "Meridian's data"}
    made = [(labels.get(path) or (f"Note for {kinds[path.parent.name][0].lower()}{kinds[path.parent.name][1:]}"
                                  if path.name.startswith("data_derivation_") else kinds[path.parent.name]),
             path) for path in got.files]
    from . import SUBCOMMANDS
    check = "rapid-mmm check" if "check" in SUBCOMMANDS else "rapid-mmm-diagnose"
    again = f"{check} {_q(got.hb_config)}"
    try:
        lines, blocked, ran = checked(got.hb_config, csv_path)
    except Exception:                      # a bug in the check: say what was made, then let it be reported
        print(end_block(made, f"the data check stopped with an error, reported below; the configs are "
                              f"written. Check the data once it is fixed: {again}"))
        raise
    print("\n".join(lines))
    print()
    if blocked:
        print(end_block(made, f"fix what the data check names in {csv_path.name} (the configs can stay as "
                              f"they are), then check again: {again}"))
        return 1
    # Never a command that would refuse: without its extra, the check does.
    print(end_block(made, f"read every finding before any fit: {again}" if ran else
                    f"add the diagnose extra with the command above, then check the data before any fit: {again}"))
    return 0


def _data_check(config: Path) -> dict | None:
    """The data check on a config init has just written, or None where the
    diagnose extra isn't installed. Its own function so a test can replace it."""
    try:
        errors.require_extra("diagnose", "the data check")
        import numpy  # noqa: F401  (a checkout has no installed metadata for require_extra to read)
        import pandas  # noqa: F401
    except errors.MissingExtra:
        return None
    except ImportError as e:               # only the two packages the extra adds: any other
        if (e.name or "").split(".")[0] not in ("numpy", "pandas"):   # import error is a bug
            raise
        return None
    from ..diagnose import diagnose
    return diagnose(str(config))


def checked(config: Path, csv_path: Path) -> tuple[list[str], bool, bool]:
    """What init says about the data, whether the file is blocked, and
    whether the check could run at all.

    init used to write configs for any file whose columns it could find
    (repeated rows, missing weeks, a 12-week history) and name the check as
    the next step, so a problem file was accepted in silence. It now runs
    the check itself: the verdict for every file, each blocking finding for
    a file that isn't ready. The configs are already written by then: they
    hold the roles, which a blocked file doesn't make wrong.
    """
    try:
        res = _data_check(config)
    except errors.UserFacingError as e:    # the check refused the file: that is the finding
        return ["Data check: it couldn't read the data.", e.message], True, True
    if res is None:
        return ["The data check wasn't run: it needs the diagnose extra (numpy and pandas), which "
                "isn't installed here. Add it with: " + errors.install_command("diagnose")], False, False
    head = res["summary"][0]
    if res["verdict"] != "not ready":
        return [f"Data check: {head}"], False, True
    blocking = [c["finding"] for c in res["checks"] if c["status"] == "block"]
    return [f"Data check: {head}", *(f"  - {finding}" for finding in blocking),
            f"The configs are written, but no model should be fitted on {csv_path.name} until "
            "these are fixed."], True, True
