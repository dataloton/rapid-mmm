"""Budget answers when more than one model is loaded, and what they cost.

- `run_budget_scenario` and `optimize_budget` give every loaded model's
  answer for the same budget, and say when the models disagree (v0.12 audit,
  46: the README's "move $50k to search" got the first model's +163,173 at
  probability 1.0, while Robyn said it loses).
- A change in spend is taken off the revenue change (49: +$50,000 on TV
  returned $40,442, a loss, and read "probability 1.0").
- Every answer from the bundled sample says it is the sample (2).
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from rapid_mmm import server
from rapid_mmm.every_model import every_model_answer
from rapid_mmm.models import BUSINESS_C_DIR, SAMPLE_A_DIR


@pytest.fixture
def sample(monkeypatch):
    """Business C: four engines that disagree (the default before 0.12's
    business F, now the messy-data example)."""
    monkeypatch.setenv("MMM_DATA_DIR", str(BUSINESS_C_DIR))
    monkeypatch.delenv("MMM_MODELS", raising=False)
    server.get_models.cache_clear()
    yield server.get_models()
    server.get_models.cache_clear()


@pytest.fixture
def default_sample(monkeypatch):
    monkeypatch.delenv("MMM_DATA_DIR", raising=False)
    monkeypatch.delenv("MMM_MODELS", raising=False)
    server.get_models.cache_clear()
    yield server.get_models()
    server.get_models.cache_clear()


def test_the_readmes_question_on_the_default_sample_gives_the_figures_it_quotes(default_sample):
    """README: all three models say revenue rises, +22,282 to +31,844, every
    range above zero."""
    s = spend(default_sample, "hb_fit")
    out = server.run_budget_scenario({"tv": s["tv"] - 50_000, "search": s["search"] + 50_000})
    every = out["every_model"]
    rows = {r["model"]: r for r in every["models"]}
    assert every["verdict"] == "agree" and set(rows) == {"hb_fit", "pymc_fit", "meridian_fit"}
    assert round(rows["pymc_fit"]["total_change"]) == 22_282 and round(rows["hb_fit"]["total_change"]) == 28_171
    assert round(rows["meridian_fit"]["total_change"]) == 31_844
    assert all(r["total_change_ci"][0] > 0 for r in rows.values())
    assert "+22,282 (pymc_fit) to +31,844 (meridian_fit)" in every["text"]
    assert out["sample_note"].startswith("Sample data: this is about business F")


def spend(ms, name="meridian"):
    return {n: c.spend for n, c in ms.get(name).channels.items()}


def moved(ms, amount=50_000):
    s = spend(ms)
    return {"tv": s["tv"] - amount, "search": s["search"] + amount}


# ---------------------------------------------------------------- 46: every model's answer

def test_the_readmes_question_gets_every_models_answer_and_says_they_disagree(sample):
    out = server.run_budget_scenario(moved(sample))
    every = out["every_model"]
    rows = {r["model"]: r for r in every["models"]}
    assert list(rows) == ["meridian", "pymc", "robyn", "hb"]
    for name, row in rows.items():       # each is that model's own answer
        assert row["total_change"] == sample.get(name).run_scenario(moved(sample))["total_change"]
        assert row["health_verdict"] == "Usable with caution"
    assert rows["meridian"]["total_change"] > 0 > rows["robyn"]["total_change"]
    assert every["verdict"] == "disagree"
    assert "robyn" in every["text"] and "lose" in every["text"]
    assert out["model"] == "meridian"
    # It comes before the one model's numbers, so it can't be missed.
    assert list(out).index("every_model") < list(out).index("total_change")


def test_naming_a_model_still_shows_the_others(sample):
    out = server.run_budget_scenario(moved(sample), model="robyn")
    assert out["model"] == "robyn" and out["every_model"]["verdict"] == "disagree"


def test_an_optimised_plan_is_scored_by_every_model(sample):
    out = server.optimize_budget(max_change_pct=30)
    plan = {r["channel"]: r["scenario_spend"] for r in out["channels"]}
    for row in out["every_model"]["models"]:
        assert row["total_change"] == pytest.approx(
            sample.get(row["model"]).run_scenario(plan)["total_change"], rel=1e-9)


def test_one_model_gets_no_every_model_block(sample, monkeypatch):
    monkeypatch.setenv("MMM_DATA_DIR", str(BUSINESS_C_DIR / "pymc_before"))
    server.get_models.cache_clear()
    assert "every_model" not in server.run_budget_scenario({"tv": 1000.0})


def test_agreement_gives_the_span_and_names_a_model_that_isnt_sure(sample):
    models = {n: sample.get(n) for n in ("meridian", "pymc", "hb")}
    every = every_model_answer(models, moved(sample))
    assert every["verdict"] == "same direction, not certain"     # hb's range includes a loss
    assert "hb" in every["text"] and "163,173" in every["text"]
    sure = every_model_answer({n: models[n] for n in ("meridian",)} | {"again": models["meridian"]},
                              moved(sample))
    assert sure["verdict"] == "agree"


def test_a_model_that_fails_health_is_shown_but_not_counted(sample):
    failed = {"status": "FAIL", "checks": [{"name": "Convergence", "status": "FAIL", "message": "x"}]}
    models = {n: sample.get(n) for n in ("meridian", "pymc", "robyn")}
    models["robyn"] = replace(models["robyn"], health=failed)
    every = every_model_answer(models, moved(sample))
    assert every["verdict"] != "disagree"
    assert "robyn" in every["not_counted"] and "health" in every["not_counted"]["robyn"]
    assert [r["model"] for r in every["models"]] == ["meridian", "pymc", "robyn"]


def test_a_model_without_the_channel_is_named_not_dropped(sample):
    pymc = sample.get("pymc")
    models = {"meridian": sample.get("meridian"),
              "pymc": replace(pymc, channels={k: v for k, v in pymc.channels.items() if k != "search"},
                              interactions=())}
    every = every_model_answer(models, moved(sample))
    assert "search" in every["not_counted"]["pymc"]
    assert every["verdict"] == "one model only"


def test_a_model_without_a_curve_is_not_counted_as_no_change(sample):
    m = sample.get("meridian")
    bare = replace(m, channels={**m.channels, "tv": replace(m.channels["tv"], response_curve=())})
    every = every_model_answer({"bare": bare, "pymc": sample.get("pymc")}, moved(sample))
    assert every["verdict"] == "one model only"
    assert "no response curve for tv" in every["not_counted"]["bare"]
    assert "nan" not in every["text"]


def test_a_range_from_one_draw_is_a_single_estimate(sample):
    robyn = sample.get("robyn")
    one = replace(robyn, channels={n: replace(c, draws=c.draws[:1])
                                   for n, c in robyn.channels.items()})
    assert one.n_draws == 1
    budget = {"tv": spend(sample)["tv"] + 50_000}
    every = every_model_answer({"pymc": sample.get("pymc"), "one": one}, budget)
    assert every["verdict"] == "same direction, not certain"
    assert "one gives no range" in every["text"]
    assert "net_change_ci" not in every["models"][1]


def test_robyns_range_is_named_as_a_spread_of_models(sample):
    text = every_model_answer({n: sample.get(n) for n in sample.names}, moved(sample))["text"]
    assert "For robyn, the range shows how much its candidate models differ" in text


def test_models_on_other_spend_or_currency_arent_compared(sample):
    m = sample.get("meridian")
    every = every_model_answer({"a": m, "b": replace(m, currency="EUR")}, moved(sample))
    assert every["verdict"] == "not comparable" and "currenc" in every["text"]
    half = replace(m, channels={n: replace(c, spend=c.spend / 2) for n, c in m.channels.items()})
    every = every_model_answer({"a": m, "b": half}, moved(sample))
    assert every["verdict"] == "not comparable" and "spend" in every["text"]


def test_opposite_signs_with_ranges_that_overlap_arent_a_disagreement(sample):
    """$50,000 less on TV: Robyn's -442 sits beside gains, with a range that includes them."""
    every = every_model_answer({n: sample.get(n) for n in sample.names}, {"tv": spend(sample)["tv"] - 50_000})
    assert every["verdict"] == "not clear"
    assert "meridian and robyn can't tell a gain from a loss" in every["text"]
    assert "overlap" in every["text"] and "saved" in every["text"]


