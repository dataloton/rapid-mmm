"""`rapid-mmm init`: from one CSV and its column roles, the four engine
configs and models.json, all reading the same data.

A generator only: it writes files and fits nothing. Every config names the
CSV by its full path (hb reads a relative path from the config's folder,
the other engines from the working folder). Meridian needs a population
per region: without a population column, init builds Meridian's file with
population = 1 through rapid_mmm.derived_data and writes the derivation
note beside it, so the same-data check can prove the four fits read the
same data.
"""

from __future__ import annotations

import contextlib
import csv
import io
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

from rapid_mmm import cli, derived_data, errors
from rapid_mmm.cli import init
from rapid_mmm.models import BUSINESS_C_DIR
from rapid_mmm.priors import RECOMMENDED

WEEKLY = (BUSINESS_C_DIR / "weekly.csv").read_bytes()
ROLES = ["--date", "date", "--outcome", "revenue", "--geo", "geo",
         "--channels", "tv_spend", "search_spend=paid_search", "social_spend", "--controls", "promo"]


REAL_DATA_CHECK = getattr(init, "_data_check", None)
PASSING = {"verdict": "ready with caution", "checks": [],
           "summary": ["The data can be modelled with caution: 1 finding(s) to weigh, none blocking."]}


@pytest.fixture(autouse=True)
def _quick_check(monkeypatch):
    """init runs the data check after writing. The tests of what it writes
    don't need pandas for that, so they get a passing answer; the tests of
    the check itself ask for `real_check`."""
    if REAL_DATA_CHECK is not None:
        monkeypatch.setattr(init, "_data_check", lambda config: PASSING)


@pytest.fixture
def real_check(monkeypatch):
    pytest.importorskip("pandas")
    assert REAL_DATA_CHECK is not None, "rapid-mmm init has no data check to run"
    monkeypatch.setattr(init, "_data_check", REAL_DATA_CHECK)


def call(*argv) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([str(a) for a in argv]) or 0
    return code, out.getvalue()


@pytest.fixture
def data(tmp_path):
    folder = tmp_path / "my data"            # a space, as real folders have
    folder.mkdir()
    csv = folder / "weekly.csv"
    csv.write_bytes(WEEKLY)
    return csv


@pytest.fixture
def made(data, tmp_path):
    out = tmp_path / "models"
    code, text = call("init", data, *ROLES, "--out", out)
    assert code == 0, text
    return {"out": out, "text": text, "csv": data,
            "configs": {e: json.loads((out / "configs" / f"{e}.json").read_text(encoding="utf-8"))
                        for e in init.ENGINES}}


def test_it_writes_four_configs_and_models_json_and_fits_nothing(made):
    out = made["out"]
    assert sorted(p.name for p in (out / "configs").iterdir()) == [
        "hb.json", "meridian.json", "pymc.json", "robyn.json"]
    assert json.loads((out / "models.json").read_text(encoding="utf-8")) == {
        "meridian": "meridian", "pymc": "pymc", "robyn": "robyn", "hb": "hb"}
    for p in [out / "models.json", *(out / "configs").iterdir()]:
        assert b"\r\n" not in p.read_bytes()
    assert not any((out / e / "model_info.json").exists() for e in init.ENGINES)


def test_three_engines_name_the_csv_by_its_full_path_and_the_same_roles(made):
    for engine in ("pymc", "robyn", "hb"):
        c = made["configs"][engine]
        assert Path(c["csv_path"]).is_absolute() and Path(c["csv_path"]) == made["csv"].resolve()
        assert (c["date_column"], c["target_column"], c["geo_column"]) == ("date", "revenue", "geo")
        assert c["channel_columns"] == {"tv_spend": "tv", "search_spend": "paid_search",
                                        "social_spend": "social"}
        assert c["control_columns"] == ["promo"]


def test_the_configs_carry_no_settings_of_their_own_but_what_a_fit_needs(made):
    """Each engine's own defaults apply, except where they put media at most of
    revenue or more (issue 175), and where Meridian can't fit: promo is the same
    in every region, so it gets a knot for every four of the 104 weeks."""
    assert not any("sampling" in c for c in made["configs"].values())
    assert {e: c["model_spec"] for e, c in made["configs"].items() if "model_spec" in c} == {
        "meridian": {"knots": 26}, "pymc": {"geo_pooling": {"sd": 0.2}, "effect_prior": "roi"},
        "hb": {"effect_prior": "roi"}}


def test_the_example_config_starts_where_inits_does():
    example = Path(__file__).resolve().parents[1] / "examples" / "pymc_config.example.json"
    assert json.loads(example.read_text(encoding="utf-8"))["model_spec"].items() >= RECOMMENDED["pymc"].items()


def test_each_engines_own_reader_accepts_its_config(made):
    from rapid_mmm import hb_export, robyn_export
    spec = hb_export.parse_hb_config(made["configs"]["hb"], made["out"] / "configs")
    assert sorted(spec["channels"]) == ["paid_search", "social", "tv"]
    assert Path(spec["csv_path"]).is_file()
    rows, _ = robyn_export.read_national(made["configs"]["robyn"])
    assert len(rows) == 104
    robyn_export.parse_robyn_spec(made["configs"]["robyn"].get("model_spec"),
                                  list(made["configs"]["robyn"]["channel_columns"]))


def test_the_data_check_reads_the_hb_config(made):
    pytest.importorskip("pandas")
    from rapid_mmm.diagnose import checks
    panel = checks.load(made["out"] / "configs" / "hb.json")
    assert sorted(panel.channels) == ["paid_search", "social", "tv"]


def test_without_a_population_column_meridian_gets_population_1_through_a_checked_derivation(made):
    c = made["configs"]["meridian"]
    fitted = Path(c["csv_path"])
    assert fitted.is_absolute() and fitted.parent == (made["out"] / "meridian").resolve()
    assert fitted != made["csv"].resolve()
    lines = fitted.read_text(encoding="utf-8").splitlines()
    assert lines[0].endswith(",population") and all(line.endswith(",1") for line in lines[1:])
    assert c["coord_to_columns"] == {
        "time": "date", "geo": "geo", "kpi": "revenue", "population": "population",
        "controls": ["promo"], "media": ["tv_spend", "search_spend", "social_spend"],
        "media_spend": ["tv_spend", "search_spend", "social_spend"]}
    assert c["media_to_channel"] == c["media_spend_to_channel"] == {
        "tv_spend": "tv", "search_spend": "paid_search", "social_spend": "social"}
    # The same check compare_models runs: the note beside the file, the source
    # found from it, and the file rebuilt byte for byte from the source.
    checked = derived_data.check(fitted.parent, {"sha256": derived_data.sha256(fitted.read_bytes())})
    assert checked is not None and checked.problem is None, checked
    assert checked.source["sha256"] == derived_data.sha256(made["csv"].read_bytes())
    assert "population was set to 1 for every region" in made["text"]
    assert "--population" in made["text"]


