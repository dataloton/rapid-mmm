"""Each engine's code default for target_accept equals its sample config's
(2026-12-11: the planted checks had copied hb's old code default, 0.9,
while every shipped config sampled at 0.95). A fit without a value must
sample at the value the shipped configs use."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _target_accept(path: Path) -> float:
    return json.loads(path.read_text(encoding="utf-8"))["sampling"]["target_accept"]


def test_hb_default_is_the_sample_configs():
    from rapid_mmm import hb_export

    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_hb_data as gen

    sample = _target_accept(ROOT / "data" / "hb" / "hb_config.json")
    assert gen.SAMPLE_SAMPLING["target_accept"] == sample
    cfg = json.loads((ROOT / "data" / "hb" / "hb_config.json").read_text(encoding="utf-8"))
    cfg["sampling"] = {k: v for k, v in cfg["sampling"].items() if k != "target_accept"}
    spec = hb_export.parse_hb_config(cfg, ROOT / "data" / "hb")
    assert spec["sampling"]["target_accept"] == sample


def test_pymc_default_is_the_sample_configs():
    from rapid_mmm import pymc_export

    sample = _target_accept(ROOT / "examples" / "pymc_config.example.json")
    seen = {}

    class FakeMMM:
        class idata:
            attrs: dict = {}

        def fit(self, X, y, **kw):
            seen.update(kw)

    pymc_export._sample(FakeMMM(), None, None, {"sampling": {"chains": 1}})
    assert seen["target_accept"] == sample
    # A config's own value still wins.
    pymc_export._sample(FakeMMM(), None, None, {"sampling": {"chains": 1, "target_accept": 0.8}})
    assert seen["target_accept"] == 0.8


# Every example and sample config: the examples, the hb sample dataset and
# the sample businesses' fit configs.
CONFIGS = [*ROOT.glob("examples/*.json"), ROOT / "data" / "hb" / "hb_config.json",
           *ROOT.glob("data/business_*/configs/*.json")]

# Configs that differ from the default on purpose, with the value approved.
# Business C's hb refit: tune 3000 and target_accept 0.99, because the default
# failed the health standard there (DECISIONS.md, "hb on business C").
DELIBERATE = {"data/business_c/configs/hb_tuned.json": 0.99}


ENGINES = {"hb": "hb", "pymc": "pymc", "pymc_marketing": "pymc", "pymc-marketing": "pymc"}


def _engine(path: Path, config: dict) -> str | None:
    """The config's own "engine" key when it has one, else its file name."""
    if config.get("engine"):
        return ENGINES.get(str(config["engine"]).lower())
    name = path.name
    return "hb" if name.startswith("hb") else "pymc" if name.startswith("pymc") else None


def test_every_example_and_sample_config_samples_at_its_engines_default():
    from rapid_mmm import hb_export, pymc_export

    default = {"hb": hb_export.DEFAULT_TARGET_ACCEPT, "pymc": pymc_export.DEFAULT_TARGET_ACCEPT}
    checked, wrong = [], []
    for path in CONFIGS:
        config = json.loads(path.read_text(encoding="utf-8"))
        sampling = config.get("sampling") or {}
        if "target_accept" not in sampling:
            continue
        rel = path.relative_to(ROOT).as_posix()
        engine = _engine(path, config)
        assert engine, (f"{rel} sets target_accept but its engine isn't known from its "
                        f"'engine' key or its name")
        checked.append(rel)
        if sampling["target_accept"] != default[engine] and DELIBERATE.get(rel) != sampling["target_accept"]:
            wrong.append((rel, sampling["target_accept"], default[engine]))
    assert not wrong, f"config, its value, its engine's default: {wrong}"
    assert len(checked) >= 20, checked     # the 20 configs that set it on 2026-12-11


def test_engine_key_wins_over_the_file_name():
    assert _engine(Path("hb_x.json"), {"engine": "pymc"}) == "pymc"
    assert _engine(Path("pymc_x.json"), {"engine": "hb"}) == "hb"
    assert _engine(Path("pymc_x.json"), {}) == "pymc"
    assert _engine(Path("x.json"), {"engine": "robyn"}) is None


# The one documented exception: the generator's recovery-seed configs keep
# 0.9. Raising it would change the generated recovery datasets' configs (a
# data change), so it was kept on 2026-12-11 (DECISIONS.md, "Planted checks
# sample at each engine's product default"). This pins it so a change is
# seen and decided, not drifted into.
RECOVERY_EXCEPTION = 0.9


def test_recovery_seed_generator_keeps_its_documented_exception(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_hb_data as gen

    cfg = gen.write_dataset(gen.simulate(gen.RECOVERY_SEEDS["no_synergy"]), tmp_path)
    assert cfg["sampling"]["target_accept"] == RECOVERY_EXCEPTION