class Answer:
    """A model that gives the answer it is told to."""
    outcome, money_outcome, currency, period = "revenue", True, "USD", "2025"
    data_fingerprint = data_derivation = data_preprocessing = None
    model_selection, n_draws, ci_level = False, 100, 0.9

    def __init__(self, value, ci):
        from types import SimpleNamespace
        self.channels = {"tv": SimpleNamespace(spend=100.0, response_curve=((0, 0), (1, 1)))}
        self.out = {"spend_change": 0, "total_change": value, "total_change_ci": ci}

    def for_geo(self, geo):
        return self

    def model_health(self):
        return {"verdict": "Healthy"}

    def run_scenario(self, budget):
        return dict(self.out)


def test_two_models_on_one_side_cant_make_a_disagreement():
    """a and b don't overlap, and both say it gains; c, the one that says it
    loses, overlaps both."""
    every = every_model_answer({"a": Answer(100, [90, 110]), "b": Answer(10, [-5, 20]),
                                "c": Answer(-1, [-50, 100])}, {"tv": 200.0})
    assert every["verdict"] == "not clear"
    every = every_model_answer({"a": Answer(100, [90, 110]), "c": Answer(-1, [-50, 80])}, {"tv": 200.0})
    assert every["verdict"] == "disagree"


def test_a_doubt_doesnt_hide_a_gap_in_size(sample):
    every = every_model_answer({n: sample.get(n) for n in ("meridian", "pymc", "hb")}, moved(sample))
    assert every["verdict"] == "same direction, not certain" and "not on how much" in every["text"]


