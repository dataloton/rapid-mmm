"""The currency a fit's amounts are in: the one its config names, or
``--currency`` when the config names none.

The data check asks for the currency in the config, and until 0.12.4 only
``--currency`` reached the export. So a business in euros that did as the
check said got a report in dollars (issue 144). Every command that writes an
export asks ``for_command``, which stops when the two differ.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from . import i18n
from .errors import UserValueError

HELP = "the currency of the amounts, such as EUR (default: the one the fit config names)"


def is_code(text: str) -> bool:
    return len(text) == 3 and text.isascii() and text.isalpha()


def code(name: object) -> str:
    """A currency as an export holds it: a three-letter code in capitals, and
    anything else as it was given. "" for none."""
    text = str(name or "").strip()
    return text.upper() if is_code(text) else text


def to_write(name: str) -> str:
    """The code ``rapid-mmm init`` writes in the configs, or a refusal."""
    found = code(name)
    if not is_code(found):
        raise UserValueError(
            what=f"{name!r} isn't a currency code.",
            why="the configs and the reports name a currency by its three-letter code.",
            next_step="give the code, for example --currency EUR.")
    return found


def of_config(config: Mapping) -> str:
    """The currency a fit config names, by itself or in its diagnosis block; "" for none."""
    return code(config.get("currency") or (config.get("diagnosis") or {}).get("currency"))


def for_command(args, config: Mapping, *, undone: str = "Nothing was fitted.") -> str:
    """The currency a command writes into its export. ``config``: the one
    ``--config`` names, or the one saved with the model (hb) without it."""
    given, named = code(args.currency), of_config(config)
    if given and named and given.upper() != named.upper():
        file = Path(args.config).name if args.config else "the config saved with the model"
        fix = f'correct "currency" in {file}' if args.config else 'name a corrected config with --config'
        raise UserValueError(
            what=f"--currency says {given}, but {file} says {named}.",
            why="an export holds one currency, and a report shows every amount in it.",
            next_step=f"leave out --currency to use {named}, or {fix}. {undone}")
    return named or given


# The places that set models side by side: what they are called there, what is done with them, and the way out
# when each one's currency is right.
PLACES = {
    "report": ("the models in this run", "adds up and compares their amounts", "put the models in separate reports."),
    "dashboard": ("the models on this page", "compares their amounts", "put the models in separate dashboards."),
    "test planner": ("these models", "averages what they expect",
                     "keep only the models in one currency in models.json (or the models setting). Either way, restart any "
                     "app connected to rapid-mmm afterwards."),
}


def of_run(named: object, models: Mapping[str, str], page: str = "report", *,
           left_out: Mapping[str, str] | None = None, run_file: str = "") -> str:
    """The currency of a run's amounts: the one any of its models names, since
    an export from before 0.12.4 can name none beside a newer one that does,
    or the one its run file names. "" when none does: its amounts then have no
    symbol, because a guess would call a business's euros dollars.

    ``models``: the currency of each model the ``page`` (one of ``PLACES``)
    shows. Two that differ stop it, since it sets their amounts side by side
    and nothing converts them. So does a run file (``run_file``: its name)
    that names another currency than they do: it would only change the symbol
    beside their amounts.

    ``left_out``: the currency of each model left out for its health. None of
    their amounts is shown, so they stop nothing, but they were fitted on the
    same data and can name its currency when nothing else does."""
    by, others, given = _by_currency(models), _by_currency(left_out or {}), code(named)
    if len(by) > 1:
        _stop_on_two(by, page)
    recorded, names = next(iter(by.items()), ("", []))
    if given and recorded and given != recorded:
        _stop_on_the_run_file(given, recorded, names, page, run_file)
    return recorded or given or (next(iter(others)) if len(others) == 1 else "")


def beside_regional_data(data: object, models: Mapping[str, str]) -> None:
    """Stops a test plan when ``workspace.json`` names another currency for
    its regional data (``data``) than the ``models`` recorded (issue 196). It
    follows ``of_run``, which has compared the models with each other: "$"
    beside a code can be the same one or another, and none isn't another."""
    given, by = code(data), _by_currency(models)
    if not given or not by or given in by:
        return
    recorded, one = next(iter(by)), len(models) == 1
    who, own = ("the model", "the model's") if one else ("the models", "the models'")
    if is_code(given) and is_code(recorded):
        raise UserValueError(
            what=f"the regional data is in {given} and {who} {'is' if one else 'are'} in {recorded}.",
            why=(f"a test's cost and its noise come from that data and its expected effect from {who}, and the test "
                 "planner doesn't convert currencies."),
            next_step=('check which currency the data is in. If workspace.json has the wrong one, correct "currency" under '
                       "geo_data. If a model recorded the wrong one, correct \"currency\" in its fit config, export that "
                       "model again with --config, which needs no new fit, and restart any app connected to rapid-mmm. If "
                       f"both are right, use data in {own} currency."))
    said = [c if is_code(c) else f'"{c}"' for c in (given, recorded)]
    vague = [s for s in said if not is_code(s)]
    no_code = "isn't a currency code" if len(vague) == 1 else "aren't currency codes"
    raise UserValueError(
        what=(f"the regional data and {who} may be in different currencies: the data says {said[0]} and {who} "
              f"{'says' if one else 'say'} {said[1]}."),
        why=(f"{' and '.join(vague)} {no_code}, so the test planner can't tell whether they are the same, and it doesn't "
             "convert currencies."),
        next_step=('name both by the three-letter code, such as USD. The data\'s is "currency" under geo_data in '
                   'workspace.json. A model\'s is "currency" in its fit config: export that model again with --config, '
                   "which needs no new fit, and restart any app connected to rapid-mmm. If the currencies do differ, use "
                   f"data in {own} currency."))


