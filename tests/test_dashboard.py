"""The static dashboard: it builds, it embeds exactly what the MCP tools
return, and it loads nothing from anywhere."""

import json
import re
from pathlib import Path

import pytest

from rapid_mmm import dashboard
from rapid_mmm.dashboard import build, label, main, money
from rapid_mmm.health_rules import docs_url
from rapid_mmm.results import at_median

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MERIDIAN = DATA / "meridian_sample"


def embedded(page: Path) -> dict:
    html = page.read_text(encoding="utf-8")
    m = re.search(r'<script type="application/json" id="mmm-data">(.*?)</script>', html, re.S)
    assert m, "no embedded data"
    return json.loads(m.group(1))


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return build(str(DATA), tmp_path_factory.mktemp("site"))


@pytest.fixture
def server(monkeypatch):
    from rapid_mmm import server
    monkeypatch.delenv("MMM_MODELS", raising=False)
    # v0.12: the page above is built on sample A, no longer the default sample.
    monkeypatch.setenv("MMM_DATA_DIR", str(DATA))
    server.get_models.cache_clear()
    yield server
    server.get_models.cache_clear()


def untag(d: dict) -> dict:
    """Server answers name the model when several are loaded; the page keys by it."""
    return {k: v for k, v in d.items() if k != "model"}


def same(a, b):
    """Equal after the JSON round trip the page goes through."""
    return json.loads(json.dumps(a)) == json.loads(json.dumps(b))


# ------------------------------------------------------------------ build

def test_builds_on_the_samples(site):
    assert site.name == "index.html" and site.exists()
    data = embedded(site)
    assert [m["model"] for m in data["models"]] == ["meridian", "pymc", "robyn"]
    assert data["default_model"] == "meridian"
    assert data["compare"] is not None
    assert data["optimizer_limits"] == ["0.1", "0.2", "0.3", "none"]


def test_builds_one_model_folder_without_comparison(tmp_path):
    page = build(str(MERIDIAN), tmp_path)
    data = embedded(page)
    assert [m["model"] for m in data["models"]] == ["sample-meridian-mmm"]
    assert data["compare"] is None and "compare" not in data["takeaways"]


def test_cli(tmp_path, capsys):
    main(["--models", str(MERIDIAN), "--out", str(tmp_path / "out"), "--title", "Acme <MMM>"])
    page = tmp_path / "out" / "index.html"
    html = page.read_text(encoding="utf-8")
    assert "<title>Acme &lt;MMM&gt;</title>" in html
    assert "Wrote" in capsys.readouterr().out


def test_models_json_file_and_pairs(tmp_path):
    a = embedded(build(str(DATA / "models.json"), tmp_path / "a"))
    b = embedded(build(f"m={MERIDIAN},p={DATA / 'pymc_sample'}", tmp_path / "b"))
    assert [m["model"] for m in a["models"]] == ["meridian", "pymc", "robyn"]
    assert [m["model"] for m in b["models"]] == ["m", "p"]


# ------------------------------------------- same numbers as the MCP tools

def test_embedded_numbers_match_the_tools(site, server):
    data = embedded(site)
    listed = server.list_models()
    assert same(data["models"], [r for r in listed if r["kind"] == "mmm"])
    assert [r["model"] for r in listed if r["kind"] != "mmm"] == ["arima", "mta"]
    for m in server.get_models().names:
        pm = data["per_model"][m]
        summary = untag(server.get_model_summary(model=m))
        assert summary.pop("notes") and same(pm["summary"], summary)      # the page's data has no notes (issue 175)
        assert same(pm["contribution"], untag(server.get_channel_contribution(model=m)))
        assert same(pm["health"], untag(server.get_model_health(model=m)))
        for ch in server.list_channels(model=m):
            # The page shows the median, which the tool gives beside the point (0.12.4).
            assert same(pm["roi"][ch], at_median(untag(server.get_channel_roi(ch, model=m))))
        for key in data["optimizer_limits"]:
            # The mean plan and the cautious one, side by side.
            assert set(pm["optimizer"][key]) == {"mean", "p10"}
            for obj, plan in pm["optimizer"][key].items():
                tool = untag(server.optimize_budget(max_change_pct=dashboard.limit_value(key),
                                                    objective=obj,
                                                    model=m))
                # The page shows one model's plan; the tool adds what the others say of it.
                assert len(tool.pop("every_model")["models"]) == 3
                assert same(plan, tool)
                assert plan["optimizer"]["objective"] == obj
    assert same(data["compare"], server.compare_models())
    # The evidence tab shows the tools' own figures.
    ev = data["evidence"]
    mta = server.get_mta_crosscheck()
    assert same({k: v for k, v in ev["mta"][0]["crosscheck"].items()
                 if not k.endswith("_label")}, mta)
    for m in server.get_models().names:
        adds = untag(server.get_model_health(model=m))["what_media_adds"]
        row = ev["benchmarks"][0]["models"][m]
        assert row["mape_improvement"] == pytest.approx(adds["mape_improvement"])
        # Robyn is compared on its test weeks only: about the same there.
        want = "about the same" if m == "robyn" else "better"
        assert row["verdict"] == adds["verdict"] == want, m