def test_a_model_on_a_prepared_input_is_used_when_it_is_the_only_one_left(sample, monkeypatch):
    from rapid_mmm import every_model
    monkeypatch.setattr(every_model, "preprocessed", lambda models: {"meridian": "prepared"})
    models = {n: sample.get(n) for n in ("meridian", "pymc")}
    both = every_model_answer(models, moved(sample))
    assert both["verdict"] == "one model only" and "prepared version" in both["not_counted"]["meridian"]
    alone = every_model_answer(models, moved(sample), verdicts={"pymc": "Not reliable"})
    assert alone["verdict"] == "one model only" and list(alone["not_counted"]) == ["pymc"]
    assert "meridian (+163,173)" in alone["text"] and "prepared version" in alone["text"]


def test_signs_that_differ_with_no_range_are_not_clear(sample):
    def bare(r):
        return replace(r, channels={n: replace(c, draws=()) for n, c in r.channels.items()})
    every = every_model_answer({"a": bare(sample.get("meridian")), "b": bare(sample.get("robyn"))}, moved(sample))
    assert every["verdict"] == "not clear" and "a and b give no range" in every["text"]
    assert "overlap" not in every["text"]


def test_the_same_direction_by_very_different_amounts_says_so(sample):
    every = every_model_answer({n: sample.get(n) for n in ("meridian", "pymc")}, moved(sample))
    assert every["verdict"] == "same direction, different size"
    assert every["text"].startswith("Both models say") and "don't all overlap" in every["text"]


def test_a_single_model_still_says_when_it_isnt_sure(sample):
    every = every_model_answer({"hb": sample.get("hb")}, moved(sample))
    assert every["verdict"] == "one model only" and "hb can't tell a gain from a loss" in every["text"]


