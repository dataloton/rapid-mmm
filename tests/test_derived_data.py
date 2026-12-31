"""Same data through a recorded derivation, checked rather than assumed (v0.12).

Business C's Meridian fit read meridian_weekly.csv: weekly.csv plus
population = 1. A dated note beside the export records the step; compare_models
and grading count the fit as fitted on weekly.csv only when the source's
fingerprint, the rebuilt file's fingerprint and the export's own all match.
Business D's Meridian fit read a preprocessed file (a region-week left out,
columns added and dropped): named, and left out of same-data agreement.
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from dashboard_helpers import node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm import dashboard, derived_data, i18n
from rapid_mmm.compare import compare_models, data_files
from rapid_mmm.errors import UserValueError
from rapid_mmm.evidence import Benchmark, health_with_benchmarks, media_adds
from rapid_mmm.export_common import data_fingerprint
from rapid_mmm.models import ModelSet
from rapid_mmm.results import MMMResults

ROOT = Path(__file__).resolve().parents[1]
C = ROOT / "data" / "business_c"
D = ROOT / "data" / "business_d"
MERIDIAN_WEEKLY_SHA = "a5d950579b22794be17da6bd383146a25ac193735bc44343dacca0a9c4e0e5fa"
WEEKLY_SHA = "9646150f64c4d30bec0fb5fd738f034cc6e477c638dff469f1c547d72be2a6c4"
POPULATION = {"kind": "add_constant_column", "column": "population", "value": 1}


def test_rebuilding_business_cs_meridian_file_gives_its_recorded_fingerprint():
    raw = (C / "weekly.csv").read_bytes()
    assert derived_data.sha256(raw) == WEEKLY_SHA
    assert derived_data.sha256(derived_data.rebuild(raw, POPULATION)) == MERIDIAN_WEEKLY_SHA


def test_the_fit_script_writes_the_same_file(tmp_path):
    """scripts/business_c_meridian.py builds the file through the same step."""
    spec = importlib.util.spec_from_file_location("bcm", ROOT / "scripts" / "business_c_meridian.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    src = tmp_path / "weekly.csv"
    shutil.copyfile(C / "weekly.csv", src)
    out = mod.meridian_csv(src)
    assert out.name == "meridian_weekly.csv"
    assert derived_data.sha256(out.read_bytes()) == MERIDIAN_WEEKLY_SHA


def _c_models(root: Path) -> dict[str, MMMResults]:
    return {m: MMMResults.load(root / f"{m}_before") for m in ("meridian", "pymc", "robyn")}


def test_business_c_compares_all_three_engines_through_the_checked_derivation():
    out = compare_models(_c_models(C))
    assert [m["model"] for m in out["models"]] == ["meridian", "pymc", "robyn"]
    line = next(w for w in out["warnings"] if w.startswith("meridian was fitted on"))
    assert "rebuilt from weekly.csv and checked" in line


@pytest.fixture
def c_copy(tmp_path):
    """Business C's weekly.csv and three exports, to break one thing at a time."""
    shutil.copyfile(C / "weekly.csv", tmp_path / "weekly.csv")
    for m in ("meridian", "pymc", "robyn"):
        shutil.copytree(C / f"{m}_before", tmp_path / f"{m}_before")
    return tmp_path


def _note(root: Path) -> Path:
    return next((root / "meridian_before").glob("data_derivation_*.json"))


def _set_fingerprint(export: Path, sha: str) -> None:
    p = export / "model_info.json"
    info = json.loads(p.read_text(encoding="utf-8"))
    info["data_fingerprint"]["sha256"] = sha
    p.write_text(json.dumps(info), encoding="utf-8")


def _refused(root: Path) -> str:
    with pytest.raises(UserValueError) as e:
        compare_models(_c_models(root))
    return str(e.value)


def test_the_copy_is_accepted_before_anything_is_broken(c_copy):
    assert len(compare_models(_c_models(c_copy))["models"]) == 3


