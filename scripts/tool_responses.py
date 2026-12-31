"""Document every MCP tool's answer: docs/tool_responses.md and docs/schemas/.

    python scripts/tool_responses.py [--check]

It calls every server tool through the MCP server itself (`mcp.call_tool`,
so each answer is the JSON a client receives) on the default sample,
business F, with the registry, grades and user folder in a temporary
folder. Two tools can't answer on business F and run on other committed
data, said in their section: get_mta_crosscheck on sample A (the only one
with MTA evidence) and the creative-level answer of
get_creative_effectiveness on hb_sample (the only export with creative
tables). list_models also runs on sample A (for Robyn's pareto_models,
benchmark and MTA entries) and hb_sample (for creatives and synergies).
analyze_experiment's reads need the pyfixest extra; without it the
committed schema is kept and the script says so, while its A/A read (no
extra) is still called and checked against that schema.

From the answers it infers each field's JSON type and whether it was
present every time its parent was; the meaning of each field comes from
scripts/tool_response_fields.py. The script stops when an answer has a
field with no meaning written there, or one only ever seen as null with no
type declared, so a new field can't reach the docs undescribed.

"Always present" means present in every answer the script saw. A field
can be declared optional in tool_response_fields.py when the code adds it
only in some cases the sample doesn't reach.

With --check it writes nothing and exits 1 if a committed file differs.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = "docs/tool_responses.md"
SCHEMA_DIR = "docs/schemas"
SCHEMA_ID = "https://github.com/dataloton/rapid-mmm/blob/main/docs/schemas/"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tool_response_fields as notes  # noqa: E402


@dataclass
class Call:
    tool: str
    args: dict = field(default_factory=dict)
    label: str = ""
    env: dict = field(default_factory=dict)       # extra environment for this call
    needs: str | None = None                       # a module the call needs (an extra)
    answer: object = None
    skipped: str | None = None


def server_tools() -> list[str]:
    from rapid_mmm import server
    return [t.name for t in asyncio.run(server.mcp.list_tools())]


def _one_fitted(work: Path) -> str:
    """A models folder as init leaves it, with one of its two engines fitted."""
    root = work / "one_fitted"
    (root / "configs").mkdir(parents=True, exist_ok=True)
    (root / "configs" / "pymc.json").write_text("{}", encoding="utf-8")
    listed = {"hb": str(ROOT / "data" / "business_f" / "hb_fit"), "pymc": "pymc"}
    (root / "models.json").write_text(json.dumps(listed), encoding="utf-8")
    return str(root)


def _orders(work: Path) -> str:
    """Business F as if its outcome were orders. No bundled sample explains a
    count, whose answers leave out what needs money (issue 176). Only names and
    types are read here, so the figures stay as they are."""
    root, sample = work / "orders", ROOT / "data" / "business_f"
    for name in ("hb_fit", "pymc_fit"):
        shutil.copytree(sample / name, root / name, dirs_exist_ok=True)
        path = root / name / "model_info.json"
        info = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**info, "outcome": "kpi", "outcome_column": "orders", "outcome_from": "name"}),
                        encoding="utf-8")
    header, weeks = (sample / "weekly.csv").read_text(encoding="utf-8").split("\n", 1)
    (root / "weekly.csv").write_text(header.replace("revenue", "orders") + "\n" + weeks, encoding="utf-8")
    space = json.loads((sample / "workspace.json").read_text(encoding="utf-8"))["geo_data"]
    (root / "workspace.json").write_text(json.dumps({"geo_data": {**space, "outcome_column": "orders"}}), encoding="utf-8")
    (root / "models.json").write_text(json.dumps({m: m for m in ("hb_fit", "pymc_fit")}), encoding="utf-8")
    return str(root)


def calls(work: Path) -> list[Call]:
    """The calls, in order: business F unless an env says otherwise. None asks
    for the returns of a Robyn model or of one model alone, and the schemas
    can refuse those answers (issue 160)."""
    sample_a = str(ROOT / "data")
    creative = "hb=" + str(ROOT / "data" / "hb" / "hb_sample")
    diag = str(ROOT / "data" / "business_f" / "diagnosis" / "config.json")
    orders = {"label": "on a model of orders", "env": {"MMM_DATA_DIR": _orders(work)}}
    return [
        Call("list_models"),
        Call("list_models", label="with an engine set up and not fitted yet", env={"MMM_DATA_DIR": _one_fitted(work)}),
        Call("list_models", label="on sample A", env={"MMM_DATA_DIR": sample_a}),
        Call("list_models", label="on hb_sample", env={"MMM_MODELS": creative}),
        Call("list_channels"),
        Call("get_model_summary"),
        Call("get_model_summary", {"model": "pymc_fit"}),
        Call("get_model_summary", **orders),
        Call("get_channel_roi", {"channel": "tv"}),
        Call("get_channel_roi", {"channel": "olv", "model": "pymc_fit"}),
        Call("get_channel_roi", {"channel": "tv"}, **orders),
        Call("get_model_health"),
        Call("get_model_health", {"model": "hb_fit"}),
        Call("get_channel_contribution"),
        Call("get_channel_contribution", {"channel": "tv"}),
        Call("get_creative_effectiveness"),
        Call("get_creative_effectiveness", label="on hb_sample", env={"MMM_MODELS": creative}),
        Call("run_budget_scenario", {"budget": "$50k from tv to search"}),
        Call("run_budget_scenario", {"budget": "$50k more on search"}, **orders),
        Call("optimize_budget"),
        Call("optimize_budget", {"objective": "p10", "min_prob_gain": 0.8, "model": "pymc_fit"}),
        Call("optimize_budget", {"total_budget": 45_800_000}, **orders),
        Call("compare_models"),
        Call("compare_models", {"curves_only": True}),
        Call("get_mta_crosscheck", label="on sample A", env={"MMM_DATA_DIR": sample_a}),
        Call("diagnose_data", {"config": diag}),
        Call("readiness_questionnaire", {"config": diag}),
        Call("design_experiment", {"channel": "tv", "fold_strategy": "random", "register_as": "planned-tv"}),
        # After the planned test is registered, so the answer shows how a
        # test with no result yet is named (not_graded_yet, 0.12.1).
        Call("grade_models", {"out_dir": str(work / "home" / "grades")}),
        Call("design_experiment", {"design": "scale_up", "channel": "search", "spend_change_pct": 0.5,
                                   "fold_strategy": "random"}),
        Call("design_experiment", {"channel": "tv", "fold_strategy": "random"}, **orders),
        Call("list_experiments"),
        Call("get_experiment", {"experiment_id": "planned-tv"}),
        # A test with a result and earlier revisions: business F's registry
        # has none until analyze_experiment runs, which needs an extra.
        Call("get_experiment", {"experiment_id": "e-tv-go-dark-atlantic"}, label="on business E's registry",
             env={"MMM_EXPERIMENTS": str(ROOT / "data" / "business_e" / "experiments")}),
        # The A/A read (0.12.1), before any result: two past weeks stand in
        # for the A/A weeks, which lie after the data. Needs no extra.
        Call("analyze_experiment", {"experiment_id": "planned-tv", "aa": "read",
                                    "start_date": "2025-05-19", "end_date": "2025-05-26"},
             label="for the A/A read, with two past weeks standing in for the A/A weeks"),
        Call("analyze_experiment", {"experiment_id": "planned-tv", "start_date": "2025-06-02",
                                    "end_date": "2025-07-21", "methods": ["pyfixest"]},
             needs="pyfixest"),
        # A read shorter than the design: the early-read warning (0.12.1).
        Call("analyze_experiment", {"experiment_id": "planned-tv", "start_date": "2025-06-02",
                                    "end_date": "2025-06-30", "methods": ["pyfixest"]},
             label="as an early read, 5 of the 8 weeks", needs="pyfixest"),
        Call("recommend_next_measurement", {"fold_strategy": "random"}),
        Call("recommend_next_measurement", {"fold_strategy": "random", "channels": ["tv"]}, **orders),
        Call("get_run_history"),
    ]


def _budget(text: str) -> dict:
    """Every channel's spend with the README's example, $50k moved from TV to
    search, or with $50k more on search and none taken from TV."""
    from rapid_mmm import server
    spend = {ch: server.get_channel_roi(ch)["spend"] for ch in server.list_channels()}
    spend["search"] += 50_000
    if "from tv" in text:
        spend["tv"] -= 50_000
    return spend


def _client_answer(result):
    """The JSON a client reads: an object's text, or a list's structured result."""
    if result.is_error:
        raise RuntimeError(result.content[0].text)
    if result.structured_content is not None and set(result.structured_content) == {"result"}:
        return result.structured_content["result"]
    return json.loads(result.content[0].text)


KEEP = ("PYTHONPATH", "PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE", "LOCALAPPDATA",
        "APPDATA", "REQUIRE_CORE")
CLEAR = ("MMM_MODELS", "MMM_DATA_DIR", "MMM_EXPERIMENTS", "MMM_RUNS", "MMM_GEO_DATA", "RAPID_MMM_HOME")


def collect(work: Path) -> list[Call]:
    """Make every call; restores the environment and the model cache after."""
    from rapid_mmm import server
    saved = dict(os.environ)
    out = calls(work)
    try:
        for c in out:
            for k in CLEAR:
                os.environ.pop(k, None)
            os.environ["RAPID_MMM_HOME"] = str(work / "home")
            os.environ["MMM_EXPERIMENTS"] = str(work / "experiments")
            os.environ.update(c.env)
            server.get_models.cache_clear()
            if c.needs and importlib.util.find_spec(c.needs) is None:
                c.skipped = f"needs the {c.needs} extra, which isn't installed here"
                continue
            args = dict(c.args)
            if isinstance(args.get("budget"), str):
                args["budget"] = _budget(args["budget"])
            c.answer = _client_answer(asyncio.run(server.mcp.call_tool(c.tool, args)))
    finally:
        os.environ.clear()
        os.environ.update(saved)
        server.get_models.cache_clear()
    return out


# ------------------------------------------------------------------ inference

def _jtype(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    return "object"


@dataclass
class Node:
    types: set = field(default_factory=set)
    objects: int = 0                               # times seen as an object
    props: dict = field(default_factory=dict)      # name -> Node, first-seen order
    present: dict = field(default_factory=dict)    # name -> times present
    items: "Node | None" = None
    values: "Node | None" = None                   # a map's values
    key_kind: str | None = None


def _names(answers: list[Call]) -> dict[str, str]:
    """Names that are data, not field names: models, channels, geos, tests."""
    from rapid_mmm import server
    kinds: dict[str, str] = {}
    saved = dict(os.environ)
    try:
        for env in ({}, {"MMM_DATA_DIR": str(ROOT / "data")}, {"MMM_MODELS": "hb=" + str(ROOT / "data" / "hb" / "hb_sample")}):
            for k in CLEAR:
                os.environ.pop(k, None)
            os.environ.update(env)
            server.get_models.cache_clear()
            ms = server.get_models()
            for name in ms.names:
                kinds.setdefault(name, "model")
                r = ms.get(name)
                for ch in r.list_channels():
                    kinds.setdefault(ch, "channel")
                for g in r.list_geos():
                    kinds.setdefault(g, "geo")
    finally:
        os.environ.clear()
        os.environ.update(saved)
        server.get_models.cache_clear()
    import csv
    with open(ROOT / "data" / "business_f" / "weekly.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            kinds.setdefault(row["geo"], "geo")
    for k, v in notes.NAMES.items():
        kinds.setdefault(k, v)
    return kinds


def _observe(tool: str, node: Node, value, path: str, kinds: dict[str, str]) -> None:
    t = _jtype(value)
    node.types.add(t)
    if f"{tool}:{path}" in notes.OPEN:          # contents vary by engine or check: not pinned
        return
    if t == "object":
        node.objects += 1
        kind = notes.MAPS.get(f"{tool}:{path}")
        if kind is None and value and all(k in kinds for k in value):
            found = {kinds[k] for k in value}
            kind = found.pop() if len(found) == 1 else "name"
        if kind is not None and node.props == {}:
            node.key_kind = kind
            node.values = node.values or Node()
            for v in value.values():
                _observe(tool, node.values, v, path + "{" + kind + "}", kinds)
            return
        for k, v in value.items():
            child = node.props.setdefault(k, Node())
            node.present[k] = node.present.get(k, 0) + 1
            _observe(tool, child, v, f"{path}.{k}" if path else k, kinds)
    elif t == "array":
        node.items = node.items or Node()
        for v in value:
            _observe(tool, node.items, v, path + "[]", kinds)


def infer(answers: list[Call]) -> dict[str, Node]:
    kinds = _names(answers)
    roots: dict[str, Node] = {}
    for c in answers:
        if c.skipped:
            continue
        _observe(c.tool, roots.setdefault(c.tool, Node()), c.answer, "", kinds)
    return roots


# ------------------------------------------------------------------ rendering

class Undescribed(Exception):
    pass


USED: set = set()


def _describe(tool: str, path: str, leaf: str, missing: list) -> str:
    d = notes.FIELDS.get(tool, {}).get(path)
    if d:
        USED.add((tool, path))
    else:
        d = notes.COMMON.get(leaf)
        USED.add(("*", leaf))
    if not d:
        missing.append(f"{tool}: {path}")
        return ""
    return d


def unused(rendered_tools: set) -> list[str]:
    """Meanings that match no field: stale entries in tool_response_fields.py."""
    out = [f"{t}: {p}" for t, paths in notes.FIELDS.items() if t in rendered_tools
           for p in paths if p != "[]" and (t, p) not in USED]
    out += [f"COMMON: {k}" for k in notes.COMMON if ("*", k) not in USED]
    return out


ORDER = ["object", "array", "string", "number", "boolean", "null"]


def _schema(tool: str, node: Node, path: str, leaf: str, missing: list, described: bool = True) -> dict:
    """A node's schema. Array items and map values aren't fields of their
    own: they take no description (the field holding them has one)."""
    types = set(node.types) | set(notes.TYPES.get(f"{tool}:{path}", ()))
    if types == {"null"}:
        missing.append(f"{tool}: {path} (only ever null: declare its type in TYPES)")
    tl = [t for t in ORDER if t in types]
    s: dict = {"type": tl[0] if len(tl) == 1 else tl}
    if described and path:
        d = _describe(tool, path, leaf, missing)
        if d:
            s["description"] = d
    if node.values is not None:
        s["propertyNames"] = {"description": f"a {node.key_kind} name"}
        s["additionalProperties"] = _schema(tool, node.values, path + "{" + node.key_kind + "}",
                                            leaf, missing, described=False)
    elif node.props:
        s["properties"] = {}
        req = []
        optional = set(notes.OPTIONAL.get(tool, ()))
        for k, child in node.props.items():
            p = f"{path}.{k}" if path else k
            s["properties"][k] = _schema(tool, child, p, k, missing)
            if node.present[k] == node.objects and p not in optional and k not in notes.NEVER_ALWAYS:
                req.append(k)
        if req:
            s["required"] = req
    if node.items is not None and node.items.types:
        s["items"] = _schema(tool, node.items, path + "[]", leaf, missing, described=False)
        if not path and not node.items.props:     # the answer itself is a list of plain values
            s["items"]["description"] = _describe(tool, "[]", "", missing)
    return s


def rows_from_schema(s: dict, path: str = "", required: bool = True) -> list[tuple]:
    """The docs table, read back from a schema: (field, type, always, meaning)."""
    rows = []
    t = s.get("type", "")
    if path and "description" in s:
        rows.append((path, " or ".join(t) if isinstance(t, list) else t, required, s["description"]))
    for k, child in s.get("properties", {}).items():
        rows += rows_from_schema(child, f"{path}.{k}" if path else k, k in s.get("required", ()))
    if isinstance(s.get("additionalProperties"), dict):
        kind = s.get("propertyNames", {}).get("description", "a name").split()[-2]
        rows += rows_from_schema(s["additionalProperties"], f"{path}{{{kind}}}", True)
    if isinstance(s.get("items"), dict):
        rows += rows_from_schema(s["items"], f"{path}[]", True)
    return rows


def strict(schema: dict) -> dict:
    """A copy that also refuses undocumented fields (for the tests)."""
    s = copy.deepcopy(schema)

    def walk(n):
        if isinstance(n, dict):
            if "properties" in n and "additionalProperties" not in n:
                n["additionalProperties"] = False
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)
    walk(s)
    return s


def _doc_sentence(tool: str) -> str:
    from rapid_mmm import server
    doc = (getattr(server, tool).__doc__ or "").strip().split("\n\n")[0]
    return " ".join(doc.split())


def render(answers: list[Call]) -> dict[str, str]:
    """{repository path: text} for the docs and every schema."""
    roots = infer(answers)
    tools = server_tools()
    missing: list[str] = []
    files: dict[str, str] = {}
    sections = []
    built = set()          # tools whose schema was built from answers
    for tool in tools:
        seen = [c for c in answers if c.tool == tool]
        skipped = [c.skipped for c in seen if c.skipped]
        path = ROOT / SCHEMA_DIR / f"{tool}.json"
        # Answers from only some of a tool's calls (analyze_experiment's A/A
        # read runs without pyfixest, its reads don't) would publish a schema
        # missing the others' fields: keep the committed one, as for no answer.
        if tool not in roots or skipped:
            if not path.is_file():
                raise SystemExit(f"{tool}: no answer ({skipped}) and no committed schema to keep")
            schema = json.loads(path.read_text(encoding="utf-8"))
            kept = skipped[0] if skipped else "not called"
        else:
            schema = {"$schema": "https://json-schema.org/draft/2020-12/schema",
                      "$id": f"{SCHEMA_ID}{tool}.json",
                      "title": f"{tool} response",
                      "description": _doc_sentence(tool),
                      **_schema(tool, roots[tool], "", tool, missing)}
            kept = None
            built.add(tool)
        files[f"{SCHEMA_DIR}/{tool}.json"] = json.dumps(schema, indent=2, ensure_ascii=False) + "\n"
        sections.append(_section(tool, seen, rows_from_schema(schema), schema, kept=kept))
    if missing:
        raise Undescribed("describe these fields in scripts/tool_response_fields.py:\n  " + "\n  ".join(missing))
    stale = unused(built)
    if stale:
        raise Undescribed("these meanings match no field (remove or fix them):\n  " + "\n  ".join(stale))
    files[DOC] = _doc(sections)
    return files


def _section(tool, seen, rows, schema, kept=None) -> str:
    def show(v):
        # A path is shown relative to the repository: never a home folder.
        if isinstance(v, str) and Path(v).is_absolute() and Path(v).resolve().is_relative_to(ROOT):
            v = Path(v).resolve().relative_to(ROOT).as_posix()
        return json.dumps(v)

    labels = []
    for c in seen:
        args = ", ".join(f"{k}={show(v)}" for k, v in c.args.items() if k != "out_dir")
        if c.tool == "run_budget_scenario":
            args = "budget=every channel's spend, with " + (
                "$50k moved from tv to search" if "from tv" in c.args["budget"] else c.args["budget"])
        labels.append(f"`{tool}({args})`" + (f" {c.label}" if c.label else ""))
    top = schema["type"] if isinstance(schema["type"], str) else " or ".join(schema["type"])
    lines = [f"## `{tool}`", "", schema.get("description", ""), "",
             f"Answer: {'an array' if top == 'array' else 'an object'}"
             f" ([schema](schemas/{tool}.json)). Seen in: " + "; ".join(labels) + "."]
    needs = sorted({c.needs for c in seen if c.needs})
    if needs:
        lines += ["", f"Checked against a real answer only where the {', '.join(needs)} extra is "
                  "installed; elsewhere the test keeps the committed schema."]
    lines += ["", "| Field | Type | Always present | Meaning |", "|---|---|---|---|"]
    for path, types, always, desc in rows:
        p = path.replace("|", "\\|")
        lines.append(f"| `{p}` | {types} | {'yes' if always else 'no'} | {desc} |")
    return "\n".join(lines)


def _doc(sections: list[str]) -> str:
    head = notes.INTRO.strip()
    toc = "\n".join(f"- [`{s.splitlines()[0][4:-1]}`](#{s.splitlines()[0][4:-1].replace('_', '_')})"
                    for s in sections)
    return head + "\n\n" + toc + "\n\n" + "\n\n".join(sections) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if a file is out of date")
    a = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        answers = collect(Path(tmp))
        try:
            files = render(answers)
        except Undescribed as e:
            print(e)
            return 1
    for c in answers:
        if c.skipped:
            print(f"{c.tool}: {c.skipped}; the committed schema is kept")
    stale = []
    for rel, text in files.items():
        path = ROOT / rel
        old = path.read_text(encoding="utf-8").replace("\r\n", "\n") if path.is_file() else None
        if old != text:
            stale.append(rel)
            if not a.check:
                from rapid_mmm.textfiles import write_text
                path.parent.mkdir(parents=True, exist_ok=True)
                write_text(path, text)
    extra = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / SCHEMA_DIR).glob("*.json")
                   if p.relative_to(ROOT).as_posix() not in files) if (ROOT / SCHEMA_DIR).is_dir() else []
    for rel in extra:
        stale.append(rel)
        if not a.check:
            (ROOT / rel).unlink()
    print(("out of date: " if a.check else "written: ") + (", ".join(stale) or "nothing"))
    return 1 if (a.check and stale) else 0


if __name__ == "__main__":
    raise SystemExit(main())
