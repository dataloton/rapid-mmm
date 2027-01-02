"""What the setup wizard's server does behind screens 2 to 5
(docs/design/setup_wizard.md, sections 3 to 5): it reads the data file, writes
the setup, runs the slow steps and opens the dashboards. Each answer is the
one a command gives. Who may ask is in test_wizard_door.py, what the page
shows of it in test_wizard_screens.py.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import make_messy_data
import pytest
from dashboard_helpers import node  # noqa: F401
from wizard_helpers import (
    CSV, PATIENCE, SAMPLES, SETUP, Page, Slow, Wizard, computer, refuse, say, wait_longer)

from rapid_mmm import cli, i18n, models
from rapid_mmm.cli import doctor, init, wrappers
from rapid_mmm.errors import MissingExtra, UserValueError
from rapid_mmm.wizard import data, door, jobs, results

ROOT = Path(__file__).resolve().parents[1]
FRENCH = ("Semaine;Région;Chiffre d'affaires;Dépenses TV\r\n2023-01-02;Québec;732465,70;5\r\n"
          "2023-01-09;Québec;1000,5;6\r\n").encode("cp1252")
PLAIN = ("Semaine,Région,Chiffre d'affaires,Dépenses TV\n2023-01-02,Québec,732465.70,5\n2023-01-09,Québec,1000.5,6\n")


@pytest.fixture(autouse=True)
def patient(monkeypatch):
    wait_longer(monkeypatch)


@pytest.fixture
def start(tmp_path):
    """Start the wizard with its page connected, as often as a test wants: ``start(csv=path)``."""
    started = []

    def one(**settings) -> Wizard:
        started.append(Wizard(tmp_path / "top" / "my models", **settings).connect())
        return started[-1]
    yield one
    for w in started:
        w.close()


def ended(w: Wizard, job: str) -> dict:
    """What the page hears once this slow step has ended."""
    until = time.monotonic() + PATIENCE
    while (told := w.post("job", job=job))["state"] == "running":
        assert time.monotonic() < until
        time.sleep(0.02)
    return told


def listed(w: Wizard) -> list[dict]:
    return json.loads((w.out / "uploads" / "uploads.json").read_text(encoding="utf-8"))["files"]


# ---------------------------------------------------------------- the data file

def test_a_plain_file_named_in_the_terminal_is_read_where_it_is(start, tmp_path):
    file = tmp_path / "données.csv"
    file.write_bytes(CSV)
    w = start(csv=file)
    told = w.post("data")
    assert {k: told[k] for k in told if k != "columns"} == {
        "file": "données.csv", "folder": str(tmp_path), "copied": False, "changes": {}, "comma": None}
    assert [column["role"] for column in told["columns"]] == ["date", "outcome", "channel"]
    assert w.server.data.engines == file and not w.out.exists()


@pytest.mark.parametrize("named", [False, True], ids=["chosen", "named"])
def test_a_file_that_isnt_plain_gets_a_copy_that_is(start, tmp_path, named):
    file = tmp_path / "hebdo.csv"
    file.write_bytes(FRENCH)
    w = start(csv=file if named else None)
    told = w.post("data") if named else w.upload("hebdo.csv", FRENCH).json
    changes = {"encoding": "Windows-1252", "separator": "semicolons"}
    assert (told["comma"], told["changes"], told["copied"]) == ("732465,70", changes, not named)
    assert w.server.data.engines is None and w.post("data")["comma"]            # nobody has said what the comma means
    copy = w.out / "uploads" / "hebdo-converted.csv"
    assert not copy.exists()
    for _ in range(2):                                # asked twice, there is still one copy
        told = w.post("data", commas=True)
        assert (told["comma"], told["changes"]) == (None, changes | {"commas": True})
    assert w.server.data.engines == copy and copy.read_text(encoding="utf-8") == PLAIN and file.read_bytes() == FRENCH
    *first, last = listed(w)
    assert len(first) == (not named)
    assert (last["file"], last["converted_from"], last["changes"]) == (
        copy.name, str(file) if named else "hebdo.csv", changes | {"commas": True})


def test_without_a_question_the_plain_copy_is_made_at_once(start):
    w = start()
    assert w.upload("weekly.csv", CSV.replace(b",", b"\t")).json["changes"] == {"separator": "tabs"}
    assert w.server.data.engines.read_bytes() == CSV and w.server.data.engines.name == "weekly-converted.csv"


@pytest.mark.parametrize("why, file", [
    ("title", b"Weekly data 2023\n\n" + CSV), ("dates", b"date,revenue,tv_spend\n02/01/2023,1000,50\n09/01/2023,1100,60\n")])
def test_a_refused_file_isnt_kept_and_leaves_none_chosen(start, why, file):
    w = start()
    w.upload("weekly.csv")
    kept = w.files()
    refused = w.upload("other.csv", file)
    assert refused.status == 400 and refused.json["error"]["code"] == why
    assert w.files() == kept and w.post("state")["file"] is None and w.post("data") == {"file": None}


def test_a_named_file_is_read_again_once_it_has_changed(start, tmp_path, monkeypatch):
    file, read, look = tmp_path / "weekly.csv", [], data.look
    monkeypatch.setattr(data, "look", lambda *a: (read.append(a), look(*a))[1])
    file.write_bytes(CSV)
    w = start(csv=file)
    assert w.post("data") == w.post("data") and len(read) == 1
    file.write_bytes(CSV.replace(b"tv_spend", b"search_spend"))
    assert w.post("data")["columns"][-1]["name"] == "search_spend" and len(read) == 2


def test_a_file_that_cant_be_opened_says_what_to_do(start, tmp_path, monkeypatch):
    file = tmp_path / "weekly.csv"
    w = start(csv=file)
    gone = w.post("data")["error"]
    assert (gone["code"], gone["values"]) == ("gone", {"file": "weekly.csv", "folder": str(tmp_path)})

    def held(path, *_):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(data, "look", held)
    locked = w.post("data")["error"]
    assert (locked["code"], locked["values"]) == ("locked", {"file": "weekly.csv"})


def test_a_folder_that_cant_be_written_says_so(start):
    w = start()
    w.out.parent.mkdir(parents=True)
    w.out.write_bytes(b"a file under the folder's name")
    refused = w.upload("weekly.csv")
    assert refused.status == 400 and refused.json["error"]["code"] == "folder"
    assert refused.json["error"]["values"] == {"folder": str(w.out)}


def test_what_the_page_hears_of_each_column():
    """The roles are init's guesses, the hints column_hints' and the kind outcomes'."""
    header = "loaded,orders,region,tv_spend,Dépenses TV,competitor_tv_spend,price,population,week,x,"
    row = "2023-01-02,5,on,6,7,8,9,100,3,z,1"
    sheet = data.plain_csv.look(_file(header, row), "weekly.csv")
    told = {c["name"]: c for c in data.columns(sheet)}
    assert list(told) == header.split(",")
    assert {name: c["role"] for name, c in told.items()} == {
        "loaded": "date", "orders": "outcome", "region": "geo", "tv_spend": "channel", "Dépenses TV": "channel",
        "competitor_tv_spend": "control", "price": None, "population": "population", "week": None, "x": None, "": "none"}
    assert [name for name, c in told.items() if not c["from_name"]] == ["loaded"]          # its values say it, not its name
    assert (told["tv_spend"]["channel"], told["Dépenses TV"]["channel"]) == ("tv", "TV")
    assert [told[name]["hint"] for name in ("price", "week", "x", "", "competitor_tv_spend")] == [
        "price", "date", "unknown", "unnamed", "competitor"]
    assert (told["orders"]["kind"], told["price"]["kind"], told["tv_spend"]["examples"]) == ("count", None, ["6"])