def test_the_derivation_check_fails_once_the_source_changes(made):
    """The proof must be able to fail: a changed source no longer rebuilds the file."""
    fitted = Path(made["configs"]["meridian"]["csv_path"])
    made["csv"].write_bytes(WEEKLY.replace(b"6469.44", b"6469.45", 1))
    checked = derived_data.check(fitted.parent, {"sha256": derived_data.sha256(fitted.read_bytes())})
    assert checked.problem and "has changed" in checked.problem


def test_with_a_population_column_meridian_reads_the_same_csv(data, tmp_path):
    text = derived_data.add_constant_column(WEEKLY.decode("utf-8"), "people", 250000)
    data.write_bytes(text.encode("utf-8"))
    out = tmp_path / "models"
    code, shown = call("init", data, *ROLES, "--population", "people", "--out", out)
    assert code == 0
    c = json.loads((out / "configs" / "meridian.json").read_text(encoding="utf-8"))
    assert Path(c["csv_path"]) == data.resolve()
    assert c["coord_to_columns"]["population"] == "people"
    assert not (out / "meridian").exists()
    assert "population was set to 1" not in shown


def test_national_data_has_no_geo_and_no_derived_file(data, tmp_path):
    out = tmp_path / "models"
    roles = [r for r in ROLES if r not in ("--geo", "geo")]
    assert call("init", data, *roles, "--out", out)[0] == 0
    c = json.loads((out / "configs" / "meridian.json").read_text(encoding="utf-8"))
    assert "geo" not in c["coord_to_columns"] and "population" not in c["coord_to_columns"]
    assert Path(c["csv_path"]) == data.resolve() and not (out / "meridian").exists()
    for engine in ("hb", "pymc"):                  # PyMC-Marketing's setting needs a region, which its fit adds in memory
        c = json.loads((out / "configs" / f"{engine}.json").read_text(encoding="utf-8"))
        assert "geo_column" not in c and c["model_spec"] == RECOMMENDED[engine]


def test_it_ends_with_what_was_made_in_full_and_the_next_step(made):
    lines = made["text"].strip().splitlines()
    start = lines.index("Made:")
    end = next(i for i in range(start + 1, len(lines)) if not lines[i].startswith("  "))
    paths = [Path(line.split(": ", 1)[1]) for line in lines[start + 1:end]]
    assert len(paths) == 7                         # 4 configs, models.json, Meridian's file, its note
    assert all(p.is_absolute() and p.exists() for p in paths)
    nxt = made["text"][made["text"].index("Next:"):]
    assert str(made["out"] / "configs" / "hb.json") in nxt
    assert set(re.findall(r"rapid-mmm ([a-z]+) ", nxt)) <= set(cli.SUBCOMMANDS)


def refusal(*argv) -> errors.UserFacingError:
    with pytest.raises(errors.UserFacingError) as e:
        call(*argv)
    return e.value


def test_a_column_that_isnt_there_is_refused_with_the_columns_that_are(data, tmp_path):
    out = tmp_path / "models"
    e = refusal("init", data, "--date", "week", "--outcome", "revenue", "--channels", "tv_spend",
                "--out", out)
    assert "'week'" in e.what and "tv_spend" in e.next_step and "date" in e.next_step
    assert not out.exists()                                # nothing half-written


@pytest.mark.parametrize("roles, said", [
    (["--date", "date", "--outcome", "revenue", "--channels", "tv_spend", "--controls", "tv_spend"],
     "tv_spend"),
    (["--date", "date", "--outcome", "revenue", "--channels", "tv_spend=x", "search_spend=x"], "'x'"),
    (["--date", "date", "--outcome", "revenue", "--geo", "geo", "--channels", "tv_spend",
      "--kpi-type", "revenue", "--population", "promo", "--controls", "promo"], "promo"),
])
def test_one_column_in_two_roles_or_one_name_for_two_channels_is_refused(data, tmp_path, roles, said):
    e = refusal("init", data, *roles, "--out", tmp_path / "models")
    assert said in e.what
    assert not (tmp_path / "models").exists()


def test_a_missing_or_empty_csv_is_refused(tmp_path):
    e = refusal("init", tmp_path / "nope.csv", *ROLES)
    assert str(tmp_path / "nope.csv") in e.what
    empty = tmp_path / "empty.csv"
    empty.write_bytes(b"date,revenue,tv_spend\n")
    assert "no rows" in refusal("init", empty, "--date", "date", "--outcome", "revenue",
                                "--channels", "tv_spend").what


BOM = b"\xef\xbb\xbf"


def rows(raw: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))


def checked(path: Path) -> derived_data.Derivation:
    """The same-data check, run on a file init wrote and the note beside it."""
    return derived_data.check(path.parent, {"sha256": derived_data.sha256(path.read_bytes())})