def test_a_file_differing_in_any_other_column_is_refused(c_copy):
    """The fit read weekly.csv + population, but with one tv_spend value
    changed: its note, updated to that file's fingerprint, can't be rebuilt."""
    text = derived_data.rebuild((c_copy / "weekly.csv").read_bytes(), POPULATION).decode()
    head, first, *rest = text.split("\n")
    cols, vals = head.split(","), first.split(",")
    i = cols.index("tv_spend")
    vals[i] = str(float(vals[i]) + 1)
    tampered = derived_data.sha256("\n".join([head, ",".join(vals), *rest]).encode())
    note = _note(c_copy)
    rec = json.loads(note.read_text(encoding="utf-8"))
    rec["fitted_on"]["sha256"] = tampered
    note.write_text(json.dumps(rec), encoding="utf-8")
    _set_fingerprint(c_copy / "meridian_before", tampered)
    msg = _refused(c_copy)
    assert "different data" in msg and "doesn't check out" in msg and "rebuilding" in msg


def test_a_changed_source_is_refused(c_copy):
    p = c_copy / "weekly.csv"
    lines = p.read_bytes().split(b"\n")
    lines[1] = lines[1].replace(b",", b",9", 1)
    p.write_bytes(b"\n".join(lines))
    assert "has changed since the note was written" in _refused(c_copy)


def test_a_wrong_step_is_refused(c_copy):
    note = _note(c_copy)
    rec = json.loads(note.read_text(encoding="utf-8"))
    rec["step"]["value"] = 2
    note.write_text(json.dumps(rec), encoding="utf-8")
    assert "rebuilding meridian_weekly.csv" in _refused(c_copy)


def test_a_missing_source_is_refused(c_copy):
    (c_copy / "weekly.csv").unlink()
    assert "isn't there to check against" in _refused(c_copy)


@pytest.mark.parametrize("export, source", [
    ("data/business_c/meridian_before", "data/business_c/weekly.csv"),            # a checkout
    ("examples/c/outputs/trial", "data/business_c/weekly.csv"),                   # its git-ignored outputs
    ("sample_data/business_c/meridian_before", "sample_data/business_c/weekly.csv")])   # an installed wheel
def test_a_path_from_the_repositorys_root_is_found(tmp_path, export, source):
    folder = tmp_path / export
    shutil.copytree(C / "meridian_before", folder)
    note = next(folder.glob("data_derivation_*.json"))
    rec = json.loads(note.read_text(encoding="utf-8"))
    rec["derived_from"]["path"] = "data/business_c/weekly.csv"
    note.write_text(json.dumps(rec), encoding="utf-8")
    fingerprint = {"sha256": MERIDIAN_WEEKLY_SHA}
    assert "isn't there to check against" in derived_data.check(folder, fingerprint).problem
    (tmp_path / source).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(C / "weekly.csv", tmp_path / source)
    checked = derived_data.check(folder, fingerprint)
    assert checked.problem is None and checked.source["sha256"] == WEEKLY_SHA


def test_a_note_for_another_file_is_refused(c_copy):
    _set_fingerprint(c_copy / "meridian_before", "0" * 64)
    assert "but the export was fitted on" in _refused(c_copy)


def test_an_unknown_step_kind_is_refused(c_copy):
    note = _note(c_copy)
    rec = json.loads(note.read_text(encoding="utf-8"))
    rec["step"]["kind"] = "anything_goes"
    note.write_text(json.dumps(rec), encoding="utf-8")
    assert "can't be run" in _refused(c_copy)


def test_without_the_note_business_c_is_refused(c_copy):
    _note(c_copy).unlink()
    assert "different data" in _refused(c_copy)


# ---------------------------------------------------------------- business D

def _d_models(root: Path = D) -> dict[str, MMMResults]:
    return {m: MMMResults.load(root / m) for m in ("hb_plan", "pymc_plan", "meridian_plan_11c")}


def test_business_d_names_meridians_preprocessing_and_leaves_it_out():
    out = compare_models(_d_models())
    assert [m["model"] for m in out["models"]] == ["hb_plan", "pymc_plan"]
    line = next(w for w in out["warnings"] if w.startswith("meridian_plan_11c was fitted on"))
    for fact in ("a preprocessed version of weekly.csv", "Calgary, week of 2025-07-07, 0.05% of revenue",
                 "anomaly indicator columns", "population column", "left out of this comparison"):
        assert fact in line
    assert "caus" not in line                     # the facts only: no claim about the TV difference