def test_curve_bands_come_from_the_draws(site):
    from rapid_mmm.models import ModelSet
    from rapid_mmm.results import quantile

    r = ModelSet.from_env({"MMM_DATA_DIR": str(DATA)}).get("meridian")
    band = embedded(site)["per_model"]["meridian"]["curves"]["tv"]
    c = r.channels["tv"]
    i = 10
    s = band["spend"][i]
    per_draw = [c.predict(s, d) for d in range(r.n_draws)]
    assert band["middle"][i] == pytest.approx(quantile(per_draw, 0.5))
    assert band["lower"][i] == pytest.approx(quantile(per_draw, 0.05))
    assert band["upper"][i] == pytest.approx(quantile(per_draw, 0.95))
    assert band["spend"][-1] == c.max_curve_spend
    assert band["lower"][i] <= band["middle"][i] <= band["upper"][i]
    assert embedded(site)["per_model"]["meridian"]["band"] == "90% credible interval"


def test_robyn_band_is_the_range_across_models(site):
    from rapid_mmm.models import ModelSet

    r = ModelSet.from_env({"MMM_DATA_DIR": str(DATA)}).get("robyn")
    pm = embedded(site)["per_model"]["robyn"]
    band, c = pm["curves"]["tv"], r.channels["tv"]
    s = band["spend"][10]
    per_model = [c.predict(s, d) for d in range(r.n_draws)]
    assert band["lower"][10] == pytest.approx(min(per_model))
    assert band["upper"][10] == pytest.approx(max(per_model))
    assert "not a posterior" in pm["band"] and "15 models" in pm["band"]


# ------------------------------------------------- no requests, safe embed

def test_the_page_requests_nothing(site):
    html = site.read_text(encoding="utf-8")
    credit = "https://github.com/dataloton"
    # 0.12.4: the page that defines the health verdicts, a link and nothing more.
    # The last two are in Chart.js's own notices, which are comments.
    assert set(re.findall(r"https?://[^\s\"'<>);]+", html)) == {
        credit, docs_url(), "https://www.chartjs.org", "https://github.com/kurkle/color#readme"}
    # The credit is a link the reader can follow, never something the page loads.
    assert html.count(f'{credit}"') == 1 and f'<a href="{credit}">dataloton</a>' in html
    assert not re.search(r"<script\b[^>]*\bsrc\s*=", html, re.I) and "sourceMappingURL" not in html
    assert not re.search(r"<(link|img|iframe|object|embed)\b", html)
    assert "@import" not in html and "url(" not in html
    # Every script body, whatever the tag's case, attributes or closing form.
    scripts = "".join(re.findall(r"<script\b[^>]*>(.*?)</script\b[^>]*>", html, re.S | re.I))
    for call in ("fetch(", "XMLHttpRequest", "import(", "WebSocket", "sendBeacon", "EventSource"):
        assert call not in scripts, call
    # The browser enforces it too.
    csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html).group(1)
    assert csp == ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                   "img-src data:; base-uri 'none'; form-action 'none'")


def test_embedded_json_cannot_close_its_script_tag():
    payload = {"x": "</script><script>alert(1)</script><!--"}
    html = dashboard.render(payload)
    block = re.search(r'id="mmm-data">(.*?)</script>', html, re.S).group(1)
    assert "<" not in block
    assert json.loads(block) == payload


def test_nan_becomes_null(tmp_path):
    assert dashboard._clean({"a": [float("nan"), 1.0, float("inf")]}) == {"a": [None, 1.0, None]}


# --------------------------------------------------------- what's on show

