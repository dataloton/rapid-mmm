"""A design with a rope but no expected effect: the false positive rate
is simulated on every null draw, never quoted from one.

Before v0.12 the design passed ``[0.0]`` as the expected effect, and the
simulation ran min(null draws, effect draws) = 1 time, so the false
positive rate it printed was 0% or 100%.
"""
import random
from pathlib import Path

import pytest

from rapid_mmm import placebo
from rapid_mmm.design import design_experiment
from rapid_mmm.geo_data import load_workspace_panel
from rapid_mmm.models import ModelSet, read_models_json

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def null_draws(n=400, seed=1):
    rng = random.Random(seed)
    return [rng.gauss(0.0, 3.0) for _ in range(n)]


def test_no_expected_effect_simulates_the_null_on_every_draw():
    theta, sds = null_draws(), [1.0] * 6
    oc = placebo.operating_characteristics(theta, sds, [], rope=2.0, seed=0)
    assert oc["simulations"] == 400
    # Draws from N(0, 3) against a rope of 2: some are called, most aren't.
    assert 0.0 < oc["false_positive_rate"] < 1.0
    # With equal fold sds and no centre noise the null decisions don't
    # depend on the effect draws at all, so the rate is the one a full
    # simulation gives.
    full = placebo.operating_characteristics(theta, sds, [-50.0] * 400, rope=2.0, seed=0)
    assert oc["false_positive_rate"] == full["false_positive_rate"]
    assert oc["null_indeterminacy"] == full["null_indeterminacy"]
    # Nothing is said about the alternative.
    for key in ("assurance", "assurance_right_sign", "alternative_indeterminacy",
                "alternative_called_null"):
        assert oc[key] is None, key
    assert oc["alternative_simulations"] == 0


def test_fewer_effect_draws_than_null_draws_dont_cut_the_null_simulation():
    theta, sds = null_draws(), [1.0] * 6
    oc = placebo.operating_characteristics(theta, sds, [-50.0] * 100, rope=2.0, seed=0)
    assert oc["simulations"] == 400 and oc["alternative_simulations"] == 100
    full = placebo.operating_characteristics(theta, sds, [-50.0] * 400, rope=2.0, seed=0)
    assert oc["false_positive_rate"] == full["false_positive_rate"]
    assert oc["assurance"] > 0.99


@pytest.mark.parametrize("theta, effects", [([0.5], []), ([0.5], [-50.0]),
                                            (null_draws(50), [-50.0])])
def test_a_rate_is_never_quoted_from_one_simulation(theta, effects):
    with pytest.raises(ValueError, match="one simulation"):
        placebo.operating_characteristics(theta, [1.0] * 6, effects, rope=2.0, seed=0)


def test_equal_length_results_are_unchanged():
    """With null and effect draws of the same length the simulation draws
    in the order it did before this change (recomputed here by hand, not
    stored values)."""
    theta, sds = null_draws(), [1.0, 2.0, 0.5, 1.5, 3.0, 1.0]
    rng = random.Random(5)
    eff = [rng.gauss(-6.0, 2.0) for _ in range(400)]
    oc = placebo.operating_characteristics(theta, sds, eff, rope=2.0, seed=3, center_noise=True)
    # Recomputed by hand, in the order the paper's Algorithm 1 draws.
    rng = random.Random(3)
    e = list(eff)
    rng.shuffle(e)
    nulls, alts = [], []
    for i in range(400):
        sd = rng.choice(sds)
        c0 = theta[i] + rng.gauss(0.0, sd)
        c1 = e[i] + theta[i] + rng.gauss(0.0, sd)
        nulls.append(placebo.rope_decision(c0, sd, 2.0))
        alts.append(placebo.rope_decision(c1, sd, 2.0))
    assert oc["false_positive_rate"] == sum(x in ("positive", "negative") for x in nulls) / 400
    assert oc["assurance"] == sum(x in ("positive", "negative") for x in alts) / 400
    assert oc["assurance_right_sign"] == sum(x == "negative" for x in alts) / 400
    assert oc["null_indeterminacy"] == sum(x == "indeterminate" for x in nulls) / 400
    assert oc["alternative_indeterminacy"] == sum(x == "indeterminate" for x in alts) / 400
    assert oc["null_correctly_null"] == sum(x == "null" for x in nulls) / 400
    assert oc["alternative_called_null"] == sum(x == "null" for x in alts) / 400


def test_reliability_without_an_effect_uses_every_simulation():
    rel = placebo.reliability(lambda s, n: (float((s * 37) % 11 - 5), 3.0), 104, 4,
                              [], 4.0, n_sims=600)
    oc = rel["operating_characteristics"]
    assert oc["simulations"] == 600 and oc["assurance"] is None
    assert 0.0 < oc["false_positive_rate"] < 1.0


def test_a_factorial_design_with_a_rope_and_no_synergy_model():
    """A model with no tv x search synergy gives no expected effect; with
    a rope given the design reports the false positive rate from all its
    simulations and no assurance."""
    every = ModelSet.load(read_models_json(DATA / "models.json")).models
    models = {"pymc": every["pymc"]}
    panel = load_workspace_panel(DATA / "business_c")
    d = design_experiment(models, panel, design="factorial", channels=["tv", "search"],
                          rope=50_000.0, n_sims=500, suggest=False)
    assert d["expected_effect"]["pooled"] is None      # the case under test
    oc = d["reliability"]["operating_characteristics"]
    assert oc["simulations"] == 500
    assert oc["assurance"] is None
    assert d["verdict"] == "not assessed"
    assert "only the false positive rate is known" in d["summary"]
    assert f"{oc['false_positive_rate']:.0%} false positive rate" in d["summary"]
    # Nothing is said about an assurance that wasn't simulated, and no
    # suggestions are promised when there are none.
    assert d["suggestions"] == []
    assert "unlikely to pin" not in d["summary"] and "assurance" not in d["summary"]
    assert "so the false positive rate rests on" in d["summary"]


def test_two_simulations_are_the_fewest_accepted():
    """The refusal is of one simulation, as its message says: two pass."""
    oc = placebo.operating_characteristics([0.1, 0.2], [1.0], [], rope=2.0, seed=0)
    assert oc["simulations"] == 2
    oc = placebo.operating_characteristics([0.1, 0.2], [1.0], [-50.0, -50.0], rope=2.0, seed=0)
    assert oc["alternative_simulations"] == 2


def test_unequal_lengths_with_centre_noise_keep_the_null_arm_whole():
    theta, sds = null_draws(), [1.0, 2.0]
    oc = placebo.operating_characteristics(theta, sds, [-50.0] * 100, rope=2.0, seed=0,
                                           center_noise=True)
    assert oc["simulations"] == 400 and oc["alternative_simulations"] == 100
    assert 0.0 < oc["false_positive_rate"] < 1.0 and oc["assurance"] > 0.99
