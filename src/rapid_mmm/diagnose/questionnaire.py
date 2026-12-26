"""The readiness questionnaire: what the business knows that the data can't
say, in ``readiness.json`` next to the fit config.

The file is the source of truth (an MCP tool that asks the questions and
writes it comes later): ``{"schema_version": 1, "answers": {id: answer}}``.
A missing or null answer is unanswered; ``"none"`` answers a list question.
Each answer feeds a diagnose_data input (``apply``): declared mediators and
drivers, expected anomalies, experiments, and warnings of its own.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..errors import UserValueError
from ..regions import unknown_words
from ..textfiles import write_text

SCHEMA_VERSION = 1
FILE_NAME = "readiness.json"


def unknown_questions(ids: list[str]) -> str:
    return f"{'unknown question' if len(ids) == 1 else 'unknown questions'}: {', '.join(ids)}"

# (id, the question, what the answer feeds). The order is the order asked.
QUESTIONS = (
    ("kpi", "Which column is the KPI the model explains, and in what currency is money recorded? "
            "Answer {\"column\": ..., \"currency\": ...}.",
     "checked against the config's target; the currency fills a config without one"),
    ("decision", "What decision will the model support (for example next year's budget split, "
                 "whether to keep a channel)?",
     "recorded with the diagnosis"),
    ("brand_metrics", "Which brand-health, awareness, consideration or other metrics is the marketing "
                      "meant to move? Name the data columns, or \"none\".",
     "declared mediators"),
    ("known_drivers", "Which non-media drivers are known to move sales (price, promotion, distribution, "
                      "stock-outs)? Name the data columns, or \"none\".",
     "declared drivers, which can explain a low anomaly"),
    ("business_events", "Which business events had dates (launches, outages, strikes, recalls)? A list of "
                        "{\"what\", \"first_week\", \"last_week\", \"geos\"}, or \"none\".",
     "expected anomalies"),
    ("media_buying", "How is media bought, and do flights line up with promotions or seasons? Answer "
                     "{\"how\": ..., \"aligned\": {channel: [\"promotions\" | \"season\" | a column]}}.",
     "collinearity and confounding warnings"),
    ("experiments", "Which experiments have already run? The path of an experiments.csv "
                    "(templates/data/experiments.csv), or \"none\".",
     "registry records for the readout check"),
    ("seasonality", "What seasonality is known (peaks, holidays)? Text, or {\"notes\": ..., \"columns\": [...]} "
                    "naming the columns that carry it.",
     "recorded; named columns must be controls"),
    ("competitor_data", "Which competitor data is available? Name the data columns, or \"none\".",
     "named columns must be controls"),
    ("data_quirks", "Any definition changes, tracking breaks or missing periods? A list of {\"what\", "
                    "\"kind\" (definition_change, tracking_break, missing_period), \"first_week\", "
                    "\"last_week\", \"geos\", \"columns\"}, or \"none\".",
     "dated quirks become expected anomalies"),
)
IDS = tuple(q[0] for q in QUESTIONS)
QUIRK_KINDS = ("definition_change", "tracking_break", "missing_period")


@dataclass
class Readiness:
    """What the answers feed into the diagnosis, and what was wrong with them."""
    path: str | None = None
    answers: dict = field(default_factory=dict)
    unanswered: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    mediators: list[str] = field(default_factory=list)
    drivers: list[str] = field(default_factory=list)
    currency: str | None = None
    kpi: str | None = None
    expected: list[dict] = field(default_factory=list)      # {what, first_week, last_week, geos, source}
    aligned: dict = field(default_factory=dict)             # channel -> [promotions | season | column]
    records: list[dict] = field(default_factory=list)
    not_controls: dict = field(default_factory=dict)        # question -> columns that aren't controls
    quirks: list[dict] = field(default_factory=list)
    undated: list[dict] = field(default_factory=list)       # {what, source}: no first_week, so never matched


def template() -> dict:
    """A blank file: every question, unanswered, with its wording."""
    return {"schema_version": SCHEMA_VERSION,
            "questions": {qid: ask for qid, ask, _ in QUESTIONS},
            "answers": {qid: None for qid in IDS}}


def read(path: str | Path) -> dict:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("answers"), dict):
        raise UserValueError(
            what=f"{path}: a readiness file needs an \"answers\" object.",
            why="the questionnaire stores each answer under \"answers\", keyed by question id.",
            next_step=("fix the file so it has {\"answers\": {...}}, or delete it and answer the "
                       "questions again with the readiness_questionnaire tool."))
    if raw.get("schema_version", SCHEMA_VERSION) != SCHEMA_VERSION:
        raise UserValueError(
            what=f"{path}: schema_version {raw.get('schema_version')} isn't supported.",
            why=f"this rapid-mmm reads readiness files with schema_version {SCHEMA_VERSION}.",
            next_step=(f"set schema_version to {SCHEMA_VERSION} if the answers follow this version's "
                       "questions, or answer the questions again with the readiness_questionnaire tool."))
    return raw


def _columns(r: Readiness, qid: str, value, columns: set[str]) -> list[str]:
    if value == "none":
        return []
    if not (isinstance(value, list) and all(isinstance(v, str) for v in value)):
        r.problems.append(f"{qid}: expected a list of column names or \"none\"")
        return []
    missing = [v for v in value if v not in columns]
    if missing:
        r.problems.append(f"{qid}: {', '.join(missing)} {'is' if len(missing) == 1 else 'are'} not in the data")
    return [v for v in value if v in columns]


def _dated(r: Readiness, qid: str, items, weeks: set[str], geos: set[str], source: str) -> list[dict]:
    if items == "none":
        return []
    if not isinstance(items, list):
        r.problems.append(f"{qid}: expected a list or \"none\"")
        return []
    out = []
    for i, e in enumerate(items):
        if not isinstance(e, dict) or not e.get("what"):
            r.problems.append(f"{qid}[{i}]: each item needs \"what\"")
            continue
        g = e.get("geos", "all")
        g = "all" if g in (None, "all") else ([g] if isinstance(g, str) else list(g))
        if g != "all" and set(g) - geos:
            absent = sorted(set(g) - geos)
            r.problems.append(f"{qid}[{i}] ({e['what']}): {'geo' if len(absent) == 1 else 'geos'} "
                              f"{unknown_words(absent, geos)} not in the data")
        first, last = e.get("first_week"), e.get("last_week") or e.get("first_week")
        if first is None:
            r.undated.append({"what": e["what"], "source": source})
            out.append({"what": e["what"], "dated": False, **{k: e[k] for k in ("kind", "columns") if k in e}})
            continue
        if first not in weeks or last not in weeks or last < first:
            r.problems.append(f"{qid}[{i}] ({e['what']}): first_week/last_week must be weeks in the data "
                              f"(got {first} to {last})")
            continue
        out.append({"what": e["what"], "first_week": first, "last_week": last, "geos": g, "dated": True,
                    "source": source, **{k: e[k] for k in ("kind", "columns") if k in e}})
    return out


def apply(path: str | Path | None, *, columns: list[str], channels: list[str], controls: list[str],
          outcome: str, weeks: list[str], geos: list[str], answers: dict | None = None) -> Readiness:
    """Read a readiness file (None: there isn't one) and turn its answers
    into diagnosis inputs, collecting what is wrong rather than failing.
    ``answers`` checks answers not yet written, as if they were the file at
    ``path`` (relative paths in them resolve against its folder)."""
    r = Readiness()
    if answers is None and (path is None or not Path(path).exists()):
        r.unanswered = list(IDS)
        return r
    path = Path(path)
    raw = {"answers": answers} if answers is not None else read(path)
    r.path = path.as_posix()
    a = r.answers = raw["answers"]
    unknown = sorted(set(a) - set(IDS))
    if unknown:
        r.problems.append(unknown_questions(unknown))
    r.unanswered = [q for q in IDS if a.get(q) in (None, "", [], {})]
    cols, wk, gs = set(columns), set(weeks), set(geos)

    k = a.get("kpi")
    if k is not None:
        if not isinstance(k, dict):
            r.problems.append("kpi: expected {\"column\", \"currency\"}")
        else:
            r.kpi, r.currency = k.get("column"), k.get("currency")
            if r.kpi and r.kpi != outcome:
                r.problems.append(f"kpi: the questionnaire's KPI is {r.kpi}, but the config models {outcome}")
    if a.get("brand_metrics") is not None:
        r.mediators = _columns(r, "brand_metrics", a["brand_metrics"], cols)
    if a.get("known_drivers") is not None:
        r.drivers = _columns(r, "known_drivers", a["known_drivers"], cols)
    if a.get("business_events") is not None:
        r.expected += [e for e in _dated(r, "business_events", a["business_events"], wk, gs, "business event")
                       if e["dated"]]
    mb = a.get("media_buying")
    if isinstance(mb, dict) and mb.get("aligned"):
        for ch, with_ in mb["aligned"].items():
            if ch not in channels:
                r.problems.append(f"media_buying: {ch} is not a channel in the config")
                continue
            with_ = [with_] if isinstance(with_, str) else list(with_)
            bad = [w for w in with_ if w not in ("promotions", "season") and w not in cols]
            if bad:
                r.problems.append(f"media_buying: {ch} aligned with {', '.join(bad)}, which is neither "
                                  "\"promotions\", \"season\" nor a column")
            r.aligned[ch] = [w for w in with_ if w not in bad]
    elif mb is not None and not isinstance(mb, (str, dict)):
        r.problems.append("media_buying: expected text or {\"how\", \"aligned\"}")
    ex = a.get("experiments")
    if ex not in (None, "none"):
        from ..registry import records_from_csv

        f = Path(ex) if Path(ex).is_absolute() else path.parent / ex
        try:
            r.records = records_from_csv(f)
        except (OSError, ValueError, KeyError) as e:
            r.problems.append(f"experiments: {e}")
    s = a.get("seasonality")
    if isinstance(s, dict) and s.get("columns") is not None:
        named = _columns(r, "seasonality", s["columns"], cols)
        if [c for c in named if c not in controls]:
            r.not_controls["seasonality"] = [c for c in named if c not in controls]
    if a.get("competitor_data") is not None:
        named = _columns(r, "competitor_data", a["competitor_data"], cols)
        if [c for c in named if c not in controls]:
            r.not_controls["competitor_data"] = [c for c in named if c not in controls]
    if a.get("data_quirks") is not None:
        r.quirks = _dated(r, "data_quirks", a["data_quirks"], wk, gs, "data quirk")
        for q in r.quirks:
            if q.get("kind") not in QUIRK_KINDS:
                r.problems.append(f"data_quirks ({q['what']}): kind must be one of {', '.join(QUIRK_KINDS)}")
            for c in q.get("columns") or []:
                if c not in cols:
                    r.problems.append(f"data_quirks ({q['what']}): {c} is not in the data")
        r.expected += [q for q in r.quirks if q["dated"]]
    return r


def expected_for(event: dict, expected: list[dict]) -> list[str]:
    """What the questionnaire expected in an anomaly event's geo and weeks."""
    return [e["what"] for e in expected
            if (e["geos"] == "all" or event["geo"] in e["geos"])
            and e["first_week"] <= event["last_week"] and event["first_week"] <= e["last_week"]]


# ------------------------------------------------------------- asking, one group at a time

GROUPS = (
    ("the business", ("kpi", "decision")),
    ("what moves sales", ("brand_metrics", "known_drivers", "business_events")),
    ("media and tests", ("media_buying", "experiments")),
    ("context and data quirks", ("seasonality", "competitor_data", "data_quirks")),
)
_ASK = {qid: (ask, feeds) for qid, ask, feeds in QUESTIONS}


def _answered(answers: dict, qid: str) -> bool:
    return answers.get(qid) not in (None, "", [], {})


def ask(qids) -> list[dict]:
    return [{"id": q, "question": _ASK[q][0], "feeds": _ASK[q][1]} for q in qids]


def next_group(answers: dict) -> tuple[str, tuple[str, ...]] | None:
    for name, qids in GROUPS:
        if not all(_answered(answers, q) for q in qids):
            return name, qids
    return None


def _question_of(problem: str) -> str:
    return problem.split(":")[0].split("[")[0].split(" (")[0].strip()


def session(config: str | Path, answers: dict | None = None, *, group: str | None = None,
            path: str | Path | None = None) -> dict:
    """One step of the questionnaire for the readiness_questionnaire tool.

    Without ``answers``: the questions of ``group`` (default: the first group
    with an unanswered question). With them (any questions, one group or
    all): validate them against the data, and only if they are usable merge
    them into the file next to the config, run diagnose_data with it, and
    return the verdict, the summary and the next group's questions.
    """
    from . import checks as ck
    from . import diagnose                  # the package's diagnose() function

    if answers is not None and not isinstance(answers, dict):
        raise UserValueError(
            what=f"answers must map question ids to answers; got a {type(answers).__name__}.",
            why="each answer is filed under the id of the question it answers.",
            next_step=("give answers as an object keyed by the ids the questions were asked with, "
                       f"e.g. {{\"seasonality\": ...}}; the ids are {', '.join(IDS)}."))
    config = Path(config)
    path = Path(path) if path else config.parent / FILE_NAME
    stored = dict(read(path)["answers"]) if path.exists() else {}
    names = {name: qids for name, qids in GROUPS}
    if group is not None and group not in names:
        raise UserValueError(
            what=f"there is no question group {group!r}.",
            why=f"group must be one of: {', '.join(names)}.",
            next_step="ask again with one of those groups, or leave group out for the next unanswered one.")

    def progress(ans):
        return {"answered": [q for q in IDS if _answered(ans, q)],
                "unanswered": [q for q in IDS if not _answered(ans, q)]}

    def asking(ans, grp=None):
        nxt = (grp, names[grp]) if grp else next_group(ans)
        return None if nxt is None else {"group": nxt[0], "questions": ask(nxt[1])}

    if answers is None:
        nxt = asking(stored, group)
        return {"status": "asking" if nxt else "complete", "file": path.name, **progress(stored),
                **(nxt or {}),
                "note": None if nxt else "Every question is answered; pass answers to change one."}
    unknown = sorted(set(answers) - set(IDS))
    if unknown:
        return {"status": "rejected", "file": path.name, "problems": [unknown_questions(unknown)],
                "questions": ask([q for q in IDS if q in answers]), **progress(stored)}
    merged = {**stored, **answers}
    p = ck.load(config)                     # the data's columns, weeks and geos
    rd = apply(path, answers=merged, columns=list(p.df.columns), channels=p.channels, controls=p.controls,
               outcome=p.outcome, weeks=[str(d) for d in p.df[p.date]], geos=[str(g) for g in p.df[p.geo]])
    mine = [x for x in rd.problems if _question_of(x) in answers]
    if mine:
        return {"status": "rejected", "file": path.name, "problems": mine,
                "questions": ask([q for q in IDS if q in answers]),
                "note": "Nothing was written: fix these answers and send them again.", **progress(stored)}
    raw = {"schema_version": SCHEMA_VERSION, "questions": {q: _ASK[q][0] for q in IDS},
           "answers": {q: merged.get(q) for q in IDS}}
    write_text(path, json.dumps(raw, indent=2) + "\n")
    res = diagnose(config, readiness=path)
    rc = next(c for c in res["checks"] if c["check"] == "readiness.questionnaire")
    nxt = asking(merged)
    return {"status": "saved", "file": path.name, **progress(merged),
            "next": nxt, "verdict": res["verdict"], "summary": res["summary"],
            "questionnaire_check": {"status": rc["status"], "finding": rc["finding"]}}