def test_takeaways(site):
    data = embedded(site)
    t = data["takeaways"]
    for key in ("roi", "mroi", "scenario", "compare"):
        assert t[key].endswith(".") and len(t[key]) > 20, key
    for m in ("meridian", "pymc", "robyn"):
        for key in ("overview", "contribution", "curves", "health"):
            assert t[key][m].endswith("."), (key, m)
        assert set(t["optimizer"][m]) == {"0.1", "0.2", "0.3", "none"}
    # Slide 11's wording (compare.agreement_clause): TV's disagreement has
    # PyMC as its outlier, so it is named.
    assert t["compare"] == ("The models agree on Search and Social; PyMC sits apart from the other "
                            "models on TV; they give opposite budget advice on Search, Social and TV.")
    assert t["mroi"].endswith("TV in Meridian; TV in Robyn.")
    assert t["overview"]["pymc"].startswith("PyMC: ")
    # Robyn's spread is a range across models, never a probability.
    assert "range 1.74 to 2.41 across 15 models" in t["overview"]["robyn"]
    assert "of 15 models" in t["optimizer"]["robyn"]["0.2"]
    assert "% of posterior draws" not in t["optimizer"]["robyn"]["0.2"]
    # The cautious plan is described next to the mean one.
    assert "The cautious plan gives up" in t["optimizer"]["pymc"]["0.2"]
    assert "The cautious plan is the same." in t["optimizer"]["meridian"]["0.2"]


def test_names_are_labelled_but_data_keeps_export_names(site):
    data = embedded(site)
    assert data["labels"] == {"models": {"meridian": "Meridian", "pymc": "PyMC",
                                         "robyn": "Robyn"},
                              "channels": {"search": "Search", "social": "Social", "tv": "TV"}}
    assert list(data["per_model"]) == ["meridian", "pymc", "robyn"]
    assert set(data["per_model"]["pymc"]["roi"]) == {"search", "social", "tv"}
    shown = data["compare_summary"]
    assert "Meridian and Robyn agree on TV; PyMC is the outlier (Meridian 1.32" in shown
    assert "PyMC 2.76" in shown
    assert not re.search(r"\b(meridian|pymc|robyn|tv)\b", shown)
    # Only the names changed, and the returns, which the page shows at the median.
    tool = data["compare"]["summary"].lower()
    for mean, median in (("meridian 1.35", "meridian 1.32"), ("robyn 1.30", "robyn 1.30"), ("pymc 2.80", "pymc 2.76")):
        assert mean in tool
        tool = tool.replace(mean, median)
    assert re.sub(r"\s+", " ", shown.lower()) == tool


@pytest.mark.parametrize("name, shown", [
    ("pymc", "PyMC"), ("meridian", "Meridian"), ("tv", "TV"), ("TV", "TV"), ("ooh", "OOH"),
    ("search", "Search"), ("paid_social", "Paid social"), ("Q2 Meridian", "Q2 Meridian"),
    ("sample-meridian-mmm", "sample-meridian-mmm"), ("radio2", "radio2"),
])
def test_label(name, shown):
    assert label(name) == shown


def test_footer_credit(site):
    html = site.read_text(encoding="utf-8")
    assert re.search(r'<footer[^>]*>\s*<p class="credit">Created by '
                     r'<a href="https://github.com/dataloton">dataloton</a></p>', html)


def test_every_tab_is_in_the_app():
    """The titles live in the catalogue as page.tab.<id>; the app names each id."""
    from rapid_mmm import i18n
    app = (Path(dashboard.ASSETS) / "app.js").read_text(encoding="utf-8")
    messages = i18n.catalogue("en")["messages"]
    tabs = {k.rpartition(".")[2]: v["text"] for k, v in messages.items() if k.startswith("page.tab.")}
    for title in ("Overview", "Channels", "Response curves", "Scenario planner", "Optimiser",
                  "Model comparison", "Model health", "Creative effectiveness"):
        assert title in tabs.values(), title
    for tab in tabs:
        assert f'id: "{tab}"' in app, tab


@pytest.mark.parametrize("value, currency, text", [
    (1_234_567, "USD", "$1.23M"), (54_321, "USD", "$54k"), (5_432, "EUR", "€5.4k"),
    (950, "GBP", "£950"), (-12_000, "USD", "−$12k"), (2_000, "", "2.0k"),
    (2_000, "JPY", "2.0k JPY"), (None, "USD", "n/a"),
])
def test_money(value, currency, text):
    assert money(value, currency) == text


# ------------------------------------------------- v0.6.1: the No-limit plans

