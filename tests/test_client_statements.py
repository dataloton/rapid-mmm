"""Seven statements a client would see, found wrong on three new businesses
(0.12.4): a renamed date column that stopped the report, a channel drawn
twice, budgets blamed for moving too little, an average return and a next
dollar on two measures, a plan that moved $0, labels under bubbles, and a yes
resting on channels graded D. And the curve-shape check, which called returns
reliable without looking at them."""

from __future__ import annotations

import copy
import json
import re
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

pytest.importorskip("pandas")
pytest.importorskip("reportlab")

from rapid_mmm import dashboard, grade_limits, grades, i18n  # noqa: E402
from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.export_common import data_fingerprint  # noqa: E402
from rapid_mmm.known_text import known  # noqa: E402
from rapid_mmm.models import ModelSet  # noqa: E402
from rapid_mmm.report import appendix, business, draw, fmt  # noqa: E402
from rapid_mmm.report import data as rdata  # noqa: E402
from rapid_mmm.report.layout import text_width  # noqa: E402
from rapid_mmm.report.model import texts  # noqa: E402
from rapid_mmm.results import MMMResults, at_median, quantile, shape_texts  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RUNS = {"d": DATA / "business_d" / "report.json", "e": DATA / "business_e" / "report.json",
        "f": DATA / "business_f" / "report_2026-12-23.json"}
F = DATA / "business_f"


@pytest.fixture(scope="module")
def loaded():
    kept = {}

    def get(name):
        if name not in kept:
            kept[name] = rdata.load(RUNS[name])
        return kept[name]
    return get


def regraded(inp, letters=None, margin=None):
    """The run with some headline grades, or its margin, replaced."""
    out = copy.copy(inp)
    out.grades = copy.deepcopy(inp.grades)
    for c, g in (letters or {}).items():
        out.grades["headline"][c]["roi_grade"] = g
    out.run = {**inp.run, **({"margin": margin} if margin else {})}
    return out


# ---------- 1. the date column's own name ----------

