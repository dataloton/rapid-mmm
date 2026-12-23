"""Keyed fingerprints of the data a model was fitted on (0.12.2).

Every fit writes data_profile.json beside its export: a fingerprint per week
and channel for spend, per week for the outcome, and one for every other
column, keyed with a secret that stays in the user folder. No engine is
needed: the four fit commands run with their fits stubbed.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import re
import sys
from pathlib import Path

import pytest

from rapid_mmm import data_changes as dc
from rapid_mmm import export_common
from rapid_mmm.errors import UserFacingError, user_data_dir

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "business_f"
CSV = (F / "weekly.csv").read_bytes()
SPEND = {"tv_spend": "tv", "olv_spend": "olv", "search_spend": "search", "social_spend": "social"}
CONFIG = {"csv_path": str(F / "weekly.csv"), "date_column": "date", "target_column": "revenue",
          "geo_column": "geo", "channel_columns": SPEND, "control_columns": ["price", "holiday"]}
MERIDIAN = {"csv_path": str(F / "weekly.csv"), "media_to_channel": SPEND, "media_spend_to_channel": SPEND,
            "coord_to_columns": {"time": "date", "geo": "geo", "kpi": "revenue", "controls": ["price", "holiday"],
                                 "media": list(SPEND), "media_spend": list(SPEND)}}
ONE, TWO = bytes(range(32)), bytes(range(1, 33))
HASH = re.compile(r"[0-9a-f]{32}")


def _rows(raw: bytes = CSV) -> list[dict]:
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


def _csv(rows: list[dict], end: str = "\n") -> bytes:
    f = io.StringIO()
    w = csv.DictWriter(f, list(rows[0]), lineterminator=end)
    w.writeheader()
    w.writerows(rows)
    return f.getvalue().encode("utf-8")


def _profile(raw: bytes = CSV, config: dict = CONFIG, secret: bytes = ONE) -> dict:
    return dc.profile(raw, config, secret, "weekly.csv")


def _changed(a: dict, b: dict) -> set[tuple]:
    """Each fingerprint that differs: (channel, week), ("outcome", week) or ("other",)."""
    out = {(ch, w) for ch in a["spend"] for w in a["spend"][ch] if a["spend"][ch][w] != b["spend"][ch].get(w)}
    out |= {("outcome", w) for w in a["outcome"] if a["outcome"][w] != b["outcome"].get(w)}
    return out | ({("other",)} if a["other_columns"] != b["other_columns"] else set())


def _edit(week: str, geo: str, column: str, value: str) -> bytes:
    rows = _rows()
    [row] = [r for r in rows if (r["date"], r["geo"]) == (week, geo)]
    assert row[column] != value
    row[column] = value
    return _csv(rows)


def _hashes(p: dict) -> list[str]:
    return [*(h for by in p["spend"].values() for h in by.values()), *p["outcome"].values(), p["other_columns"]]


# ------------------------------------------------------------- the profile

def test_one_fingerprint_per_week_and_channel_per_week_of_sales_and_one_for_the_rest():
    p, rows = _profile(), _rows()
    weeks, geos = sorted({r["date"] for r in rows}), sorted({r["geo"] for r in rows})
    assert p["weeks"] == weeks and p["regions"] == geos and p["channels"] == ["olv", "search", "social", "tv"]
    assert {ch: list(by) for ch, by in p["spend"].items()} == {ch: weeks for ch in p["channels"]}
    assert list(p["outcome"]) == weeks
    assert p["columns"] == {"date": "date", "region": "geo", "outcome": "revenue",
                            "spend": {"olv": ["olv_spend"], "search": ["search_spend"],
                                      "social": ["social_spend"], "tv": ["tv_spend"]},
                            "other": ["holiday", "price"]}
    hashes = _hashes(p)
    assert len(hashes) == len(weeks) * 5 + 1 and all(HASH.fullmatch(h) for h in hashes)
    assert p["data_fingerprint"] == export_common.data_fingerprint(F / "weekly.csv")   # ties it to the export


def test_the_exact_format_is_fixed():
    """A later version must work out the same fingerprints from new data, so
    the hashed text can't change without a new version number. Built here
    by hand, with none of the module's code."""
    raw = b"date,geo,revenue,tv_spend,note\n2024-01-01,b,10,0.00,x\n2024-01-01,a,,2.50,\n"
    config = {"csv_path": "w.csv", "target_column": "revenue", "geo_column": "geo",
              "channel_columns": {"tv_spend": "tv"}}
    got = dc.profile(raw, config, ONE, "w.csv")

    def mac(text: str) -> str:
        return hmac.new(ONE, text.encode("utf-8"), hashlib.sha256).hexdigest()
    assert got["version"] == 1 and got["secret_label"] == mac('["label"]')[:16]
    assert got["spend"] == {"tv": {"2024-01-01": mac(
        '["spend","tv","2024-01-01",[["a",[["number","2.5"]]],["b",[["number","0.0"]]]]]')[:32]}}
    assert got["outcome"] == {"2024-01-01": mac(
        '["outcome","2024-01-01",[["a",[["empty"]]],["b",[["number","10.0"]]]]]')[:32]}
    assert got["other_columns"] == mac(
        '["other",["note"],[["2024-01-01","a",[["empty"]]],["2024-01-01","b",[["text","x"]]]]]')[:32]


