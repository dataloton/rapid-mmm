"""The modelling knowledge base: one structured entry per finding.

Entries live in ``entries/*.json`` (packaged with the library). Each says
what a symptom looks like in the tools' outputs (a signal in ``signals``
with its thresholds), what it means in plain language, the fixes in rank
order, which engines it applies to, the evidence, and how far it is
established:

- ``validated``: a fix shown to improve recovery against a known truth;
- ``observed``: seen in a run or a dataset, no fix shown to work yet;
- ``hypothesis``: expected from how the models work, not yet seen.

Developer lessons stay in ``docs/LEARNINGS.md``; decisions in
``docs/DECISIONS.md``, which entries link to where a decision made a rule.

    from rapid_mmm import knowledge
    entry = knowledge.get("stuck-chain-or-competing-modes")
    knowledge.check(entry, chains=...)
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path

from ..errors import UserFacingError, UserKeyError
from . import signals

ENTRIES_DIR = Path(__file__).parent / "entries"
STATUSES = ("validated", "observed", "hypothesis")
ENGINES = ("any", "hb", "pymc-marketing", "meridian", "robyn")
FIX_KINDS = ("config", "code", "data", "design", "model", "reporting", "sampler")
REQUIRED = ("id", "title", "status", "status_note", "engines", "symptom", "diagnosis",
            "fixes", "evidence", "decisions", "learnings", "added", "grade_cap",
            "shared_blind_spot")
GRADE_CAPS = ("B", "C", "D", None)   # Phase 3, approved 2026-12-10
SYMPTOM_REQUIRED = ("signal", "reads", "fires_when", "thresholds", "thresholds_chosen")
EVIDENCE_REQUIRED = ("dataset", "run", "shows", "test")


class EntryError(UserFacingError, ValueError):
    """A knowledge-base entry breaks the schema."""


def validate(entry: Mapping) -> None:
    """Raise EntryError if an entry breaks the schema."""
    eid = entry.get("id", "?")

    def need(ok: bool, msg: str) -> None:
        if not ok:
            raise EntryError(
                what=f"knowledge-base entry {eid}: {msg}.",
                why="every entry in knowledge/entries must follow the schema the tools read.",
                next_step=(f"fix {eid}'s JSON file as the message says; docs/knowledge.md "
                           "describes each field."))

    missing = [k for k in REQUIRED if k not in entry]
    need(not missing, f"missing {missing}")
    extra = sorted(set(entry) - set(REQUIRED))
    need(not extra, f"unknown fields {extra}")
    need(isinstance(eid, str) and eid == eid.lower() and " " not in eid, "id must be kebab-case")
    need(entry["status"] in STATUSES, f"status must be one of {STATUSES}")
    need(bool(entry["status_note"].strip()), "status_note is empty")
    need(entry["engines"] and set(entry["engines"]) <= set(ENGINES), f"engines must be from {ENGINES}")
    s = entry["symptom"]
    need(all(k in s for k in SYMPTOM_REQUIRED), f"symptom needs {SYMPTOM_REQUIRED}")
    need(s["signal"] in signals.SIGNALS, f"unknown signal {s['signal']!r}")
    need(isinstance(s["reads"], list) and s["reads"], "symptom.reads must name the outputs read")
    need(isinstance(s["thresholds"], dict), "symptom.thresholds must be an object")
    need(bool(entry["diagnosis"].strip()), "diagnosis is empty")
    need(entry["grade_cap"] in GRADE_CAPS, f"grade_cap must be one of {GRADE_CAPS}")
    need(isinstance(entry["shared_blind_spot"], bool), "shared_blind_spot is a boolean")
    need(not entry["shared_blind_spot"] or entry["grade_cap"] == "C",
         "a shared blind spot caps at C (Phase 3 decision 3)")
    ranks = [f.get("rank") for f in entry["fixes"]]
    need(ranks == list(range(1, len(ranks) + 1)), "fixes must be ranked 1, 2, ...")
    for f in entry["fixes"]:
        need({"rank", "action", "kind", "built", "shown_to_work"} <= set(f),
             "a fix needs rank, action, kind, built, shown_to_work")
        need(f["kind"] in FIX_KINDS, f"fix kind must be one of {FIX_KINDS}")
        need(isinstance(f["built"], bool) and isinstance(f["shown_to_work"], bool),
             "built and shown_to_work are booleans")
    need(entry["evidence"], "no evidence")
    for e in entry["evidence"]:
        need(all(k in e for k in EVIDENCE_REQUIRED), f"evidence needs {EVIDENCE_REQUIRED}")
    validated = any(f["shown_to_work"] for f in entry["fixes"])
    need((entry["status"] == "validated") == validated,
         "status is validated exactly when a fix is shown to work against a known truth")


@lru_cache(maxsize=1)
def _load() -> tuple[dict, ...]:
    out = []
    for p in sorted(ENTRIES_DIR.glob("*.json")):
        e = json.loads(p.read_text(encoding="utf-8"))
        validate(e)
        if p.stem != e["id"]:
            raise EntryError(
                what=f"{p.name}: file name must be the id {e['id']!r}.",
                why="the tools find an entry by its id, through the file's name.",
                next_step=f"rename the file to {e['id']}.json, or change its id to {p.stem!r}.")
        out.append(e)
    return tuple(out)


def entries() -> list[dict]:
    """Every entry, validated, sorted by id."""
    return [dict(e) for e in _load()]


def get(entry_id: str) -> dict:
    for e in _load():
        if e["id"] == entry_id:
            return dict(e)
    raise UserKeyError(
        what=f"there is no knowledge-base entry {entry_id!r}.",
        why="an entry is named by its id, in kebab-case.",
        next_step=("ask again with one of the ids: "
                   + ", ".join(e["id"] for e in _load()) + "."))


def check(entry: Mapping | str, *args, **inputs) -> dict:
    """Run an entry's signal on tool outputs, with the entry's thresholds
    (keyword arguments override them)."""
    e = get(entry) if isinstance(entry, str) else entry
    s = e["symptom"]
    res = signals.SIGNALS[s["signal"]](*args, **{**s["thresholds"], **inputs})
    return {"id": e["id"], **res}