@pytest.fixture
def renamed(tmp_path):
    """Business F's Robyn fit on a weekly file whose date column is "week"."""
    shutil.copytree(F / "robyn_fit", tmp_path / "robyn_fit", ignore=shutil.ignore_patterns("robyn_model"))
    text = (F / "weekly.csv").read_text(encoding="utf-8")
    assert text.startswith("date,")
    (tmp_path / "weekly.csv").write_text("week," + text[5:], encoding="utf-8", newline="\n")
    info = tmp_path / "robyn_fit" / "model_info.json"
    told = {**json.loads(info.read_text(encoding="utf-8")), "data_fingerprint": data_fingerprint(tmp_path / "weekly.csv")}
    info.write_text(json.dumps(told), encoding="utf-8")

    def run(config: dict, **more) -> Path:
        (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
        file = {**json.loads(RUNS["f"].read_text(encoding="utf-8")), "config": "config.json",
                "models": {"robyn_fit": {"export": "robyn_fit", "engine": "robyn"}}, **more}
        del file["grades"]
        (tmp_path / "report.json").write_text(json.dumps(file), encoding="utf-8")
        return tmp_path / "report.json"
    return run


def config(engine: str, date: str | None) -> dict:
    c = json.loads((F / "configs" / f"{engine}.json").read_text(encoding="utf-8"))
    if engine == "meridian":
        return {**c, "coord_to_columns": {**c["coord_to_columns"], "time": date}}
    c.pop("date_column", None)
    return {**c, "date_column": date} if date else c


@pytest.mark.parametrize("engine, date, more", [
    ("pymc", "week", {}), ("meridian", "week", {}), ("pymc", "week", {"date_column": "date"}),
    ("pymc", None, {"date_column": "week"})])
def test_the_report_reads_the_date_column_the_config_names(renamed, engine, date, more):
    inp = rdata.load(renamed(config(engine, date), **more))
    assert str(inp.weekly["week"].dtype).startswith("datetime") and "date" not in inp.weekly
    slides, _ = business.build(inp)
    assert len(slides) > 20


def test_a_date_column_the_file_lacks_is_named_in_a_message(renamed):
    with pytest.raises(UserValueError) as e:
        rdata.load(renamed(config("pymc", "day")))
    assert "day" in str(e.value) and "parse_dates" not in str(e.value)


# ---------- 2. slide 12 ----------

@pytest.mark.parametrize("name", list(RUNS))
def test_slide_12_draws_each_channel_once(loaded, name):
    f = business.Facts(loaded(name))
    for big in f.channels:                      # the largest budget may also be the strongest channel
        f.spend = {**f.spend, big: 10 * max(f.spend.values())}
        shown = [p["channel"] for p in business.curves(f).data["panels"]]
        assert len(set(shown)) == len(shown) == min(3, len(f.channels)), (name, big, shown)


# ---------- 3. what the data did to the estimate ----------

BARELY = "The data barely narrowed the models' estimates; planned spend variation or a test can."


@pytest.fixture(scope="module")
def e_dives(loaded):
    """Business E's facts and its channels' pages, in the channels' order."""
    f = business.Facts(loaded("e"))
    return f, [s for s in appendix.deep_dives(f) if s.kind == "deepdive"]


def test_the_summary_the_data_line_and_the_data_page_agree(e_dives):
    """Business E's CRM varies on its own (data part A) and is graded D
    because its estimate barely moved from the prior."""
    f, dives = e_dives
    cs, _, why = business._finding_unreadable(f)
    assert why == BARELY and "crm" in cs
    assert {c for c in f.every if f.narrowing(c) == "barely"} == set(cs)
    lines = {c: dict(s.data["strip"])["DATA"] for c, s in zip(f.every, dives, strict=True)}
    assert lines["crm"] == "Its spend varies on its own, but the data barely narrowed the models' estimate."
    assert lines["search"].startswith("Moves with ") and lines["search"].endswith(
        " The data barely narrowed the models' estimate.")
    assert "barely" not in lines["tv"]
    page = appendix.data_checks(f)
    assert "CRM varied on its own, but the data barely narrowed its estimate" in page.headline
    assert "How far the data narrowed an estimate is measured after the fit." in " ".join(page.footnotes)


def test_the_data_page_adds_its_note_only_with_that_part(loaded):
    f = business.Facts(loaded("d"))             # display is listed for too little variation
    assert f.narrowing("display") == "barely"
    page = appendix.data_checks(f)
    assert "barely" not in page.headline and "after the fit" not in " ".join(page.footnotes)


def held_by(inp, channel: str, data_part: str, prior: str | None, level: str = "D"):
    """The run with the channel at D, set by an identifiability with these parts."""
    out = regraded(inp, {channel: "D"})
    head = out.grades["headline"][channel]
    head["set_by"] = {m: ["identifiability"] for m in head["models"]}
    for m in head["models"]:
        idv = out.grades["models"][m]["channels"][channel]["components"]["identifiability"]
        idv["level"] = level
        idv["value"] = {**(idv.get("value") or {}), "data_part": data_part, "prior_part": {"level": prior}}
    return out


@pytest.mark.parametrize("part, prior, want", [
    ("A", "D", "The data barely narrowed the models' estimates;"), ("D", "A", "It was on air in too few weeks"),
    ("A", None, "The data don't yet say enough about its effect;")])
def test_the_summary_gives_the_reason_that_holds_the_channel(loaded, monkeypatch, part, prior, want):
    f = business.Facts(held_by(loaded("f"), "tv", part, prior))
    monkeypatch.setattr(f, "need_variation", lambda: ["tv"])
    assert business._finding_unreadable(f)[2].startswith(want)


@pytest.mark.parametrize("level, want", [("D", "barely"), ("C", "barely"), ("B", None)])
def test_a_weak_estimate_is_said_at_c_as_at_d(loaded, level, want):
    assert business.Facts(held_by(loaded("f"), "tv", "A", level, level)).narrowing("tv") == want


def test_no_page_says_a_budget_moved_too_little():
    for lang in ("en", "fr"):
        said = json.loads((ROOT / f"src/rapid_mmm/locales/{lang}.json").read_text(encoding="utf-8"))["messages"]
        assert not [k for k, v in said.items() if "moved too little" in v["text"] or "trop peu varié" in v["text"]]


@pytest.mark.parametrize("weeks, want", [(156, "three years"), (154, "three years"), (134, "134 weeks"),
                                         (104, "two years"), (52, "one year"), (107, "107 weeks"), (26, "26 weeks")])
def test_a_period_is_called_years_only_when_it_is_whole_years(loaded, weeks, want):
    inp = copy.copy(loaded("f"))
    inp.models = {m: replace(v, results=replace(v.results, period_weeks=weeks)) for m, v in inp.models.items()}
    inp.weekly = inp.weekly[inp.weekly["date"].isin(sorted(inp.weekly["date"].unique())[:weeks])]
    f = business.Facts(inp)
    assert f.weeks == weeks
    assert i18n.t("kpi.channels", n=4, years=f.years, weeks=f.weeks) == f"4 channels, {want}"
    if weeks == 134:                            # the tile itself, once
        assert f"4 channels, {want}" in [k.get("sub") for k in business.executive(f).data["kpis"]]


# ---------- 4. one measure ----------

@pytest.mark.parametrize("folder", ["business_e/meridian_fit", "business_d/hb_plan", "business_f/robyn_fit"])
def test_a_return_and_its_next_dollar_are_the_middle_of_the_draws(folder):
    r = MMMResults.load(DATA / folder)
    bands = dashboard.curve_bands(r)
    for c in r.list_channels():
        draws = [r._switch_off(r.channels[c], d) for d in range(r.n_draws)]
        spend = r.channels[c].spend
        roi, mroi = quantile([o / spend for o, _ in draws], .5), quantile([m for _, m in draws], .5)
        tool = r.channel_roi(c)
        assert (tool["roi_median"], tool["mroi_median"]) == pytest.approx((roi, mroi))
        shown = at_median(tool)
        assert (shown["roi"], shown["mroi"]) == pytest.approx((roi, mroi))
        assert tool["roi"] == pytest.approx(r._switch_off(r.channels[c], None)[0] / spend, abs=1e-4)  # the mean stays
        own = quantile([r.channels[c].predict(spend, d) for d in range(r.n_draws)], .5)
        assert bands[c]["current_outcome"] == pytest.approx(own)


def test_the_report_and_the_dashboard_show_the_same_returns(loaded):
    inp = loaded("e")
    for m in inp.models.values():
        for c, s in m.channels.items():
            shown = at_median(m.results.channel_roi(c))
            assert (s.roi, s.mroi) == pytest.approx((shown["roi"], shown["mroi"])), (m, c)


def test_a_flattening_channel_has_no_room_to_grow(e_dives):
    """Business E's CRM: the mean of the next dollar (4.80) was set beside a
    median average (3.08). By the median the next dollar returns 1.44."""
    f, dives = e_dives
    crm = " ".join(texts(dives[f.every.index("crm")]))
    assert "CRM" in crm and "1.44" in crm and "4.80" not in crm and "room to grow" not in crm


def test_every_page_with_regions_or_curves_uses_the_median(e_dives):
    """Each place that reads a return or a curve, on business E: the region
    map, the region pages, the channel's page and slide 12."""
    f, dives = e_dives
    hb = next(m for m in f.models if m.engine == "hb").results
    mid = {g: {c: at_median(hb.for_geo(g).channel_roi(c))["roi"] for c in f.every} for g in hb.list_geos()}
    heat = appendix.region_returns(f)
    assert [[x["t"] for x in row] for row in heat.data["cells"]] == \
        [[fmt.ratio(mid[g][c]) for g in mid] for c in f.every]
    mean = [[fmt.ratio(hb.for_geo(g).channel_roi(c)["roi"]) for g in mid] for c in f.every]
    assert mean != [[x["t"] for x in row] for row in heat.data["cells"]]
    crm = dives[f.every.index("crm")]
    assert [r[1] for r in crm.data["regions"]] == [fmt.ratio(mid[g]["crm"]) for g in mid]
    by_name = {f.lab(c): c for c in f.every}
    for panel in business.curves(f).data["panels"]:
        for m, line in zip(f.models, panel["lines"], strict=True):
            c = by_name[panel["channel"]]
            assert line["y"][20] == pytest.approx(m.results.middle_curve(c, [line["x"][20]])[0])
            assert line["y"][20] == pytest.approx(quantile(
                [m.results.channels[c].predict(line["x"][20], d) for d in range(m.results.n_draws)], .5))
    for m, line in zip(f.models, crm.data["curve"]["series"], strict=True):
        ch = m.results.channels["crm"]
        assert line["y"][-1] == pytest.approx(quantile(
            [ch.predict(ch.response_curve[-1][0], d) for d in range(m.results.n_draws)], .5))


def test_a_model_without_draws_keeps_its_point():
    r = MMMResults.load(F / "robyn_fit")
    bare = replace(r, channels={n: replace(c, draws=()) for n, c in r.channels.items()})
    assert not bare.n_draws
    c = bare.list_channels()[0]
    row = bare.channel_roi(c)
    assert "roi_median" not in row and at_median(row)["roi"] == row["roi"]
    assert bare.middle_curve(c, [bare.channels[c].spend]) == [bare.channels[c].predict(bare.channels[c].spend)]


# ---------- 5. a plan that keeps today's split ----------

def plan_at(letters: dict) -> dict:
    """hb's best plan on business F within the limits these grades give."""
    limits = grade_limits.from_grades({"headline": {c: {"roi_grade": g} for c, g in letters.items()}},
                                      {"limits": {"A": 30, "B": 15, "C": 5, "D": 0}, "from": "the defaults"})
    return MMMResults.load(F / "hb_fit").optimize_budget(channel_limits=limits)


@pytest.mark.parametrize("letters, want", [
    ({"tv": "D", "search": "D", "social": "D", "olv": "D"}, ("no_grade", None)),
    ({"tv": "B", "search": "D", "social": "D", "olv": "D"}, ("one_grade", "tv")),
    ({"tv": "B", "search": "B", "social": "D", "olv": "D"}, None)])
def test_a_plan_that_moves_nothing_says_why(letters, want):
    plan = plan_at(letters)
    assert dashboard._nothing_moves(plan, dashboard.GRADE_LIMIT) == want


def test_a_flat_limit_that_finds_nothing_says_so():
    plan = plan_at({c: "D" for c in ("tv", "search", "social", "olv")})
    assert dashboard._nothing_moves(plan, "0.1") == ("same", None)


def test_the_page_says_todays_split_stays(tmp_path):
    """The whole page, every channel at D: no $0 move, no channel named, no
    cautious plan beside it."""
    run = dashboard.load_run(RUNS["f"])
    for h in run.grades["headline"].values():
        h["roi_grade"] = "D"
    one = "hb_fit"
    run.models = ModelSet({one: run.models.get(one)})
    r = run.models.get(one)
    data = dashboard.build_payload(run.models, {one: run.labels[one]}, run)
    # The page's returns are the medians too (item 4), under the page's names.
    page = sorted((v["roi"], v["mroi"]) for v in data["per_model"][one]["roi"].values())
    assert page == [pytest.approx(p) for p in sorted((v["roi_median"], v["mroi_median"]) for v in map(
        r.channel_roi, r.list_channels()))]
    line = data["takeaways"]["optimizer"][one]["grade"]
    assert re.fullmatch(r"Within each channel's grade limit, .+ keeps today's split: no channel's grade allows a move\.",
                        line), line


# ---------- 6. slide 10 ----------

def test_no_label_or_bubble_covers_an_area_name(loaded):
    for name in RUNS:
        for lang in ("en", "fr"):
            with i18n.use(lang, loaded(name).currency):
                s = business.investment_map(business.Facts(loaded(name)))
                laid = draw.lay_out(s)
                areas = [str(i18n.t("map.pays_back")), str(i18n.t("map.below"))]
            circles = [(p["cx"], p["cy"], p["r"]) for p in laid if p["t"] == "circle" and p.get("fill")]
            labels = {str(p["label"]) for p in s.data["points"]}
            box = {}
            for p in laid:
                if p["t"] == "text" and (p["s"] in areas or p["s"] in labels):
                    w = text_width(p["s"], "xb" if p["s"] in areas else "sb", p["size"], .08 if p["s"] in areas else 0)
                    x = p["x"] - (w if p["anchor"] == "end" else 0)
                    box[p["s"]] = (x, p["y"] - 11, x + w, p["y"])
            assert set(areas) <= set(box)
            for a in areas:
                x0, y0, x1, y1 = box[a]
                assert not [c for c in circles if ((max(x0, min(c[0], x1)) - c[0]) ** 2
                                                  + (max(y0, min(c[1], y1)) - c[1]) ** 2) ** .5 < c[2]], (name, lang, a)
                assert not [k for k, q in box.items() if k != a and not (x1 < q[0] or q[2] < x0 or y1 < q[1] or q[3] < y0)]


def test_a_label_that_would_run_through_an_area_name_moves(loaded):
    """A small bubble just left of "Pays back" clears the name, but its label,
    which goes on the right, would print over it."""
    with i18n.use("en", loaded("f").currency):
        s = business.investment_map(business.Facts(loaded("f")))
        name = str(i18n.t("map.pays_back"))

        def drawn():
            laid = draw.lay_out(s)
            (area,) = [p for p in laid if p["t"] == "text" and p["s"] == name]
            return laid, area, area["x"] - text_width(name, "xb", area["size"], .08)
        d = s.data
        small = min(d["points"], key=lambda p: p["revenue"])
        small["revenue"] = 0.0          # the smallest bubble, 8 px
        for p in d["points"]:           # the others keep clear of the name's line
            if p is not small:
                p["roi"] = d["be"]
        laid, area, left = drawn()
        (x0, y0, w, h), = [p["box"] for p in laid if p["t"] == "chart"]
        cx, cy = left - 44, area["y"] - 5
        small["spend"] = (cx - x0) / w * d["xmax"]
        lo, hi = ([p for p in laid if p["t"] == "chart"][0][k] for k in ("ymin", "ymax"))
        small["roi"] = lo * (hi / lo) ** ((y0 + h - cy) / h)
        laid, moved, left = drawn()
        assert cx + 8 + 6 < left < cx + 8 + 6 + text_width(small["label"], "sb", 16) < x0 + w      # on the right, it would
        assert (moved["x"], moved["y"]) == (area["x"], area["y"])      # the bubble doesn't cover the name
        assert any(abs(p["cx"] - cx) < 1 and abs(p["cy"] - cy) < 1 for p in laid if p["t"] == "circle")
        (label,) = [p for p in laid if p["t"] == "text" and p["s"] == small["label"]]
    x = label["x"] - (text_width(label["s"], "sb", 16) if label["anchor"] == "end" else 0)
    beside = x + text_width(label["s"], "sb", 16) <= left or x >= area["x"]
    assert beside or abs(label["y"] - area["y"]) >= 14, (x, label["y"], left, area["y"])


@pytest.mark.parametrize("key, name", [("tv", "TV"), ("olv", "OLV"), ("crm_email", "CRM email"),
                                       ("paid_search", "Paid search"), ("ooh", "OOH"), ("Tv", "TV"), ("tvs", "Tvs")])
def test_a_channel_without_a_label_keeps_its_acronym(key, name):
    assert i18n.usual_name(key) == dashboard.label(key) == name


# ---------- 7. does media pay back ----------

WEAK = {"tv": "D", "search": "D", "social": "D", "olv": "D"}


def payback(inp, lang="en"):
    with i18n.use(lang, inp.currency):
        f = business.Facts(inp)
        tiles = " ".join(texts(business.executive(f)))
        return f, " ".join(texts(business.questions(f))), tiles, " ".join(texts(business.top10(f)))


def test_a_yes_resting_on_weak_grades_is_partly(loaded):
    f, asked, tiles, top = payback(regraded(loaded("f"), WEAK, .6))
    assert f.profit_verdict() == "pays back" and f.weak_share() == pytest.approx(1)
    assert "Every model's 90% range is above it, but 100% of the spend is graded C or D." in asked
    assert "Raise the grades of the largest channels; each channel's page gives the next step." in asked
    assert "may pay back" in tiles and "pays back" not in tiles
    assert "but 100% of the spend is graded C or D." in top
    _, asked, tiles, _ = payback(regraded(loaded("f"), WEAK, .6), "fr")
    assert "à confirmer" in tiles and "de niveau C ou D" in asked


@pytest.mark.parametrize("letter", ["C", "D"])
@pytest.mark.parametrize("fix", [grades.FIX_START_KEPT, grades.FIX_START_EITHER, grades.FIX_START_COUNT])
def test_no_next_step_is_promised_when_no_weak_channel_has_one(loaded, fix, letter):
    """Business F with every weak channel's page at "None yet." """
    inp = regraded(loaded("f"), {**WEAK, "tv": letter, "olv": "B"}, .6)
    for c in WEAK:          # online video is graded B, so its step doesn't count
        inp.grades["headline"][c]["next_step"] = fix if c != "olv" else "run a test"
    said = {"en": ("No step raises these grades yet; each channel's page says why.", "gives the next step"),
            "fr": ("Aucune étape ne permet encore de relever ces niveaux ; la page de chaque canal explique pourquoi.",
                   "indique la prochaine étape")}
    for lang, (none, step) in said.items():
        f, asked, _, _ = payback(inp, lang)
        assert f.weak_share() and none in asked.replace("\xa0", " ").replace("\u202f", " ") and step not in asked
    for c in ("tv", "social"):                         # one channel with a step, strong or small
        one = regraded(inp)
        one.grades["headline"][c]["next_step"] = "run a test"
        _, asked, _, _ = payback(one)
        assert "each channel's page gives the next step." in asked and "No step raises" not in asked


def test_the_yes_stays_with_strong_grades_and_without_grades(loaded):
    strong = {c: "B" for c in WEAK}
    ungraded = regraded(loaded("f"), {}, .6)
    ungraded.grades = None
    for inp in (regraded(loaded("f"), strong, .6), ungraded):
        f, asked, tiles, top = payback(inp)
        assert f.profit_verdict() == "pays back" and f.weak_share() is None
        assert "is graded C or D" not in asked + top and "may pay back" not in tiles


def test_half_the_spend_is_not_most_of_it(loaded):
    f = business.Facts(regraded(loaded("f"), WEAK, .6))
    f.share = {"tv": .5, "search": .5, "social": 0.0, "olv": 0.0}
    f.grade = {**f.grade, "search": "B"}
    assert f.weak_share() is None
    f.share = {**f.share, "tv": .51, "search": .49}
    assert fmt.pct(f.weak_share()) == "51%"
    f.grade = {**f.grade, "tv": "C"}
    assert fmt.pct(f.weak_share()) == "51%"


# ---------- the curve-shape check ----------

CALLS_RELIABLE = re.compile(r"returns? near[^.;]*\breliable\b|rendements?[^.;]*\bfiables?\b", re.I)


def test_no_curve_shape_text_calls_a_return_reliable():
    """The code, the catalogues, and what every committed export says once it
    is read: those written before 0.12.4 hold the old sentence."""
    old = 0
    for info in sorted(DATA.glob("**/model_info.json")):
        raw = info.read_text(encoding="utf-8")
        told = json.loads(raw)
        if not CALLS_RELIABLE.search(raw):
            continue
        old += 1
        said = json.dumps(shape_texts({k: told.get(k) for k in ("health", "notes")}))
        assert not CALLS_RELIABLE.search(said), info
        assert "This check doesn't cover the return itself; see its grade." in said
    assert old >= 5
    for lang in ("en", "fr"):
        assert not CALLS_RELIABLE.search((ROOT / f"src/rapid_mmm/locales/{lang}.json").read_text(encoding="utf-8"))
    hb = (ROOT / "src/rapid_mmm/hb_export.py").read_text(encoding="utf-8")
    assert not re.search(r"near\s+current[\s\"]+spend|are\s+reliable", hb)


def test_a_loaded_export_gives_todays_text_everywhere():
    r = MMMResults.load(DATA / "business_e" / "hb_fit")
    weak = [c for c, v in r.notes["curve_shape"].items() if v["status"] == "weakly identified"]
    assert weak
    plan = r.run_scenario({weak[0]: r.channels[weak[0]].spend * 1.5})
    said = json.dumps([r.model_health(), r.channel_roi(weak[0]), plan], default=str)
    assert not CALLS_RELIABLE.search(said) and "see its grade" in said


@pytest.mark.parametrize("folder", ["business_e/hb_fit", "business_c/hb_tuned_2026-12-13", "business_d/hb_plan"])
def test_the_health_page_has_the_sentence_in_french(folder):
    r = MMMResults.load(DATA / folder)
    (check,) = [c for c in r.health["checks"] if c["name"] == "Curve shape"]
    with i18n.use("fr"):
        said = known(check["message"], {c: c for c in r.list_channels()})
    assert said and "Cette vérification ne porte pas sur le rendement lui-même" in said