def test_the_profile_holds_no_figure():
    """Names, weeks and hashes only. Every number in the file, and every
    national weekly total, is searched for as text too."""
    p, rows = _profile(), _rows()
    known = {*p["weeks"], *p["regions"], *p["channels"], "date", "geo", "revenue", *SPEND, "price", "holiday"}
    fixed = {"version", "method", "secret_label", "data_fingerprint"}

    def leaves(x):
        if isinstance(x, dict):
            return [v for k, x2 in x.items() if k not in fixed for v in leaves(x2)]
        return [v for x2 in x for v in leaves(x2)] if isinstance(x, list) else [x]
    odd = [v for v in leaves(p) if not (isinstance(v, str) and (v in known or HASH.fullmatch(v)))]
    assert odd == []
    text = json.dumps(p)
    figures = {r[c] for r in rows for c in ("revenue", *SPEND, "price")}
    for c in ("revenue", *SPEND):
        for w in p["weeks"]:
            total = sum(float(r[c]) for r in rows if r["date"] == w)
            figures |= {f"{total:.2f}", repr(total)} - {"0.0"}
    assert len(figures) > 5000 and not [v for v in figures if "." in v and v in text]


def test_the_same_secret_gives_the_same_profile_and_another_changes_every_fingerprint():
    a, again, b = _profile(), _profile(), _profile(secret=TWO)
    assert a == again
    assert all(x != y for x, y in zip(_hashes(a), _hashes(b), strict=True))
    assert a["secret_label"] != b["secret_label"]
    assert {k: a[k] for k in ("weeks", "regions", "channels", "columns", "data_fingerprint")} == \
        {k: b[k] for k in ("weeks", "regions", "channels", "columns", "data_fingerprint")}


def test_guessing_the_true_figures_without_the_secret_matches_nothing():
    """One national region: the easiest file to guess. The guesser has the
    whole profile, this code and the right figures, but not the secret."""
    national = _csv([{k: v for k, v in r.items() if k != "geo"} for r in _rows() if r["geo"] == "on_toronto"])
    config = {k: v for k, v in CONFIG.items() if k != "geo_column"}
    real = _profile(national, config)
    assert real["regions"] == [] and real["columns"]["region"] is None
    found = set(_hashes(real))
    for guess in (b"", bytes(32), real["secret_label"].encode(), real["data_fingerprint"]["sha256"].encode()):
        assert not found & set(_hashes(_profile(national, config, guess)))
    plain = {hashlib.sha256(t.encode()).hexdigest()[:32] for r in _rows(national)
             for c in ("revenue", *SPEND) for t in (r[c], repr(float(r[c])))}
    assert not found & plain