def test_a_byte_order_mark_is_taken_off_in_a_copy_all_four_configs_read(data, tmp_path):
    """Excel's "CSV UTF-8" starts with a byte-order mark, which Robyn's reader
    took as part of the first column's name before v0.12 (it reads with
    utf-8-sig now). init writes a copy without it, as a recorded
    derivation, and every config reads the copy."""
    from rapid_mmm import robyn_export
    lines = WEEKLY.splitlines(keepends=True)
    first = lines[1].split(b",")[1]
    national = b"".join([lines[0], *(x for x in lines[1:] if x.split(b",")[1] == first)])
    data.write_bytes(BOM + national)
    roles = [r for r in ROLES if r not in ("--geo", "geo")]            # national: one data file
    robyn = {"csv_path": str(data), "date_column": "date", "target_column": "revenue",
             "channel_columns": {"tv_spend": "tv"}}
    with_mark = robyn_export.read_national(robyn)                      # the reader takes the mark off
    out = tmp_path / "models"
    code, shown = call("init", data, *roles, "--out", out)
    assert code == 0
    copy = (out / "data" / "weekly.csv").resolve()
    for engine in init.ENGINES:
        c = json.loads((out / "configs" / f"{engine}.json").read_text(encoding="utf-8"))
        assert Path(c["csv_path"]) == copy, engine
    assert not copy.read_bytes().startswith(BOM)
    assert rows(copy.read_bytes()) == rows(data.read_bytes()) and len(rows(copy.read_bytes())) == 104
    assert copy.read_bytes() == national.replace(b"\r\n", b"\n")
    d = checked(copy)
    assert d.problem is None and d.source["sha256"] == derived_data.sha256(data.read_bytes())
    assert d.step == {"kind": "remove_byte_order_mark"}
    assert robyn_export.read_national({**robyn, "csv_path": str(copy)}) == with_mark   # the same rows
    assert "byte-order mark" in shown and str(copy) in shown
    assert data.read_bytes() == BOM + national                         # the original is untouched
    data.write_bytes(BOM + national.replace(b".", b".1", 1))
    assert "has changed" in checked(copy).problem                      # the check can fail


def test_with_a_mark_and_no_population_meridians_file_is_derived_from_the_copy(data, tmp_path):
    data.write_bytes(BOM + WEEKLY)
    out = tmp_path / "models"
    assert call("init", data, *ROLES, "--out", out)[0] == 0
    copy = out / "data" / "weekly.csv"
    meridian = Path(json.loads((out / "configs" / "meridian.json").read_text(encoding="utf-8"))["csv_path"])
    assert meridian == (out / "meridian" / "meridian_weekly.csv").resolve()
    d = checked(meridian)
    assert d.problem is None
    # Meridian's fit counts as fitted on the file the other three configs name.
    assert d.source["sha256"] == derived_data.sha256(copy.read_bytes())
    assert checked(copy).problem is None


def test_a_windows_file_with_the_mark_and_crlf_checks_out(data, tmp_path):
    data.write_bytes(BOM + WEEKLY.replace(b"\n", b"\r\n"))
    out = tmp_path / "models"
    assert call("init", data, *ROLES, "--out", out)[0] == 0
    copy = out / "data" / "weekly.csv"
    assert checked(copy).problem is None and rows(copy.read_bytes()) == rows(data.read_bytes())
    assert checked(out / "meridian" / "meridian_weekly.csv").problem is None


@pytest.mark.parametrize("marked", [True, False], ids=["its-own-copy-path", "an-earlier-copy"])
def test_the_source_is_never_a_file_init_would_write_or_remove(tmp_path, marked):
    """--force must not reach the user's data: a CSV sitting where init puts
    its copy would be overwritten, or removed as an earlier run's file."""
    out = tmp_path / "models"
    source = tmp_path / "weekly.csv"
    source.write_bytes(BOM + WEEKLY)
    assert call("init", source, *ROLES, "--out", out)[0] == 0
    inside = out / "data" / "weekly.csv"                   # an earlier run's copy (no mark)
    if marked:
        inside.write_bytes(BOM + WEEKLY)                   # or the user's own marked file, put there
    before = inside.read_bytes()
    e = refusal("init", inside, *ROLES, "--out", out, "--force")
    assert str(inside.resolve()) in e.what and "--out" in e.next_step
    assert inside.read_bytes() == before
    assert (out / "configs" / "hb.json").is_file()         # nothing was cleared either


def test_a_file_without_the_mark_gets_no_copy(made):
    assert not (made["out"] / "data").exists() and "byte-order mark" not in made["text"]