def test_a_preprocessing_note_that_doesnt_check_out_counts_for_nothing(tmp_path):
    """A note whose fingerprint isn't the export's never lets a fit through:
    the models are refused as fitted on different data."""
    shutil.copyfile(D / "weekly.csv", tmp_path / "weekly.csv")
    for m in ("hb_plan", "pymc_plan", "meridian_plan_11c"):
        shutil.copytree(D / m, tmp_path / m)
    note = next((tmp_path / "meridian_plan_11c").glob("data_preprocessing_*.json"))
    rec = json.loads(note.read_text(encoding="utf-8"))
    rec["fitted_on"]["sha256"] = "0" * 64
    note.write_text(json.dumps(rec), encoding="utf-8")
    with pytest.raises(UserValueError, match="different data"):
        compare_models(_d_models(tmp_path))


def test_a_preprocessed_fit_alone_with_one_other_leaves_nothing_to_compare():
    ms = {m: MMMResults.load(D / m) for m in ("hb_plan", "meridian_plan_11c")}
    with pytest.raises(UserValueError, match="leaves hb_plan to compare"):
        compare_models(ms)


# ---------------------------------------------------------------- remove_byte_order_mark

UNMARK = {"kind": "remove_byte_order_mark"}
MARK = b"\xef\xbb\xbf"


def _unmark_note(folder: Path, source: bytes) -> dict:
    """source.csv (with its mark), the copy rebuilt from it, and the note; the copy's fingerprint."""
    built = derived_data.rebuild(source, UNMARK)
    (folder / "source.csv").write_bytes(source)
    (folder / "copy.csv").write_bytes(built)
    (folder / "data_derivation_2026-12-14.json").write_text(json.dumps({
        "fitted_on": {"file": "copy.csv", "sha256": derived_data.sha256(built)},
        "derived_from": {"file": "source.csv", "path": "source.csv", "sha256": derived_data.sha256(source)},
        "step": UNMARK}), encoding="utf-8")
    return {"sha256": derived_data.sha256(built)}


@pytest.mark.parametrize("body", [
    b"date,x\n2024-01-01,1\n",
    b"date,x\r\n2024-01-01,1\r\n",                         # CRLF, as Excel writes on Windows
    b"date,x\n2024-01-01,1",                               # no final newline
    "date,r\u00e9gion\n2024-01-01,\u00cele\n".encode("utf-8"),
    b'date,x\n2024-01-01,"a\rb"\n',                        # a lone CR inside a field
    "date,x\n2024-01-01,a\ufeffb\n".encode("utf-8"),       # the same character later in the file
    MARK + b"date,x\n1,2\n",                               # two marks: one comes off, one stays
], ids=["lf", "crlf", "no-final-newline", "non-ascii", "lone-cr", "mark-inside", "two-marks"])
def test_removing_the_mark_takes_off_exactly_one_mark_and_rebuilds_byte_for_byte(tmp_path, body):
    source = MARK + body
    built = derived_data.rebuild(source, UNMARK)
    assert built == body.replace(b"\r\n", b"\n")           # only the mark gone (and CRLF as LF, as fingerprints read)
    assert derived_data.rebuild(source, UNMARK) == built   # the same bytes every time
    d = derived_data.check(tmp_path, _unmark_note(tmp_path, source))
    assert d.problem is None and d.source["sha256"] == derived_data.sha256(source)
    assert d.describe().endswith("without its byte-order mark")