def test_weeks_with_the_same_figure_have_different_fingerprints():
    """Else anyone could pick out the weeks a channel was off."""
    rows = _rows()                                              # F's channels are never off: two are here
    off = sorted({r["date"] for r in rows})[10:30]
    for r in rows:
        if r["date"] in off:
            r["tv_spend"] = r["olv_spend"] = "0.00"
    p = _profile(_csv(rows))
    assert len({p["spend"]["tv"][w] for w in off}) == len(off) == 20
    assert len(set(_hashes(p))) == len(_hashes(p))              # nor do two channels off in one week match


def test_only_the_numbers_count_not_how_the_file_is_written():
    rows = _rows()
    for r in rows:
        for c in ("revenue", *SPEND, "price"):
            r[c] = repr(float(r[c])) if float(r[c]) else "0"
    again = b"\xef\xbb\xbf" + _csv(rows[::-1], end="\r\n")
    a, b = _profile(), _profile(again)
    assert _changed(a, b) == set()
    assert a["data_fingerprint"] != b["data_fingerprint"]       # the file did change


def test_a_change_shows_only_where_it_is():
    a, w, t, o = _profile(), "2024-09-02", "on_toronto", "on_ottawa"
    [spend] = [r["search_spend"] for r in _rows() if (r["date"], r["geo"]) == (w, t)]
    assert _changed(a, _profile(_edit(w, t, "search_spend", "1.00"))) == {("search", w)}
    assert _changed(a, _profile(_edit(w, t, "revenue", "1.00"))) == {("outcome", w)}
    assert _changed(a, _profile(_edit(w, t, "price", "9.99"))) == {("other",)}
    # An empty cell isn't a zero.
    empty, zero = _profile(_edit(w, t, "search_spend", "")), _profile(_edit(w, t, "search_spend", "0"))
    assert _changed(a, empty) == _changed(empty, zero) == {("search", w)}
    # Moved between two regions: the national total is the same.
    rows = _rows()
    for r in rows:
        if r["date"] == w and r["geo"] in (t, o):
            r["search_spend"] = f"{float(r['search_spend']) + (1000 if r['geo'] == o else -1000):.2f}"
    assert float(spend) > 1000 and _changed(a, _profile(_csv(rows))) == {("search", w)}


def test_a_channel_with_two_columns_sees_a_move_between_them():
    config = {**CONFIG, "channel_columns": {**SPEND, "olv_spend": "tv"}}
    rows = _rows()
    row = next(r for r in rows if float(r["tv_spend"]) > 100)
    before = _profile(_csv(rows), config)
    row["tv_spend"], row["olv_spend"] = (f"{float(row['tv_spend']) - 100:.2f}",
                                         f"{float(row['olv_spend']) + 100:.2f}")
    assert before["columns"]["spend"]["tv"] == ["olv_spend", "tv_spend"]
    assert _changed(before, _profile(_csv(rows), config)) == {("tv", row["date"])}


def test_meridians_config_gives_the_same_profile_and_reach_channels_count_as_spend():
    assert _profile(config=MERIDIAN) == _profile()
    rf = {**MERIDIAN, "media_spend_to_channel": {k: v for k, v in SPEND.items() if v != "olv"},
          "rf_spend_to_channel": {"olv_spend": "olv"}}
    assert _profile(config=rf) == _profile()


def test_a_meridian_config_that_leaves_geo_out_still_has_regions():
    """Meridian reads a column named geo by default, and a file without one
    as national."""
    coords = {k: v for k, v in MERIDIAN["coord_to_columns"].items() if k != "geo"}
    assert _profile(config=MERIDIAN | {"coord_to_columns": coords}) == _profile()
    national = _csv([{k: v for k, v in r.items() if k != "geo"} for r in _rows() if r["geo"] == "on_toronto"])
    for config in (MERIDIAN, MERIDIAN | {"coord_to_columns": coords}):
        p = _profile(national, config)
        assert p["regions"] == [] and p["columns"]["region"] is None


def test_hbs_creative_columns_count_as_their_channels_spend():
    folder = ROOT / "data" / "hb"
    config = json.loads((folder / "hb_config.json").read_text(encoding="utf-8"))
    p = _profile((folder / "weekly.csv").read_bytes(), config)
    assert p["channels"] == ["search", "social", "tv"]
    assert p["columns"]["spend"]["tv"] == ["tv_brand_15s_spend", "tv_brand_30s_spend", "tv_promo_30s_spend"]
    assert not [c for c in p["columns"]["other"] if c.endswith("_spend")]
    del config["channel_columns"]                               # creatives alone are a valid hb config
    p = _profile((folder / "weekly.csv").read_bytes(), config)
    assert p["channels"] == ["social", "tv"] and p["columns"]["other"][-1] == "search_spend"


