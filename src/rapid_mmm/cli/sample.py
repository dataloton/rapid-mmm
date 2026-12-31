"""rapid-mmm sample and rapid-mmm start: a first look, with no fitting.

    rapid-mmm sample    the bundled sample's models compared channel by
                        channel, and its evidence grades
    rapid-mmm start     doctor (in brief), then the sample, then what to do
                        next: connect an AI app, or set up your own data.
                        The first time, the setup wizard opens instead

The sample is business F, whatever MMM_DATA_DIR or MMM_MODELS say: it is
read from the package, and the numbers come from the same functions the
tools use (`compare.compare_models`, `grading.grade_models`), so the
command can't show a figure the tools wouldn't. No engine is imported.

The grades need numpy and pandas (the diagnose extra). Without them the
comparison still shows and the grades are listed as left out, with the
install command. The grade files go to rapid-mmm's user folder, never
beside the sample.
"""

from __future__ import annotations

from pathlib import Path

from .. import errors
from ..errors import require_extra
from ..grades import FIX_NONE
from ..models import DEFAULT_DATA_DIR
from . import doctor
from .common import end_block, opened_wizard, parser

SAMPLE = "business_f"
VERDICTS = {"agree": "the models agree", "disagree": "the models disagree",
            "inconclusive": "the comparison is inconclusive"}
INTRO = ("The sample is business F, a made-up Canadian business: 4 channels, 12 regions, 156 weeks. "
         "PyMC-Marketing, hb (Rapid MMM's own engine) and Google Meridian were each fitted on the same "
         "weekly data. "
         "Nothing is fitted now: these are their saved results, read from the package.")
# Each next step, by the subcommand it names: shown only once that
# subcommand exists, so the screen never sends anyone to a command that
# isn't there. The second text is what to say until then.
NEXT = {
    "connect": ("ask an AI app about these models: rapid-mmm connect claude-desktop "
                "(or claude-code, cursor or antigravity)",
                "ask an AI app about these models: "
                "https://github.com/dataloton/rapid-mmm#quick-start"),
    "init": ("set up your own data: rapid-mmm init your_data.csv",
             f"fit your own data: {errors.DOCS}/engines.md"),
}


def next_steps() -> list[str]:
    from . import SUBCOMMANDS
    steps = [ready if name in SUBCOMMANDS else until for name, (ready, until) in NEXT.items()]
    return [steps[0], *(f"or {s}" for s in steps[1:])]


def comparison() -> dict:
    """compare_models on the bundled sample, as the tool computes it."""
    from ..compare import compare_models
    from ..models import ModelSet, read_models_json
    models = ModelSet.load(read_models_json(DEFAULT_DATA_DIR / "models.json"))
    return compare_models({name: models.get(name) for name in models.names}, evidence=models.evidence)


def render_comparison(c: dict) -> str:
    width = max(len(m["model"]) for m in c["models"]) + 1
    out = ["Models"]
    out += [f"  {m['model']:<{width}} {m['engine']}: {m['health_verdict']}" for m in c["models"]]
    # Robyn's interval is a spread of models, not a posterior: said only
    # when a Robyn model is shown.
    robyn = any("robyn" in str(m.get("engine") or "").lower() for m in c["models"])
    out += ["",
            "ROI by channel: the outcome lost if the channel were switched off, per unit of its",
            "spend, with each model's interval"
            + (" (Robyn's is the range across the models it kept)" if robyn else "")]
    for row in c["channels"]:
        out.append(f"  {row['channel']}: {VERDICTS.get(row['verdict'], row['verdict'])}")
        for name, m in row["models"].items():
            interval = (f"  ({m['roi_ci'][0]:.2f} to {m['roi_ci'][1]:.2f})" if m.get("roi_ci") else "")
            out.append(f"    {name:<{width}} {m['roi']:.2f}{interval}")
        out.append(f"    {row['reason']}")
    out += ["", "In short", c["summary"]]
    return "\n".join(out)


def grade() -> tuple[dict, Path]:
    """grade_models on the bundled sample, and the folder its files went to."""
    from ..grading import grade_models
    out_dir = errors.user_data_dir() / SAMPLE / "grades_output"
    return grade_models(dataset=str(DEFAULT_DATA_DIR), out_dir=str(out_dir)), out_dir


def render_grades(result: dict) -> str:
    out = ["Evidence grades, A (best) to D: how far each channel's numbers can be trusted",
           f"  {'channel':<10} {'ROI':<5} {'curve':<6} {'share of spend':<15} what would raise it"]
    for row in result["where_to_start"]:
        head = result["headline"].get(row["channel"], {})
        out.append(f"  {row['channel']:<10} {row.get('roi_grade') or '-':<5} "
                   f"{head.get('curve_grade') or '-':<6} {row['spend_share']:<15.0%} {row['action'] or FIX_NONE}")
    healthy = result.get("healthy_models") or []
    out.append(f"  Each grade is the lowest over the models that pass health ({', '.join(healthy)}).")
    return "\n".join(out)


def show() -> tuple[list[tuple[str, Path]], list[str]]:
    """Print the sample. Returns what was made and what was left out."""
    print(INTRO)
    print()
    print(render_comparison(comparison()))
    print()
    made, left_out = [], []
    try:
        require_extra("diagnose", "the sample's evidence grades")
        # Measured 2026-12-23: 17 to 19 s on my laptop. Promise only "under a
        # minute"; tests/test_cli_sample.py checks the wording, and times the
        # run only under pytest -m timing.
        print("Grading the sample (under a minute)...", flush=True)
        result, out_dir = grade()
    except ImportError as exc:
        missing = errors.from_exception(exc, "the sample's evidence grades")
        if missing is None:
            raise
        # The comparison above needs no extra; the grades do. Say so in the
        # same three parts as any error, and carry on: this isn't a failure.
        print("The evidence grades aren't shown:")
        print(missing.message)
        left_out.append("the evidence grades (see above for the one command that adds them)")
    else:
        print(render_grades(result))
        made = [("Grades", out_dir / "grades.json"), ("Grade summary", out_dir / "grades_summary.md")]
    print()
    return made, left_out


def main(argv: list[str] | None = None) -> int:
    p = parser("sample", "The bundled sample's models compared, and its evidence grades. "
                         "Nothing is fitted.", "rapid-mmm sample")
    p.parse_args(argv)
    made, left_out = show()
    print(end_block(made, "\n      ".join(next_steps()),
                    nothing="nothing: the comparison only reads", left_out=left_out))
    return 0


def main_start(argv: list[str] | None = None) -> int:
    p = parser("start", "A first look: what works on this computer, the sample models compared "
                        "and graded, and what to do next. The first time, it opens the setup wizard instead.",
               "rapid-mmm start")
    p.parse_args(argv)
    if opened_wizard():
        return 0
    facts = doctor.gather()
    print("Step 1 of 2: this computer (rapid-mmm doctor has the detail)")
    brief, fixes = doctor.brief(facts)
    print(brief)
    print()
    print("Step 2 of 2: the sample models, with no fitting")
    made, left_out = show()
    steps = next_steps()
    if fixes:
        steps.insert(0, "do the first fix above (rapid-mmm doctor lists them again), then:")
    print(end_block(made, "\n      ".join(steps),
                    nothing="nothing: the comparison only reads", left_out=left_out))
    return 0 if doctor.core_works(facts) else 1