@pytest.mark.parametrize("gap, verdict", [(0.04, "agree"), (0.06, "not comparable")])
def test_current_spend_may_differ_by_a_twentieth_of_the_move(sample, gap, verdict):
    m = sample.get("meridian")
    tv = m.channels["tv"]
    other = replace(m, channels={**m.channels, "tv": replace(tv, spend=tv.spend + gap * 50_000)})
    budget = {"search": m.channels["search"].spend + 50_000, "tv": tv.spend}
    every = every_model_answer({"a": m, "b": other}, budget)
    # The move is 50,000 for one and 50,000 plus the gap for the other.
    assert every["verdict"] == verdict, every["text"]


def test_models_fitted_on_different_data_arent_compared(sample):
    m = sample.get("meridian")
    prints = [replace(m, data_fingerprint={"sha256": c * 64, "file": f"{c}.csv"}, data_derivation=None)
              for c in "ab"]
    every = every_model_answer(dict(zip(("one", "two"), prints)), moved(sample))
    assert every["verdict"] == "not comparable"
    assert "different data" in every["text"] and "a.csv: one" in every["text"]


def test_a_model_with_no_recorded_data_is_named(sample):
    p = replace(sample.get("pymc"), data_fingerprint=None, data_derivation=None)
    every = every_model_answer({"hb": sample.get("hb"), "pymc": p}, moved(sample))
    assert "pymc recorded no data fingerprint" in every["text"]


def test_a_model_with_no_diagnostics_isnt_counted(sample):
    m = sample.get("robyn")
    every = every_model_answer({"meridian": sample.get("meridian"), "robyn": replace(m, health=None)},
                               moved(sample))
    assert every["not_counted"] == {"robyn": 'its health is "Unknown"'}


def test_the_servers_own_health_verdict_is_the_one_used(sample, monkeypatch):
    """It counts a benchmark the model alone doesn't know about."""
    monkeypatch.setattr(type(sample), "model_health",
                        lambda self, name: {"verdict": "Not reliable" if name == "robyn" else "Healthy"})
    every = server.run_budget_scenario(moved(sample))["every_model"]
    assert list(every["not_counted"]) == ["robyn"]


def test_a_regions_budget_is_put_to_the_models_for_that_region(sample):
    hb = sample.get("hb")
    geo = hb.list_geos()[0]
    local = hb.for_geo(geo)
    budget = {"tv": local.channels["tv"].spend * 1.2}
    every = every_model_answer({"hb": hb, "pymc": sample.get("pymc")}, budget, geo=geo)
    assert every["models"][0]["total_change"] == local.run_scenario(budget)["total_change"]
    assert geo in every["not_counted"]["pymc"]


def test_an_outcome_written_in_another_case_is_the_same_outcome(sample):
    m = sample.get("meridian")
    every = every_model_answer({"a": m, "b": replace(m, outcome="Revenue")}, moved(sample))
    assert every["verdict"] == "agree"


def test_an_unchanged_budget_isnt_a_disagreement(sample):
    every = every_model_answer({n: sample.get(n) for n in sample.names}, {})
    assert every["verdict"] == "no change"


# ---------------------------------------------------------------- 49: net of the extra spend

def test_extra_spend_is_taken_off_and_a_losing_plan_doesnt_read_as_a_gain(sample):
    r = sample.get("meridian")
    out = r.run_scenario({"tv": r.channels["tv"].spend + 50_000})
    assert out["total_change"] == pytest.approx(40_442, abs=1)
    assert out["spend_change"] == pytest.approx(50_000)
    assert out["net_change"] == pytest.approx(out["total_change"] - 50_000)
    assert out["net_change"] < 0
    lo, hi = out["total_change_ci"]
    assert out["net_change_ci"] == pytest.approx([lo - 50_000, hi - 50_000])
    assert out["probability_change_positive"] == 1.0
    assert out["probability_net_positive"] < 0.5
    note = out["net_note"]
    assert "50,000" in note and "before" in note and "probability_net_positive" in note


