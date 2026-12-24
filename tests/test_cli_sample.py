"""`rapid-mmm sample` and `rapid-mmm start`.

sample shows the bundled sample (business F): its three engines compared
channel by channel, and its evidence grades. Nothing is fitted: no engine
is imported. start runs doctor, then sample, then says what to do next:
connect an AI app, or set up your own data.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import time
from pathlib import Path

import pytest

from rapid_mmm import cli, errors
from rapid_mmm.cli import doctor, sample
from rapid_mmm.compare import compare_models
from rapid_mmm.models import DEFAULT_DATA_DIR, SAMPLE_A_DIR, ModelSet, read_models_json

pytest.importorskip("pandas")        # the grades need numpy and pandas (the diagnose extra)

ENGINE_MODULES = ("pymc", "pymc_marketing", "meridian", "tensorflow", "jax", "pytensor")


def call(*argv) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv)) or 0
    return code, out.getvalue()


@pytest.fixture(scope="module")
def shown(tmp_path_factory):
    """One real `rapid-mmm sample` (grading takes under a minute), with the
    user folder in a temporary place and the model setting pointed
    elsewhere, to show the sample doesn't follow it."""
    home = tmp_path_factory.mktemp("sample-home")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("RAPID_MMM_HOME", str(home))
        mp.setenv("MMM_DATA_DIR", str(SAMPLE_A_DIR))
        before, files = set(sys.modules), sample_files()
        code, out = call("sample")
        loaded = set(sys.modules) - before
    return {"code": code, "out": out, "home": home, "loaded": loaded,
            "sample_untouched": files == sample_files()}


def sample_files() -> list[tuple[str, int]]:
    """Every file and folder of the sample with its modification time."""
    return sorted((p.as_posix(), p.stat().st_mtime_ns) for p in DEFAULT_DATA_DIR.rglob("*"))


@pytest.fixture
def no_grading(monkeypatch):
    """Skip the grading where a test is about something else."""
    monkeypatch.setattr(sample, "grade", lambda: (
        {"headline": {"tv": {"roi_grade": "D", "curve_grade": "D"}},
         "where_to_start": [{"channel": "tv", "spend_share": 0.37, "roi_grade": "D",
                             "action": "run a test"}],
         "healthy_models": ["hb_fit"]}, Path(errors.user_data_dir()) / "business_f" / "grades_output"))


def test_sample_shows_each_models_roi_as_the_comparison_tool_gives_it(shown):
    assert shown["code"] == 0
    models = ModelSet.load(read_models_json(DEFAULT_DATA_DIR / "models.json"))
    want = compare_models({n: models.get(n) for n in models.names})
    assert [m["model"] for m in want["models"]] == ["hb_fit", "pymc_fit", "meridian_fit"]
    for row in want["channels"]:
        for name, m in row["models"].items():
            line = f"{name:<13} {m['roi']:.2f}  ({m['roi_ci'][0]:.2f} to {m['roi_ci'][1]:.2f})"
            assert line in shown["out"], line
    assert want["summary"] in shown["out"]
    models_block = shown["out"].split("ROI by channel")[0]
    assert models_block.count("Healthy") == 2 and models_block.count("Usable with caution") == 1
    assert "Robyn" not in shown["out"]               # no Robyn model, so no Robyn wording


COUNT_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
COUNT = re.compile(r"\b(one|two|three|four|five|six|\d+) (?:engines?|models?)\b")


def help_text(*argv) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.suppress(SystemExit):
        cli.main(list(argv))
    return out.getvalue()


def test_the_sample_help_counts_only_the_models_the_sample_has():
    """0.12.1 said "the sample's four engines compared" in both helps; the
    sample had two models (three from 0.12.2). A count is allowed only if it is the sample's."""
    n = len(ModelSet.load(read_models_json(DEFAULT_DATA_DIR / "models.json")).names)
    top = [line for line in help_text("--help").splitlines() if line.strip().startswith("rapid-mmm sample")]
    assert len(top) == 1, top
    texts = {"rapid-mmm --help": top[0], "rapid-mmm sample --help": help_text("sample", "--help")}
    assert "compared" in texts["rapid-mmm sample --help"], "the help text wasn't found"
    claims = {where: [COUNT_WORDS.get(m.group(1), m.group(1)) for m in COUNT.finditer(t)]
              for where, t in texts.items()}
    assert {where: [c for c in found if int(c) != n] for where, found in claims.items()} == \
        {where: [] for where in texts}, (n, claims)


def grading_line(out: str) -> str:
    return next(x for x in out.splitlines() if x.startswith("Grading the sample"))


def test_the_grading_line_claims_no_more_than_under_a_minute(shown):
    """The line said "about 15 seconds"; on my laptop grading takes 17 to
    19 s, and a slower machine takes longer. It promises only "under a
    minute": no figure in seconds, no "about"."""
    line = grading_line(shown["out"])
    assert line == "Grading the sample (under a minute)...", line
    assert not re.search(r"\d|\babout\b|\bseconds?\b", line), line


