"""Two dashboard takeaways that said "every" about things they hadn't looked at.

- "Every channel's next unit of spend still returns more than it costs"
  counted a channel with no marginal ROI as one that pays back.
- "Every model predicts / Both models predict the held-out weeks better
  than a forecast ... with no media" left out the models that couldn't be
  compared with the benchmark, so "every" meant "every one I could check".

Sample A's three models, with a stand-in benchmark that Robyn can't be
compared with (it reports only its test weeks, and the stand-in has no
weekly forecast rows to rescore).
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from dashboard_helpers import node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm import dashboard, i18n
from rapid_mmm.evidence import Benchmark
from rapid_mmm.models import ModelSet

DATA = Path(__file__).resolve().parent.parent / "data"
EVERY = "Every channel's next unit of spend still returns more than it costs."


@pytest.fixture(scope="module")
def ms():
    return ModelSet.from_env({"MMM_DATA_DIR": str(DATA)})


@pytest.fixture(scope="module")
def payload(ms):
    return dashboard.build_payload(ms)


def with_mroi(payload: dict, values) -> dict:
    """A copy of the payload with each (model, channel)'s marginal ROI set
    by `values(model, channel, mroi)`."""
    p = copy.deepcopy(payload)
    for m, block in p["per_model"].items():
        for ch, row in block["roi"].items():
            row["mroi"] = values(m, ch, row["mroi"])
    return p


def bench(mape: float) -> Benchmark:
    return Benchmark(model_name="b", engine="", outcome="revenue", currency="USD",
                     holdout_window={"dates": [["2026-05-04", "2026-06-29"]]},
                     primary={"label": "ARIMAX", "exog": ["price"],
                              "fit": {"test": {"mape": mape, "r_squared": 0.3}}},
                     secondary=None)


def benchmark_line(ms, names, mape) -> tuple[str, dict]:
    sub = ModelSet({m: ms.models[m] for m in names}, {"b": bench(mape)})
    row = dashboard.build_payload(sub)["evidence"]["benchmarks"][0]
    return row["takeaway"], {m: a["verdict"] for m, a in row["models"].items()}


# ------------------------------------------------------------- marginal ROI

def test_every_channel_is_said_only_when_every_channel_has_a_marginal_roi(ms, payload):
    all_above = with_mroi(payload, lambda m, ch, v: 1.5)
    assert dashboard.takeaways(ms, all_above)["mroi"] == EVERY


def test_a_channel_with_no_marginal_roi_isnt_counted_as_paying_back(ms, payload):
    """The channels below 1 lose their marginal ROI: nothing is below 1 any
    more, but nothing is known about them either."""
    below = {(m, ch) for m, b in payload["per_model"].items() for ch, r in b["roi"].items()
             if r["mroi"] is not None and r["mroi"] < 1}
    assert ("meridian", "tv") in below                       # the fixture has something to hide
    p = with_mroi(payload, lambda m, ch, v: None if (m, ch) in below else v)
    line = dashboard.takeaways(ms, p)["mroi"]
    assert not line.startswith("Every channel") and "Every channel's" not in line
    assert "No marginal ROI for TV in Meridian; TV in Robyn" in line
    assert "returns more than it costs" in line               # still true of the ones measured


def test_channels_below_one_are_named_and_so_are_the_ones_with_none(ms, payload):
    p = with_mroi(payload, lambda m, ch, v: None if (m, ch) == ("pymc", "search") else v)
    line = dashboard.takeaways(ms, p)["mroi"]
    assert "TV in Meridian; TV in Robyn." in line             # as before
    assert line.endswith("No marginal ROI for Search in PyMC.")


def test_with_no_marginal_roi_at_all_nothing_is_claimed(ms, payload):
    line = dashboard.takeaways(ms, with_mroi(payload, lambda m, ch, v: None))["mroi"]
    assert "returns more than it costs" not in line and "Every" not in line
    assert line == "No model gives a marginal ROI, so whether the next unit of spend pays back isn't known."


# ---------------------------------------------------------------- benchmark

def test_a_model_that_cant_be_compared_stays_in_the_sentence(ms):
    line, verdicts = benchmark_line(ms, ("meridian", "pymc", "robyn"), 0.14)
    assert verdicts == {"meridian": "better", "pymc": "better", "robyn": "not comparable"}
    assert not line.startswith(("Every model", "Both models"))
    assert line.startswith("Meridian and PyMC predict the held-out weeks better than a forecast")
    assert line.endswith("Robyn couldn't be compared with it (its row says why).")


def test_both_and_every_are_said_when_all_were_compared(ms):
    line, verdicts = benchmark_line(ms, ("meridian", "pymc"), 0.14)
    assert set(verdicts.values()) == {"better"}
    assert line.startswith("Both models predict the held-out weeks better") and "compared with it" not in line


def test_one_better_model_beside_one_not_compared_isnt_the_whole_story(ms):
    line, verdicts = benchmark_line(ms, ("meridian", "robyn"), 0.14)
    assert verdicts == {"meridian": "better", "robyn": "not comparable"}
    assert line.startswith("Meridian predicts the held-out weeks better")
    assert line.endswith("Robyn couldn't be compared with it (its row says why).")


def test_a_model_that_doesnt_beat_it_is_named_and_so_is_the_one_not_compared(ms):
    line, verdicts = benchmark_line(ms, ("meridian", "pymc", "robyn"), 0.05)
    assert verdicts["robyn"] == "not comparable" and "better" not in verdicts.values()
    assert line.startswith("Meridian and PyMC do not beat a forecast")
    assert line.endswith("Robyn couldn't be compared with it (its row says why).")


def test_when_none_can_be_compared_no_reason_is_made_up(ms):
    """The old line said none "held out the same weeks": Robyn's reason here
    is that the benchmark has no weekly rows to rescore on its test weeks."""
    line, verdicts = benchmark_line(ms, ("robyn",), 0.14)
    assert verdicts == {"robyn": "not comparable"}
    assert line == "Robyn couldn't be compared with the benchmark (its row says why)."


LEFT_OUT = {
    "en": "{} couldn't be compared with a forecast that uses no media, so this verdict leaves that check out. "
          "The Other evidence tab says why.",
    "fr": "{} n'a pas pu être comparé à une prévision sans médias : ce verdict n'en tient donc pas compte. "
          "L'onglet « Autres éléments » indique pourquoi.",
}


@pytest.mark.parametrize("lang", LEFT_OUT)
def test_a_verdict_that_leaves_the_forecast_out_says_so(node, ms, tmp_path, lang):  # noqa: F811
    """It may only look better for that (issue 177). A model that was compared doesn't say it, and nor does a page
    without a forecast."""
    def health(benchmarks: dict) -> list[str]:
        with i18n.use(lang):
            page = dashboard.write_page(dashboard.build_payload(ModelSet(ms.models, benchmarks)), tmp_path,
                                        texts=dashboard.page_texts([lang], {}, lang))
        return [" ".join(x.split()) for x in read_page(node, page, query=f"lang={lang}")["tabs"]["health"]["visible"]]
    said = " ".join(health({"b": bench(0.14)}))
    assert LEFT_OUT[lang].format("Robyn") in said
    assert not any(LEFT_OUT[lang].format(name) in said for name in ("Meridian", "PyMC"))
    assert LEFT_OUT[lang].split("{}")[1] not in " ".join(health({}))