def test_dates_written_in_words_keep_their_weeks_apart():
    """The first ten characters are the week only when they are a date."""
    rows = [{"date": d, "revenue": "1", "tv_spend": "2"} for d in ("December 22, 2025", "December 29, 2025")]
    config = {"target_column": "revenue", "channel_columns": {"tv_spend": "tv"}}
    assert _profile(_csv(rows), config)["weeks"] == ["December 22, 2025", "December 29, 2025"]
    rows[0]["date"], rows[1]["date"] = "2025-12-22 00:00:00", "2025-12-29T00:00:00"
    assert _profile(_csv(rows), config)["weeks"] == ["2025-12-22", "2025-12-29"]


# -------------------------------------------------------------- the secret

def test_the_secret_is_made_once_in_the_user_folder():
    path = dc.secret_path()
    assert path.parent == user_data_dir() and not path.exists()
    secret = dc.user_secret()
    assert len(secret) == 32 and path.is_file() and [p.name for p in path.parent.iterdir()] == [path.name]
    kept = path.read_bytes()
    assert dc.user_secret() == secret and path.read_bytes() == kept
    if os.name != "nt":
        assert path.stat().st_mode & 0o077 == 0                 # only the user can read it
    path.unlink()
    assert dc.user_secret() != secret


def test_a_secret_copied_by_hand_still_reads():
    """An editor may add a byte-order mark or a Windows line ending."""
    dc.secret_path().write_bytes(b"\xef\xbb\xbf" + ONE.hex().upper().encode() + b"\r\n")
    assert dc.user_secret() == ONE


@pytest.mark.parametrize("contents", [b"", b"not a secret", ONE.hex()[:-2].encode(), b"\xff\xfe\x00"])
def test_a_secret_file_that_cant_be_used_is_never_replaced_or_shown(contents):
    path = dc.secret_path()
    path.write_bytes(contents)
    with pytest.raises(UserFacingError) as caught:
        dc.user_secret()
    assert path.read_bytes() == contents and str(path) in str(caught.value)
    shown = contents.decode("latin-1").strip()
    assert not shown or shown not in str(caught.value)


def test_two_programs_starting_together_share_one_secret(monkeypatch):
    """The other program's file appears between looking and writing."""
    path, real = dc.secret_path(), os.open

    def other_first(p, flags, *a, **k):
        if Path(p) == path and flags & os.O_CREAT and not path.exists():
            path.write_text(TWO.hex() + "\n", encoding="utf-8")
        return real(p, flags, *a, **k)
    monkeypatch.setattr(os, "open", other_first)
    assert dc.user_secret() == TWO


def test_a_secret_that_cant_be_written_whole_leaves_no_file(monkeypatch):
    class Full:
        """A file on a full disk: part of the text goes in, then it fails."""
        def __init__(self, *a, **k):
            self.f = open(*a, **k)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.f.close()

        def write(self, data):
            self.f.write(data[:10])
            raise OSError(28, "No space left on device")
    monkeypatch.setattr(dc, "open", Full, raising=False)
    with pytest.raises(OSError, match="No space"):
        dc.user_secret()
    assert not dc.secret_path().exists()                        # half a secret would never be replaced


# ------------------------------------------------------------ the commands