def test_no_limit_plans_and_default(site):
    data = embedded(site)
    pm = data["per_model"]
    # With ±10-30% the bounds bind and the two plans coincide for Meridian;
    # with no limit they differ. The tab opens on the optimiser's own
    # default, ±30% (0.12.1; until then on "No limit" when the plans differed).
    assert not dashboard.plans_differ(pm["meridian"]["optimizer"]["0.2"])
    assert dashboard.plans_differ(pm["meridian"]["optimizer"]["none"])
    assert data["default_optimizer_limit"] == "0.3"
    plan = pm["meridian"]["optimizer"]["none"]["mean"]
    assert plan["optimizer"]["bounds"]["tv"][1] == pytest.approx(400_000)  # the curve's end
    assert data["takeaways"]["optimizer"]["meridian"]["none"].startswith(
        "With no limit per channel, Meridian")
    assert "The cautious plan gives up" in data["takeaways"]["optimizer"]["meridian"]["none"]


def test_the_tab_opens_on_the_optimisers_default_limit():
    """The same plan optimize_budget gives with no limit asked (0.12.1),
    whether or not the cautious plan differs anywhere."""
    differ = {"mean": {"total_scenario_spend": 100, "channels": [{"scenario_spend": 50}]},
              "p10": {"total_scenario_spend": 100, "channels": [{"scenario_spend": 90}]}}
    assert dashboard.default_limit({"none": differ, "0.3": differ}) == "0.3"
    assert dashboard.default_limit({"none": differ}) == "none"        # a page without ±30% plans
    assert dashboard.limit_value("none") == "none" and dashboard.limit_value("0.3") == 0.3


# ------------------------------------------------------- datasets, geos, creatives

@pytest.fixture(scope="module")
def two_datasets(tmp_path_factory):
    out = tmp_path_factory.mktemp("two")
    main(["--out", str(out), "--dataset", "a", "Sample business A: 3 engines", str(DATA),
          "--dataset", "b", "Sample business B: hb with geo and creatives",
          str(DATA / "hb" / "models.json")])
    return embedded(out / "index.html")


def test_page_with_a_dataset_switcher(two_datasets):
    ds = two_datasets["datasets"]
    assert [(d["id"], d["label"]) for d in ds] == [
        ("a", "Sample business A: 3 engines"),
        ("b", "Sample business B: hb with geo and creatives")]
    a, b = ds[0]["payload"], ds[1]["payload"]
    assert [m["model"] for m in a["models"]] == ["meridian", "pymc", "robyn"]
    assert [m["model"] for m in b["models"]] == ["hb"]
    assert "geos" not in a and b["geos"][0] == "central"
    app = (Path(dashboard.ASSETS) / "app.js").read_text(encoding="utf-8")
    assert 'QS.get("data")' in app and 'QS.get("geo")' in app


def test_geo_payload_is_the_geo_model(two_datasets):
    from rapid_mmm.results import MMMResults

    b = two_datasets["datasets"][1]["payload"]
    north = MMMResults.load(DATA / "hb" / "hb_sample").for_geo("north")
    g = b["geo_payloads"]["north"]
    assert g["models"] == ["hb"] and g["compare"] is None
    assert same(g["per_model"]["hb"]["roi"]["tv"], at_median(north.channel_roi("tv")))
    assert g["per_model"]["hb"]["scenario"]["interactions"][0]["lift_draws"] == list(
        north.interactions[0].lift_draws)


def test_creatives_and_synergy_are_embedded(two_datasets):
    from rapid_mmm.results import MMMResults

    hb = MMMResults.load(DATA / "hb" / "hb_sample")
    pm = two_datasets["datasets"][1]["payload"]["per_model"]["hb"]
    assert same(pm["creatives"], hb.creative_effectiveness())
    assert pm["summary"]["interactions"][0]["lift_ci"] == hb.synergy(hb.interactions[0])["lift_ci"]
    assert "creatives" not in two_datasets["datasets"][0]["payload"]["per_model"]["meridian"]


def test_dataset_ids_must_be_unique(tmp_path):
    with pytest.raises(ValueError, match="unique"):
        build(None, tmp_path, datasets=[("a", "A", str(DATA)), ("a", "B", str(DATA))])


def test_models_and_dataset_are_exclusive(tmp_path):
    with pytest.raises(SystemExit):
        main(["--models", str(DATA), "--dataset", "a", "A", str(DATA), "--out", str(tmp_path)])
