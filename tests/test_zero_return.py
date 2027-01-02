"""A channel whose middle return is zero or below it stopped the client
report with a math error (issue 123). Each report here is built from a copy
of business F's Robyn fit with some channels' effects changed."""

from __future__ import annotations

import csv
import json
import re
import shutil
from pathlib import Path

import pytest

pytest.importorskip("pandas")
pytest.importorskip("reportlab")

from rapid_mmm.errors import UserValueError  # noqa: E402
from rapid_mmm.report import build_report, render  # noqa: E402
from rapid_mmm.report.draw import lay_out  # noqa: E402
from rapid_mmm.report.layout import H  # noqa: E402
from rapid_mmm.report.model import Report, texts  # noqa: E402

F = Path(__file__).resolve().parents[1] / "data" / "business_f"
CHANNELS = ("tv", "olv", "search", "social")


def run_file(folder: Path, returns: dict[str, float]) -> Path:
    """Business F with its Robyn fit alone. A channel in ``returns`` gets
    that return: its summary, its curve and two of every three draws are
    scaled to it, as when most of the selected models give it no effect."""
    shutil.copytree(F / "configs", folder / "configs")
    shutil.copy(F / "weekly.csv", folder / "weekly.csv")
    fit = folder / "robyn_fit"
    shutil.copytree(F / "robyn_fit", fit, ignore=shutil.ignore_patterns("robyn_model"))
    scale = {}
    for name in ("channel_summary.csv", "response_curves.csv", "response_curve_draws.csv"):
        rows = list(csv.DictReader((fit / name).open(encoding="utf-8")))
        for r in rows:
            c = r["channel"]
            if name == "channel_summary.csv" and c in returns:
                scale[c] = returns[c] / float(r["roi"])
            if c in scale and int(r.get("draw", 0)) % 3 != 2:
                for k in {"incremental_outcome", "roi", "mroi"} & set(r):
                    r[k] = repr(float(r[k]) * scale[c])
        with (fit / name).open("w", encoding="utf-8", newline="") as out:
            w = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    run = json.loads((F / "report_2026-12-23.json").read_text(encoding="utf-8"))
    run["models"] = {"robyn_fit": {"export": "robyn_fit", "engine": "robyn"}}
    del run["grades"]
    path = folder / "report.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    return path


ZERO = {"social": 0.0}
BELOW = {"social": -0.2}
LARGEST = {"tv": 0.0}               # business F's largest budget
LARGEST_BELOW = {"tv": -0.2}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Each report once: its slides and what each one draws."""
    done = {}

    def build(returns, lang="en"):
        key = (tuple(returns.items()), lang)
        if key not in done:
            rep = build_report(run_file(tmp_path_factory.mktemp("zero"), returns), lang)
            with rep.language():
                done[key] = rep, [lay_out(s) for s in rep.slides]
        return done[key]
    return build


def plain(x) -> str:
    return str(x).replace("\u00a0", " ").replace("\u202f", " ")


def slide(rep, kind, name=None):
    return next((s, i) for i, s in enumerate(rep.slides)
                if s.kind == kind and (name is None or s.headline.startswith(name)))


def saturation(rep, name) -> str:
    """What the channel's own page says about its next dollar."""
    s, _ = slide(rep, "deepdive", name)
    return plain(s.data["strip"][1][1])


@pytest.mark.parametrize("returns, lang, label, text", [
    (ZERO, "en", "Paid social 0.0",
     "This scale starts above zero, so paid social sits on the bottom edge of the chart."),
    (ZERO, "fr", "Social payant 0,0",
     "Cette échelle commence au-dessus de zéro : Social payant se trouve donc sur le bord inférieur du graphique."),
    (BELOW, "en", "Paid social −0.2",
     "This scale starts above zero, so paid social sits on the bottom edge of the chart."),
    (LARGEST, "en", "TV 0.0", "This scale starts above zero, so TV sits on the bottom edge of the chart."),
    ({"tv": 0.0, "social": -0.2}, "fr", "TV 0,0",
     "Cette échelle commence au-dessus de zéro : TV et Social payant se trouvent donc sur le bord inférieur "
     "du graphique."),
])
def test_the_channel_sits_on_the_bottom_edge_and_the_slide_says_why(built, returns, lang, label, text):
    rep, drawn = built(returns, lang)
    s, i = slide(rep, "map")
    assert text in [plain(words) for _, words in s.data["side"]]
    # The other channels keep the range a report without a zero has.
    assert (s.data["ymin"], s.data["ymax"]) == (0.3, 14.0)
    chart = next(p for p in drawn[i] if p["t"] == "chart")
    _, y, _, h = chart["box"]
    at = [plain(p["s"]) for p in drawn[i] if p["t"] == "text"].index(label)
    word = [p for p in drawn[i] if p["t"] == "text"][at]
    bubble = min((p for p in drawn[i] if p["t"] == "circle"),
                 key=lambda p: abs(p["cx"] - word["x"]) + abs(p["cy"] - word["y"]))
    assert bubble["cy"] == pytest.approx(y + h)
    assert min(chart["series"][0]["y"]) == 0.3              # nor below the axis in the PowerPoint's own chart