def _file(*lines: str) -> Path:
    path = Path(doctor.errors.user_data_dir()) / "columns.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------- the setup

@pytest.fixture(scope="module")
def messy(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("messy")
    make_messy_data.make(folder)
    return folder


def answers(columns: list[dict], **more) -> dict:
    """What the page sends when somebody leaves every suggestion as it is.
    ``more``: roles for columns that got none."""
    roles = {c["name"]: more.get(c["name"], c["role"]) for c in columns}

    def those(role: str) -> list[str]:
        return [name for name, given in roles.items() if given == role]

    one = {role: next(iter(those(role)), None) for role in ("date", "outcome", "geo", "population")}
    names = {c["name"]: c["channel"] for c in columns}
    return {"roles": {**one, "channels": {name: names[name] for name in those("channel")}, "controls": those("control")},
            "kind": "money", "currency": "CAD", "language": "en"}


def inside(folder: Path) -> dict[str, str]:
    """The files of a models folder, without the folder's own path."""
    texts = {p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8") for p in folder.rglob("*") if p.is_file()}
    for here in (json.dumps(str(folder))[1:-1], folder.as_posix()):            # a path is written in either form
        texts = {name: text.replace(here, "HERE") for name, text in texts.items()}
    return texts


@pytest.mark.parametrize("name", ["business_c", "business_d", "business_f", *make_messy_data.MAKERS])
def test_the_setup_and_its_check_are_the_commands_own(start, messy, tmp_path, monkeypatch, capsys, name):
    """The same configs as `rapid-mmm init`'s, byte for byte, or the same
    refusal, and the verdict and findings of `rapid-mmm check` on them."""
    pytest.importorskip("pandas")
    file = SAMPLES / name / "weekly.csv" if name.startswith("business") else messy / f"{name}.csv"
    w = start(csv=file)
    # beside it: a note says where the data lies from there
    other = w.out.parent / "by command"
    asked = answers(w.post("data")["columns"], **{make_messy_data.HTML_NAME: "channel", "price": "control"})
    roles = asked["roles"]
    command = ["init", str(file), "--date", roles["date"], "--outcome", roles["outcome"], "--geo", roles["geo"], "--channels",
               *(f"{column}={channel}" for column, channel in roles["channels"].items()), "--controls", *roles["controls"],
               "--kpi-type", "revenue", "--currency", "CAD", "--lang", "en", "--out", str(other)]
    if name == "numbers_as_text":
        with pytest.raises(UserValueError) as refused:
            cli.main(command)
        blank = {"code": 0, "values": 0}                     # for the page alone
        assert w.post("configs", **asked)["error"] | blank == refused.value.as_dict() | blank
        assert not w.out.exists()
        return
    with monkeypatch.context() as quick:                                        # the check is compared below
        quick.setattr(init, "checked", lambda *_: ([], False, True))
        cli.main(command)
    assert w.post("configs", **asked) == {"saved": 1}
    assert inside(w.out) == inside(other) and len(inside(other)) >= 6

    run_check, theirs = wrappers.run_check, []
    monkeypatch.setattr(wrappers, "run_check", lambda *a, **k: (theirs.append((a, k, run_check(*a, **k))), theirs[-1][2])[1])
    w.post("job", job="check", start=True)
    ours = ended(w, "check")["result"]
    [(given, options, found)] = theirs
    assert (given, options) == ((w.out / "configs" / "hb.json",), {})           # as `rapid-mmm check` runs it
    assert ours["verdict"] == found["verdict"]
    for group, status in (("fix_first", "block"), ("weigh", "warn"), ("passed", "pass")):
        assert [c["check"] for c in ours[group]] == [
            c["check"] for c in found["checks"] if c["status"] == status and c["check"] != "readiness.questionnaire"]


def test_a_columns_name_can_hold_an_equals_sign(start):
    w = start()
    w.upload("weekly.csv", CSV.replace(b"tv_spend", b"type=tv"))
    roles = SETUP["roles"] | {"channels": {"type=tv": "TV"}}
    assert w.post("configs", **SETUP | {"roles": roles}) == {"saved": 1}
    config = json.loads((w.out / "configs" / "hb.json").read_text(encoding="utf-8"))
    assert config["channel_columns"] == {"type=tv": "TV"}


def test_the_answers_go_where_init_puts_them(start):
    w = start()
    w.upload("weekly.csv")
    assert w.post("state")["setup"] is False
    assert w.post("configs", **SETUP | {"kind": "count", "language": "fr", "currency": " cad "}) == {"saved": 1}
    configs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (w.out / "configs").iterdir()}
    assert {name: config["currency"] for name, config in configs.items()} == dict.fromkeys(init.ENGINES, "CAD")
    assert configs["meridian"]["kpi_type"] == "non_revenue" and configs["hb"]["channel_columns"] == {"tv_spend": "tv"}
    assert json.loads((w.out / "workspace.json").read_text(encoding="utf-8"))["language"] == "fr"
    assert w.post("state")["setup"] is True


def test_only_its_own_untouched_files_are_replaced_without_a_question(start):
    w = start()
    w.upload("weekly.csv")
    assert [w.post("configs", **SETUP) for _ in range(2)] == [{"saved": 1}, {"saved": 2}]
    changed = w.out / "configs" / "hb.json"
    changed.write_text(changed.read_text(encoding="utf-8").replace("CAD", "USD"), encoding="utf-8")
    before = w.files()
    refused = w.post("configs", **SETUP)["error"]
    assert refused["code"] == "exists" and str(Path("configs/hb.json")) in refused["values"]["files"]
    assert w.files() == before
    assert w.post("configs", **SETUP, replace=True) == {"saved": 3} and "CAD" in changed.read_text(encoding="utf-8")
    later = start()                                   # the files of an earlier run aren't this one's
    later.upload("weekly.csv")
    assert later.post("configs", **SETUP)["error"]["code"] == "exists"


@pytest.mark.parametrize("change", [
    {"roles": None}, {"roles": {}}, {"roles": SETUP["roles"] | {"date": None}}, {"roles": SETUP["roles"] | {"geo": 3}},
    {"roles": SETUP["roles"] | {"channels": ["tv_spend"]}}, {"roles": SETUP["roles"] | {"channels": {"tv_spend": " "}}},
    {"roles": SETUP["roles"] | {"controls": "tv_spend"}}, {"kind": "revenue"}, {"kind": None}, {"currency": None},
    {"currency": "dollars"}, {"language": "de"}, {"language": None}], ids=str)
def test_only_answers_the_page_can_give_are_written(start, change):
    w = start()
    w.upload("weekly.csv")
    before = w.files()
    assert w.ask("POST", "/api/configs", json.dumps(SETUP | change).encode()).status == 400
    assert w.files() == before and w.server.made is None


def test_nothing_is_written_before_there_is_a_file_that_can_be_read(start):
    w = start()
    body = json.dumps(SETUP).encode()
    assert w.ask("POST", "/api/configs", body).status == 400
    w.upload("weekly.csv", CSV.replace(b",", b";").replace(b"1000", b"1000,5"))        # what the comma means is still open
    assert w.ask("POST", "/api/configs", body).status == 400
    w.post("data", commas=True)
    assert w.ask("POST", "/api/configs", body).status == 200


@pytest.mark.parametrize("body, code, values", [
    (CSV.replace(b"1100", b"NA"), "na", {"column": "revenue", "value": "NA", "row": 3}),
    (CSV.replace(b"1100", b"$1100"), "number", {"column": "revenue", "value": "$1100", "row": 3}),
    (CSV.replace(b",60", b",6%"), "number", {"column": "tv_spend", "value": "6%", "row": 3}),
])
def test_what_only_the_roles_show_is_refused_at_the_save(start, body, code, values):
    w = start()
    assert w.upload("weekly.csv", body).status == 200
    refused = w.post("configs", **SETUP)["error"]
    assert (refused["code"], refused["values"]) == (code, values) and w.server.made is None


def test_a_file_deleted_before_the_save_is_missed(start, tmp_path):
    file = tmp_path / "weekly.csv"
    file.write_bytes(CSV)
    w = start(csv=file)
    w.post("data")
    file.unlink()
    assert w.post("configs", **SETUP)["error"]["code"] == "gone" and w.server.made is None


# ---------------------------------------------------------------- the slow steps

@pytest.fixture
def slow(monkeypatch):
    one = Slow()
    monkeypatch.setitem(door.SLOW, "doctor", one)
    yield one
    one.may_end.set()


def test_a_slow_step_says_how_it_goes_and_what_it_found(start, slow):
    w = start()
    assert w.post("job", job="doctor") == {"state": "none"} and not slow.runs           # asking starts nothing
    w.post("job", job="doctor", start=True)
    assert slow.goes.wait(PATIENCE)
    now = w.post("job", job="doctor", start=True)     # a reload of the page picks it up
    assert (now["state"], now["doing"], now["result"], slow.runs) == ("running", {"engine": "hb", "env": None}, None, 1)
    slow.may_end.set()
    now = ended(w, "doctor")
    assert (now["state"], now["result"], now["error"]) == ("done", {"found": "all of it"}, None)
    w.post("job", job="doctor", start=True)           # "Check again"
    assert ended(w, "doctor")["state"] == "done" and slow.runs == 2


@pytest.mark.parametrize("ends, code", [(refuse, None), (lambda: 1 / 0, "bug")], ids=["refusal", "bug"])
def test_a_slow_step_that_fails_says_why(start, slow, ends, code):
    slow.ends = ends
    slow.may_end.set()
    w = start()
    w.post("job", job="doctor", start=True)
    now = ended(w, "doctor")
    assert (now["state"], now["result"], now["error"].get("code")) == ("failed", None, code)
    assert now["error"]["what"] == "the disk is full." if code is None else "ZeroDivisionError" in now["error"]["details"]


@pytest.mark.parametrize("name", [None, 3, "", "build", "session", ["doctor"]], ids=repr)
def test_only_the_wizards_own_steps_can_be_started(start, name):
    assert start().ask("POST", "/api/job", json.dumps({"job": name, "start": True}).encode()).status == 400


def test_one_slow_step_runs_at_a_time():
    """A small computer can't hold two of them."""
    steps, first, second = jobs.Jobs(), Slow(), Slow()
    steps.start("a", first)
    assert first.goes.wait(PATIENCE)
    waits = steps.start("b", second)
    assert not second.goes.wait(0.1) and waits.state == "running"
    second.may_end.set()
    first.may_end.set()
    assert second.goes.wait(PATIENCE)


def test_a_step_on_something_else_takes_the_place_of_the_one_before():
    steps, blocker, old, new = jobs.Jobs(), Slow(), Slow(), Slow()
    steps.start("other", blocker)
    assert blocker.goes.wait(PATIENCE)
    first = steps.start("check", old, 1)
    assert steps.start("check", old, 1) is first      # the same work goes on
    second = steps.start("check", new, 2)
    assert steps.last("check") is second and second is not first
    for one in (blocker, old, new):
        one.may_end.set()
    assert new.goes.wait(PATIENCE) and not old.runs   # the one before was dropped while it waited


def test_the_system_check_is_doctors(start, monkeypatch):
    """In its words for the page, saying which engine it is on."""
    facts, said = {"every": "fact"}, []
    monkeypatch.setattr(doctor, "gather", lambda say: (say(doctor.Checking("pymc", ".venv-pymc")), facts)[1])
    monkeypatch.setattr(doctor, "for_page", lambda found: {"for the page": found})
    assert door.SLOW["doctor"](None, said.append) == {"for the page": facts}
    assert said == [{"engine": "pymc", "env": ".venv-pymc"}]


def test_a_check_counts_for_one_setup(start, monkeypatch):
    runs = []
    monkeypatch.setitem(door.SLOW, "check", lambda server, say: runs.append(server.saves) or {"verdict": "ready"})
    w = start()
    assert w.ask("POST", "/api/job", b'{"job": "check", "start": true}').status == 400          # nothing to check yet
    w.upload("weekly.csv")
    for save in (1, 2):
        w.post("configs", **SETUP)
        assert w.post("job", job="check") == {"state": "none"}
        w.post("job", job="check", start=True)
        assert ended(w, "check")["result"] == {"verdict": "ready"} and runs[-1] == save


@pytest.mark.parametrize("named", [False, True], ids=["chosen", "named"])
def test_the_check_says_which_file_can_be_corrected_where_it_is(start, tmp_path, monkeypatch, named):
    monkeypatch.setitem(door.SLOW, "check", lambda server, say: {})
    file = tmp_path / "weekly.csv"
    file.write_bytes(CSV)
    w = start(csv=file if named else None)
    w.post("data") if named else w.upload("weekly.csv")
    w.post("configs", **SETUP)
    assert w.post("job", job="check", start=True)["in_place"] == ("weekly.csv" if named else None)


def test_a_setup_of_an_earlier_run_can_be_checked(start):
    pytest.importorskip("pandas")
    first = start()
    first.upload("weekly.csv")
    first.post("configs", **SETUP)
    later = start()
    later.post("job", job="check", start=True)
    now = ended(later, "check")
    assert now["result"]["verdict"] == "not ready" and now["in_place"] is None                   # two weeks are too few


def test_a_setup_broken_by_hand_since_is_checked_all_the_same(start):
    """The check then says what is wrong with the config, and not that there is no setup."""
    pytest.importorskip("pandas")
    w = start()
    w.upload("weekly.csv")
    w.post("configs", **SETUP)
    init.hb_config(w.out).write_text("{", encoding="utf-8")
    w.post("job", job="check", start=True)
    now = ended(w, "check")
    assert now["state"] == "failed" and "JSON" in now["error"]["what"]


def test_a_check_that_isnt_installed_gives_the_command(start, monkeypatch):
    def missing(*_):
        raise MissingExtra(what="numpy isn't installed.", why="the check needs it.", next_step="install it.", extra="diagnose")

    w = start()
    w.upload("weekly.csv")
    w.post("configs", **SETUP)
    monkeypatch.setattr(wrappers, "run_check", missing)
    monkeypatch.setattr(door, "install_mode", lambda: "uv-tool")
    w.post("job", job="check", start=True)
    now = ended(w, "check")
    assert now["state"] == "done" and now["result"] == {"install": doctor.to_install("diagnose", "uv-tool")}


# ---------------------------------------------------------------- the last screen

@pytest.fixture
def saved(start, monkeypatch):
    """A wizard with a setup, on a computer where hb and PyMC-Marketing are ready."""
    monkeypatch.setitem(door.SLOW, "doctor", lambda server, say: computer("hb", "pymc"))
    w = start()
    w.upload("weekly.csv")
    w.post("configs", **SETUP)
    return w


def commands(told: dict) -> list[str]:
    return [one["command"] for one in told["fits"]]


def test_the_commands_wait_for_the_system_check(saved):
    told = saved.post("results")
    assert (told["models"], told["to_fit"], told["fits"], told["ready"], told["problem"]) == ([], 4, None, None, None)
    saved.post("job", job="doctor", start=True)
    ended(saved, "doctor")
    told = saved.post("results")
    printed = {line.split(":")[0].strip(): line.partition(": ")[2].removesuffix(init.CANT_RUN)
               for line in init.fit_lines(saved.out)}
    assert commands(told) == [printed["hb"], printed["pymc"]]                  # as init prints them
    assert (told["ready"], told["configs"]) == (2, str(saved.out / "configs"))


def test_an_engine_in_its_own_environment_is_run_from_there(saved, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    facts = computer("hb", "robyn")
    facts["engines"][3]["env"] = ".venv-robyn"
    monkeypatch.setitem(door.SLOW, "doctor", lambda server, say: facts)
    saved.post("job", job="doctor", start=True)
    ended(saved, "doctor")
    hb, robyn = commands(saved.post("results"))
    folder = Path.cwd() / ".venv-robyn"
    assert hb.startswith("rapid-mmm-fit-hb ") and str(folder) in robyn
    assert robyn == init.fit_line("robyn", saved.out / "configs" / "robyn.json", saved.out / "robyn", "", folder)
    assert robyn.count("--python") == 1


def test_when_the_system_check_itself_fails_every_command_is_shown(saved, monkeypatch):
    """One that can't run says why in the terminal."""
    monkeypatch.setitem(door.SLOW, "doctor", lambda server, say: 1 / 0)
    saved.post("job", job="doctor", start=True)
    ended(saved, "doctor")
    told = saved.post("results")
    assert (told["ready"], len(told["fits"]), told["to_fit"]) == (4, 4, 4)


def test_a_finished_fit_is_a_model_until_the_setup_changes(saved):
    saved.post("job", job="doctor", start=True)
    ended(saved, "doctor")
    before = saved.post("results")["connect"]["cursor"]["command"]
    saved.fit("pymc")
    told = saved.post("results")
    assert (told["models"], told["to_fit"], told["problem"]) == (["PyMC-Marketing"], 3, None)
    assert [command.split()[0] for command in commands(told)] == ["rapid-mmm-fit-hb"]
    assert before == "rapid-mmm connect cursor" and str(saved.out) in told["connect"]["cursor"]["command"]
    time.sleep(0.05)
    saved.post("configs", **SETUP | {"currency": "USD"})                       # its fit is of the setup before
    told = saved.post("results")
    assert (told["models"], told["to_fit"], len(told["fits"])) == (["PyMC-Marketing"], 4, 2)


@pytest.mark.parametrize("break_it", [
    lambda out: (out / "pymc" / "model_info.json").write_text("{", encoding="utf-8"),
    lambda out: (out / "models.json").write_text("[]", encoding="utf-8")], ids=["a-fit", "the-list"])
def test_a_model_that_cant_be_read_is_said(saved, break_it):
    saved.fit("pymc")
    assert saved.post("results")["models"] == ["PyMC-Marketing"]
    break_it(saved.out)
    told = saved.post("results")
    assert told["models"] == [] and {"what", "why", "next_step"} <= set(told["problem"])


@pytest.mark.parametrize("kind, option", [("money", ""), ("count", " --outcome kpi")])
def test_the_commands_say_what_the_name_of_the_outcome_doesnt(saved, start, monkeypatch, kind, option):
    """And a wizard that is started later says the same."""
    saved.post("configs", **SETUP | {"kind": kind})
    for w in (saved, start()):
        w.post("job", job="doctor", start=True)
        ended(w, "doctor")
        assert [command.endswith(f'"{option}') for command in commands(w.post("results"))] == [True, True]


def test_the_last_screen_reads_the_configs_for_robyn_and_the_weeks_held_back(saved, monkeypatch):
    monkeypatch.setitem(door.SLOW, "doctor", lambda server, say: computer("robyn"))
    saved.upload("weekly.csv", CSV.replace(b"tv_spend", b"TV spend"))
    saved.post("configs", **SETUP | {"roles": SETUP["roles"] | {"channels": {"TV spend": "TV"}}})
    saved.post("job", job="doctor", start=True)
    ended(saved, "doctor")
    told = saved.post("results")
    assert [(one["wrong_names"], one["for_example"]) for one in told["fits"]] == [(["TV spend"], "TV_spend")]
    assert told["fits"][0]["command"] is None                   # it would only stop
    assert told["holds_back"] is False
    config = saved.out / "configs" / "pymc.json"
    config.write_text(json.dumps(json.loads(config.read_text(encoding="utf-8")) | {
        "holdout": {"dates": [["2023-01-09", "2023-01-09"]]}}), encoding="utf-8")
    assert saved.post("results")["holds_back"] is True


# ---------------------------------------------------------------- the dashboards

@pytest.fixture
def built(monkeypatch):
    """Dashboards that are built once ``may_end`` is set, which it is at first:
    each is the text "own" or "example" and how often one was built."""
    class Built:
        count, fails, may_end = 0, False, threading.Event()

        def build(self, out):
            self.count += 1
            assert self.may_end.wait(PATIENCE)
            if self.fails:
                refuse()
            return f"<p>{'own' if out else 'example'} {self.count}</p>".encode(), ["a line for the terminal"]
    one = Built()
    one.may_end.set()
    monkeypatch.setattr(results, "build", one.build)
    yield one
    one.may_end.set()


def waits(w: Wizard, address: str) -> dict:
    """What the dashboard's tab hears while it waits, until the build has ended."""
    until = time.monotonic() + PATIENCE
    while (told := w.ask("GET", address, headers={door.WAITS_HEADER: "yes"}).json)["state"] == "running":
        assert time.monotonic() < until
        time.sleep(0.02)
    return told


def address(w: Wizard, name: str = "example") -> str:
    return w.post("results")["dashboards"][name]


def test_opening_a_dashboard_builds_it_and_says_so_meanwhile(saved, built):
    example = address(saved)
    built.may_end.clear()
    first = saved.ask("GET", f"{example}?lang=fr")
    page = first.body.decode()
    with i18n.use("fr"):
        assert str(i18n.t("wizard.dashboard.preparing")) in page and 'lang="fr" dir="ltr"' in page and "{" not in page
    assert first.headers["Content-Security-Policy"] == door.HEADERS["Content-Security-Policy"]
    assert saved.ask("GET", example, headers={door.WAITS_HEADER: "yes"}).json == {"state": "running", "why": None}
    built.may_end.set()
    assert waits(saved, example) == {"state": "done", "why": None}
    for query in ("", "?lang=fr", "?lang=en&geo=on_toronto", "?data=x"):         # the dashboard's own menus reload it so
        there = saved.ask("GET", example + query)
        assert (there.status, there.body, there.headers["Content-Security-Policy"]) == (
            200, b"<p>example 1</p>", door.DASHBOARD_POLICY)
    assert built.count == 1 and saved.post("job", job="example")["result"] == {"told": ["a line for the terminal"]}


def test_a_dashboard_can_run_its_own_script_and_ask_nobody():
    policy = dict(part.strip().split(" ", 1) for part in door.DASHBOARD_POLICY.split(";"))
    assert policy == {"default-src": "'none'", "script-src": "'unsafe-inline'", "style-src": "'unsafe-inline'",
                      "img-src": "data:",
                      "base-uri": "'none'", "form-action": "'none'", "frame-ancestors": "'none'"}


def test_nobody_can_guess_where_a_dashboard_is(saved, start, built):
    mine, other = address(saved), address(start())
    assert mine != other and mine != address(saved, "own") and len(mine) > 50
    for guess in (other, mine[:-1], mine + "x", "/dashboard/", "/dashboard/example/", mine.upper()):
        assert saved.ask("GET", guess).status == 404
    assert saved.ask("GET", mine, headers={"Host": "evil.example"}).status == 403 and not built.count


def test_a_failed_build_says_why_and_a_new_click_tries_again(saved, built):
    built.fails = True
    example = address(saved)
    saved.ask("GET", example)
    told = waits(saved, example)
    assert told["state"] == "failed" and "the disk is full." in told["why"] and "make room, then try again." in told["why"]
    assert waits(saved, example) == told and built.count == 1                     # a tab that waits never starts it again
    built.fails = False
    built.may_end.clear()
    assert b"<p>example" not in saved.ask("GET", example).body                    # it waits again
    built.may_end.set()
    assert waits(saved, example)["state"] == "done" and saved.ask("GET", example).body == b"<p>example 2</p>"


def tab(w: Wizard, node: str, lang: str = "en") -> Page:  # noqa: F811
    """The tab of the example dashboard, as its button opens it."""
    return w.page(node, f"{w.server.origin}{address(w)}?lang={lang}")


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
def test_the_tab_shows_the_dashboard_once_it_is_built(saved, built, node, lang):  # noqa: F811
    built.may_end.clear()
    there, preparing = tab(saved, node, lang), say(lang, "dashboard.preparing")
    assert (there.now["lang"], there.now["title"], there.now["words"]) == (lang, preparing, [preparing])
    assert there.do("later")["words"] == [preparing]
    built.may_end.set()
    assert there.do("wait", "example")["words"] == ["example 1"] and built.count == 1


def test_the_tab_says_why_there_is_no_dashboard(saved, built, node):  # noqa: F811
    built.fails = True
    there = tab(saved, node)
    title, why = there.do("wait", say("en", "dashboard.failed"))["words"]
    assert title == say("en", "dashboard.failed") and "the disk is full." in why and "make room, then try again." in why
    assert there.do("later")["asked"] == [] and built.count == 1


def test_the_tab_says_that_the_wizard_has_stopped(saved, built, node):  # noqa: F811
    built.may_end.clear()
    there = tab(saved, node)
    saved.post("finish")
    saved.thread.join(PATIENCE)
    assert there.do("later")["words"] == [say("en", "lost.stopped")]


def test_the_own_dashboard_is_built_anew_after_another_fit(saved, built):
    saved.fit("pymc")
    own = address(saved, "own")
    saved.ask("GET", own)
    waits(saved, own)
    assert saved.ask("GET", own).body == b"<p>own 1</p>"
    saved.fit("robyn", "business_c/robyn_before")
    assert saved.post("job", job="own") == {"state": "none"}
    saved.ask("GET", own)
    waits(saved, own)
    assert saved.ask("GET", own).body == b"<p>own 2</p>"


def test_opening_a_dashboard_counts_as_using_the_wizard(saved, built):
    example = address(saved)
    saved.server._last_used = long_ago = time.monotonic() - 100
    saved.ask("GET", example)
    assert saved.server._last_used > long_ago


@pytest.mark.parametrize("own", [False, True], ids=["example", "own"])
def test_a_dashboard_is_the_commands_own(monkeypatch, tmp_path, own):
    """`rapid-mmm dashboard` on one's models, or on the sample with its run file."""
    from rapid_mmm import dashboard
    asked = []

    def build(source, folder, **options):
        asked.append((source, Path(folder), options))
        options["told"].append("a line")
        page = Path(folder) / "index.html"
        page.write_bytes(b"<p>built</p>")
        return page

    monkeypatch.setattr(dashboard, "build", build)
    assert results.build(tmp_path if own else None) == (b"<p>built</p>", ["a line"])
    [(source, folder, options)] = asked
    assert (source, options.get("run")) == ((str(tmp_path), None) if own else (None, models.sample_run()))
    assert not folder.exists() and models.sample_run().is_file()


# ---------------------------------------------------------------- the links

def test_every_link_into_the_documents_leads_somewhere():
    ours = {name: address for name, address in door.LINKS.items() if address.startswith(door.DOCS)}
    assert {"requirements", "questionnaire", "holdout", "apps", "colab"} <= set(ours)
    for address in ours.values():
        path, _, anchor = address.removeprefix(door.DOCS).strip("/").partition("#")
        there = ROOT / "docs" / path
        assert there.exists(), address
        if anchor:
            titles = [line.lstrip("#").strip().replace("`", "").lower()
                      for line in there.read_text(encoding="utf-8").splitlines()
                      if line.startswith("#")]
            assert anchor in {"".join(c for c in title if c.isalnum() or c in "-_ ").replace(" ", "-")
                              for title in titles}, address