def _run_fit(engine: str, tmp_path: Path, monkeypatch, during=lambda data: None) -> Path:
    """The engine's fit command, its fit and its export stubbed; the export
    folder. ``during(data file)`` runs in place of the sampling. hb takes the
    export's data fingerprint at the end of its fit and the others after the
    export, all of them after the sampling."""
    from importlib import import_module

    from rapid_mmm import checkout, priors
    mod = import_module(f"rapid_mmm.{engine}_export")
    out, conf = tmp_path / "out", tmp_path / "configs"
    out.mkdir(exist_ok=True)
    conf.mkdir(exist_ok=True)
    data = tmp_path / "weekly.csv"
    data.write_bytes(CSV)
    model_file = out / f"{engine}_model.bin"
    monkeypatch.setenv("MMM_RUNS", "off")
    monkeypatch.setattr(checkout, "require_checkout", lambda *a: None)
    monkeypatch.setattr(mod, "pull_for_fit", lambda engine, config, *a: (config, {"notes": []}))
    monkeypatch.setattr(mod, "record_run", lambda *a, **k: None)
    monkeypatch.setattr(priors, "record_trial", lambda *a, **k: None)

    def export(*a, **k):
        info = {"engine": engine}
        if engine == "hb":                                      # hb's own export carries its fingerprint
            info["data_fingerprint"] = export_common.data_fingerprint(data)
        export_common.write_export({"model_info": info, "channel_summary": [], "response_curves": []}, out)
    if engine == "robyn":
        monkeypatch.setattr(mod, "fit", lambda config, d, *a: (during(data), Path(d).mkdir(),
                                                               ({}, {}, {"channel_names": []}))[2])
        monkeypatch.setattr(mod, "_write", export)
        monkeypatch.setattr(mod, "robyn_carryover", lambda *a: {})
        monkeypatch.setattr(mod, "stamp_carryover", lambda *a: None)
    else:
        monkeypatch.setattr(mod, "fit", (lambda config, d, *a: (during(data), Path(d).mkdir())) if engine == "hb"
                            else (lambda config: during(data)))
        monkeypatch.setattr(mod, "_export", export)
    if engine == "pymc":
        monkeypatch.setattr(mod, "write_prior_check", lambda *a: None)
    if engine in ("pymc", "meridian"):
        monkeypatch.setattr(mod, "stamp", lambda *a: None)
        monkeypatch.setattr(mod, "save_model", lambda mmm, o: (model_file.write_bytes(b"x"), model_file)[1])
    elif engine == "robyn":
        monkeypatch.setattr(mod, "stamp", lambda *a: None)
    # hb reads a relative csv_path from the config's folder, the others from the working folder.
    config = MERIDIAN if engine == "meridian" else CONFIG
    config = config | {"csv_path": "../weekly.csv" if engine == "hb" else str(data)}
    (conf / "fit.json").write_text(json.dumps(config), encoding="utf-8")
    mod.main_fit(["--config", str(conf / "fit.json"), "--out", str(out)])
    return out


ENGINES = ("hb", "pymc", "meridian", "robyn")


@pytest.mark.parametrize("engine", ENGINES)
def test_every_fit_command_writes_the_profile_and_never_the_secret(tmp_path, monkeypatch, capsys, engine):
    out = _run_fit(engine, tmp_path, monkeypatch)
    got = json.loads((out / "data_profile.json").read_text(encoding="utf-8"))
    info = json.loads((out / "model_info.json").read_text(encoding="utf-8"))
    secret = dc.user_secret()
    assert got.pop("fit_identity") == info["fit_identity"]
    assert got == _profile(secret=secret)
    printed = capsys.readouterr()
    for name, text in [("the output", (printed.out + printed.err).encode()),
                       *((p.name, p.read_bytes()) for p in tmp_path.rglob("*") if p.is_file())]:
        assert secret not in text and secret.hex().encode() not in text.lower(), name


