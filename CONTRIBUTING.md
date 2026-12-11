# Contributing to Rapid MMM

Thank you for considering a contribution. I maintain Rapid MMM on my own,
so a clear issue or a small, well-tested pull request helps most. Please
read this page and the [code of conduct](CODE_OF_CONDUCT.md) first.

- **Conduct reports:** privately, by email to youssef.hakim.ca@gmail.com.
- **Security problems:** privately, through the Security tab's
  **Report a vulnerability** ([SECURITY.md](SECURITY.md)), never in a
  public issue.

## Setup

Rapid MMM needs Python 3.12 or 3.13.

```powershell
git clone https://github.com/dataloton/rapid-mmm.git
cd rapid-mmm
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

On macOS or Linux, use `python3.12 -m venv .venv` and
`source .venv/bin/activate` instead. To fit models, install an engine's
extra. Some engines can't share an environment
([which extras can share one](docs/engines.md#which-extras-can-share-an-environment)).

## Running the tests

`pytest` runs the default suite: fast, with no modelling library needed.
The slow real fits run only when asked for, with a marker:

| Marker | Needs | Runs |
| --- | --- | --- |
| `-m hb` | PyMC | the hb engine on simulated data, checking it recovers the truth |
| `-m arima` | statsmodels | a real ARIMA benchmark fit |
| `-m robyn` | R with Robyn and nevergrad | a tiny real Robyn fit |
| `-m meridian` | Google Meridian (needs AVX2) | a tiny real Meridian fit |
| `-m pymc` | PyMC-Marketing | a tiny real PyMC-Marketing fit |
| `-m pymc_fit` | PyMC-Marketing | the planted check of the in-model experiment: four full fits on simulated data, opt-in even where PyMC-Marketing is installed |
| `-m pyfixest` | PyFixest | the real difference-in-differences |
| `-m causalpy` | CausalPy | a real synthetic control fit |

`meridian` and `pymc` tests also run in a plain `pytest` wherever their
engine is installed, and skip where it isn't. A test that needs a
git-ignored file skips with the reason where the file is absent, as in CI.

Before you open a pull request, run the default suite from a fresh clone
of your branch, so nothing passes only because of files on your machine.

## A new test must fail once

Before trusting a new test, make it fail on purpose: run it against the
code before your fix, or break the thing it checks (for example, change
the formula it tests), and see it fail. Then restore the code and see it
pass. A test that has never failed may not be able to. Say in the pull
request how you made it fail.

The same goes for thresholds and pass criteria: fix them before you look
at results, and never change a seed, a threshold or the synthetic data to
make a test pass without saying so in the pull request. When a fix is
needed, say whether it is a code fix, a data change or a test change.

## Synthetic data only, never client data

Every dataset in this repository is synthetic or public. Never commit
client data, client names (even as an example), or anything derived from
them: no exports, no screenshots, no figures. Also no absolute local
paths, such as a path from a drive letter or your home folder; exports
record paths relative to the repository. The release checks scan for
these, and a pull request that adds any will be closed.

## Proposing a dataset or an engine

Open an issue first (the feature request form), before writing code.

- **A dataset:** say what it tests that the current businesses
  ([docs/datasets](docs/datasets/)) don't. A synthetic dataset needs its
  generator, a fixed seed and the truth computed the way the exporters
  compute ROI (switch-off, same weeks and regions), with a test that
  checks it. Print the generator's scale (revenue, media share, noise,
  ROIs) before writing any files.
- **An engine:** it must export to the shared format
  ([Using your own model](docs/engines.md#using-your-own-model)), match
  the library's own ROI and marginal ROI, label anything it can't do (for
  example a holdout that isn't clean), and come with a tiny real fit
  behind its own `pytest` marker.

Decisions are recorded in [DECISIONS.md](docs/DECISIONS.md) and lessons
in [LEARNINGS.md](docs/LEARNINGS.md); check both before reopening a
settled choice.

## Commit style

- One change per commit, with a subject that says what it does, in the
  imperative ("Add the CRV3 skip for one treated geo", not "Added" or
  "Fixes").
- Commit with your GitHub noreply email. No attribution or co-author
  trailers for tools.
- A fix, workaround or design decision adds a line to
  [LEARNINGS.md](docs/LEARNINGS.md) in the same commit.
- Pull requests go into `main` and merge only with CI green.