def _by_currency(models: Mapping[str, str]) -> dict[str, list[str]]:
    by: dict[str, list[str]] = {}
    for name, currency in models.items():
        if code(currency):
            by.setdefault(code(currency), []).append(name)
    return by


def _stop_on_the_run_file(given: str, recorded: str, names: list[str], page: str, run_file: str) -> None:
    """The stop for a run file that names another currency (``given``) than
    its models ``recorded``."""
    said = {c: c if is_code(c) else f'"{c}"' for c in (given, recorded)}
    vague = [said[c] for c in (given, recorded) if not is_code(c)]
    one = len(names) == 1
    with i18n.use(i18n.DEFAULT):                       # a stop is in English, whatever the page's language
        listed, unclear = i18n.join(names), i18n.join(vague)
    configs = f"the fit config{'' if one else 's'} of {listed}"
    again = (f"export {'that model' if one else 'those models'} again with --config. "
             f"{'It needs' if one else 'They need'} no new fit.")
    if not is_code(recorded):
        next_step = (f'set "currency" to the three-letter code, such as USD, in {configs}, and {again} '
                     "The run file must name the same code.")
    elif vague:
        next_step = (f'if your data is in {recorded}, change "currency" in the run file to {recorded}. If it isn\'t, '
                     f'write its three-letter code there, correct "currency" in {configs}, and {again}')
    else:
        next_step = (f'check which currency your data is in. If it is {recorded}, change "currency" in the run file to '
                     f'{recorded}. If it is {given}, correct "currency" in {configs}, and {again}')
    no_code = "isn't a currency code" if len(vague) == 1 else "aren't currency codes"
    raise UserValueError(
        what=f"the run file{f', {run_file},' if run_file else ''} says {said[given]}, but {listed} recorded "
             f"{said[recorded]}.",
        why=(f"{unclear} {no_code}, so the {page} can't tell whether they are the same, " if vague else
             f"the {page} would show amounts in {recorded} as {given}, ") + "and it doesn't convert currencies.",
        next_step=next_step)


def _stop_on_two(by: Mapping[str, list[str]], page: str) -> None:
    """The stop for a run whose models recorded more than one currency (``by``:
    the currency, then its models). "$" beside CAD can be one currency or two,
    so it says that rather than call them different."""
    codes, unclear = [c for c in by if is_code(c)], [c for c in by if not is_code(c)]
    two, may_be_one = len(by) == 2, len(codes) < 2
    said = {c: c if is_code(c) else f'"{c}"' for c in by}
    with i18n.use(i18n.DEFAULT):                       # a stop is in English, whatever the page's language
        style = "and" if two and all(len(names) == 1 for names in by.values()) else "clauses"
        listed = i18n.join([f"{i18n.join(names)} recorded {said[c]}" for c, names in by.items()], style)
        vague, old = i18n.join([said[c] for c in unclear]), [name for c in unclear for name in by[c]]
        renamed = i18n.join(old)
    who, does, apart = PLACES[page]
    if may_be_one:
        one = len(old) == 1
        no_code = "isn't a currency code" if len(unclear) == 1 else "aren't currency codes"
        raise UserValueError(
            what=f"{who} may be in different currencies: {listed}.",
            why=(f"{vague} {no_code}, so the {page} can't tell whether they are the same, "
                 "and it doesn't convert currencies."),
            next_step=(f'set "currency" to the three-letter code, such as USD, in the fit config{"" if one else "s"} of '
                       f"{renamed}, and export {'that model' if one else 'those models'} again with --config. "
                       f"{'It needs' if one else 'They need'} no new fit. If the currencies do differ, {apart}"))
    raise UserValueError(
        what=f"{who} are in different currencies: {listed}.",
        why=f"the {page} {does}, and it doesn't convert currencies.",
        next_step=('check which currency your data is in. If a model recorded the wrong one, correct "currency" in its '
                   "fit config and export that model again with --config. It needs no new fit. "
                   f"If {'both are' if two else 'they are all'} right, {apart}"))