@pytest.mark.parametrize("engine", ENGINES)
def test_a_fit_finishes_without_a_profile_when_the_secret_cant_be_read(tmp_path, monkeypatch, capsys, engine):
    path = dc.secret_path()
    path.write_text("zq-7f3a\n", encoding="utf-8")
    out = _run_fit(engine, tmp_path, monkeypatch)
    said = capsys.readouterr().out
    assert "data_profile.json not written" in said and str(path) in said and "zq-7f3a" not in said
    assert not (out / "data_profile.json").exists() and path.read_text(encoding="utf-8") == "zq-7f3a\n"
    assert "fit_identity" in json.loads((out / "model_info.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("engine", ENGINES)
def test_no_profile_when_the_data_changes_while_the_model_is_fitting(tmp_path, monkeypatch, capsys, engine):
    """The export's own fingerprint is taken after the sampling, so it
    describes the new file; the model saw the old one."""
    out = _run_fit(engine, tmp_path, monkeypatch,
                   lambda data: data.write_bytes(_edit("2024-09-02", "on_toronto", "tv_spend", "1.00")))
    assert "changed while the model was being fitted" in capsys.readouterr().out
    assert not (out / "data_profile.json").exists()


@pytest.mark.parametrize("break_it", ["no file", "no column", "not UTF-8", "a bug", "an odd console"])
def test_nothing_about_the_profile_can_stop_a_finished_fit(tmp_path, monkeypatch, capsys, break_it):
    data = tmp_path / "weekly.csv"
    data.write_bytes(CSV + (b"\xe9" if break_it == "not UTF-8" else b""))
    (tmp_path / "model_info.json").write_text(json.dumps(
        {"data_fingerprint": export_common.data_fingerprint(data)}), encoding="utf-8")
    config = CONFIG | {"csv_path": str(data)}
    if break_it == "no file":
        data.unlink()
    elif break_it == "no column":
        config["target_column"] = "sales"
    elif break_it == "a bug":
        monkeypatch.setattr(dc, "profile", lambda *a: 1 / 0)
    elif break_it == "an odd console":                          # a piped cp1252 console can't print this name
        config["target_column"] = "売上"
        monkeypatch.setattr("sys.stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))
    (tmp_path / "data_profile.json").write_text("an earlier one", encoding="utf-8")
    assert dc.write_profile(tmp_path, config, dc.read_data(config)) is None
    if break_it == "an odd console":
        sys.stdout.flush()
        said = sys.stdout.buffer.getvalue().decode("cp1252")
    else:
        said = capsys.readouterr().out
    assert "data_profile.json not written" in said
    assert not (tmp_path / "data_profile.json").exists()


def test_a_reexport_keeps_the_profile_of_the_same_fit_only(tmp_path, monkeypatch):
    """Through Robyn's re-export, which needs no R. Another fit's profile
    must not survive; the same fit's can't be made again without its data."""
    from test_stale_exports import IDENT, _export, _model
    monkeypatch.setenv("MMM_RUNS", "off")
    model, out = _model(tmp_path), tmp_path / "models" / "robyn"
    _export(model, out)
    at = out / "data_profile.json"
    assert not at.exists()
    mine = json.dumps({"version": 1, "fit_identity": IDENT})
    for text, kept in ((mine, True), (json.dumps({"version": 1, "fit_identity": {**IDENT, "config_sha256": "b" * 64}}), False),
                       (json.dumps({"version": 1}), False), ("{damaged", False)):
        at.write_text(text, encoding="utf-8")
        _export(model, out)
        assert at.exists() is kept, text
        assert not kept or at.read_text(encoding="utf-8") == text


def test_a_failed_reexport_leaves_the_profile_as_it_was(tmp_path, monkeypatch):
    from rapid_mmm import robyn_export as rx
    from test_stale_exports import _export, _model
    monkeypatch.setenv("MMM_RUNS", "off")
    model, out = _model(tmp_path), tmp_path / "models" / "robyn"
    _export(model, out)
    (out / "data_profile.json").write_text('{"another": "fit"}', encoding="utf-8")

    def broken(*a, **k):
        raise RuntimeError("stopped")
    monkeypatch.setattr(rx, "stamp_carryover", broken)
    with pytest.raises(RuntimeError):
        _export(model, out)
    assert (out / "data_profile.json").read_text(encoding="utf-8") == '{"another": "fit"}'


def test_every_engines_reexport_hands_the_kept_profile_on():
    """Three re-exports need their engine, so this reads the commands' source.
    The profile is read before the export clears it."""
    for engine in ENGINES:
        src = (ROOT / "src" / "rapid_mmm" / f"{engine}_export.py").read_text(encoding="utf-8")
        exp = src[src.index("def main_export("):].split("\ndef ")[0]
        read, write = exp.find("same_fit_file(args.out, args.model, PROFILE)"), exp.find("with restored_on_failure(")
        assert 0 < read < write < exp.find("profile=profile"), engine