def test_removing_a_mark_that_isnt_there_is_refused_and_the_check_says_so(tmp_path):
    """The step never strips a first character that isn't the mark."""
    with pytest.raises(UserValueError, match="doesn't start with one"):
        derived_data.rebuild(b"date,x\n1,2\n", UNMARK)
    fp = _unmark_note(tmp_path, MARK + b"date,x\n1,2\n")
    (tmp_path / "source.csv").write_bytes(b"date,x\n1,2\n")           # the mark is gone from the source
    rec = json.loads((tmp_path / "data_derivation_2026-12-14.json").read_text(encoding="utf-8"))
    rec["derived_from"]["sha256"] = derived_data.sha256(b"date,x\n1,2\n")
    (tmp_path / "data_derivation_2026-12-14.json").write_text(json.dumps(rec), encoding="utf-8")
    d = derived_data.check(tmp_path, fp)
    assert d.source is None and "can't be run" in d.problem


def test_a_changed_copy_or_source_fails_the_mark_check(tmp_path):
    source = MARK + b"date,x\n1,2\n"
    fp = _unmark_note(tmp_path, source)
    assert "but the export was fitted on" in derived_data.check(tmp_path, {"sha256": "0" * 64}).problem
    (tmp_path / "source.csv").write_bytes(MARK + b"date,x\n1,3\n")
    assert "has changed" in derived_data.check(tmp_path, fp).problem


def test_a_file_that_isnt_utf8_fails_the_check_safely(tmp_path):
    fp = _unmark_note(tmp_path, MARK + b"date,x\n1,2\n")
    bad = MARK + b"date,x\n1,\xff\n"
    (tmp_path / "source.csv").write_bytes(bad)
    rec = json.loads((tmp_path / "data_derivation_2026-12-14.json").read_text(encoding="utf-8"))
    rec["derived_from"]["sha256"] = derived_data.sha256(bad)
    (tmp_path / "data_derivation_2026-12-14.json").write_text(json.dumps(rec), encoding="utf-8")
    assert "can't be run" in derived_data.check(tmp_path, fp).problem


def test_business_cs_population_note_still_checks_out_with_the_second_step_added():
    info = json.loads((C / "meridian_before" / "model_info.json").read_text(encoding="utf-8"))
    d = derived_data.check(C / "meridian_before", info["data_fingerprint"])
    assert d.problem is None and d.step == POPULATION
    assert d.fitted_on["sha256"] == MERIDIAN_WEEKLY_SHA and d.source["sha256"] == WEEKLY_SHA
    assert d.describe() == ("meridian_weekly.csv (a5d950579b22), which is weekly.csv (9646150f64c4) "
                            "plus a constant population column (= 1)")


# ------------------------------------------------ against the no-media forecast

F = ROOT / "data" / "business_f"


@pytest.fixture
def f_copy(tmp_path):
    """Business F's weekly.csv, and its Meridian export, which read
    meridian_weekly.csv: the same file with population = 1."""
    shutil.copyfile(F / "weekly.csv", tmp_path / "weekly.csv")
    shutil.copytree(F / "meridian_fit", tmp_path / "meridian_fit")
    return tmp_path


def _forecast(file: Path, mape: float = 0.077) -> Benchmark:
    """A no-media forecast fitted on ``file``, on the weeks business F holds out."""
    return Benchmark(model_name="arima", engine="", outcome="revenue", currency="USD",
                     holdout_window={"dates": [["2025-10-06", "2025-12-22"]]},
                     primary={"label": "ARIMAX", "exog": ["price"], "fit": {"test": {"mape": mape, "r_squared": 0.4}}},
                     secondary=None, data_fingerprint=data_fingerprint(file))


def _meridian(root: Path) -> MMMResults:
    return MMMResults.load(root / "meridian_fit")


def _notes_file(root: Path) -> Path:
    return next((root / "meridian_fit").glob("data_derivation_*.json"))


def _change_the_note(root: Path, part: str, **values) -> None:
    rec = json.loads(_notes_file(root).read_text(encoding="utf-8"))
    rec[part].update(values)
    _notes_file(root).write_text(json.dumps(rec), encoding="utf-8")


def _lock_the_note(root: Path) -> None:
    """A folder in its place can't be opened as a file, on any system."""
    note = _notes_file(root)
    note.unlink()
    note.mkdir()


def _add_a_week(root: Path) -> None:
    with (root / "weekly.csv").open("ab") as f:
        f.write(b"2025-12-29,on_toronto,1,1,1,1,1,1,0\n")


