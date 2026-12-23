"""The published response formats (docs/tool_responses.md, docs/schemas/)
match what the tools answer.

`scripts/tool_responses.py` calls every server tool on the default sample
(business F; MTA on sample A, which has MTA evidence) and writes the docs
and one JSON Schema per tool. Here every answer is validated against its
committed schema (a field marked always present must be there, and no field
may be missing from the schema), and the generated files must equal the
committed ones, so the docs can't drift from the code.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "docs" / "schemas"
DOC = ROOT / "docs" / "tool_responses.md"


def _script():
    spec = importlib.util.spec_from_file_location("tool_responses", ROOT / "scripts" / "tool_responses.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tool_responses"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    """Every tool's answers, and the docs and schemas built from them."""
    gen = _script()
    work = tmp_path_factory.mktemp("tool_responses")
    answers = gen.collect(work)
    return gen, answers, gen.render(answers)


def _committed_schema(tool: str) -> dict:
    path = SCHEMAS / f"{tool}.json"
    assert path.is_file(), f"no committed schema for {tool}: run python scripts/tool_responses.py"
    return json.loads(path.read_text(encoding="utf-8"))


def test_every_server_tool_has_a_schema_and_a_section():
    tools = set(_script().server_tools())
    assert len(tools) == 20
    assert {p.stem for p in SCHEMAS.glob("*.json")} == tools
    doc = DOC.read_text(encoding="utf-8")
    for name in tools:
        assert f"## `{name}`" in doc


def test_every_answer_on_business_f_fits_its_schema(generated):
    """A field the schema marks always present must be there, and every
    field in an answer must be in the schema (strict: no undocumented field)."""
    from jsonschema import Draft202012Validator
    gen, answers, _ = generated
    problems = []
    for call in answers:
        if call.skipped:
            continue
        schema = gen.strict(_committed_schema(call.tool))
        for err in Draft202012Validator(schema).iter_errors(call.answer):
            problems.append(f"{call.label}: {'/'.join(map(str, err.absolute_path))}: {err.message[:200]}")
    assert problems == []


def test_a_missing_always_present_field_fails_the_schema(generated):
    """The check can fail: drop one always-present field from a real answer."""
    from jsonschema import Draft202012Validator
    gen, answers, _ = generated
    call = next(c for c in answers if c.tool == "get_channel_roi" and not c.skipped)
    schema = _committed_schema("get_channel_roi")
    field = schema["required"][0]
    broken = {k: v for k, v in call.answer.items() if k != field}
    assert not Draft202012Validator(schema).is_valid(broken)


def test_an_undocumented_field_fails_the_strict_check(generated):
    from jsonschema import Draft202012Validator
    gen, answers, _ = generated
    call = next(c for c in answers if c.tool == "get_channel_roi" and not c.skipped)
    schema = gen.strict(_committed_schema("get_channel_roi"))
    assert not Draft202012Validator(schema).is_valid({**call.answer, "roi_guess": 0})


def test_the_committed_docs_and_schemas_are_current(generated):
    """Rerun the script and compare: a change to a tool's answer needs
    `python scripts/tool_responses.py` and its new field described."""
    _, _, files = generated
    stale = []
    for rel, text in files.items():
        path = ROOT / rel
        old = path.read_text(encoding="utf-8").replace("\r\n", "\n") if path.is_file() else None
        if old != text:
            stale.append(rel)
    assert stale == [], f"out of date (run python scripts/tool_responses.py): {stale}"


def _server_tools() -> dict:
    import asyncio

    from rapid_mmm import server
    return {t.name: t for t in asyncio.run(server.mcp.list_tools())}


def _field_names(schema: dict) -> set[str]:
    """Every field name anywhere in a schema."""
    found = set(schema.get("properties", {}))
    for child in [*schema.get("properties", {}).values(), schema.get("items"), schema.get("additionalProperties")]:
        if isinstance(child, dict):
            found |= _field_names(child)
    return found


# The neighbours each description must tell its tool apart from.
NEIGHBOURS = {
    "list_channels": {"list_models", "get_model_summary"},
    "get_channel_contribution": {"get_channel_roi", "get_model_summary", "run_budget_scenario"},
    "get_experiment": {"list_experiments", "analyze_experiment", "design_experiment"},
    "recommend_next_measurement": {"design_experiment", "compare_models", "list_experiments"},
}
# In code only in some cases the documented calls don't reach (named in the
# registry's record format and in server._with_sample_note).
NOT_ON_THE_SAMPLE = {"get_experiment": {"interaction", "analysis"},
                     "recommend_next_measurement": {"sample_data_note"}}


