"""Every loaded model's answer to one budget, and whether they agree.

A budget question used to get the first model's answer alone. On the
bundled sample, moving 50,000 from TV to search is +163,173 at probability
1.0 for Meridian and a loss for Robyn, so one model's answer read as
settled when the models contradict each other. `run_budget_scenario` and
`optimize_budget` now carry this block beside the model asked.

The verdict reads the figure that decides the budget: the change after the
extra spend when the total changes (`net_change`), else the change in the
outcome. It counts only models whose health can be relied on, and compares
only models that describe the same business: same data, period, currency
and outcome, and near enough the same current spend.
"""

from __future__ import annotations

from .compare import _join, data_files, preprocessed, same_data_fingerprint
from .errors import UserFacingError
from .evidence import kept_by_robyn, kept_note
from .results import MMMResults, signed_int

# A budget is a spend per channel, so two models with different current
# spend read it as different moves. Beyond this share of the move itself,
# their answers aren't to the same question (my choice: the tolerance
# compare_models uses for current spend).
MOVE_MISMATCH = 0.05
# Verdicts (MMMResults.model_health) whose answers are shown, not counted.
NOT_COUNTED = ("Not reliable", "Unknown")

_KEYS = ("spend_change", "total_change", "total_change_ci", "probability_change_positive",
         "models_with_gain", "net_change", "net_change_ci", "probability_net_positive",
         "models_with_net_gain")


def _signed(v: float) -> str:
    s = signed_int(v)
    return "+" + s if v > 0 and s != "0" else s


def _comparable(models: dict[str, MMMResults], budget: dict[str, float]) -> str | None:
    """Why these models' answers can't be set side by side, or None. A model
    with no currency counts as one in another currency (issue 158)."""
    files = data_files(models)
    if files:
        return "they were fitted on different data (" + "; ".join(
            f"{f}: {', '.join(m)}" for f, m in files.items()) + ")"
    for attr, label in (("currency", "currencies"), ("outcome_label", "outcomes"), ("period", "periods")):
        values = {m: getattr(r, attr) for m, r in models.items()}
        if len({str(v).strip().lower() for v in values.values()}) > 1:
            return f"they cover different {label} (" + ", ".join(
                f"{m}: {v or 'not set'}" for m, v in values.items()) + ")"
    spend = {ch: [r.channels[ch].spend for r in models.values()] for ch in budget}
    apart = sum(max(s) - min(s) for s in spend.values())
    move = min(sum(abs(budget[ch] - r.channels[ch].spend) for ch in budget) for r in models.values())
    if apart > MOVE_MISMATCH * move:
        return (f"their current spend on these channels differs by {apart:,.0f}, against a move of "
                f"{move:,.0f}, so the budget is a different change for each")
    return None


def every_model_answer(models: dict[str, MMMResults], budget: dict[str, float],
                       geo: str | None = None, verdicts: dict[str, str] | None = None) -> dict:
    """Each model's answer for `budget`, and a plain reading of them all.

    `verdicts` gives each model's health verdict (the server's, with a
    benchmark counted); without it each model's own is used.
    """
    rows, why_not, counted = [], {}, {}
    prepared = preprocessed(models)          # as compare_models: another input, so not counted
    for name, r in models.items():
        verdict = (verdicts or {}).get(name) or r.model_health()["verdict"]
        row = {"model": name, "health_verdict": verdict}
        rows.append(row)
        try:
            r = r.for_geo(geo)
        except UserFacingError:
            why_not[name] = f"it has no results for the region {geo}"
            continue
        lacks = sorted(set(budget) - set(r.channels))
        if lacks:
            why_not[name] = f"it has no channel {_join(lacks)}"
            continue
        no_curve = sorted(ch for ch in budget if not r.channels[ch].response_curve)
        if no_curve:                 # its answer would be NaN, which is neither a gain nor a loss
            why_not[name] = f"it has no response curve for {_join(no_curve)}"
            continue
        out = r.run_scenario(budget)
        row.update({k: out[k] for k in _KEYS if k in out})
        if r.n_draws == 1:           # a "range" from one draw is a single estimate
            row = {k: v for k, v in row.items() if not k.endswith("_ci")}
            rows[-1] = row
        row["range_is"] = ("none" if r.n_draws < 2 else
                           f"smallest to largest of its {r.n_draws} models" if r.model_selection else
                           f"{r.ci_level:.0%} credible interval")
        if verdict in NOT_COUNTED:
            why_not[name] = f"its health is \"{verdict}\""
        else:
            counted[name] = (r, row)
    # A model on a prepared input isn't set beside the others; with none of
    # them left to rely on, its answer is the one there is.
    aside = [m for m in counted if m in prepared]
    if len(aside) < len(counted):
        for m in aside:
            del counted[m]
            why_not[m] = "it was fitted on a prepared version of the others' data"
        aside = []

    verdict, text = _read(counted, budget)
    if aside:
        text += f" {_join(aside)} was fitted on a prepared version of the data the models left out read."
    unknown = [m for m, (r, _) in counted.items() if not (same_data_fingerprint(r) or {}).get("sha256")]
    if len(counted) > 1 and unknown and verdict not in ("not comparable", "no change"):
        text += (f" {_join(unknown)} recorded no data fingerprint, so it can't be confirmed that the "
                 "models were fitted on the same data.")
    spread = [m for m, (r, row) in counted.items() if r.model_selection and "total_change_ci" in row]
    if spread and verdict not in ("not comparable", "no change"):
        text += (f" For {_join(spread)}, the range shows how much its candidate models differ, "
                 "not statistical uncertainty.")
    if verdict not in ("not comparable", "no change") and (kept := kept_by_robyn({m: r for m, (r, _) in counted.items()})):
        text += f" {kept_note('robyn', kept)}"
    if why_not:
        text += " Not counted: " + "; ".join(f"{m} ({w})" for m, w in why_not.items()) + "."
    return {"verdict": verdict, "text": text, "models": rows, "not_counted": why_not}