def test_a_cut_adds_back_what_it_saves(sample):
    r = sample.get("meridian")
    out = r.run_scenario({"tv": r.channels["tv"].spend - 50_000})
    assert out["net_change"] == pytest.approx(out["total_change"] + 50_000)
    assert "saved" in out["net_note"]


def test_a_budget_of_the_same_size_needs_no_note(sample):
    out = sample.get("meridian").run_scenario(moved(sample))
    assert out["spend_change"] == 0 and out["net_change"] == out["total_change"]
    assert out["probability_net_positive"] == out["probability_change_positive"]
    assert "net_note" not in out


def test_rounding_in_a_moved_budget_isnt_a_change_in_spend(sample):
    r = sample.get("meridian")
    b = moved(sample)
    assert r.run_scenario({**b, "tv": b["tv"] + 0.01})["spend_change"] == 0


def test_a_budget_that_isnt_a_number_is_refused_plainly(sample):
    from rapid_mmm.errors import UserValueError
    with pytest.raises(UserValueError, match="must be a number"):
        sample.get("hb").run_scenario({"tv": float("nan")})


def test_robyns_net_is_a_count_of_models(sample):
    r = sample.get("robyn")
    out = r.run_scenario({"tv": r.channels["tv"].spend + 50_000})
    assert out["models_with_net_gain"]["of"] == r.n_draws
    assert "models_with_net_gain" in out["net_note"] and "probability" not in out["net_note"]


def test_an_outcome_that_isnt_revenue_has_no_net(sample):
    """Orders can't have spend taken off them: say so, give no net figure."""
    r = replace(sample.get("meridian"), outcome="orders")
    out = r.run_scenario({"tv": r.channels["tv"].spend + 50_000})
    assert "net_change" not in out and "probability_net_positive" not in out
    assert "orders" in out["net_note"] and "50,000" in out["net_note"]


def test_the_models_are_judged_on_the_net_when_spend_changes(sample):
    """Every model says revenue rises with $50k more on TV, and that it
    doesn't pay for itself: that is one direction, and it is a loss."""
    s = spend(sample)
    every = every_model_answer({n: sample.get(n) for n in sample.names}, {"tv": s["tv"] + 50_000})
    assert all(r["total_change"] > 0 > r["net_change"] for r in every["models"])
    assert every["verdict"] in ("agree", "same direction, not certain")
    assert "lose" in every["text"] and "extra spend" in every["text"]


# ---------------------------------------------------------------- 2: the sample says it is the sample

ANSWERS = {
    "summary": lambda: server.get_model_summary(),
    "roi": lambda: server.get_channel_roi("tv"),
    "contribution": lambda: server.get_channel_contribution(),
    "creative": lambda: server.get_creative_effectiveness(),
    "scenario": lambda: server.run_budget_scenario({"tv": 1000.0}),
    "optimiser": lambda: server.optimize_budget(),
    "design": lambda: server.design_experiment(channel="tv", weeks=6),
    "health": lambda: server.get_model_health(),
    "compare": lambda: server.compare_models(),
}


@pytest.mark.parametrize("name", ANSWERS)
def test_every_answer_from_the_bundled_sample_says_so(default_sample, name):
    out = ANSWERS[name]()
    assert "business F" in out["sample_note"] and "MMM_DATA_DIR" in out["sample_note"]
    assert next(iter(out)) == "sample_note"


def test_a_folder_the_user_named_gets_no_sample_note(monkeypatch):
    monkeypatch.delenv("MMM_MODELS", raising=False)
    monkeypatch.setenv("MMM_DATA_DIR", str(SAMPLE_A_DIR))
    server.get_models.cache_clear()
    try:
        assert "sample_note" not in server.get_channel_roi("tv")
        assert "sample_note" not in server.run_budget_scenario({"tv": 1000.0})
    finally:
        server.get_models.cache_clear()