def files_in(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def test_force_leaves_no_file_from_the_earlier_run(data, tmp_path):
    """Regional with a mark, then national without: the copy, Meridian's file
    and both notes must go, and what init didn't write must stay."""
    out = tmp_path / "models"
    data.write_bytes(BOM + WEEKLY)
    assert call("init", data, *ROLES, "--out", out)[0] == 0
    assert len(files_in(out)) == 9          # 4 configs, models.json, copy + note, Meridian's file + note
    (out / "meridian" / "model_info.json").write_text("{}", encoding="utf-8")        # a fit's export
    (out / "meridian" / "data_derivation_2026-01-01.json").write_text(               # someone's own note
        json.dumps({"script": "scripts/mine.py", "fitted_on": {"file": "model_info.json"}}), encoding="utf-8")
    (out / "configs" / "arima.json").write_text("{}", encoding="utf-8")
    data.write_bytes(WEEKLY)
    roles = [r for r in ROLES if r not in ("--geo", "geo")]
    assert call("init", data, *roles, "--out", out, "--force")[0] == 0
    assert files_in(out) == [
        "configs/arima.json", "configs/hb.json", "configs/meridian.json", "configs/pymc.json",
        "configs/robyn.json", "meridian/data_derivation_2026-01-01.json", "meridian/model_info.json",
        "models.json"]
    assert not (out / "data").exists()


def test_stale_files_are_refused_without_force_even_if_this_run_wouldnt_write_them(made):
    for engine in init.ENGINES:
        (made["out"] / "configs" / f"{engine}.json").unlink()
    roles = [r for r in ROLES if r not in ("--geo", "geo")]
    e = refusal("init", made["csv"], *roles, "--out", made["out"])
    assert "meridian_weekly.csv" in e.what and "--force" in e.next_step
    assert (made["out"] / "meridian" / "meridian_weekly.csv").is_file()


def test_existing_files_are_never_overwritten_without_force(made):
    cfg = made["out"] / "configs" / "hb.json"
    cfg.write_text('{"mine": true}', encoding="utf-8")
    e = refusal("init", made["csv"], *ROLES, "--out", made["out"])
    assert "hb.json" in e.what and "--force" in e.next_step
    assert cfg.read_text(encoding="utf-8") == '{"mine": true}'
    assert call("init", made["csv"], *ROLES, "--out", made["out"], "--force")[0] == 0
    assert "csv_path" in json.loads(cfg.read_text(encoding="utf-8"))


BOTH = ("hb and PyMC-Marketing now start from each channel's return, so their next fits will differ from the last "
        "ones.")


@pytest.mark.parametrize("before,said", [
    ({"hb": None, "pymc": None}, BOTH),                              # configs from before 0.12.4
    ({"hb": None}, "hb now starts from each channel's return, so its next fit will differ from the last one."),
    ({"pymc": {"geo_pooling": {"sd": 0.2}}}, "PyMC-Marketing now starts from each channel's return, so its next fit will "
     "differ from the last one."),
    ({"hb": {"effect_prior": "coefficient"}, "pymc": "x"}, BOTH),
    ({}, None)])                                                     # both had it already
def test_replacing_a_config_without_starting_assumptions_says_the_next_fit_will_differ(made, before, said):
    """doctor, check and a refresh advise --force for a file that moved, and
    it gives these two engines another model (issue 175)."""
    for engine, spec in before.items():
        cfg = made["out"] / "configs" / f"{engine}.json"
        c = {k: v for k, v in json.loads(cfg.read_text(encoding="utf-8")).items() if k != "model_spec"}
        cfg.write_text(json.dumps(c if spec is None else {**c, "model_spec": spec}), encoding="utf-8")
    code, shown = call("init", made["csv"], *ROLES, "--out", made["out"], "--force")
    assert code == 0 and [x for x in shown.splitlines() if "from each channel's return" in x] == ([said] if said else [])


def test_nothing_is_said_of_a_first_config_a_broken_one_or_a_count(made, tmp_path):
    assert "each channel's return" not in made["text"]
    for engine in ("hb", "pymc"):
        (made["out"] / "configs" / f"{engine}.json").write_text("{", encoding="utf-8")
    code, shown = call("init", made["csv"], *ROLES, "--out", made["out"], "--force")
    assert code == 0 and "each channel's return" not in shown
    for engine in ("hb", "pymc"):
        (made["out"] / "configs" / f"{engine}.json").write_text("{}", encoding="utf-8")
    code, shown = call("init", made["csv"], *ROLES, "--out", made["out"], "--force", "--kpi-type", "non-revenue")
    assert code == 0 and "each channel's return" not in shown


def test_force_keeps_other_models_already_listed(made):
    listed = made["out"] / "models.json"
    listed.write_text('{"arima": "arima_run", "hb": "my_hb"}', encoding="utf-8")
    assert call("init", made["csv"], *ROLES, "--out", made["out"], "--force")[0] == 0
    assert json.loads(listed.read_text(encoding="utf-8")) == {
        "arima": "arima_run", "hb": "my_hb", "meridian": "meridian", "pymc": "pymc", "robyn": "robyn"}


def test_without_roles_and_without_a_terminal_it_says_which_flags_to_give(data, tmp_path, monkeypatch):
    monkeypatch.setattr(init, "interactive", lambda: False)
    e = refusal("init", data, "--out", tmp_path / "models")
    assert "--date" in e.next_step and "--outcome" in e.next_step and "--channels" in e.next_step
    assert "tv_spend" in e.next_step                       # the file's own columns


def test_a_script_with_no_input_is_told_which_flags_to_give(data, tmp_path):
    """The real command with the null device as its input. Windows calls
    that device a terminal, so init gets as far as its first question there."""
    out = tmp_path / "models"
    code = ("import sys; from rapid_mmm import commands; "
            f"sys.argv = ['rapid-mmm', 'init', {str(data)!r}, '--out', {str(out)!r}]; "
            "sys.exit(commands.rapid_mmm())")
    env = {**os.environ, "PYTHONPATH": str(Path(init.__file__).resolve().parents[2])}
    got = subprocess.run([sys.executable, "-c", code], stdin=subprocess.DEVNULL, capture_output=True,
                         text=True, encoding="utf-8", errors="replace", env=env, timeout=60)
    said = got.stdout + got.stderr
    assert got.returncode == 1
    assert "This is a bug" not in said and "What happened:" in said and "--channels SPEND1" in said, said
    assert not out.exists()


@pytest.mark.parametrize("answered", [0, 4])
def test_an_input_that_ends_at_any_question_writes_nothing(data, tmp_path, monkeypatch, answered):
    left = [""] * answered

    def ask(question):
        if not left:
            raise EOFError("EOF when reading a line")
        return left.pop()
    monkeypatch.setattr(init, "interactive", lambda: True)
    monkeypatch.setattr(init, "ask", ask)
    e = refusal("init", data, "--out", tmp_path / "models")
    assert not left and "--date" in e.next_step and "--channels" in e.next_step and "tv_spend" in e.next_step
    assert not (tmp_path / "models").exists()


def test_in_a_terminal_it_asks_for_each_role_and_offers_its_guess(data, tmp_path, monkeypatch):
    asked = []
    answers = iter(["", "", "", "", "tv_spend, search_spend=paid_search, social_spend", "promo", "fr"])

    def ask(question: str) -> str:
        asked.append(question)
        return next(answers)
    monkeypatch.setattr(init, "interactive", lambda: True)
    monkeypatch.setattr(init, "ask", ask)
    out = tmp_path / "models"
    assert call("init", data, "--out", out)[0] == 0
    assert len(asked) == 7 and "[date]" in asked[0] and "[revenue]" in asked[1] and "[geo]" in asked[2]
    assert "language" in asked[6] and "[en]" in asked[6]
    assert json.loads((out / "workspace.json").read_text(encoding="utf-8")) == {"language": "fr"}
    hb = json.loads((out / "configs" / "hb.json").read_text(encoding="utf-8"))
    assert (hb["date_column"], hb["target_column"], hb["geo_column"]) == ("date", "revenue", "geo")
    assert hb["channel_columns"]["search_spend"] == "paid_search" and hb["control_columns"] == ["promo"]


def test_an_answer_that_isnt_a_column_is_asked_again(data, tmp_path, monkeypatch):
    answers = iter(["wk", "date", "", "none", "", "", ""])
    said = []
    monkeypatch.setattr(init, "interactive", lambda: True)
    monkeypatch.setattr(init, "ask", lambda q: (said.append(q), next(answers))[1])
    out = tmp_path / "models"
    assert call("init", data, "--out", out)[0] == 0
    hb = json.loads((out / "configs" / "hb.json").read_text(encoding="utf-8"))
    assert hb["date_column"] == "date" and "geo_column" not in hb
    assert list(hb["channel_columns"]) == ["tv_spend", "search_spend", "social_spend"]   # the guess
    assert not (out / "workspace.json").exists()     # Enter: English, nothing to record


def test_lang_is_written_beside_the_configs_and_keeps_what_is_there(data, tmp_path):
    out = tmp_path / "models"
    out.mkdir()
    (out / "workspace.json").write_text('{"report_run": "r.json"}', encoding="utf-8")
    assert call("init", data, *ROLES, "--out", out, "--lang", "FR")[0] == 0
    assert json.loads((out / "workspace.json").read_text(encoding="utf-8")) == {"report_run": "r.json",
                                                                               "language": "fr"}


def test_an_unknown_language_stops_before_anything_is_written(data, tmp_path):
    out = tmp_path / "models"
    e = refusal("init", data, *ROLES, "--out", out, "--lang", "klingon")
    assert "klingon" in e.what and "fr" in e.next_step
    assert not out.exists()


def test_the_currency_is_written_in_the_four_configs_and_only_when_given(made, data, tmp_path):
    assert all("currency" not in c for c in made["configs"].values())
    out = tmp_path / "euros"
    assert call("init", data, *ROLES, "--out", out, "--currency", "eur")[0] == 0
    configs = {e: json.loads((out / "configs" / f"{e}.json").read_text(encoding="utf-8")) for e in init.ENGINES}
    assert {e: c.pop("currency") for e, c in configs.items()} == dict.fromkeys(init.ENGINES, "EUR")
    without = {k: v for k, v in made["configs"].items() if k != "meridian"}       # Meridian's names its own copy
    assert {k: v for k, v in configs.items() if k != "meridian"} == without


def test_the_data_check_reads_the_currency_init_wrote(real_check, data, tmp_path):
    from rapid_mmm.diagnose import checks
    out = tmp_path / "models"
    assert call("init", data, *ROLES, "--out", out, "--currency", "EUR")[0] == 0
    for engine in init.ENGINES:
        assert checks.load(out / "configs" / f"{engine}.json").currency == "EUR"


@pytest.mark.parametrize("given", ["euros", ""])
def test_a_currency_that_isnt_a_code_stops_before_anything_is_asked_or_written(data, tmp_path, monkeypatch, given):
    monkeypatch.setattr(init, "interactive", lambda: pytest.fail("went on to the questions"))
    out = tmp_path / "models"
    e = refusal("init", data, "--out", out, "--currency", given)
    assert e.what == f"{given!r} isn't a currency code." and "--currency EUR" in e.next_step
    assert not out.exists()


# ---------------------------------------------------------------- doctor

def test_doctor_says_plainly_when_a_configs_csv_is_gone(made, monkeypatch):
    from rapid_mmm.cli import doctor
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: {"rscript": None, "fix": "install R"})
    monkeypatch.delenv("MMM_MODELS", raising=False)
    monkeypatch.setenv("MMM_DATA_DIR", str(made["out"]))
    assert "no longer there" not in call("doctor")[1]
    made["csv"].unlink()
    out = call("doctor")[1]
    for engine in ("pymc", "robyn", "hb"):
        assert f"{engine}.json" in out
    assert out.count("no longer there") >= 3 and str(made["csv"].resolve()) in out
    assert "rapid-mmm init" in out                         # the way to point the configs at it again