# What stops a copy from being confirmed, and the reason that is given.
UNCONFIRMED = {
    "another step": (lambda root: _change_the_note(root, "step", value=2),
                     "rebuilding meridian_weekly.csv from weekly.csv gives 30ec86562ab9, not 46830dec86b9"),
    "a step that can't be run": (lambda root: _change_the_note(root, "step", column="price"),
                                 "the recorded step can't be run ("),
    "the weekly file has changed": (_add_a_week, "weekly.csv has changed since the note was written ("),
    "the weekly file is gone": (lambda root: _change_the_note(root, "derived_from", path="../../clients/acme/weekly.csv"),
                                "the source file weekly.csv isn't there to check against"),
    "the note is about a newer copy": (lambda root: _change_the_note(root, "fitted_on", sha256="0" * 64),
                                       "data_derivation_2026-12-23.json describes 000000000000, but the export was "
                                       "fitted on 46830dec86b9"),
    "a note that can't be read": (lambda root: _notes_file(root).write_text("{", encoding="utf-8"),
                                  "data_derivation_2026-12-23.json can't be read ("),
    "a note that can't be opened": (_lock_the_note, "data_derivation_2026-12-23.json can't be read ("),
}


def test_a_copy_that_checks_out_is_set_against_the_forecast(f_copy):
    """init adds a population column for Meridian alone, and the forecast
    reads the original file. Meridian was never compared with it (issue 168)."""
    got = media_adds("meridian", _meridian(f_copy), _forecast(f_copy / "weekly.csv"))
    assert got["comparable"] and got["verdict"] == "better"
    assert got["text"].startswith("meridian predicts held-out weeks 84% more accurately than a forecast")


@pytest.mark.parametrize("what", UNCONFIRMED)
def test_a_copy_that_doesnt_check_out_isnt_set_against_it(f_copy, what):
    """Both may hold the same data, so "fitted on different data" could be
    untrue. The reason is given, on one line and without any folder."""
    forecast, (change, why) = _forecast(f_copy / "weekly.csv"), UNCONFIRMED[what]
    change(f_copy)
    model = _meridian(f_copy)
    assert model.data_derivation.source is None
    got = media_adds("meridian", model, forecast)
    assert got["comparable"] is False
    assert got["text"].startswith("meridian and the benchmark read different files (meridian_weekly.csv 46830dec86b9 vs "
                                  "weekly.csv 3641d40ac955), and the note on meridian's copy can't show that they hold "
                                  f"the same data: {why}")
    assert got["text"].endswith(". So their holdout errors aren't comparable.")
    assert not any(x in got["text"] for x in ("\n", ".)", "acme", f_copy.name))


def _other_file(root: Path) -> Path:
    """The weekly file with one value changed."""
    other = root / "other.csv"
    lines = (root / "weekly.csv").read_bytes().split(b"\n")
    lines[1] = lines[1].replace(b",", b",9", 1)
    other.write_bytes(b"\n".join(lines))
    return other


@pytest.mark.parametrize("checks_out", [True, False])
def test_a_forecast_of_another_file_is_refused(f_copy, checks_out):
    """Other data, whether or not the copy checks out."""
    if not checks_out:
        UNCONFIRMED["another step"][0](f_copy)
    model = _meridian(f_copy)
    assert bool(model.data_derivation.source) is checks_out
    got = media_adds("meridian", model, _forecast(_other_file(f_copy)))
    assert got["comparable"] is False
    said = "were fitted on different data" if checks_out else "read different files"
    assert f"meridian and the benchmark {said} (meridian_weekly.csv 46830dec86b9 vs other.csv " in got["text"]


@pytest.mark.parametrize("checks_out", [True, False])
def test_a_forecast_of_the_copy_itself_is_still_compared(f_copy, checks_out):
    """Both read the very same file, whatever the note says about its source."""
    copy = f_copy / "meridian_weekly.csv"
    copy.write_bytes(derived_data.rebuild((f_copy / "weekly.csv").read_bytes(), POPULATION))
    if not checks_out:
        UNCONFIRMED["another step"][0](f_copy)
    assert media_adds("meridian", _meridian(f_copy), _forecast(copy))["comparable"]


