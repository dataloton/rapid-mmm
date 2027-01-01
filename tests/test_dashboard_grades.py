"""The dashboard's evidence view: each channel's four answers (0.12.1,
docs/design/grades_wording.md, approved 2026-12-21), read on the page as a
reader sees it (tests/js/page_text.js), at desktop and phone widths.

The dashboard keeps grades.json's own wording (the analyst surface,
decided 2026-12-14), with model and channel names as the page's labels;
the buying line and the standing line are the report's.

Needs Node (tests/dashboard_helpers.py): skipped without it unless
REQUIRE_NODE=1, as in CI.
"""

from __future__ import annotations

import json
import re
import shutil

import pytest

from dashboard_helpers import ROOT, embedded, node, read_page  # noqa: F401  (node is a fixture)
from rapid_mmm import dashboard, grades, grading
from rapid_mmm.dashboard import build_payload, load_run, write_page
from rapid_mmm.report.answers import STANDING_LINE

SETTINGS = ".{0,60}(?:effect_prior|geo_pooling|model_spec|plan_options)"
E = ROOT / "data" / "business_e" / "report.json"
F = ROOT / "data" / "business_f" / "report_2026-12-19.json"


def _page(tmp_path_factory, run_file, name):
    run = load_run(run_file)
    return write_page(build_payload(run.models, run.labels, run), tmp_path_factory.mktemp(name))


@pytest.fixture(scope="module")
def built_e(tmp_path_factory):
    return _page(tmp_path_factory, E, "e")


@pytest.fixture(scope="module")
def built_f(tmp_path_factory):
    return _page(tmp_path_factory, F, "f")


@pytest.fixture(scope="module")
def page_e(node, built_e):
    return read_page(node, built_e)


def _text(page, tab="grades"):
    return " ".join(page["tabs"][tab]["visible"])


def test_the_evidence_view_shows_online_videos_four_answers(page_e):
    assert page_e["tabs"]["grades"]["title"] == "Evidence grades"
    t = _text(page_e)
    for s in ("Online video · C, Unclear", STANDING_LINE,
              "Move spend at most 5% per quarter (default) until the next step is done.",
              "Did the model pass its checks?", "Can the data separate this channel?", "Do the models agree?",
              "Has a test confirmed it?", "Review: the holdout check wasn't run: the export has no holdout",
              "Set aside", "Start with: refit leaving out the last weeks, and check the forecast for them.",
              "Also needed:"):
        assert s in t, s


def test_the_evidence_view_names_models_and_channels_by_the_pages_labels(page_e):
    t = " ".join(page_e["tabs"]["grades"]["visible"] + page_e["tabs"]["grades"]["collapsed"])
    for key in ("hb_fit", "pymc_likelihood", "meridian_fit", "display_programmatic", "ooh_dooh",
                "streaming_video", " olv"):
        assert key not in t, key
    assert "Hierarchical Bayesian" in t or "HB" in t
    # What was found and the evidence are one click away, never missing.
    assert "ROI is too uncertain in" in t


def test_an_answer_above_the_grade_reads_nothing_needed(node, built_f):
    t = _text(read_page(node, built_f))
    assert "Paid social · B, Likely" in t
    assert "Move up to 15% per quarter (default), in steps, or run a test to unlock more." in t
    # Checks and data are A under a B grade: nothing needed there.
    block = t[t.index("Paid social · B, Likely"):]
    nxt = re.search(r" · [A-D], [A-Z]", block[len("Paid social · B, Likely"):])
    block = block[:len("Paid social · B, Likely") + nxt.start()] if nxt else block  # this card only
    assert block.index("Passed") < block.index("Nothing needed.") < block.index("Do the models agree?")
    # The answers at the grade keep their own fixes: exactly two rows need nothing.
    agree = block[block.index("Do the models agree?"):]
    assert "Nothing needed." not in agree
    assert block.count("Nothing needed.") == 2


def test_the_page_gives_the_reports_steps(built_f):
    """One action is one step, on the page as in the report: F's paid social
    has a single "Next step:" (review finding, 2026-12-21)."""
    g = embedded(built_f)["grades"]["channels"]["social"]
    assert g["steps"] == [["Next step:", "run a geo test on paid social. It would settle which model is closer "
                                         "and confirm the return."]]


def test_the_phone_layout_shows_the_same_words(node, built_e, page_e):
    narrow = read_page(node, built_e, narrow=True)
    assert narrow["tabs"]["grades"]["visible"] == page_e["tabs"]["grades"]["visible"]


def test_the_grade_note_carries_the_standing_line(page_e):
    assert STANDING_LINE in _text(page_e, "channels")


def test_the_payload_carries_the_four_answers_relabelled(built_e):
    g = embedded(built_e)["grades"]["channels"]["olv"]
    assert g["grade_words"] == "Unclear"
    assert [r["question"] for r in g["questions"]] == ["Did the model pass its checks?",
                                                       "Can the data separate this channel?",
                                                       "Do the models agree?", "Has a test confirmed it?"]
    assert all("olv" not in r["fix"] for r in g["questions"])
    assert g["buying_text"] == "Move spend at most 5% per quarter (default) until the next step is done."