def test_a_small_return_that_prints_above_zero_still_widens_the_scale(built):
    rep, _ = built({"social": 0.07})
    s, _ = slide(rep, "map")
    assert next(p["label"] for p in s.data["points"] if p["roi"] < 0.3) == "Paid social 0.1"
    assert 0.03 < s.data["ymin"] < 0.07
    assert "starts above zero" not in " ".join(map(str, texts(s)))


@pytest.mark.parametrize("returns, lang, name, text", [
    (ZERO, "en", "Paid social", "The next dollar returns 0.00, and so does the average: nothing here shows room to grow."),
    (ZERO, "fr", "Social payant",
     "1 $ de plus rapporte 0,00, comme la moyenne : rien n'indique ici une marge de progression."),
    (LARGEST, "en", "TV", "The next dollar returns 0.00, and so does the average: nothing here shows room to grow."),
    (BELOW, "en", "Paid social",
     "The next dollar returns −0.14 and the average is −0.20: nothing here shows room to grow."),
    (BELOW, "fr", "Social payant",
     "1 $ de plus rapporte −0,14, contre −0,20 en moyenne : rien n'indique ici une marge de progression."),
])
def test_a_channel_that_returns_nothing_has_no_room_to_grow(built, returns, lang, name, text):
    assert saturation(built(returns, lang)[0], name) == text


def test_the_other_channels_keep_their_own_sentence(built):
    said = saturation(built(ZERO)[0], "TV")
    assert "room to grow" in said and "nothing here shows" not in said


def curve(drawn, colour="#DB2777"):
    """The points of the model's curve, in slide pixels."""
    return [c[1:] for p in drawn if p["t"] == "path" and p["stroke"] == colour for c in p["d"]]


def test_the_largest_budget_at_zero_is_a_flat_line_on_the_zero(built):
    rep, drawn = built(LARGEST)
    s, i = slide(rep, "curves")
    tv = next(p for p in s.data["panels"] if p["channel"] == "TV")
    assert (tv["ymax"], tv["yticks"]) == (1, [[0, "0"]])
    assert "ymin" not in tv
    assert plain(s.headline).endswith("the next dollar of TV returns about 0 cents.")
    assert all(0 <= y <= H for _, y in curve(drawn[i]))


@pytest.mark.parametrize("returns, name", [(BELOW, "Paid social"), (LARGEST_BELOW, "TV")])
def test_a_curve_below_zero_falls_inside_its_chart(built, returns, name):
    """It left the slide on slide 12, and was flat at zero on the channel's page."""
    rep, drawn = built(returns)
    pages = [slide(rep, "deepdive", name)]
    if name == "TV":
        pages.append(slide(rep, "curves"))
    for s, i in pages:
        chart = [p for p in drawn[i] if p["t"] == "chart" and p.get("ymin", 0) < 0]
        assert len(chart) == 1, s.kind
        (_, y, _, h), (se,) = chart[0]["box"], chart[0]["series"]
        assert chart[0]["ymin"] < min(se["y"]) < 0
        assert se["y"][-1] == min(se["y"])
        ys = [b for _, b in curve(drawn[i])]
        assert y <= min(ys) < y + h * 0.3 and y + h * 0.8 < max(ys) <= y + h     # it falls over the height it has
    plot = slide(rep, "deepdive", name)[0].data["curve"]
    labels = [lab for _, lab in plot["yticks"]]
    assert plot["ymax"] == 0
    assert labels[0] == "0" and all(x.startswith("−") for x in labels[1:]) and len(labels) > 1


@pytest.mark.parametrize("returns", [dict.fromkeys(CHANNELS, 0.0), dict.fromkeys(CHANNELS, -0.2),
                                     {"tv": 0.0, "olv": -0.1, "search": 0.0, "social": -0.3}])
def test_with_no_return_above_zero_the_report_stops_and_says_so(tmp_path, returns):
    """The slides rank the channels: "TV drove the most revenue" would be false."""
    with pytest.raises(UserValueError) as stopped:
        build_report(run_file(tmp_path, returns))
    assert str(stopped.value) == (
        "What happened: no channel's return is above zero, so the models find no gain from any media.\n"
        "Why: the report ranks channels by what they bring in, and there is nothing to rank.\n"
        "What to do: if this was a short trial fit, run a full one. If one model is at fault, take it out of the "
        "run file's models. Then build the report again. If the result is right, show it on the dashboard instead.")


def test_one_channel_above_zero_is_enough_for_a_report(built):
    rep, _ = built({"tv": 0.0, "olv": 0.0, "social": -0.2})
    s, _ = slide(rep, "map")
    assert sum(p["roi"] > 0.05 for p in s.data["points"]) == 1


def test_every_format_is_written(built, tmp_path):
    pytest.importorskip("pptx")
    from pptx import Presentation
    rep, _ = built({"tv": 0.0, "social": -0.2}, "fr")
    some = [s for s in rep.slides if s.kind in ("map", "curves", "deepdive")]
    out = render(Report(rep.meta, some, [], rep.lang), tmp_path)
    assert re.search("Cette échelle commence", out["html"].read_text(encoding="utf-8"))
    axes = [x.chart.value_axis.minimum_scale for x in Presentation(str(out["pptx"])).slides[0].shapes if x.has_chart]
    assert axes == [0.3]