# ------------------------------------------------- the data check after writing
#
# init wrote configs for a file with repeated rows, missing weeks or 12 weeks
# of history and said nothing: the user learnt of it only if they ran check.
# It now runs the data check on the config it just wrote and says what blocks.

def awkward(tmp_path, name: str) -> Path:
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "make_messy_data", Path(__file__).resolve().parents[1] / "scripts" / "make_messy_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.make(tmp_path / "awkward")
    return tmp_path / "awkward" / f"{name}.csv"


CHECK_ROLES = ["--date", "date", "--outcome", "revenue", "--geo", "geo",
               "--channels", "tv_spend", "search_spend", "social_spend", "--controls", "promo"]


@pytest.mark.parametrize("name, finding", [
    ("duplicate_dates", "8 repeated geo-week rows"),
    ("missing_weeks", "4 weeks missing from every region ("),
    ("short_history", "12 weeks of history: too short"),
])
def test_a_file_the_data_check_blocks_is_said_to_be_not_ready(real_check, tmp_path, name, finding):
    out = tmp_path / "models"
    code, text = call("init", awkward(tmp_path, name), *CHECK_ROLES, "--out", out)
    assert code == 1                                        # as rapid-mmm check: a script can stop here
    assert "not ready" in text and finding in text
    assert sorted(p.name for p in (out / "configs").iterdir()) == [
        "hb.json", "meridian.json", "pymc.json", "robyn.json"]      # the configs are written and listed
    assert "Made:" in text and str(out / "configs" / "hb.json") in text
    last = text.strip().splitlines()[-1]
    assert last.startswith("Next:") and "fix" in last and "rapid-mmm check" in last


def test_a_file_that_passes_says_so_with_the_verdict(real_check, data, tmp_path):
    code, text = call("init", data, *CHECK_ROLES, "--out", tmp_path / "models")
    assert code == 0
    assert "Data check: The data can be modelled with caution: 4 findings to weigh, none blocking." in text
    assert "not ready" not in text
    assert "rapid-mmm check" in text.strip().splitlines()[-1]     # where each finding is


def test_shuffled_rows_pass_like_the_same_rows_in_order(real_check, data, tmp_path):
    in_order = call("init", data, *CHECK_ROLES, "--out", tmp_path / "a")[1]
    shuffled = call("init", awkward(tmp_path, "unsorted_dates"), *CHECK_ROLES, "--out", tmp_path / "b")
    assert shuffled[0] == 0
    line = next(x for x in in_order.splitlines() if x.startswith("Data check:"))
    assert line in shuffled[1]


def test_without_the_diagnose_extra_init_says_the_check_wasnt_run(data, tmp_path, monkeypatch):
    monkeypatch.setattr(init, "_data_check", lambda config: None)
    code, text = call("init", data, *CHECK_ROLES, "--out", tmp_path / "models")
    assert code == 0
    assert "The data check wasn't run" in text and errors.install_command("diagnose") in text
    last = text.strip().splitlines()[-1]       # the check would refuse without its extra: that comes first
    assert last.index("add the diagnose extra") < last.index("rapid-mmm check")