def _at_d(base, hb_start):
    """Business F with every channel at D: both models' starting assumptions
    let media bring more than all of the revenue. PyMC-Marketing started from
    its own defaults, hb from ``hb_start``."""
    folder = base / "business_f"
    folder.mkdir()
    run = json.loads(F.read_text(encoding="utf-8"))
    manifest = json.loads((F.parent / "grading.json").read_text(encoding="utf-8"))
    manifest["models"] = {m: manifest["models"][m] for m in run["models"]}
    (folder / "grading.json").write_text(json.dumps(manifest), encoding="utf-8")
    shutil.copy2(F.parent / "weekly.csv", folder)
    for name in ("diagnosis", "configs", *run["models"]):
        shutil.copytree(F.parent / name, folder / name)
    for name, ci, plan in (("hb_fit", [0.24, 1.01], {"effect_prior": hb_start}),
                           ("pymc_fit", [1.83, 3.07], {"adstock": "geometric", "saturation": "logistic",
                                                       "geo_pooling": False, "effect_prior": "default"})):
        path = folder / name / "model_info.json"
        info = json.loads(path.read_text(encoding="utf-8"))
        info["notes"]["plan_options"] = {**(info["notes"].get("plan_options") or {}), **plan}
        path.write_text(json.dumps(info), encoding="utf-8")
        (folder / name / "prior_check.json").write_text(
            json.dumps({"gate": {"media_share": {"ci": ci, "median": sum(ci) / 2}},
                        "with_effect_prior_roi": {"in_use": name == "hb_fit" and hb_start == "roi", "own_spreads": False,
                                                  "passed": name != "hb_fit" or hb_start != "roi"}}), encoding="utf-8")
    grading.grade_models(dataset=str(folder), out_dir=str(folder / "grades"))
    run_file = folder / "report.json"
    run_file.write_text(json.dumps({"models": run["models"], "channel_labels": run["channel_labels"],
                                    "grades": "grades/grades.json"}), encoding="utf-8")
    return folder, dashboard.build(None, folder / "site", run=run_file, langs=["en", "fr"])


@pytest.fixture(scope="module")
def built_d(tmp_path_factory):
    """As from the configs that init wrote before 0.12.4."""
    return _at_d(tmp_path_factory.mktemp("d"), "default")


@pytest.fixture(scope="module")
def built_no_step(tmp_path_factory):
    """hb fails with the recommended starting assumptions."""
    return _at_d(tmp_path_factory.mktemp("no_step"), "roi")


@pytest.mark.parametrize("lang,step,raised", [
    ("en", "Refit the model with starting assumptions based on each channel's return.",
     "to raise it: refit the model with starting assumptions based on each channel's return"),
    ("fr", "Réajuster le modèle avec des hypothèses de départ fondées sur le rendement de chaque canal.",
     "pour le relever : réajuster le modèle avec des hypothèses de départ fondées sur le rendement de chaque canal")])
def test_the_page_words_the_starting_assumptions_step_without_its_settings(node, built_d, lang, step, raised):
    """grades.json names the settings to write after that D, for each engine
    (issue 175). This page can go to a client: neither what it shows nor its
    data names one, and it says once what both models need."""
    folder, page = built_d
    given = json.loads((folder / "grades" / "grades.json").read_text(encoding="utf-8"))["headline"]
    assert {(h["roi_grade"], h["questions"]["checks"]["fix"]) for h in given.values()} == {
        ("D", f"{grades.FIX_START} {grades.FIX_START_PYMC}")}
    read = read_page(node, page, f"?lang={lang}")
    seen = [s for tab in read["tabs"].values() for s in tab["visible"] + tab["collapsed"]]
    assert step in _text(read) and any(raised in s for s in seen)
    lead, first = embedded(page)["grades"]["channels"]["tv"]["steps"][0]
    assert (lead, first[0].upper() + first[1:]) == ("Next step:", grades.START_FOR_CLIENT)
    assert max(s.lower().count(step.lower().rstrip(".")) for s in seen) == 1
    assert not re.findall(SETTINGS, page.read_text(encoding="utf-8"))


@pytest.mark.parametrize("lang,none,why,raised", [
    ("en", "None yet.", "The model already has the recommended starting assumptions, and at this level of media spend they "
     "don't pass this check.", "no step raises it yet: the model already has"),
    ("fr", "Aucune pour l'instant.", "Le modèle a déjà les hypothèses de départ recommandées et, à ce niveau de "
     "dépenses médias, elles ne passent pas cette vérification.",
     "aucune étape ne le relève pour l'instant : le modèle a déjà")])
def test_the_page_says_when_no_step_raises_a_grade_yet(node, built_no_step, lang, none, why, raised):
    """hb fails with the recommended settings, so the ones PyMC-Marketing
    lacks don't raise any channel's grade: the page doesn't offer them."""
    folder, page = built_no_step
    given = json.loads((folder / "grades" / "grades.json").read_text(encoding="utf-8"))["headline"]
    assert {(h["roi_grade"], h["questions"]["checks"]["fix"]) for h in given.values()} == {("D", grades.FIX_START_KEPT)}
    read = read_page(node, page, f"?lang={lang}")
    seen = [s for tab in read["tabs"].values() for s in tab["visible"] + tab["collapsed"]]
    assert f"{none} {why}" in _text(read) and any(raised in s for s in seen)
    assert f"{none[0].lower()}{none[1:]} {why}" in _text(read)          # the line under the channel
    card = embedded(page)["grades"]["channels"]["tv"]
    assert card["steps"] == [["Next step:", "n" + grades.FIX_START_KEPT[1:]]]
    assert card["buying_text"] == "Don't move spend on this figure."
    assert not any("en anglais" in s and why[:20] in s for s in seen)
    assert not any(s in t for t in seen for s in ("starting assumptions based on", "hypothèses de départ fondées sur"))
    assert not re.findall(SETTINGS, page.read_text(encoding="utf-8"))