@pytest.mark.timing
def test_the_grading_run_keeps_its_under_a_minute(tmp_path, monkeypatch):
    """Opt-in (pytest -m timing): a wall-clock bound fails on a slow runner
    for reasons that aren't the code's, so the default suite never times."""
    monkeypatch.setenv("RAPID_MMM_HOME", str(tmp_path))
    seconds, real_grade = [], sample.grade

    def timed_grade():
        start = time.perf_counter()
        try:
            return real_grade()
        finally:
            seconds.append(time.perf_counter() - start)

    monkeypatch.setattr(sample, "grade", timed_grade)
    code, out = call("sample")
    assert code == 0 and "under a minute" in grading_line(out)
    assert seconds and seconds[0] < 60, seconds


def test_sample_says_what_it_is_and_that_nothing_is_fitted(shown):
    assert "business F" in shown["out"] and "made-up Canadian business" in shown["out"]
    assert "4 channels, 12 regions, 156 weeks" in shown["out"]
    assert "Nothing is fitted" in shown["out"]
    assert not [m for m in shown["loaded"] if m.split(".")[0] in ENGINE_MODULES]


def test_sample_shows_the_grades_and_writes_them_to_the_user_folder_only(shown):
    out = shown["out"]
    assert "Evidence grades" in out
    # Each row's step is the first of the weakest answers' fixes. Search (C) is held by the models'
    # disagreement, so a geo test. The B channels name Meridian's divergences first (0.12.2).
    for channel, step in (("search", "A geo test settles which is closer."),
                          ("tv", "Refit with longer sampling."), ("olv", "Refit with longer sampling."),
                          ("social", "Refit with longer sampling.")):
        assert any(line.split()[:1] == [channel] and step in line for line in out.splitlines()), channel
    made = [Path(line.split(": ", 1)[1]) for line in out.splitlines()
            if line.startswith("  Grades") or line.startswith("  Grade summary")]
    assert len(made) == 2
    for path in made:
        assert path.is_absolute() and path.is_file()
        assert shown["home"].resolve() in path.resolve().parents
    # The geo test the B channels' rows named before Meridian isn't lost: it follows the refit.
    head = json.loads(next(p for p in made if p.suffix == ".json").read_text(encoding="utf-8"))["headline"]
    closer = "A geo test settles which is closer."
    assert {c: head[c]["raise_grade"]["also_needed"] for c in ("tv", "olv", "social")} == {
        "tv": [closer, "Run a geo test on tv."], "olv": ["Run a geo test on olv."],
        "social": [closer, "Run a geo test on social."]}
    assert shown["sample_untouched"]                  # nothing written beside the sample itself
    assert out.strip().splitlines()[-1].startswith(("Next:", "      "))
    assert "Next:" in out


def test_without_the_data_extra_the_comparison_still_shows_and_the_grades_say_what_to_install(
        monkeypatch):
    def missing(extra, for_what):
        raise errors.missing_extra(extra, for_what)
    monkeypatch.setattr(sample, "require_extra", missing)
    for command in ("sample", "start"):
        code, out = call(command)
        assert code in (0, 1), out                       # start's status is doctor's, never the grades'
        assert "hb_fit" in out and "ROI by channel" in out
        # After the comparison, the three parts, in order, with this install's own command.
        after = out[out.index("ROI by channel"):]
        what, why, do = (after.index(label) for label in ("What happened:", "Why:", "What to do:"))
        assert what < why < do < after.index("Made:")
        assert "the diagnose extra" in after[what:why]
        assert errors.install_command("diagnose") in after[do:after.index("Made:")]
        assert "Left out: the evidence grades" in out
        assert "Traceback" not in out
    assert call("sample")[0] == 0


def test_start_runs_doctor_then_the_sample_then_gives_both_next_steps(monkeypatch, no_grading):
    monkeypatch.delenv("MMM_DATA_DIR", raising=False)
    monkeypatch.delenv("MMM_MODELS", raising=False)
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: {"rscript": None, "fix": "install R"})
    code, out = call("start")
    assert code == 0
    first, second, third = out.index("Step 1"), out.index("Step 2"), out.index("Next:")
    assert first < out.index("Python {}.{}".format(*sys.version_info[:2])) < second
    assert second < out.index("ROI by channel") < third
    tail = out[third:]
    assert "an AI app" in tail and "your own data" in tail
    named = set(re.findall(r"rapid-mmm ([a-z]+)", tail))
    assert named <= set(cli.SUBCOMMANDS), f"start names commands that don't exist: {named}"


def test_a_next_step_names_a_command_only_once_it_exists(monkeypatch):
    monkeypatch.setattr(cli, "SUBCOMMANDS", {k: v for k, v in cli.SUBCOMMANDS.items()
                                             if k not in ("connect", "init")})
    assert not re.search(r"rapid-mmm [a-z]", " ".join(sample.next_steps()))
    monkeypatch.setattr(cli, "SUBCOMMANDS", {**cli.SUBCOMMANDS, "connect": None, "init": None})
    steps = " ".join(sample.next_steps())
    assert "rapid-mmm connect claude-desktop" in steps and "rapid-mmm init" in steps


def test_start_carries_on_past_a_doctor_finding_and_exits_1(monkeypatch, tmp_path, no_grading):
    monkeypatch.setenv("MMM_DATA_DIR", str(tmp_path))            # the user's own models don't load
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: {"rscript": None, "fix": "install R"})
    code, out = call("start")
    assert code == 1
    assert "To fix (" in out and "the models don't load" in out
    assert "ROI by channel" in out                       # the sample doesn't depend on that setting
    assert "rapid-mmm doctor" in out[out.index("Next:"):]