def test_a_meridian_no_better_than_the_forecast_loses_its_healthy_verdict(f_copy):
    """The consequence: it stayed Healthy where another engine is held at
    "Usable with caution"."""
    model = _meridian(f_copy)
    healthy = replace(model, health={**model.health, "divergences": 0, "status": "PASS"})
    assert healthy.model_health()["verdict"] == "Healthy"
    beside = health_with_benchmarks("meridian", healthy, {"arima": _forecast(f_copy / "weekly.csv", mape=0.0126)})
    assert beside["what_media_adds"]["verdict"] == "about the same"
    assert any("its media effects add little to the fit" in w for w in beside["warnings"])
    assert beside["verdict"] == "Usable with caution"


# ------------------------------------------------ the same on the dashboard, which a client may read

# A file's name with any folder before it, the first characters of a hash, or
# the raw error of a note that isn't JSON.
DETAIL = re.compile(r"[\w./-]+\.(?:csv|json)\b|\b[0-9a-f]{12}\b|Expecting property name[^:]*")


def _site(root: Path, listed: dict[str, str], forecast_of: Path) -> tuple[Path, set[str]]:
    """The dashboard of the exports in ``listed`` beside a forecast of
    ``forecast_of``, and every detail that the tools give of their files:
    names, folders, hashes and raw errors."""
    shutil.copytree(ROOT / "data" / "arima_sample", root / "arima")
    info = json.loads((root / "arima" / "model_info.json").read_text(encoding="utf-8"))
    info["data_fingerprint"] = data_fingerprint(forecast_of)
    (root / "arima" / "model_info.json").write_text(json.dumps(info), encoding="utf-8")
    source = root / "models.json"
    source.write_text(json.dumps({**listed, "arima": "arima"}), encoding="utf-8")
    models = ModelSet.from_env({"MMM_MODELS": str(source)})
    told = [models.model_health(m)["what_media_adds"]["text"] for m in models.names]
    if not data_files(models.models):
        told += compare_models(models.models)["warnings"]
    return dashboard.build(str(source), root / "site"), set(DETAIL.findall(" ".join(told)))


def _nothing_of(details: set[str], page: Path) -> None:
    """The whole file, not only what shows: anyone can open a page's source."""
    html = page.read_text(encoding="utf-8")
    assert not [d for d in {*details, page.parents[1].name} if d in html]


def _as_read(key: str, **values) -> str:
    """A text of the page as its reader returns it, with plain spaces."""
    return " ".join(i18n.t(key, **values).split())


@pytest.mark.parametrize("what, detail", [
    (None, "46830dec86b9"),
    ("another step", "30ec86562ab9"),
    ("the weekly file is gone", "../../clients/acme/weekly.csv"),
    ("a note that can't be read", "Expecting property name enclosed in double quotes"),
])
def test_before_you_compare_has_the_reports_words_for_a_copy(node, f_copy, what, detail):
    """Two fits of the same copy are compared, whether or not the copy checks
    out. The tab says it as the report's cross-check slide does, and the file
    has none of what the tools say (issue 168)."""
    if what:
        UNCONFIRMED[what][0](f_copy)
    page, details = _site(f_copy, {"first": "meridian_fit", "second": "meridian_fit"}, f_copy / "weekly.csv")
    assert {detail, "meridian_weekly.csv"} <= details
    _nothing_of(details, page)
    for lang in i18n.LANGUAGES:
        shown = read_page(node, page, f"?lang={lang}")["tabs"]["compare"]["visible"]
        with i18n.use(lang):
            for name in ("First", "Second"):
                assert _as_read("diverge.data_unconfirmed" if what else "diverge.data_rebuilt", model=name) in shown