@pytest.mark.parametrize("name", NEIGHBOURS)
def test_a_description_names_its_neighbours_and_only_real_fields(name):
    """Every word in backticks is a tool, one of the tool's arguments or a
    field of its published schema, so a renamed field can't stay behind."""
    import re
    tools = _server_tools()
    text = tools[name].description
    quoted = set(re.findall(r"`([^`]+)`", text))
    assert NEIGHBOURS[name] <= quoted & set(tools)
    fields = _field_names(_committed_schema(name)) | NOT_ON_THE_SAMPLE.get(name, set())
    known = set(tools) | set(tools[name].input_schema["properties"]) | fields
    if name == "list_channels":      # a plain list has no fields; it names the arguments its names go into
        known |= {"channel", "budget"}
        assert "channel" in tools["get_channel_roi"].input_schema["properties"]
        assert "budget" in tools["run_budget_scenario"].input_schema["properties"]
    else:
        assert len(quoted & fields) >= 5
    assert quoted - known == set()


def test_list_channels_output_is_described_not_just_named_result(generated):
    """The SDK wraps a list as {"result": [...]}; the schema a client reads
    says what the list and each item are, as the published pages do, and the
    answer itself is still the plain list."""
    gen, answers, _ = generated
    out = _server_tools()["list_channels"].output_schema["properties"]["result"]
    assert out["title"] == "Channels" and "alphabetical order" in out["description"]
    item = out["items"]
    assert item["type"] == "string" and item["description"]
    assert _committed_schema("list_channels")["items"] == item
    assert f"| `[]` | string | yes | {item['description']} |" in DOC.read_text(encoding="utf-8")
    assert next(c for c in answers if c.tool == "list_channels").answer == ["olv", "search", "social", "tv"]


def test_a_contribution_leaves_synergy_out_and_the_docs_say_so():
    """Its incremental_outcome is the channel's own effect; get_channel_roi's
    is what switching the channel off would lose, synergy included."""
    from rapid_mmm.results import MMMResults
    r = MMMResults.load(ROOT / "data" / "hb" / "hb_sample")
    out = r.channel_contribution()
    own = {c["channel"]: c["incremental_outcome"] for c in out["channels"]}
    synergy = out["interactions"][0]["incremental_outcome"]
    assert synergy and r.channel_roi("tv")["incremental_outcome"] == pytest.approx(own["tv"] + synergy)
    assert (out["baseline_outcome"] + sum(own.values()) + synergy) == pytest.approx(out["total_outcome"])
    schema = _committed_schema("get_channel_contribution")["properties"]
    for field in (schema["incremental_outcome"], schema["channels"]["items"]["properties"]["incremental_outcome"]):
        assert "switched off" not in field["description"] and "synergy" in field["description"]


def test_every_tool_was_called_or_says_why_not(generated):
    gen, answers, _ = generated
    called = {c.tool for c in answers if not c.skipped}
    skipped = {c.tool: c.skipped for c in answers if c.skipped}
    assert called | set(skipped) == set(gen.server_tools())
    # Only analyze_experiment may be skipped, and only for its extra.
    assert set(skipped) <= {"analyze_experiment"}
    for why in skipped.values():
        assert "pyfixest" in why


def test_the_aa_read_is_called_everywhere_and_fits_the_schema(generated):
    """analyze_experiment(aa="read") needs no extra, so it runs in every
    environment, CI included, and its answer must fit the committed schema,
    which lists the A/A check and the early-read warning."""
    from jsonschema import Draft202012Validator
    gen, answers, _ = generated
    aa = [c for c in answers if c.tool == "analyze_experiment" and c.args.get("aa") == "read"]
    assert len(aa) == 1 and not aa[0].skipped
    answer = aa[0].answer
    assert answer["aa_check"]["status"] in ("passed", "failed")
    assert answer["registered"]["revision"] >= 2
    schema = _committed_schema("analyze_experiment")
    assert {"aa_check", "early_read"} <= set(schema["properties"])
    assert {"pairs", "problems", "note", "alarm"} <= set(schema["properties"]["aa_check"]["properties"])
    assert list(Draft202012Validator(gen.strict(schema)).iter_errors(answer)) == []


def test_the_early_read_answer_carries_its_warning(generated):
    gen, answers, _ = generated
    early = next(c for c in answers if c.tool == "analyze_experiment"
                 and c.args.get("end_date") == "2025-06-30")
    if early.skipped:
        pytest.skip("could not import 'pyfixest': the early read runs where its extra is installed")
    got = early.answer["early_read"]
    assert (got["weeks_read"], got["weeks_designed"]) == (5, 8)
    assert early.answer["summary"].startswith(got["note"])
