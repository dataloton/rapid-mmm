"""Inputs to the client report, read once.

Every file goes through ``read_text``, which refuses any path naming a truth
file: the report describes what the models say, never the answer key.
Models that fail the shared health standard are dropped here, before any
slide is built, and listed by name only (``Inputs.left_out``).
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from .. import currencies, data_check, data_file, i18n, outcomes, regions
from ..errors import UserFacingError, UserFileNotFoundError, UserValueError, require_extra, user_data_dir
from ..evidence import UNBEATEN, Benchmark, folder_kind, media_adds, unbeaten
from ..i18n import DEFAULT, PSEUDO, resolve, t
from ..results import MMMResults, at_median, quantile
from . import fmt

TAIL = 0.05  # 90% ranges
REGION_PAGES = 6  # regions with their own pages unless the run file sets region_pages


class TruthFileRefused(UserFacingError, ValueError):
    """A path names a truth file (the answer key), which the report never reads."""


def is_truth_path(path, root=None) -> bool:
    """True when a folder or file in ``path`` is a truth file: "truth" as a
    whole word of its name (``truth/``, ``truth.json``, ``test_truth.json``,
    ``planted_truth_v6.json``). A word that only contains it, as in
    ``truthful-brand``, is not one.

    With ``root`` (the run file's folder), only the part of the path below
    it is checked: what the run file names, never the folders it sits in
    (a run in ``truth-studies/`` loads). A path the run file names outside
    its folder (absolute) is checked whole."""
    p = Path(path)
    if root is not None:
        try:
            p = p.relative_to(Path(root))
        except ValueError:
            pass
    for part in p.parts:
        stem = part.lower().split(".")[0] if not part.startswith(".") else part.lower()
        if "truth" in re.split(r"[^a-z0-9]+", stem):
            return True
    return False


def refuse_truth(path, who: str = "the report", root=None) -> None:
    if is_truth_path(path, root):
        raise TruthFileRefused(
            what=f"{who} never reads truth files: {path}",
            why=('a file or folder named with the word "truth" is treated as the answer key, and the '
                 "report describes what the models say, never the answer key."),
            next_step=("remove that path from the run file or command; if it isn't a truth file, rename it so "
                       '"truth" isn\'t a word of its name.'))


def read_text(path: Path, root=None) -> str:
    refuse_truth(path, root=root)
    return Path(path).read_text(encoding="utf-8")


def read_json(path: Path, root=None):
    return json.loads(read_text(path, root))


def _median(xs):
    return quantile(xs, 0.5)


def _q(xs):
    return [quantile(xs, TAIL), quantile(xs, 1 - TAIL)]


@dataclass
class ChannelStats:
    name: str
    spend: float
    roi: float                 # median of the switch-off ROI draws (point ROI without draws)
    roi_ci: list[float] | None
    mroi: float | None         # median over draws, or point (the curve's slope at today's spend)
    mroi_ci: list[float] | None
    incremental: float         # median incremental revenue


@dataclass
class ModelStats:
    key: str                   # name in report.json, e.g. hb_fit
    engine: str                # hb, pymc, meridian, ...
    status: str                # shared-standard status
    results: MMMResults
    total_spend: float
    incremental: float         # median total incremental revenue
    incremental_ci: list[float] | None
    roi: float
    roi_ci: list[float] | None
    channels: dict[str, ChannelStats]
    regions: list[str] = field(default_factory=list)


def model_stats(key: str, engine: str, r: MMMResults, status: str) -> ModelStats:
    cur = r._current_spend()
    spend = sum(cur.values())
    n = r.n_draws
    if n:
        totals = [r._total(cur, d) for d in range(n)]
        inc, inc_ci = _median(totals), _q(totals)
    else:
        inc, inc_ci = r._total(cur), None
    chans = {}
    for c in r.list_channels():
        x = at_median(r.channel_roi(c))      # the next dollar at the median, as the return is (0.12.4)
        draws = r.roi_draws(c)
        sp = x["spend"]
        if draws:
            roi, roi_ci = _median(draws), _q(draws)
        else:
            roi, roi_ci = x["roi"], None
        chans[c] = ChannelStats(c, sp, roi, roi_ci, x.get("mroi"), x.get("mroi_ci"),
                                roi * sp)
    return ModelStats(key, engine, status, r, spend, inc, inc_ci,
                      inc / spend if spend else math.nan,
                      [v / spend for v in inc_ci] if inc_ci else None,
                      chans, r.list_geos())


ENGINE_ORDER = ("hb", "pymc", "meridian", "robyn", "arima")


class _EngineLabels(Mapping):
    """The engines' names. Four are product names; the hierarchical Bayesian
    model's is a description, so it is in the reader's language."""

    NAMES = {"hb": None, "pymc": "PyMC-Marketing", "meridian": "Meridian", "robyn": "Robyn", "arima": "ARIMA"}

    def __getitem__(self, engine: str) -> str:
        return self.NAMES[engine] or t(f"engine.{engine}")

    def __iter__(self):
        return iter(self.NAMES)

    def __len__(self):
        return len(self.NAMES)


ENGINE_LABEL = _EngineLabels()
ENGINE_COLOUR = {"hb": "#0F766E", "pymc": "#6D28D9", "meridian": "#2563EB", "robyn": "#DB2777",
                 "arima": "#64748B"}


def region_label(region_labels: dict[str, str] | None, geo: str) -> str:
    """A region's name for the reader: the run file's ``region_labels``,
    else the key in words; parts of two letters or fewer are codes
    (province, state) and stay upper case: ab_calgary -> AB Calgary,
    nl_pe -> NL PE. The report and the dashboard's Geo picker both use it."""
    lab = (region_labels or {}).get(geo)
    if lab:
        return lab
    return " ".join(p.upper() if len(p) <= 2 else p.title() for p in geo.split("_") if p)


def run_notes(run: dict, channel_labels: dict[str, str]) -> list[str]:
    """The run file's ``notes`` (a text or a list of texts) as a reader sees
    them, with channel keys as their labels. The report's A19 and the
    dashboard's Overview both show these, so they read the same."""
    notes = run.get("notes")
    if notes is None:
        return []
    if isinstance(notes, str):
        notes = [notes]
    if not isinstance(notes, list) or not all(isinstance(n, str) for n in notes):
        raise UserValueError(
            what=f'the run file\'s "notes" is {notes!r}.',
            why='a run file\'s "notes" must be a text or a list of texts.',
            next_step='write "notes" as one text in quotes, or a list of texts: ["first note", "second note"].')
    names = {k: v for k, v in channel_labels.items() if k != v}
    pattern = (re.compile(r"(?<![\w-])(" + "|".join(re.escape(k) for k in sorted(names, key=len, reverse=True))
                          + r")(?![\w-])") if names else None)
    out = []
    for n in (" ".join(x.split()) for x in notes):
        if not n:
            continue
        # A note with no translation stays English, its names too, and says so.
        ours = i18n.has_words(n, run.get("translations"))
        text = i18n.written(n, run.get("translations"))
        if pattern:
            text = pattern.sub(lambda m: names[m.group(1)] if ours else i18n.in_english(names[m.group(1)]), text)
        out.append(text if ours else i18n.t("dash.own_words", text=text))
    return out


def run_translations(run: dict) -> dict[str, dict[str, str]]:
    """The run file's ``translations``: per language, its own names and
    notes in that language, e.g. {"fr": {"Loyalty app": "Appli fidélité"}}."""
    given = run.get("translations") or {}
    if not isinstance(given, dict) or not all(
            isinstance(words, dict) and all(isinstance(v, str) for v in words.values()) for words in given.values()):
        raise UserValueError(
            what='the run file\'s "translations" can\'t be read.',
            why="it must hold, for each language, the run file's texts and what each reads in that language.",
            next_step='write it as {"fr": {"Loyalty app": "Appli fidélité"}}, or remove it.')
    return {i18n.resolve(lang): words for lang, words in given.items()}


PERCENT_MEASURES = ("availability", "distribution")     # drawn as percentages on the context slide
UNITS = ("share", "percent")                            # 0.78, or 78


def context_columns(run: dict) -> dict[str, tuple[str, str | None]]:
    """The run file's ``context_columns``: per measure, its column in the
    weekly data and, for a percentage, its unit (v0.12.2). Availability and
    distribution are written {"column": "osa", "unit": "share"}; a plain
    column name is read as a share, as it was before units."""
    out = {}
    for key, given in (run.get("context_columns") or {}).items():
        if not given:
            continue
        if key not in PERCENT_MEASURES:
            out[key] = (given, None)
            continue
        entry = {"column": given, "unit": "share"} if isinstance(given, str) else given
        if (not isinstance(entry, dict) or set(entry) != {"column", "unit"}
                or not isinstance(entry["column"], str) or entry["unit"] not in UNITS):
            raise UserValueError(
                what=f"the run file's context_columns has {given!r} for {key}.",
                why=f"{key} is shown as a percentage, so the report needs its column and whether the column "
                    'holds a "share" (0.78) or a "percent" (78).',
                next_step=f'write it as "{key}": {{"column": "its column\'s name", "unit": "share"}}, '
                          'or with "unit": "percent".')
        out[key] = (entry["column"], entry["unit"])
    return out


def check_shares(name: str, run: dict, weekly) -> None:
    """Stop when a measure's values don't fit its unit (v0.12.2). A share
    above 1: business D's distribution, recorded in percent, was shown as
    "7806% to 8193%". A percent that never passes 1: a share, which would
    be shown as "1%"."""
    from .. import number_columns

    for key, (column, unit) in context_columns(run).items():
        if unit is None or column not in weekly.columns:
            continue
        shown = Path(name).name
        number_columns.check_frame(shown, weekly, [column])
        top = float(weekly[column].max())
        if unit == "percent" and top <= 1 + 1e-9:
            raise UserValueError(
                what=f"the run file's {key} column ({column} in {shown}) is marked as a percent, "
                     f"but it never goes above {top:g}, so it looks like a share.",
                why="a percent runs from 0 to 100, so the report would show 0.78 as 1%.",
                next_step=f'if the column is a share, write "{key}": {{"column": "{column}", '
                          '"unit": "share"} under context_columns in the run file; if it is in percent, '
                          "correct its values.")
        if unit == "share" and top > 1 + 1e-9:
            raise UserValueError(
                what=f"the run file's {key} column ({column} in {shown}) is read as a share, "
                     f"but it goes up to {top:g}.",
                why="a share runs from 0 to 1, so the report would show 78 as 7800%.",
                next_step=f'if the column is in percent, write "{key}": {{"column": "{column}", '
                          '"unit": "percent"} under context_columns in the run file; if it is a share, '
                          "correct the values above 1.")


@dataclass
class Inputs:
    root: Path
    run: dict
    models: dict[str, ModelStats]          # healthy models only, in ENGINE_ORDER
    left_out: dict[str, str]               # model key -> status (FAIL)
    grades: dict | None
    experiments: list[dict]
    readout_checks: dict | None
    weekly: object | None                  # pandas DataFrame
    config: dict | None                    # one fit config: column names
    validation: dict | None                # stage 2 driver validation (absent: illustrative)
    media_detail: object | None = None     # pandas DataFrame: date, geo, channel_column, vendor, funnel, spend
    period: str | None = None              # the first export's period, "start/end"
    left_out_health: dict = field(default_factory=dict)  # key -> {"engine", "health"}: checks only
    health: dict = field(default_factory=dict)           # healthy key -> standard-applied health
    one_region_export: bool = False        # the exports name one region between them
    benchmarks: dict = field(default_factory=dict)       # no-media forecasts: name -> Benchmark
    media_adds: dict = field(default_factory=dict)       # healthy key -> [evidence.media_adds per benchmark]
    currency: str = ""                     # the one its models or its run file name (currencies.of_run)

    def period_dates(self) -> tuple[str, str] | None:
        if not self.period or "/" not in self.period:
            return None
        a, b = (x.strip()[:10] for x in self.period.split("/"))
        return a, b

    # ---- helpers used by the slide builders
    @property
    def margin(self) -> float:
        return float(self.run.get("margin", 0.4))

    @property
    def one_series(self) -> bool:
        """The data are one series: no region column, or one region in it.
        No text about the data or the models then names regions (0.12.3).
        Read from the weekly data (an empty region counts as another, as in
        the data check); without it, from an export with one region, then
        the grades file. A run with none of the three doesn't say, and
        keeps the wording for several regions."""
        if self.weekly is not None and self.config:
            geo = column_names(self.config).get("geo_column")
            return geo not in self.weekly.columns or self.weekly[geo].nunique(dropna=False) <= 1
        if self.one_region_export:
            return True
        from .answers import graded_one_series
        return graded_one_series((self.grades or {}).get("models") or {})

    @property
    def region_pages(self) -> int:
        """How many regions get their own results and scenario pages (the
        largest by revenue); the rest share one summary table. The run file's
        ``region_pages``, default 6; 0 puts every region in the table."""
        v = self.run.get("region_pages", REGION_PAGES)
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise UserValueError(
                what=f"the run file's region_pages is {v!r}.",
                why="region_pages must be a whole number, 0 or more: how many regions get their own pages.",
                next_step=f"set region_pages to a whole number such as {REGION_PAGES} (the default), "
                          "or 0 to put every region in one table.")
        return v

    def label(self, channel: str) -> str:
        lab = (self.run.get("channel_labels") or {}).get(channel)
        return self.written(lab or i18n.usual_name(channel))

    def written(self, text: str) -> str:
        """The run file's own words, in the report's language when the run
        file (``translations``) or the catalogue has them."""
        return i18n.written(text, self.run.get("translations"))

    def left_as_written(self) -> list[str]:
        """The run file's own texts this report shows untranslated."""
        run = self.run
        notes = run.get("notes") or []
        texts = [*([notes] if isinstance(notes, str) else notes), run.get("footer_note"), run.get("period_as_written"),
                 *(run.get("channel_labels") or {}).values(), *(run.get("region_labels") or {}).values()]
        return [x for x in dict.fromkeys(texts) if x and not i18n.has_words(x, run.get("translations"))]

    def region_label(self, geo: str) -> str:
        """The run file's label, else the key in words (``region_label``)."""
        return self.written(region_label(self.run.get("region_labels"), geo))

    def channels(self) -> list[str]:
        """Channels every healthy model has, by spend (largest first)."""
        sets = [set(m.channels) for m in self.models.values()]
        common = set.intersection(*sets) if sets else set()
        first = next(iter(self.models.values()))
        return sorted(common, key=lambda c: -first.channels[c].spend)

    def spend(self, channel: str) -> float:
        """The channel's spend, from the first model that has it."""
        return next(m.channels[channel].spend for m in self.models.values() if channel in m.channels)

    def every_channel(self) -> list[str]:
        """Channels any healthy model has, by spend (largest first). The
        business spent on all of them, so they are all in the spend totals."""
        return sorted({c for m in self.models.values() for c in m.channels}, key=lambda c: (-self.spend(c), c))

    def missing_channels(self) -> dict[str, list[str]]:
        """Channels excluded by the common-model comparison, and which models
        lack them, by spend (largest first).

        Kept apart from ``channels()``, which deliberately takes the
        intersection for like-for-like comparisons. An omitted channel still
        incurred spend, so ``every_channel()`` counts it in the totals."""
        return {channel: missing for channel in self.every_channel()
                if (missing := [key for key, model in self.models.items() if channel not in model.channels])}

    def whole(self) -> list[ModelStats]:
        """The healthy models with every channel. Only these can give a total
        (revenue from media, profit) or a budget scenario: the others leave
        out what a channel brought in, or credit it to something else."""
        every = set(self.every_channel())
        return [m for m in self.models.values() if every <= set(m.channels)]

    def grade(self, channel: str) -> str | None:
        if not self.grades:
            return None
        h = (self.grades.get("headline") or {}).get(channel)
        return h.get("roi_grade") if h else None

    def headline(self, channel: str) -> dict:
        return ((self.grades or {}).get("headline") or {}).get(channel) or {}

    def per_model(self, channel: str, attr: str) -> list[float]:
        return [getattr(m.channels[channel], attr) for m in self.models.values()
                if channel in m.channels and getattr(m.channels[channel], attr) is not None]


PROFILE = "profile.json"


def prepared_by() -> tuple[dict | None, str]:
    """The name and email for the cover's "prepared by" line, from
    ``profile.json`` in the user folder, read each time so that a deleted
    profile is gone from the next report. ``{"name", "email"}``, or None
    without a name: no line, and no message. When the file can't be read, a
    note for the person building the report says so. Nothing else in the
    file reaches a report."""
    path = user_data_dir() / PROFILE
    try:
        saved = json.loads(path.read_text(encoding="utf-8-sig"))
        name, email = (" ".join((saved.get(k) or "").split()) for k in ("name", "email"))
    except FileNotFoundError:
        return None, ""
    except (OSError, ValueError, AttributeError):
        return None, (f'the cover has no "prepared by" line: {PROFILE}, which holds your name, can\'t be read. '
                      f"It is in {path.parent}.")
    return ({"name": name, "email": email} if name else None), ""


def run_language(run_path: str | Path, lang: str | None = None) -> str:
    """The language to write a run in: ``lang``, else the run file's
    ``language``, else the one in the ``workspace.json`` beside it (where
    ``rapid-mmm init --lang`` puts it), else English."""
    if lang == PSEUDO:
        return lang
    if lang:
        return resolve(lang)
    run_path = Path(run_path)
    workspace = run_path.parent / "workspace.json"
    for path in (run_path, workspace):
        # A run file that isn't there is load's to explain.
        named = read_json(path, run_path.parent).get("language") if path.is_file() else None
        if named:
            return resolve(named)
    return DEFAULT


def run_benchmarks(run: dict, root: Path, who: str = "the report") -> dict:
    """The no-media forecasts a run's models are set against (issue 128): the
    folder the run file names as ``"benchmark"``, else those listed in the
    ``models.json`` beside it, which the tools read."""
    root = Path(root)
    if "benchmark" in run:
        named = run["benchmark"]
        if not isinstance(named, str) or not named.strip():
            raise UserValueError(
                what=f"the run file's benchmark is {named!r}.",
                why="benchmark must be the folder that rapid-mmm-benchmark-arima wrote, relative to the run file.",
                next_step='write it as "benchmark": "<folder>", or remove it from the run file.')
        folder = root / named
        refuse_truth(folder, who, root=root)
        if not (folder / "model_info.json").is_file():
            raise UserFileNotFoundError(
                what=f"the run file's benchmark, {folder}, has no model_info.json.",
                why="benchmark must be the folder that rapid-mmm-benchmark-arima wrote, relative to the run file.",
                next_step="correct the folder in the run file, or run rapid-mmm-benchmark-arima into it.")
        if (kind := folder_kind(folder)) != "benchmark":
            raise UserValueError(
                what=f"the run file's benchmark, {folder}, isn't a no-media forecast (its kind is {kind!r}).",
                why="the models are compared with a forecast that uses no media, from rapid-mmm-benchmark-arima.",
                next_step="name the folder that rapid-mmm-benchmark-arima wrote; a model goes under models.")
        return {folder.name: Benchmark.load(folder)}
    listing = root / "models.json"
    if not listing.is_file():
        return {}
    try:
        entries = read_json(listing, root)
        folders = {str(name): root / folder for name, folder in entries.items()}
    except (ValueError, AttributeError, TypeError) as e:
        if isinstance(e, UserFacingError):
            raise
        raise UserValueError(
            what=f"{listing} can't be read as a list of models.",
            why=f"{who} looks there for a no-media forecast to compare the models with.",
            next_step='correct it to {"name": "folder"} pairs, or name the forecast\'s folder as "benchmark" '
                      "in the run file.") from None
    return {name: Benchmark.load(folder) for name, folder in folders.items()
            if not is_truth_path(folder, root) and (folder / "model_info.json").is_file()
            and folder_kind(folder) == "benchmark"}


def load(run_path: str | Path, overrides: dict | None = None) -> Inputs:
    """Read a run file. ``overrides`` replace its top-level keys (a test
    config, e.g. ``{"scenarios": {...}}``), so no copy of the run file is
    needed."""
    run_path = Path(run_path)
    root = run_path.parent
    # Truth files are judged on what the run file names, below its folder.
    rj = lambda p: read_json(p, root)    # noqa: E731
    rt = lambda p: read_text(p, root)    # noqa: E731
    run = {**rj(run_path), **(overrides or {})}
    models, left_out = {}, {}
    left_health, all_health = {}, {}   # health only: a left-out model's numbers are never kept
    left_channels = {}                 # its channels' names, since the business spent on them
    every = {}                         # every model as read, a left-out one too: its outcome and its currency
    period, one_region = None, set()
    entries = run["models"]
    benchmarks, adds = run_benchmarks(run, root), {}
    for key, spec in entries.items():
        folder = root / spec["export"]
        refuse_truth(folder, root=root)
        r = MMMResults.load(folder)
        its_regions = regions.of_models([r])
        if len(its_regions) == 1:
            # One region is the whole model: nothing to set beside another
            # region, so it reads as a national model (0.12.3). The name is
            # kept for the check on the run file's region_labels.
            r = replace(r, geos={})
            one_region |= its_regions
        period = period or r.period
        every[key] = r
        its_health = r.judged_health()       # the dashboard's and the tools' verdict too
        status = its_health["status"]
        if status in ("FAIL", "UNKNOWN"):
            # v0.12: health that can't be judged is left out like a failure,
            # and named on the health slide.
            left_out[key] = status
            left_health[key] = {"engine": spec["engine"], "status": status, "health": its_health}
            left_channels[key] = list(r.channels)
            continue
        adds[key] = [media_adds(key, r, b) for b in benchmarks.values()]
        if status == "PASS" and unbeaten(adds[key]):       # as the tools and the dashboard lower it
            status = "REVIEW"
            its_health = {**its_health, "status": status, "summary": UNBEATEN}
        all_health[key] = its_health
        models[key] = model_stats(key, spec["engine"], r, status)
    models = dict(sorted(models.items(), key=lambda kv: ENGINE_ORDER.index(kv[1].engine)
                         if kv[1].engine in ENGINE_ORDER else 99))
    stop_on_a_count(run_path, every, outcomes.run_configs(run, root, rj))
    currency = currencies.of_run(run.get("currency"), {key: m.results.currency for key, m in models.items()},
                                 left_out={key: every[key].currency for key in left_out}, run_file=run_path.name)

    def opt(name, reader):
        p = run.get(name)
        return reader(root / p) if p else None

    grades = opt("grades", rj)
    if grades is not None:
        check_grades_match(run, root, root / run["grades"], grades)
    exps = []
    if run.get("experiments"):
        for p in sorted((root / run["experiments"]).glob("*.json")):
            exps.append(rj(p))
    config = opt("config", rj)
    geo_column = regions.column(config) if config else None
    # The config says what the weekly data's columns are called. Its names go
    # to every slide as one set (a Meridian config has its own keys for them);
    # the run file's date_column is for a config that doesn't name one (0.12.4).
    date_column = run.get("date_column", "date")
    if config:
        config = column_names(config, date_column)
        date_column = config["date_column"]
    weekly = None
    if run.get("weekly_data"):
        require_extra("report", "The client report")
        text = data_file.clean(run["weekly_data"], rt(root / run["weekly_data"]), date_column)
        # Without the column, check_weekly_data below says so in its own words.
        header = next(csv.reader(io.StringIO(text)), [])
        weekly = regions.read_frame(io.StringIO(text), geo_column, name=run["weekly_data"],
                                    parse_dates=[c for c in header if c == date_column])
    check_same_data(run, root, models)
    check_channels(models, left_channels, left_out)
    if weekly is not None and config:
        check_weekly_data(run["weekly_data"], weekly, config, date_column,
                          [data_check.recorded(h) for h in all_health.values()])
        check_spend_columns(weekly.columns, config, list(dict.fromkeys(c for m in models.values() for c in m.channels)),
                            date_column)
    if weekly is not None:
        check_shares(run["weekly_data"], run, weekly)
    in_weekly = set(weekly[geo_column]) if weekly is not None and geo_column in weekly.columns else set()
    regions.check_labels(run.get("region_labels"),
                         in_weekly | one_region | regions.of_models(m.results for m in models.values()))
    validation = None
    if run.get("driver_validation") and (root / run["driver_validation"]).exists():
        validation = rj(root / run["driver_validation"])
    media = None
    if run.get("media_detail"):
        require_extra("report", "The client report")
        media = regions.read_frame(io.StringIO(rt(root / run["media_detail"])), geo_column,
                                   allow_empty=True)      # a national buy has no region
    run = dict(run)
    run["translations"] = run_translations(run)
    if period and i18n.active() != i18n.DEFAULT:   # the default label written out by hand is still the default
        with i18n.use(i18n.DEFAULT):
            by_hand = run.get("period_label") == period_label(period)
        if by_hand:
            del run["period_label"]
    run["period_as_written"] = run.get("period_label")
    for k in ("period_label", "period_short"):
        if run.get(k):
            run[k] = i18n.written(run[k], run["translations"])
    if not run.get("period_label") and period:
        run["period_label"] = period_label(period)
    inp = Inputs(root, run, models, left_out, grades, exps, opt("readout_checks", rj),
                 weekly, config, validation, media, period, left_health, all_health,
                 # Two exports with a region each are two regions, not one series.
                 len(one_region | regions.of_models(m.results for m in models.values())) == 1,
                 benchmarks, adds, currency)
    inp.region_pages   # a bad value stops here, not after the slides are built
    return inp


def stop_on_a_count(run_path: Path, models: Mapping[str, MMMResults], configs: Mapping[str, dict]) -> None:
    """The report is written for money, so it stops when the outcome of any of
    the run's models is a count, such as orders (issue 153), by the rule it
    shares with the dashboard and a scheduled refresh
    (``outcomes.says_count``). A model left out for its health counts too: it
    has the same outcome. ``configs``: the models' fit configs
    (``outcomes.run_configs``), for what an export from before 0.12.4 doesn't
    record."""
    counted = outcomes.counts(models, configs)
    if not counted:
        return
    from ..cli.connect import shell_word
    called = next(filter(None, (outcomes.name_of(models[key], configs.get(key)) for key in counted)), "")
    meridian = [key for key in counted if "meridian" in models[key].engine.lower()]
    others = [key for key in counted if key not in meridian]
    # Meridian's config can't say that such a column is money: init wrote "revenue" there by itself. Another name can.
    rename = any(outcomes.misread(outcomes.column_of(models[key], configs.get(key))) for key in meridian)
    renamed = f"If {called} is money, rename the column in the data file, then run rapid-mmm init and every fit again."
    whose = "its" if others else "Meridian's"
    dashboard = f"build the dashboard instead: rapid-mmm dashboard --run {shell_word(str(run_path))}."
    with i18n.use(i18n.DEFAULT):                       # a stop is in English, whatever the report's language
        listed, exported = i18n.join(counted), i18n.join(others)
    if "label" in counted.values():
        what = f"the outcome of {listed}{f' ({called})' if called else ''} is a count"
        in_config = f'set "kpi_type" to "revenue" in {whose} config and ' + (
            "fit it again." if any(counted[key] == "label" for key in meridian) else "export it again with --config.")
        money = f"If the outcome is money, export {exported} again with --outcome revenue." if others else (
            f"If the outcome is money, {in_config}")
        if others and meridian:
            money += f" For Meridian, {in_config}"
        next_step = f"{dashboard} {renamed if rename else money}"
    else:
        one = len(counted) == 1
        what = (f'{listed} {"is" if one else "are"} exported as "revenue", but {"its" if one else "their"} outcome '
                f"column, {called}, looks like a count")
        which = "it" if one else "each model" if len(counted) == len(models) else exported
        as_count = f'set "kpi_type" to "non_revenue" in {whose} config and fit it again'
        if rename:
            first = f"export {exported} again with --outcome kpi. For Meridian, {as_count}" if others else as_count
            next_step = f"if {called} is a count, {first}. Then {dashboard} {renamed}"
        elif others:
            next_step = (f"if {called} is a count, export {which} again with --outcome kpi, then {dashboard} "
                         f"If {called} is money, export {which} again with --outcome revenue.")
            if meridian:
                next_step += (' For Meridian, "kpi_type" in its config says which. For a count, set it to '
                              '"non_revenue" and fit it again. For money, set it to "revenue" and export it again '
                              "with --config.")
        else:
            next_step = (f"if {called} is a count, {as_count}, then {dashboard} If {called} is money, set "
                         '"kpi_type" to "revenue" there and export it again with --config.')
    raise UserValueError(
        what=f"{what}, and the client report can't show one yet.",
        why=(f"the report is written for money. It would call the {called or 'count'} revenue and compare "
             f"{'them' if called else 'it'} with the spend."),
        next_step=next_step)


def check_same_data(run: dict, root: Path, models: dict[str, ModelStats]) -> None:
    """v0.12: the report sets its models side by side and takes figures from
    the weekly data, so, as compare_models and grading do, it stops when the
    models were fitted on different data, or when the weekly data isn't the
    data they were fitted on. A model fitted on a checked preprocessing of
    another's file is left out of both checks, as compare_models leaves it
    out of its comparison."""
    from ..compare import data_files, derivation_notes, preprocessed, same_data_fingerprint
    from ..export_common import data_fingerprint

    results = {k: m.results for k, m in models.items()}
    left = preprocessed(results)
    pooled = {k: r for k, r in results.items() if k not in left}
    split = data_files(pooled) if len(pooled) > 1 else None
    if split:
        raise UserValueError(
            what=("the run's models were fitted on different data: "
                  + "; ".join(f"{f}: {', '.join(ms)}" for f, ms in split.items()) + "."
                  + "".join(f" {line}" for line in derivation_notes(pooled))),
            why=("the report sets the models' results side by side (the cross-check and the ranges "
                 "across models), which only means something when they read the same data."),
            next_step=("list models fitted on one data file in the run file, or refit one of them on "
                       "the other's data."))
    if not run.get("weekly_data"):
        return
    weekly = data_fingerprint(root / run["weekly_data"])
    other = {}
    for k, r in pooled.items():
        fp = same_data_fingerprint(r) or {}
        # The file the model read, or the source of its checked derivation:
        # weekly data matching either is the model's data.
        read = (r.data_fingerprint or {}).get("sha256")
        if fp.get("sha256") and weekly["sha256"] not in (fp["sha256"], read):
            name = fp.get("file") or "another file"
            other[k] = name + (f" (another version, {fp['sha256'][:12]})" if name == weekly["file"] else "")
    if other:
        # A model fitted on a checked preprocessing of this very file: the
        # report can't yet trace it back (0.12.1), so it asks for the
        # preprocessed file the model read.
        prepared = {k: (pooled[k].data_fingerprint or {}).get("file") or "its preprocessed file"
                    for k in other
                    if (p := pooled[k].data_preprocessing) is not None and p.checked
                    and p.derived_from.get("sha256") == weekly["sha256"]}
        raise UserValueError(
            what=(f"the run file's weekly_data ({weekly['file']}) isn't the data the models were fitted on: "
                  + "; ".join(f"{k} was fitted on {f}" for k, f in other.items()) + "."),
            why=("the report's spend, revenue and year-on-year figures come from the weekly data, so they "
                 "would describe other data than the models' results."
                 + (f" {', '.join(prepared)} read a preprocessed version of {weekly['file']}, and the report "
                    "can't yet take its figures from the file it was prepared from." if prepared else "")),
            next_step=((f"pass the preprocessed weekly file the models were fitted on "
                        f"({', '.join(sorted(set(prepared.values())))}) as weekly_data in the run file, "
                        "with the config that describes it." if len(prepared) == len(other) else "")
                       or ("name the data file the models were fitted on as weekly_data in the run file, or "
                           "refit the models on this file.")))


def column_names(config: dict, date_column: str = "date") -> dict:
    """A fit config with the weekly data's columns under one set of names
    (a Meridian config keeps them in ``coord_to_columns``)."""
    cfg = dict(config)
    if "coord_to_columns" in cfg:                       # a Meridian config
        cc = cfg["coord_to_columns"]
        cfg.update(date_column=cc.get("time"), geo_column=cc.get("geo"), target_column=cc.get("kpi"),
                   channel_columns=cfg.get("media_spend_to_channel") or cc.get("media_spend") or [],
                   control_columns=cc.get("controls") or [])
    cfg["date_column"] = cfg.get("date_column") or date_column
    return cfg


def channel_spend(weekly, config: dict):
    """One spend series per channel, including creatives, as in the data check.

    Keep the totals separate from the weekly file: a source column can have
    the same name as a channel, and other report figures use the source file.
    """
    import pandas as pd

    from ..diagnose.checks import spend_columns

    groups = spend_columns(column_names(config))
    return pd.DataFrame({c: weekly[cols].sum(axis=1, skipna=False)
                         for c, cols in groups.items()}, index=weekly.index)


def check_spend_columns(columns, config: dict, channels, date_column: str = "date") -> None:
    """Stops when the config names no spend column for one of ``channels``,
    or a column (a creative's too) that the weekly data doesn't have:
    ``channel_spend`` needs them all."""
    from ..diagnose import checks as ck

    groups = ck.spend_columns(column_names(config, date_column))
    unnamed = [ch for ch in channels if ch not in groups]
    absent = [f"{ch} ({c!r})" for ch, cols in groups.items() for c in cols if c not in columns]
    if unnamed or absent:
        raise UserValueError(
            what=" ".join(([f"the run file's config names no spend column for {', '.join(unnamed)}."] if unnamed else [])
                          + ([f"the weekly data doesn't have these spend columns: {', '.join(absent)}."] if absent else [])),
            why="the report counts the spend of every channel any of its models has, by week and by year.",
            next_step=("name the config of a model fitted on every channel as config in the run file, "
                       "with the weekly data it was fitted on."))


def check_channels(models: dict[str, ModelStats], left_channels: dict[str, list[str]] | None = None,
                   left_out: dict[str, str] | None = None) -> None:
    """Stops when no healthy model has every channel: then nothing can give
    the report's totals. Often one channel has two names. ``left_channels``:
    the channels of each model left out for its health (``left_out``: its
    status). The business spent on those too, so one that only such a model
    has stops the report rather than vanish from it. Also stops when no
    channel is in every model: then there is nothing to compare."""
    if not models:
        return
    healthy = {c for m in models.values() for c in m.channels}
    only_there = {k: sorted(set(cs) - healthy) for k, cs in (left_channels or {}).items() if set(cs) - healthy}
    every = healthy.union(*only_there.values())
    lack = {k: sorted(every - set(m.channels)) for k, m in models.items()}
    if all(lack.values()):
        steps = []
        if not any(healthy == set(m.channels) for m in models.values()):
            steps.append("if two of these names are the same channel, give it one name in every fit config "
                         "and fit again. Otherwise fit one model with every channel.")
        if only_there:
            one = len(only_there) == 1
            gone = ", ".join(sorted({c for cs in only_there.values() for c in cs}))
            steps.append(f"{'Fix' if steps else 'fix'} {'that model' if one else 'those models'} and fit "
                         f"{'it' if one else 'them'} again, or add {gone} to a model that passes.")
        raise UserValueError(
            what=("no model in this run includes every channel: "
                  + "; ".join(f"{k} doesn't have {', '.join(cs)}" for k, cs in lack.items()) + "."
                  + "".join(f" {k} has {', '.join(cs)}, but the report leaves it out because "
                            + ("its health can't be judged." if (left_out or {}).get(k) == "UNKNOWN"
                               else "it failed its health check.") for k, cs in only_there.items())),
            why=("the report's totals (revenue from media, profit, the budget scenarios) need a model "
                 "fitted on every channel."),
            next_step=" ".join(steps))
    if not set.intersection(*(set(m.channels) for m in models.values())):
        raise UserValueError(
            what=("no channel is in every model of this run: "
                  + "; ".join(f"{k} has {', '.join(sorted(m.channels))}" for k, m in models.items()) + "."),
            why="the report compares the models channel by channel, so it needs a channel that every model has.",
            next_step="use the same channel names in every fit config, and fit again.")


def check_weekly_data(name: str, weekly, config: dict, date_column: str = "date", skipped=()) -> None:
    """v0.12: diagnose_data's structure checks on the weekly data the report
    reads. A blocking finding (repeated or missing weeks, under a year of
    history, bad values, a channel that never spends) stops the report:
    every figure taken from the weekly data would be off without a word.
    Numbers written as text stop it the way the data check does.
    ``skipped``: each model's ``--skip-check`` record. A finding that every
    model was fitted past doesn't stop the report, whose health slide says so
    with the reason given."""
    from .. import number_columns
    from ..diagnose import checks as ck

    cfg = column_names(config, date_column)
    date, outcome = cfg["date_column"], cfg.get("target_column")
    shown = Path(name).name
    missing = [c for c in (date, outcome) if c not in weekly.columns]
    if missing:     # the checks can't run, so the report doesn't build on unchecked data (v0.12)
        raise UserValueError(
            what=(f"the weekly data ({shown}) has no {' or '.join(repr(c) for c in missing)} column, "
                  "which the run's config names."),
            why="the report checks the weekly data before using it, and can't without its date and outcome.",
            next_step="name the config the models were fitted with, and the data file it describes, in the run file.")
    groups = {ch: there for ch, cols in ck.spend_columns(cfg).items() if (there := [c for c in cols if c in weekly.columns])}
    number_columns.check_frame(shown, weekly, [outcome, *dict.fromkeys(c for cols in groups.values() for c in cols)])
    geo = cfg.get("geo_column") if cfg.get("geo_column") in weekly.columns else None
    df = weekly.assign(**({} if geo else {"_national": "national"}))    # a copy; national data: one row a week
    own = ck.add_up(df, groups)
    p = ck.Panel(df=df, date=date, geo=geo or "_national", outcome=outcome, channels=list(groups), members=groups, own=own,
                 controls=[c for c in (cfg.get("control_columns") or []) if c in weekly.columns])
    blocks = [c for c in ck.structure(p) if c["status"] == "block" and not data_check.went_past(c, list(skipped))]
    if blocks:
        raise UserValueError(
            what=f"the weekly data ({shown}) fails the data check: " + " ".join(c["finding"] for c in blocks),
            why=("every figure the report takes from the weekly data (spend, revenue, growth, the weeks "
                 "counted) would be off without a word, and models fitted on it can't be relied on."),
            next_step=("fix the data (diagnose_data lists each problem), refit the models on the fixed "
                       "file, and build the report again."))


def _grades_export(p: str, grades_dir: Path) -> Path | None:
    """A grades file's export path, resolved: relative to the grades file's
    folder (from v0.12), to a folder above it (the repository, before), or,
    for a dataset folder copied elsewhere, by its folder name beside the
    grades file."""
    for cand in [base / p for base in (grades_dir, *grades_dir.parents)] + [grades_dir / Path(p).name]:
        if p and cand.is_dir():
            return cand.resolve()
    return None


def check_grades_match(run: dict, root: Path, grades_path: Path, grades: dict) -> None:
    """v0.12: a run's grades must grade exactly the run's exports, or the
    deck would show grades of models it doesn't show. Stops with what
    differs."""
    ours = {(root / m["export"]).resolve(): m["export"] for m in run["models"].values()}
    theirs = {}
    for name, m in (grades.get("models") or {}).items():
        p = _grades_export(str(m.get("export", "")), grades_path.parent)
        theirs[p or f"(not found) {m.get('export')}"] = m.get("export") or name
    only_run = sorted(v for k, v in ours.items() if k not in theirs)
    only_grades = sorted(v for k, v in theirs.items() if k not in ours)
    if only_run or only_grades:
        parts = ([f"only in the run: {', '.join(only_run)}"] if only_run else []) \
            + ([f"only in the grades: {', '.join(only_grades)}"] if only_grades else [])
        raise UserValueError(
            what=f"the run file's grades file ({run['grades']}) grades other models than the run "
                 f"({'; '.join(parts)}).",
            why="the report would show grades of models it doesn't show, or channels graded "
                "without a model it shows.",
            next_step="grade the run's own exports (grade_models with a grading.json that lists them) "
                      "and name that grades.json in the run file, or remove the run file's grades key "
                      "so the report says the channels aren't graded.")


def period_label(period: str) -> str:
    """'2024-01-08/2026-12-28' -> 'Jan 2024 – Dec 2026'."""
    from datetime import date
    try:
        a, b = (date.fromisoformat(x.strip()[:10]) for x in period.replace(" to ", "/").split("/"))
    except ValueError:
        return period
    return f"{fmt.month(a)} – {fmt.month(b)}"