def test_a_check_that_cant_run_still_leaves_the_list_of_what_was_made(data, tmp_path, monkeypatch):
    def broken(config):
        raise errors.UserValueError(what="the data file has no week 3.", why="w.", next_step="add it.")
    monkeypatch.setattr(init, "_data_check", broken)
    code, text = call("init", data, *CHECK_ROLES, "--out", tmp_path / "models")
    assert code == 1
    assert "the data file has no week 3." in text and "What to do: add it." in text
    assert "Made:" in text and text.strip().splitlines()[-1].startswith("Next:")


def test_the_real_check_is_skipped_only_for_the_missing_extra(tmp_path, monkeypatch):
    """`_data_check` gives None (init then says "wasn't run") for the diagnose
    extra and its two packages only; any other import error is a bug and must
    not read as "not installed"."""
    assert REAL_DATA_CHECK is not None

    def missing(extra, for_what):
        raise errors.missing_extra(extra, for_what)
    monkeypatch.setattr(errors, "require_extra", missing)
    assert REAL_DATA_CHECK(tmp_path / "hb.json") is None

    def broken(extra, for_what):
        raise ImportError("cannot import name 'structure'", name="rapid_mmm.diagnose.checks")
    monkeypatch.setattr(errors, "require_extra", broken)
    with pytest.raises(ImportError):
        REAL_DATA_CHECK(tmp_path / "hb.json")

    def no_pandas(extra, for_what):
        raise ModuleNotFoundError("No module named 'pandas'", name="pandas")
    monkeypatch.setattr(errors, "require_extra", no_pandas)
    assert REAL_DATA_CHECK(tmp_path / "hb.json") is None


def test_a_bug_in_the_check_still_leaves_the_list_of_what_was_made(data, tmp_path, monkeypatch):
    def bug(config):
        raise KeyError("geo_column")
    monkeypatch.setattr(init, "_data_check", bug)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), pytest.raises(KeyError):
        cli.main(["init", str(data), *CHECK_ROLES, "--out", str(tmp_path / "models")])
    text = out.getvalue()
    assert "Made:" in text and str(tmp_path / "models" / "configs" / "hb.json") in text
    assert text.strip().splitlines()[-1].startswith("Next:")


def test_the_real_check_runs_on_national_data_and_an_awkward_column_name(real_check, tmp_path):
    rows = [r for r in csv.DictReader(io.StringIO(WEEKLY.decode("utf-8"))) if r["geo"] == "g01"]
    assert len(rows) == 104
    national = tmp_path / "national.csv"
    columns = [c for c in rows[0] if c != "geo"]
    national.write_bytes(("\n".join([",".join(columns), *(",".join(r[c] for c in columns) for r in rows)])
                          + "\n").encode("utf-8"))
    code, text = call("init", national, "--date", "date", "--outcome", "revenue",
                      "--channels", "tv_spend", "search_spend", "social_spend", "--out", tmp_path / "n")
    # Until 0.12.3 the check refused national data, and init named it as the next step all the same.
    assert code == 0 and "Data check: The data can be modelled with caution" in text
    last = text.strip().splitlines()[-1]
    assert last.startswith("Next:")
    named = re.search(r'rapid-mmm (\w+) "([^"]+)"', last)
    code, text = call(*named.groups())                     # the command it names, as printed
    assert code == 0 and text.startswith("The data can be modelled with caution")
    code, text = call("init", awkward(tmp_path, "html_channel_name"), "--date", "date", "--outcome", "revenue",
                      "--geo", "geo", "--channels", "<b>tv</b>", "search_spend", "social_spend",
                      "--out", tmp_path / "h")
    assert code == 0 and "Data check: The data can be modelled with caution" in text


# ------------------------------------------------- the outcome's kind (v0.12 audit)

def outcome_file(tmp_path, name) -> Path:
    path = tmp_path / f"{name}.csv"
    head, rest = WEEKLY.split(b"\n", 1)
    path.write_bytes(head.replace(b"revenue", name.encode()) + b"\n" + rest)
    return path


def init_on(tmp_path, name, *extra) -> tuple[str, str]:
    """(Meridian's kpi_type, what init printed) for an outcome column of that name."""
    out = tmp_path / f"models_{name}"
    roles = [name if r == "revenue" else r for r in ROLES]
    code, text = call("init", outcome_file(tmp_path, name), *roles, "--out", out, *extra)
    assert code == 0, text
    cfg = json.loads((out / "configs" / "meridian.json").read_text(encoding="utf-8"))
    return cfg["kpi_type"], text


def told(text) -> list[str]:
    """What each engine's fit command gives as --outcome: Meridian, PyMC-Marketing, Robyn, hb.
    Without the note on an engine that can't run here, such as PyMC-Marketing on Python 3.15."""
    return [line.removesuffix(init.CANT_RUN).partition(" --outcome ")[2]
            for line in text.splitlines() if "rapid-mmm-fit" in line]


@pytest.mark.parametrize("name", ["orders", "conversions", "Commandes"])
def test_an_outcome_that_counts_things_isnt_read_as_revenue(tmp_path, name):
    kpi, text = init_on(tmp_path, name)
    assert kpi == "non_revenue"                      # as Meridian spells it: it refuses "non-revenue"
    # 1.2 per 1 spent is a return in money: orders per 1 spent are far fewer (issue 175).
    configs = [json.loads(p.read_text(encoding="utf-8")) for p in (tmp_path / f"models_{name}" / "configs").iterdir()]
    assert len(configs) == 4 and [c["model_spec"] for c in configs if "model_spec" in c] == [{"knots": 26}]
    assert f"{name} is read as a count" in text and "--kpi-type revenue" in text
    # The fits read the same from the column's name, so all four models get one label (test_outcomes runs them).
    assert told(text) == ["", "", "", ""]


def test_a_revenue_outcome_says_so_and_fits_as_before(tmp_path):
    kpi, text = init_on(tmp_path, "revenue")
    assert kpi == "revenue" and "revenue is read as money" in text and told(text) == ["", "", "", ""]


def test_a_name_that_could_be_either_is_said(tmp_path):
    kpi, text = init_on(tmp_path, "sales")
    assert kpi == "revenue" and told(text) == ["", "", "", ""]
    assert "sales doesn't say whether it is money or a count" in text and "--kpi-type non-revenue" in text