def test_before_you_compare_says_why_a_model_on_prepared_data_is_missing(node, c_copy):
    """compare_models leaves it out of every row. The note gives the changes
    in the analyst's own words, as the report does, and says that the model
    wasn't compared (issue 168). The tab still draws the others."""
    folder = c_copy / "meridian_before"
    own = json.loads((folder / "model_info.json").read_text(encoding="utf-8"))["data_fingerprint"]
    (folder / "data_preprocessing_2026-12-30.json").write_text(json.dumps({
        "fitted_on": own, "derived_from": {"path": "../weekly.csv", "file": "weekly.csv", "sha256": WEEKLY_SHA},
        "changes": ["one week in Toronto left out", "awareness dropped"]}), encoding="utf-8")
    page, details = _site(c_copy, {m: f"{m}_before" for m in ("meridian", "pymc", "robyn")}, c_copy / "weekly.csv")
    assert {"weekly.csv", "meridian_weekly.csv"} <= details
    _nothing_of(details, page)
    for lang, changes in (("en", "one week in Toronto left out; awareness dropped"),
                          ("fr", "(en anglais) one week in Toronto left out ; awareness dropped")):
        shown = read_page(node, page, f"?lang={lang}")["tabs"]["compare"]["visible"]
        with i18n.use(lang):
            assert (_as_read("diverge.data_changed", model="Meridian", changes=changes) + " "
                    + _as_read("reason.other_data")) in shown
            assert _as_read("page.compare.model_roi", model="Robyn") in shown
            assert not any(_as_read("page.compare.model_roi", model="Meridian") in text for text in shown)


def _row(root: Path, forecast: Benchmark) -> dict:
    """Meridian's row on the dashboard's Other evidence tab."""
    page = dashboard.build_payload(ModelSet({"meridian": _meridian(root)}, {"arima": forecast}))
    return page["evidence"]["benchmarks"][0]["models"]["meridian"]


def test_the_dashboard_gives_the_refusal_in_plain_words(node, f_copy):
    """One copy checks out, but the forecast read another file; the other
    copy's note can't be read. The Other evidence tab has one sentence for
    both. This page compares no models, since their files differ too."""
    shutil.copytree(f_copy / "meridian_fit", f_copy / "unread")
    next((f_copy / "unread").glob("data_derivation_*.json")).write_text("{", encoding="utf-8")
    page, details = _site(f_copy, {"checked": "meridian_fit", "unread": "unread"}, _other_file(f_copy))
    assert {"other.csv", "46830dec86b9", "data_derivation_2026-12-23.json"} < details
    _nothing_of(details, page)
    for lang in i18n.LANGUAGES:
        tabs = read_page(node, page, f"?lang={lang}")["tabs"]
        assert "compare" not in tabs
        with i18n.use(lang):
            for name in ("Checked", "Unread"):
                assert _as_read("dash.bench_other_files", model=name) in tabs["evidence"]["visible"]


def test_a_regions_part_of_the_page_has_none_of_it_either(f_copy):
    """It holds the model's health a second time."""
    models = ModelSet({"hb": MMMResults.load(F / "hb_fit")}, {"arima": _forecast(_other_file(f_copy))})
    details = set(DETAIL.findall(models.model_health("hb")["what_media_adds"]["text"]))
    region = json.dumps(dashboard.geo_payload(models, min(models.get("hb").geos), {"models": {}, "channels": {}}))
    assert "other.csv" in details and not [d for d in details if d in region]


def test_the_dashboard_keeps_every_other_reading_of_the_forecast(f_copy):
    """Only a refusal about the data has a sentence of its own there. A
    forecast that doesn't say which file it read isn't one."""
    forecast, copy = _forecast(f_copy / "weekly.csv"), f_copy / "meridian_weekly.csv"
    copy.write_bytes(derived_data.rebuild((f_copy / "weekly.csv").read_bytes(), POPULATION))
    for same in (forecast, _forecast(copy), replace(forecast, data_fingerprint=None)):
        assert _row(f_copy, same)["text"].startswith("Meridian predicts held-out weeks 84% more accurately than")
    later = replace(forecast, holdout_window={"dates": [["2026-01-05", "2026-03-23"]]})
    assert _row(f_copy, later)["text"].startswith("Meridian held out different weeks from the benchmark (")
