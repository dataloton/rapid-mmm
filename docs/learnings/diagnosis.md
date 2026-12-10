# Data diagnosis

Lessons from building `diagnose_data` (v0.9.1 Phase 2,
[plan](../fitting_plans/phase2_diagnosis.md)).

## The checks live in the package; the scripts wrap them

`scripts/data_checks.py`, the anomaly rule (`scripts/business_d_anomalies.py`)
and business E's readout checks moved into `rapid_mmm.diagnose` (`panel`,
`anomalies`, `readout`). The scripts keep their command lines and call the
package. `tests/test_diagnose.py::test_moved_checks_still_write_the_committed_outputs`
reruns each and compares with the committed outputs:

- `readout_checks.json` byte for byte;
- `anomaly_check.json` as text;
- `checks.json` `main` as JSON.

So a later change to a check can't move a committed number unnoticed. The
anomaly rule now takes its controls as an argument. Business E's script
still sets `business_d_anomalies.CONTROLS`, which the wrapper reads when it
is called.

## A short-adstock mediator rule misses a slow brand stock

The mediator check regresses each control, within geo, on the channels'
spend, adstocked at decay 0.5 and lagged 0–4 weeks. It warns at R² ≥ 0.3,
a threshold fixed on 2026-12-10 before it was computed on business D.

- **Business E:** it flags organic search clicks (0.51) and app penetration
  (0.70). It also flags price (0.61) and distribution (0.48). Those are
  planned alongside media, not on the path from media to sales, which is
  why the wording offers both readings.
- **Business D:** it misses awareness (0.13), the mediator planted there.
  D's awareness is a slow stock (decay per week well under 0.5, built over
  months), and a short adstock can't reproduce it.

Silence on brand health isn't a clean bill. A strict xfail
(`test_business_d_awareness_is_found_undeclared`) records the miss. A
longer memory is the obvious change, but it is a threshold decision, and
it was not made after seeing the 0.13.

## The readout's pre-period rule decides the drift

Business E's readout checks use the dataset's own pre-period. That is the
last 8 weeks of the 40 before the test, skipping the weeks around year end
(week index mod 52 outside 2–42). The tool has no such rule for an
arbitrary dataset, so it skips the weeks flagged by the holiday control.

On E's search test, the pre-period drift moved from −2.37% (own rule) to
−0.01% (holiday weeks), and the pre-trend flag went with it. The readout is
still flagged for two other reasons:
- its measured window was revised (8 → 10 weeks);
- organic search clicks moved (z 3.48).

Organic clicks rising while paid search is paused may be the test's own
effect rather than a confounder. The check is a screen; read the flagged
readout before acting on it.

## Only a declared driver explains an anomaly, and only a low one

The first version let any control at its lowest 5% "explain" an event. It
explained away both of business D's planted anomalies. The +44% Calgary
spike was "explained" by a low promotion ACV, though a low driver can't
raise sales.

Now two conditions must hold. The driver must be declared under
`diagnosis.drivers` (OSA, distribution). The event must be low, as a
stock-out lowers sales. Every control still enters the anomaly regression.

## Fit configs resolve `csv_path` differently

- hb resolves `csv_path` against the config's folder (`../weekly.csv`).
- PyMC-Marketing and Meridian resolve it against the working folder
  (`data/business_d/weekly.csv`).

The diagnosis tries the config's folder first, then the working folder. It
also reads Meridian's `coord_to_columns` layout, so strict mode works with
every engine's config.