def file_bytes(folder: Path) -> dict[str, bytes]:
    """Every file under ``folder``, with the folder's own path written as OUT."""
    return {p.relative_to(folder).as_posix(): p.read_bytes().replace(folder.as_posix().encode(), b"OUT")
            for p in folder.rglob("*") if p.is_file()}


@pytest.mark.parametrize("raw", [WEEKLY, b"\xef\xbb\xbf" + WEEKLY], ids=["plain", "marked"])
def test_create_writes_what_the_command_writes_and_prints_nothing(data, tmp_path, capsys, raw):
    """A caller that isn't the command (the wizard) gets the same files."""
    data.write_bytes(raw)
    call("init", data, *ROLES, "--out", tmp_path / "a", "--lang", "fr")
    capsys.readouterr()
    given = {"date": "date", "outcome": "revenue", "geo": "geo", "controls": ["promo"],
             "channels": ["tv_spend", "search_spend=paid_search", "social_spend"]}
    got = init.create(data, given, tmp_path / "b", lang="fr")
    assert capsys.readouterr() == ("", "")
    assert file_bytes(tmp_path / "b") == file_bytes(tmp_path / "a")
    assert sorted(got.files) == sorted(p for p in got.out.rglob("*") if p.is_file())
    assert got.hb_config.is_file() and got.kpi_type == "revenue" and got.population_1
    assert got.unmarked is raw.startswith(b"\xef\xbb\xbf") and got.data.is_file()
    assert data.read_bytes() == raw                         # the source is never changed


@pytest.mark.parametrize("missing", ["date", "outcome"])
def test_create_refuses_a_role_every_engine_needs_before_writing(data, tmp_path, missing):
    given = {"date": "date", "outcome": "revenue", "channels": ["tv_spend"], missing: None}
    with pytest.raises(errors.UserValueError) as e:
        init.create(data, given, tmp_path / "models")
    assert f"no column was named as the {missing}" in e.value.what
    assert not (tmp_path / "models").exists()


def test_create_keeps_an_earlier_runs_files_unless_told(data, tmp_path):
    given = {"date": "date", "outcome": "revenue", "geo": "geo", "channels": ["tv_spend"]}
    got = init.create(data, given, tmp_path / "models")
    before = file_bytes(got.out)
    with pytest.raises(errors.UserValueError, match="earlier run"):
        init.create(data, {**given, "channels": ["search_spend"]}, got.out)
    assert file_bytes(got.out) == before
    init.create(data, {**given, "channels": ["search_spend"]}, got.out, force=True)
    assert file_bytes(got.out) != before


def test_suggested_roles_are_the_guesses_the_terminal_offers():
    columns = ["Week", "Region", "Sales", "tv_spend", "search_cost", "price", "Population"]
    assert init.suggest_roles(columns) == {
        "date": "Week", "outcome": "Sales", "geo": "Region", "population": "Population",
        "channels": ["tv_spend", "search_cost"], "controls": []}      # price: left for a person to say
    assert init.suggest_roles(["a", "b"]) == {
        "date": None, "outcome": None, "geo": None, "population": None, "channels": [], "controls": []}


def test_french_names_are_suggested_too():
    def roles(*columns):
        return tuple(init.suggest_roles(list(columns)).values())
    assert roles("Semaine", "Région", "Chiffre d'affaires", "Habitants", "Dépenses TV", "Dépenses réseaux sociaux",
                 "Dépenses concurrents", "Prix") == (
        "Semaine", "Chiffre d'affaires", "Région", "Habitants", ["Dépenses TV", "Dépenses réseaux sociaux"],
        ["Dépenses concurrents"])
    assert roles("DEBUT_SEMAINE", "marche", "CA_HT", "cout_tv", "radio_depenses", "concurrent_a_spend") == (
        "DEBUT_SEMAINE", "CA_HT", "marche", None, ["cout_tv", "radio_depenses"], ["concurrent_a_spend"])
    # Accents written as marks of their own (macOS), and a curly apostrophe.
    apart = unicodedata.normalize("NFD", "Période")
    assert roles(apart, "Chiffre d\u2019affaires", "Ventes") == (apart, "Chiffre d\u2019affaires", None, None, [], [])
    # Commandes is an outcome too, after a name for money.
    assert [roles("Semaine", *names)[1] for names in (["Commandes"], ["Commandes", "Ventes"], ["Commandes", "CA"])] == [
        "Commandes", "Ventes", "CA"]
    # An English name comes first, and neither a rate, another cost, a total nor a plain "Dépenses" is a channel.
    assert roles("Semaine", "week", "Ventes", "revenue", "Coût par clic", "Coût des ventes", "Coût d'acquisition",
                 "Dépenses totales", "Total dépenses", "Dépenses média totales", "Dépenses", "Dépenses (€)",
                 "concurrent_users") == (
        "week", "revenue", None, None, [], [])
    assert init.parse_channels(["Dépenses TV", "Coût-Réseaux_sociaux", "tv_dépenses", "Dépenses radio=Radio", "TV Spend"]) == {
        "Dépenses TV": "TV", "Coût-Réseaux_sociaux": "Réseaux_sociaux", "tv_dépenses": "tv", "Dépenses radio": "Radio",
        "TV Spend": "TV Spend"}


def test_enter_at_every_question_sets_up_a_french_file(real_check, data, tmp_path, monkeypatch):
    head, rest = WEEKLY.split(b"\n", 1)
    names = {"date": "Semaine", "geo": "Région", "revenue": "Chiffre d'affaires", "tv_spend": "Dépenses TV",
             "search_spend": "Dépenses recherche", "social_spend": "Dépenses réseaux sociaux"}
    data.write_bytes(",".join(names.get(c, c) for c in head.decode().split(",")).encode() + b"\n" + rest)
    monkeypatch.setattr(init, "interactive", lambda: True)
    monkeypatch.setattr(init, "ask", lambda q: "")
    code, said = call("init", data, "--out", tmp_path / "models")
    assert code == 0 and "Chiffre d'affaires is read as money, from its name" in said
    assert "Data check: The data can be modelled with caution" in said
    hb = json.loads((tmp_path / "models" / "configs" / "hb.json").read_text(encoding="utf-8"))
    assert (hb["date_column"], hb["target_column"], hb["geo_column"]) == ("Semaine", "Chiffre d'affaires", "Région")
    assert hb["channel_columns"] == {"Dépenses TV": "TV", "Dépenses recherche": "recherche",
                                     "Dépenses réseaux sociaux": "réseaux sociaux"}


