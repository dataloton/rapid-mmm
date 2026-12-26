"""How often the mediator rule fires on a control media have nothing to do with.

    python scripts/mediator_chance.py

The rule (`confounding.mediators` in rapid_mmm.diagnose) explains each
control with lags 0-4 of every channel after carryover 0.5 and warns at
R² >= 0.3. Here media and control are simulated apart from each other, so
every warning is chance. "Persistence" is how much a week resembles the
last one: 0 has no memory, prices and the economy are near 1. The table in
docs/learnings/diagnosis.md comes from this script (seed 0; 1,000
simulations a line for one series, 40 for twelve regions). It reads no
data, and no truth file.
"""
import numpy as np

from rapid_mmm.diagnose.checks import MEDIATOR_R2, _adjusted

SEED, RUNS, RUNS_BY_REGION = 0, 1000, 40
PERSISTENCE = (0, .5, .8, .95, .99)
CASES = [(1, c, t) for t in (52, 104, 156) for c in (3, 4, 6)] + [(12, c, t) for t in (104, 156) for c in (3, 6)]


def remember(x: np.ndarray, share: float) -> np.ndarray:
    """Add ``share`` of each week to the next, along the first axis (weeks)."""
    for t in range(1, len(x)):
        x[t] += share * x[t - 1]
    return x


def r2(y: np.ndarray, x: np.ndarray) -> float:
    left = y - x @ np.linalg.lstsq(x, y, rcond=None)[0]      # both are centred by region already
    return 1 - (left ** 2).sum() / (y ** 2).sum()


def simulate(rng, runs: int, regions: int, channels: int, weeks: int, rho: float) -> list[float]:
    """The plain R² of each run. All runs are drawn together, for speed."""
    media = np.clip(remember(rng.normal(size=(weeks, runs, regions, channels)), .3) + 1, 0, None)
    carried = remember(media, .5)
    lags = np.concatenate([carried[4 - k:weeks - k] for k in range(5)], axis=-1)
    control = remember(rng.normal(size=(weeks, runs, regions)), rho)[4:]
    lags, control = lags - lags.mean(0), control - control.mean(0)
    return [r2(control[:, i].reshape(-1), lags[:, i].reshape(-1, 5 * channels)) for i in range(runs)]


def main() -> None:
    rng = np.random.default_rng(SEED)
    for regions, channels, weeks in CASES:
        for rho in PERSISTENCE:
            got = simulate(rng, RUNS if regions == 1 else RUNS_BY_REGION, regions, channels, weeks, rho)
            line = (f"regions {regions:2}  channels {channels}  weeks {weeks:3}  persistence {rho:4}: "
                    f"plain {np.mean([v >= MEDIATOR_R2 for v in got]):4.0%}")
            if regions == 1:
                adjusted = [_adjusted(v, weeks - 4, 5 * channels) for v in got]
                line += ("  adjusted: not judged" if adjusted[0] is None
                         else f"  adjusted {np.mean([v >= MEDIATOR_R2 for v in adjusted]):4.0%}")
            print(line, flush=True)


if __name__ == "__main__":
    main()