def _read(counted: dict[str, tuple[MMMResults, dict]], budget: dict[str, float]) -> tuple[str, str]:
    if not counted:
        return "no model to rely on", "No loaded model can be relied on for this budget."
    models = {m: r for m, (r, _) in counted.items()}
    rows = {m: row for m, (_, row) in counted.items()}
    if len(counted) > 1:
        # Checked before anything is said about the answers. A plan is rounded
        # to the cent, so "the same spend" allows for that.
        if all(abs(budget[ch] - r.channels[ch].spend) <= 1e-6 * max(r.channels[ch].spend, 1.0)
               for r in models.values() for ch in budget):
            return "no change", "This is the current budget, so no model predicts a change."
        why = _comparable(models, budget)
        if why:
            return "not comparable", (f"These models' answers can't be compared: {why}. Read each on "
                                      "its own, and don't treat a match or a difference between them "
                                      "as evidence.")
    first = next(iter(models.values()))
    net = first.money_outcome and any(row["spend_change"] for row in rows.values())
    key = "net_change" if net else "total_change"
    value = {m: row[key] for m, row in rows.items()}
    ranges = {m: row.get(f"{key}_ci") for m, row in rows.items()}
    what = "money" if net else first.outcome_name
    after = ""
    if net:
        extra = [row["spend_change"] for row in rows.values()]
        after = (" once the extra spend is taken off" if min(extra) > 0 else
                 " once the spend saved is added back" if max(extra) < 0 else
                 " once the change in spend is counted")     # their current spend differs a little

    def named(names) -> str:
        return _join([f"{m} ({_signed(value[m])})" for m in names])

    up = [m for m, v in value.items() if v > 0]
    down = [m for m, v in value.items() if v < 0]
    flat = [m for m in value if m not in up and m not in down]
    unsure = [m for m, ci in ranges.items() if ci is None or ci[0] <= 0 <= ci[1]]

    def apart(ms, others) -> bool:
        """Whether a model in each group has a range clear of the other's."""
        return any(ranges[a][0] > ranges[b][1] or ranges[b][0] > ranges[a][1]
                   for a in ms for b in others if ranges[a] and ranges[b])

    size = "Their ranges don't all overlap, so they agree on the direction and not on how much."
    no_range = [m for m in unsure if ranges[m] is None]
    doubt = [m for m in unsure if ranges[m] is not None and m not in flat]
    parts = ([f"{_join(doubt)} can't tell a gain from a loss "
              f"({'their ranges include' if len(doubt) > 1 else 'the range includes'} zero)"]
             if doubt else [])
    parts += [f"{_join(no_range)} {'give' if len(no_range) > 1 else 'gives'} no range"] if no_range else []
    unsettled = " and ".join(parts)
    if not up and not down:
        return "no change", "No model predicts a change from this budget."
    if len(counted) == 1:
        return "one model only", (f"Only one model's answer can be used, {named(value)}{after}, so nothing "
                                  "confirms or contradicts it." + (f" {unsettled}." if unsettled else ""))
    if sum(map(bool, (up, down, flat))) > 1:
        sides = "; ".join(f"{named(ms)} {'say' if len(ms) > 1 else 'says'} it {verb}"
                          for ms, verb in ((up, f"gains {what}"), (down, f"loses {what}"),
                                           (flat, "changes nothing")) if ms)
        advice = (" Don't act on one model's answer: a test on the channels being changed "
                  "(design_experiment) is what can settle it.")
        unsettled = f" {unsettled}." if unsettled else ""
        # Opposite signs near zero can be the same answer: the models
        # contradict each other only when two on different sides have ranges
        # that don't overlap.
        if apart(up, down + flat) or apart(down, flat):
            return "disagree", f"The models disagree on this budget{after}: {sides}.{unsettled}{advice}"
        return "not clear", (f"The models don't settle whether this budget pays{after}: {sides}.{unsettled}"
                             + ("" if no_range else " The ranges on the two sides overlap, so they don't "
                                                    "contradict each other.") + advice)
    lo, hi = min(value, key=value.get), max(value, key=value.get)
    text = (f"{'Both' if len(value) == 2 else f'All {len(value)}'} models say this budget "
            f"{'gains' if up else 'loses'} {what}{after}, from "
            f"{_signed(value[lo])} ({lo}) to {_signed(value[hi])} ({hi})")
    if unsure:
        return "same direction, not certain", (f"{text}, but {unsettled}."
                                               + (f" {size}" if apart(value, value) else ""))
    if apart(value, value):
        return "same direction, different size", f"{text}. {size}"
    return "agree", (text + ", and every range stays on that side of zero. Agreement doesn't rule out "
                     "a mistake the models share.")