# The column names of a national retail file made with the R package
# dammmdatagen; the file itself isn't in the repository.
RETAIL = ("week,sales,display_spend,facebook_spend,search_branded_spend,tv_spend,radio_spend,ooh_spend,"
          "competitor_a_spend,competitor_b_spend,competitor_c_spend,price_a,price_b,price_c,dist_a,dist_b,"
          "dist_c,sunshine,precipitation,temperature,cpi,cci,gdp,event_a,event_b").split(",")
RETAIL_MEDIA = ["display_spend", "facebook_spend", "search_branded_spend", "tv_spend", "radio_spend", "ooh_spend"]
RETAIL_COMPETITORS = ["competitor_a_spend", "competitor_b_spend", "competitor_c_spend"]


@pytest.fixture()
def retail(tmp_path) -> Path:
    rows = [",".join([f"2024-01-{day:02d}", *(str(day + i) for i in range(len(RETAIL) - 1))]) for day in (1, 8, 15)]
    path = tmp_path / "retail_weekly.csv"
    path.write_text("\n".join([",".join(RETAIL), *rows]) + "\n", encoding="utf-8")
    return path


def test_a_competitors_spend_is_suggested_as_an_outside_factor_never_as_media():
    assert init.suggest_roles(RETAIL) == {
        "date": "week", "outcome": "sales", "geo": None, "population": None,
        "channels": RETAIL_MEDIA, "controls": RETAIL_COMPETITORS}


def test_enter_at_every_question_never_makes_a_competitor_a_channel(retail, tmp_path, monkeypatch):
    monkeypatch.setattr(init, "interactive", lambda: True)
    monkeypatch.setattr(init, "ask", lambda q: "")
    out = tmp_path / "models"
    code, said = call("init", retail, "--out", out)
    hb = json.loads((out / "configs" / "hb.json").read_text(encoding="utf-8"))
    assert list(hb["channel_columns"]) == RETAIL_MEDIA and hb["control_columns"] == RETAIL_COMPETITORS
    assert code == 0 and "competitor's" not in said


def test_every_left_out_column_is_named_with_a_hint(retail, tmp_path, monkeypatch):
    """Enter at every question left 14 of this file's 25 columns out, and
    nothing said so."""
    monkeypatch.setattr(init, "interactive", lambda: True)
    monkeypatch.setattr(init, "ask", lambda q: "")
    out = tmp_path / "models"
    _, said = call("init", retail, "--out", out)
    lost = [c for c in RETAIL if c not in ("week", "sales", *RETAIL_MEDIA, *RETAIL_COMPETITORS)]
    lines = said.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Left out of the model: 14 columns."))
    assert "--controls" in lines[start] and "--force" in lines[start]
    assert [line.strip().split(":")[0] for line in lines[start + 1:start + 15]] == lost
    assert "  price_a: looks like a price, usually a control" in lines
    assert "  dist_b: looks like distribution, usually a control" in lines
    # Named as controls, they are no longer listed; with nothing left out, nothing is said.
    _, said = call("init", retail, "--date", "week", "--outcome", "sales", "--channels", *RETAIL_MEDIA,
                   "--controls", *RETAIL_COMPETITORS, *lost, "--out", out, "--force")
    assert "Left out" not in said


def test_one_left_out_column_and_a_region_not_named(data, tmp_path):
    roles = [r for r in ROLES if r not in ("--geo", "geo", "--controls", "promo")]
    _, said = call("init", data, *roles, "--controls", "promo", "--out", tmp_path / "models")
    assert "Left out of the model: 1 column. " in said
    assert "  geo: looks like the region: name it with --geo if the data is by region" in said


def test_a_competitor_set_as_media_is_said_even_where_the_check_cant_run(retail, tmp_path, monkeypatch):
    monkeypatch.setattr(init, "_data_check", lambda config: None)          # its extra isn't installed
    given = ("--date", "week", "--outcome", "sales", "--channels", "tv_spend", "competitor_a_spend=other")
    code, said = call("init", retail, *given, "--out", tmp_path / "flags")
    assert code == 0 and "The data check wasn't run" in said
    assert "Named as a competitor's, but set as your own media: competitor_a_spend." in said
    # Answered in a terminal, it isn't offered again as a control, which would give it two roles.
    monkeypatch.setattr(init, "interactive", lambda: True)
    monkeypatch.setattr(init, "ask", lambda q: "tv_spend, competitor_a_spend" if "media spend" in q else "")
    assert call("init", retail, "--out", tmp_path / "asked")[0] == 0
    hb = json.loads((tmp_path / "asked" / "configs" / "hb.json").read_text(encoding="utf-8"))
    assert hb["control_columns"] == ["competitor_b_spend", "competitor_c_spend"]


def test_the_kpi_type_given_wins(tmp_path):
    kpi, text = init_on(tmp_path, "orders", "--kpi-type", "revenue")
    assert kpi == "revenue" and told(text) == ["", "revenue", "revenue", "revenue"]
    assert "The outcome orders is read as money, as --kpi-type revenue says." in text and "rename the column" not in text
    kpi, text = init_on(tmp_path, "sales", "--kpi-type", "non-revenue")
    assert kpi == "non_revenue" and "doesn't say" not in text and told(text) == ["", "kpi", "kpi", "kpi"]
    assert "The outcome sales is read as a count, not money, as --kpi-type non-revenue says." in text


def test_money_under_a_name_that_meridians_config_cant_settle(tmp_path):
    """init wrote revenue for Commandes by itself before 0.12.4, so there that
    line shows no choice, and the other engines' --outcome does."""
    kpi, text = init_on(tmp_path, "Commandes", "--kpi-type", "revenue")
    assert kpi == "revenue" and told(text) == ["", "revenue", "revenue", "revenue"]
    assert ("The outcome Commandes is read as money, as --kpi-type revenue says. If you fit Meridian, rename the column "
            "in the file and run this again first: its name looks like a count, and no client report is built until "
            "then.") in text
    assert "rename the column" not in init_on(tmp_path, "Inscriptions", "--kpi-type", "non-revenue")[1]
