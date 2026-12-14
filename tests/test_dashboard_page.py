"""What a reader of the dashboard sees, read without a browser.

tests/js/page_text.js runs a built page's own scripts against a small fake
DOM, opens every tab and returns each tab's visible text and, separately,
the text only a hover shows. The dashboard's checks on visible wording are
built on it, so these tests check the reader itself first: on a made-up
page whose answer is known, and on sample A and business E.

Needs Node (tests/dashboard_helpers.py): skipped without it, unless
REQUIRE_NODE=1 (set in CI), where it fails instead.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dashboard_helpers import E, embedded as _embedded, node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm.dashboard import build


def e_models() -> str:
    run = json.loads((E / "report.json").read_text(encoding="utf-8"))
    return ",".join(f"{k}={(E / v['export']).as_posix()}" for k, v in run["models"].items())


@pytest.fixture(scope="module")
def pages(node, tmp_path_factory):
    out = {}
    # v0.12: sample A is no longer the default, so it's named.
    sample_a = str(Path(__file__).resolve().parents[1] / "data")
    for name, source in (("sample_a", sample_a), ("business_e", e_models())):
        page = build(source, tmp_path_factory.mktemp(name))
        out[name] = (page, read_page(node, page))
    return out


# ---------- the reader on a page whose answer is known

TOY = """<!doctype html><html><body>
<p id="subtitle"></p><div id="controls"></div><div id="tabs"></div><main id="panels"></main>
<script type="application/json" id="mmm-data">{}</script>
<script>
(function () {
  var tabs = document.getElementById("tabs"), panels = document.getElementById("panels");
  document.getElementById("subtitle").textContent = "Toy page";
  [["one", "First"], ["two", "Second"]].forEach(function (t) {
    var b = document.createElement("button");
    b.id = "tab-" + t[0];
    b.textContent = t[1];
    var p = document.createElement("section");
    p.id = "panel-" + t[0];
    p.hidden = true;
    b.addEventListener("click", function () {
      p.hidden = false;
      if (p.firstChild) return;
      var shown = document.createElement("span");
      shown.setAttribute("title", "only on hover " + t[0]);
      shown.textContent = "shown " + t[0];
      var gone = document.createElement("span");
      gone.hidden = true;
      gone.textContent = "hidden " + t[0];
      var link = document.createElement("a");
      link.setAttribute("href", "go-" + t[0] + "/");
      link.textContent = "link " + t[0];
      p.appendChild(shown);
      p.appendChild(gone);
      p.appendChild(link);
      var fold = document.createElement("details");
      var sum = document.createElement("summary");
      sum.textContent = "more " + t[0];
      var inside = document.createElement("span");
      inside.textContent = "folded " + t[0];
      var foldedLink = document.createElement("a");
      foldedLink.setAttribute("href", "folded-" + t[0] + "/");
      foldedLink.textContent = "folded link " + t[0];
      fold.appendChild(sum);
      fold.appendChild(inside);
      fold.appendChild(foldedLink);
      p.appendChild(fold);
      if (t[0] !== "one" || typeof window.Chart === "undefined") return;
      var cv = document.createElement("canvas");
      cv.id = "toy-chart";
      cv.setAttribute("aria-label", "Toy chart");
      p.appendChild(cv);
      new Chart(cv, { type: "bar",
        data: { labels: ["a", "b"], datasets: [{ label: "spend", data: [1, 2.5] }] },
        options: { scales: { x: { title: { text: "Spend" } } },
                   plugins: { tooltip: { callbacks: { label: function (it) { return "value " + it.raw; } } } } },
        plugins: [{ id: "note", afterDatasetsDraw: function (c) { c.ctx.fillText("break-even", 0, 0); } }] });
    });
    tabs.appendChild(b);
    panels.appendChild(p);
  });
})();
</script></body></html>
"""


def test_the_reader_separates_visible_hover_and_hidden_text(node, tmp_path):
    page = tmp_path / "toy.html"
    page.write_text(TOY, encoding="utf-8")
    got = read_page(node, page)
    assert got["subtitle"] == "Toy page"
    chart = {"id": "toy-chart", "tab": "one", "title": "Toy chart", "type": "bar", "axes": ["Spend"],
             "labels": ["a", "b"], "datasets": [{"label": "spend", "type": "bar", "data": [1, 2.5]}],
             "tooltips": ["value 1", "value 2.5"], "annotations": ["break-even"]}
    # A closed <details> shows its summary; the rest is "collapsed", one click
    # away, and its links aren't listed: a reader can't follow them yet.
    assert got["tabs"] == {
        "one": {"title": "First", "visible": ["shown one", "link one", "more one"], "hover": ["only on hover one"],
                "collapsed": ["folded one", "folded link one"],
                "links": [{"text": "link one", "href": "go-one/"}], "charts": [chart]},
        "two": {"title": "Second", "visible": ["shown two", "link two", "more two"], "hover": ["only on hover two"],
                "collapsed": ["folded two", "folded link two"],
                "links": [{"text": "link two", "href": "go-two/"}], "charts": []},
    }
    assert got["header_links"] == []
    # Without Chart.js (its CDN request failed) the text is the same and nothing is drawn.
    bare = read_page(node, page, charts=False)
    assert bare["tabs"]["one"]["visible"] == ["shown one", "link one", "more one"]
    assert bare["tabs"]["one"]["charts"] == []


def test_the_reader_records_sample_as_charts(pages):
    """Every chart on sample A, with its data as the payload has it: the ROI
    chart's points are each model's ROI, channel by channel, and each point
    has its tooltip; curves are one chart per channel."""
    page, got = pages["sample_a"]
    data = _embedded(page)
    ids = {tab: [c["id"] for c in t["charts"]] for tab, t in got["tabs"].items()}
    assert ids == {"overview": [], "channels": ["chart-roi", "chart-mroi", "chart-contrib"],
                   "curves": ["chart-curve-search", "chart-curve-social", "chart-curve-tv"],
                   "scenario": ["chart-scenario"], "optimiser": ["chart-opt"], "compare": [],
                   "evidence": ["chart-bench-0", "chart-mta-0"], "health": []}
    roi = got["tabs"]["channels"]["charts"][0]
    models = [m["model"] for m in data["models"]]
    lab = data["labels"]
    want_labels, want_points = [], []
    for c in sorted({c for m in models for c in data["per_model"][m]["roi"]}):
        for m in models:
            # Each point names its channel, model and grade (sample A has no
            # grades file), and a leaky holdout (fixes 4 and 6).
            leaky = data["per_model"][m]["health"].get("holdout_clean") is False
            want_labels.append(f"{lab['channels'][c]} · {lab['models'][m]} · not graded"
                               + (" · holdout not clean" if leaky else ""))
            want_points.append(data["per_model"][m]["roi"][c]["roi"])
    # Required, not only matched: every point's label carries a grade, and
    # exactly the leaky models' points carry the flag (sample A has both kinds).
    leaky_models = {lab["models"][m] for m in models
                    if data["per_model"][m]["health"].get("holdout_clean") is False}
    assert leaky_models and leaky_models != {lab["models"][m] for m in models}
    for got_label in roi["labels"]:
        assert " · not graded" in got_label, got_label
        assert got_label.endswith(" · holdout not clean") == (got_label.split(" · ")[1] in leaky_models), got_label
    assert roi["labels"] == want_labels
    assert roi["datasets"][0]["label"] == "ROI"
    assert roi["datasets"][0]["data"] == pytest.approx(want_points, rel=1e-12)
    assert len(roi["tooltips"]) == len(want_points)
    assert all(t.startswith("ROI ") for t in roi["tooltips"])
    assert roi["annotations"] == ["break-even (1.0)"]
    for c in got["tabs"]["curves"]["charts"]:
        assert c["title"].startswith("Response curve for "), c["title"]
        assert "estimate (curve not graded)" in [d["label"] for d in c["datasets"]], c["id"]


# ---------- the reader on real pages

def test_the_reader_opens_every_tab_on_sample_a_and_business_e(pages):
    expected = {
        "sample_a": ["overview", "channels", "curves", "scenario", "optimiser", "compare",
                     "evidence", "health"],
        "business_e": ["overview", "channels", "curves", "scenario", "optimiser", "compare",
                       "health"],
    }
    for name, (page, got) in pages.items():
        assert list(got["tabs"]) == expected[name], name
        for tab, t in got["tabs"].items():
            # Closed tables count as one click away: their text is "collapsed".
            assert len(t["visible"]) + len(t["collapsed"]) >= 20, (name, tab, t["visible"])
            assert len(t["visible"]) >= 10, (name, tab, t["visible"])
        n = len(_embedded(page)["models"])
        assert got["subtitle"].startswith(f"{n} models: "), (name, got["subtitle"])
        # Non-ASCII text comes through intact on every platform: the fit's R²
        # (U+00B2) and the minus sign (U+2212), and no replacement characters.
        text = json.dumps(got, ensure_ascii=False)
        assert "�" not in text, name
        health = " ".join(got["tabs"]["health"]["visible"])
        assert "R²" in health, (name, health[:300])
        assert "−" in text, name


def test_the_reader_shows_the_payloads_own_text(pages):
    """Every overview takeaway written in Python is visible on the page, word
    for word: the reader sees what app.js puts on screen."""
    for name, (page, got) in pages.items():
        overview = " ".join(got["tabs"]["overview"]["visible"])
        takeaways = _embedded(page)["takeaways"]["overview"]
        assert takeaways, name
        for model, text in takeaways.items():
            assert text in overview, (name, model, text)
