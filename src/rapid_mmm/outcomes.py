"""What an outcome's name says about it: money, a count, or nothing clear.

``rapid-mmm init`` reads it for Meridian's ``kpi_type``, calibration to
compare what a test measured with what the model explains, and every fit and
export for the label it writes when ``--outcome`` isn't given (``record``,
issue 152). Whether an export's outcome is a count is for ``says_count`` to
say, for the dashboard, the budget tools, a refresh and the client report. A
name is read only where it is plain; "sales" can be either, so it is "can't
tell", never a guess. Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

HELP = "revenue, or kpi for a count such as orders (default: read from the outcome column's name)"
LOOKS = "looks like a count"            # in a fit's line about its outcome, which a refresh repeats in its summary
MONEY = {"revenue", "revenues", "turnover", "gmv", "income", "usd", "eur", "gbp", "cad",
         "aud", "nzd", "chf", "jpy", "cny", "inr", "brl", "mxn", "sek", "nok", "dkk", "pln",
         "aed", "sar", "egp", "zar", "sgd", "hkd", "ht", "ttc"}         # HT and TTC: before and after tax, in French
COUNT = {"order", "orders", "conversion", "conversions", "unit", "units", "lead", "leads",
         "signup", "signups", "registration", "registrations", "customer", "customers",
         "subscriber", "subscribers", "subscription", "subscriptions", "install", "installs",
         "download", "downloads", "transaction", "transactions", "booking", "bookings",
         "purchase", "purchases", "visit", "visits", "session", "sessions", "click", "clicks",
         "quantity", "qty", "volume", "count", "trials", "applications"}
# The French names for revenue, as `plain` writes them. "CA" counts only as the
# whole name, or before a tax: inside a longer one it can be Canada.
FRENCH_MONEY = ("chiffre d affaires", "chiffre affaires", "ca", "ca ht", "ca ttc")
# French counts, and what each counts in English, so that a test on orders is
# compared with a model of Commandes.
FRENCH_COUNT = {"commande": {"order"}, "reservation": {"booking"}, "inscription": {"registration", "signup"}}
FRENCH_COUNTS = {word + s for word in FRENCH_COUNT for s in ("", "s")}
VALUE = {"value", "valeur", "montant", "amount", "spend"}
VALUE_OF = {"sales", "basket", "cart", "ventes", "panier"}      # with one of those, as a count word is: money
SAYS_ONLY_COUNT = {"quantity", "qty", "volume", "count"}        # a count, not of what
# Money with these: chiffre d'affaires, volume d'affaires, gross merchandise volume.
SUM_OF = {"chiffre": {"affaires"}, "volume": {"affaires", "merchandise", "payment", "payments"}}
# The total or price of one of these can be money: order_total, but never total_orders.
IS_WORTH = {"order", "purchase", "transaction", "booking", "commande", "reservation"}


def plain(name: str | None) -> str:
    """A name without accents, capitals or punctuation: Chiffre d'affaires -> chiffre d affaires."""
    letters = "".join(c for c in unicodedata.normalize("NFKD", str(name or "")) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", letters.lower()))


def _words(name: str | None) -> set[str]:
    return set(re.sub(r"\bsign (ups?)\b", r"sign\1", plain(name)).split())       # sign_ups is signups


def _counted(name: str | None) -> set[str]:
    """What a count's name says is counted, in English and the singular."""
    said = {w.removesuffix("s") for w in _words(name) & (COUNT | FRENCH_COUNTS) - SAYS_ONLY_COUNT}
    return set().union(*(FRENCH_COUNT.get(w, {w}) for w in said))


def kind(name: str | None) -> str | None:
    """"money", "count", or None when the name doesn't say. A money word
    wins, and so does the value of something: an order value is money,
    while a "kpi_value" says nothing. An order total and an amount of orders
    can be either."""
    said, words = plain(name), _words(name)
    counted, amount_of = words & (COUNT | FRENCH_COUNTS), "amount of" in said
    if (words & MONEY or said in FRENCH_MONEY or any(w in words and words & of for w, of in SUM_OF.items())
            or words & VALUE and (counted or words & VALUE_OF) and not amount_of):
        return "money"
    if (not counted or amount_of
            or words & {"total", "price"} and words & IS_WORTH and not words & SAYS_ONLY_COUNT):
        return None
    return "count" if words & COUNT or not words & {"ca", "prix"} else None     # "CA commandes" can be either


def of_kpi_type(kpi_type: object) -> str | None:
    """"money" or "count" for Meridian's ``kpi_type``, None for anything else.
    Meridian writes a count ``non_revenue``; ``init`` wrote ``non-revenue``
    from 0.12.0 to 0.12.3 (issue 169)."""
    return {"revenue": "money", "non_revenue": "count", "non-revenue": "count"}.get(
        str(kpi_type or "").strip().lower())


def meridian_type(kpi_type):
    """A ``kpi_type`` as Meridian takes it: ``non_revenue`` for a count in
    either spelling (it refuses the other), and anything else as it is."""
    return "non_revenue" if of_kpi_type(kpi_type) == "count" else kpi_type


def to_give(column: str | None, kpi_type: object, answered: bool = False) -> str:
    """The ``--outcome`` a fit command needs so that the fit takes the
    outcome as Meridian's ``kpi_type`` has it, or "" when it would read the
    same from the column's name. ``answered``: someone just said it, so a name
    that doesn't say isn't asked about again. Without that, a config that
    says revenue for a count is someone's answer only if ``init`` didn't
    write it by itself (``misread``)."""
    says, is_a = kind(column), of_kpi_type(kpi_type)
    if is_a == "count":
        return "" if says == "count" else "kpi"
    answered = answered or says == "count" and not misread(column)
    return "revenue" if is_a and answered and says != "money" else ""


def record(given: str | None, column: str | None) -> dict:
    """What an export says about its outcome: its label, its column, and where
    the label comes from. ``option``: someone gave ``--outcome``, which always
    wins. ``name``: the column's name says it. ``default``: the name doesn't
    say, so it is revenue, as it was for every column before 0.12.4."""
    column, given = str(column or ""), str(given or "").strip()
    says = kind(column)
    return {"outcome": given or ("kpi" if says == "count" else "revenue"), "outcome_column": column,
            "outcome_from": "option" if given else "name" if says else "default"}


def of_meridian(config: Mapping) -> str:
    """The label of a Meridian model fitted with this config, or "" when it
    has no ``kpi_type`` to say. A count is revenue when the config also names
    a column for the revenue of one (``revenue_per_kpi``)."""
    is_a, coords = of_kpi_type(config.get("kpi_type")), config.get("coord_to_columns")
    priced = isinstance(coords, Mapping) and coords.get("revenue_per_kpi")
    return "" if not is_a else "kpi" if is_a == "count" and not priced else "revenue"


def record_meridian(config: Mapping, label: str) -> dict:
    """The same for a Meridian export, less its label: the model gives that.
    ``config``: the fit config's ``kpi_type`` settles it. ``default``: it
    doesn't. There is none, so Meridian took the outcome as revenue whatever
    its column; it was changed after the fit; or it says revenue for a count
    that ``init`` took for money by itself (``misread``)."""
    column, is_a = of_config(config), of_kpi_type(config.get("kpi_type"))
    settled = is_a and of_meridian(config) == label and not (is_a == "money" and misread(column))
    return {"outcome_column": column, "outcome_from": "config" if settled else "default"}


def misread(column: str | None) -> bool:
    """Whether ``init`` before 0.12.4 took this count for money. It couldn't
    read sign_ups or Commandes, and wrote ``"kpi_type": "revenue"`` by
    itself, so that line in a Meridian config doesn't show that anyone chose
    it. Such a column needs another name when it does hold money."""
    return kind(column) == "count" and not set(re.split(r"[^a-z0-9]+", str(column).lower())) & COUNT


def if_money(column: str) -> str:
    """What to do when a column that looks like a count holds money and
    Meridian's config doesn't settle it. A column with a new name goes
    through ``init``: Meridian may read a copy it made."""
    return ("rename the column in the data file, then run rapid-mmm init and the fit again" if misread(column)
            else 'set "kpi_type" to "revenue" and export the model again with --config')


def note(info: Mapping | None, what: str = "model",
         again: str = "export it again with --outcome kpi. No new fit is needed.") -> str:
    """The line a command prints when neither ``--outcome`` nor the column's
    name said what the outcome is; "" otherwise. ``info``: the export's
    model_info."""
    if not info or info.get("outcome_from") != "default" or not info.get("outcome_column"):
        return ""
    return (f"The name {info['outcome_column']} doesn't say whether it is money or a count, so this {what} is "
            f"exported as money (revenue). If it is a count, {again}")


def given(info: Mapping) -> str:
    """The outcome someone gave an export with ``--outcome``, or "". One made
    before 0.12.4 records no choice: its label is one unless it is revenue,
    the default then, or Meridian's, which comes from the model."""
    label = str(info.get("outcome") or "").strip()
    if info.get("outcome_from"):
        return label if info["outcome_from"] == "option" else ""
    return "" if label.lower() == "revenue" or _by_meridian(info.get("engine")) else label


def _by_meridian(engine: object) -> bool:
    return "meridian" in str(engine or "").lower()


def kept(previous: Mapping, info: Mapping) -> dict:
    """What an export of the same fit keeps from the one it replaces: the
    outcome someone gave, when nobody gave this one another."""
    if "outcome_from" not in info:              # Meridian's without --config, which has its column
        return {k: previous[k] for k in ("outcome_column", "outcome_from") if k in previous}
    was = given(previous)
    return {"outcome": was, "outcome_from": "option"} if was and info["outcome_from"] != "option" else {}


def json_or_none(path: str | Path, read: Callable[[Path], object] | None = None) -> dict | None:
    """The JSON object at ``path``, or None when it can't be read. For a fit
    config looked up only for the outcome of an older export, which a page, a
    refresh and a list of models can do without. ``read``: how to read it,
    where truth files are refused; by default, as JSON."""
    path = Path(path)
    try:
        said = read(path) if read else json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return said if isinstance(said, dict) else None


def config_beside(export: str | Path, read: Callable[[Path], object] | None = None) -> dict | None:
    """The fit config kept beside an export folder, where ``init`` writes it:
    configs/hb.json for hb/. For a link to a folder, the one beside the link,
    else beside the folder. None when there is none."""
    for place in dict.fromkeys((Path(os.path.abspath(export)), Path(export).resolve())):
        if config := json_or_none(place.parent / "configs" / f"{place.name}.json", read):
            return config
    return None


def run_configs(run: Mapping, root: Path, read: Callable[[Path], object]) -> dict[str, dict]:
    """The fit configs of a report run file's models, by the names it gives
    them: each model's own, kept beside its export, else the one the run file
    names for all of them. ``root``: the run file's folder."""
    shared = json_or_none(root / run["config"], read) if run.get("config") else None
    found = {name: config_beside(root / spec["export"], read) or shared for name, spec in run["models"].items()}
    return {name: config for name, config in found.items() if config}


def of_config(config: Mapping | None) -> str:
    """The outcome column a fit config names, Meridian's or another engine's; "" for none."""
    config = config or {}
    coords = config.get("coord_to_columns")
    return str((coords.get("kpi") if isinstance(coords, Mapping) else "") or config.get("target_column") or "")


def column_of(model, config: Mapping | None = None) -> str:
    """The outcome column of an export: the one it was fitted on, or the fit
    config's when the export doesn't say. "" when neither is known."""
    return model.outcome_column or of_config(config)


def _of_this_fit(model, config: Mapping | None) -> Mapping:
    """``config``, or none when it isn't the one this model was fitted with. It
    names another outcome, so it was changed since. Or the model is Meridian's
    and the config another engine's, so it can't say what Meridian was told."""
    if not config or model.outcome_column and of_config(config) != model.outcome_column:
        return {}
    return {} if _by_meridian(model.engine) and "coord_to_columns" not in config else config


def chosen(model, config: Mapping | None = None) -> bool:
    """Whether someone is known to have chosen an export's label: with
    ``--outcome``, or with ``kpi_type`` in a Meridian config. A Meridian
    export made before 0.12.4 doesn't record it, so its config is asked."""
    if model.outcome_from:
        return model.outcome_from in ("option", "config")
    config = _of_this_fit(model, config)
    return _by_meridian(model.engine) and record_meridian(
        config, str(model.outcome or "").strip().lower())["outcome_from"] == "config"


def settled(model, config: Mapping | None = None) -> dict:
    """An export's outcome column, and where its label comes from, once its
    fit config has been asked for what one made before 0.12.4 doesn't record.
    With no config of its fit, where the label comes from stays open ("")."""
    comes_from = model.outcome_from
    if not comes_from and _of_this_fit(model, config):
        comes_from = ("config" if chosen(model, config) else
                      "option" if given({"outcome": model.outcome, "engine": model.engine}) else "default")
    return {"outcome_column": column_of(model, config), "outcome_from": comes_from}


def recorded(info: Mapping, export: str | Path, read: Callable[[Path], object] | None = None) -> dict:
    """The outcome column of the export in this folder, and where its label
    comes from: as its model_info records them or, for one made before 0.12.4,
    which has neither, as the fit left them. The record of the data it was
    fitted on names the column (data_profile.json, from 0.12.2). Without
    that, the config kept beside the export is taken as the fit's."""
    model = Recorded.of(info)
    if model.outcome_from:
        return settled(model)
    columns = (json_or_none(Path(export) / "data_profile.json", read) or {}).get("columns")
    fitted_on = columns.get("outcome") if isinstance(columns, Mapping) else ""
    model = replace(model, outcome_column=model.outcome_column or str(fitted_on or ""))
    return settled(model, config_beside(export, read))


def says_count(model, config: Mapping | None = None) -> str | None:
    """Whether an export's outcome is a count, and what says so. This is the
    one rule for the dashboard, the budget tools, a scheduled refresh and the
    client report (issues 152 and 153):

    - "label": the export calls it ``kpi``, or by a name for a count;
    - "column": it says revenue, nobody is known to have chosen that, and its
      outcome column is plainly a count (an export made before 0.12.4, or a
      Meridian one whose config doesn't settle it);
    - None: it is money, or nothing says.

    A Meridian model of orders is right to say revenue when its config says
    ``non_revenue`` and gives the revenue of one (``revenue_per_kpi``). Only
    that config shows it, so without it the label stands.

    ``model``: an ``MMMResults``, a ``Benchmark`` or a ``Recorded``.
    ``config``: the fit config, read only for what an export made before
    0.12.4 doesn't record."""
    label = str(model.outcome or "").strip()
    if is_count(label):
        return "label"
    if label.lower() != "revenue" or chosen(model, config):
        return None
    if _by_meridian(model.engine) and not (model.outcome_from or _of_this_fit(model, config)):
        return None
    return "column" if kind(column_of(model, config)) == "count" else None


def is_count(label: str | None) -> bool:
    """Whether a label says a count: a model's, or what a registered test measured."""
    label = str(label or "").strip()
    return _only_a_count(label) or kind(label) == "count"


def _only_a_count(label: str) -> bool:
    """A label that says a count and not of what, as Meridian's exports do."""
    return label.lower() == "kpi" or of_kpi_type(label) == "count"


def counts(models: Mapping, configs: Mapping[str, Mapping] | None = None) -> dict[str, str]:
    """The models among ``models`` whose outcome is a count, by name, each
    with what says so (``says_count``). ``configs``: their fit configs by the
    same names, as ``run_configs`` finds them."""
    return {name: says for name, model in models.items() if (says := says_count(model, (configs or {}).get(name)))}


def label_of(model, config: Mapping | None = None) -> str:
    """An export's label as models are compared by it: ``kpi`` for one that
    says revenue of a count, so that it is set beside newer exports of the
    same orders. Meridian's says how it was fitted. Told that orders are
    revenue, it gives them the default priors of money, so its figures can't
    be set beside another model's, of orders or of revenue, until it is
    fitted again."""
    if says_count(model, config) != "column":
        return model.outcome
    return f"{column_of(model, config)} fitted as revenue" if _by_meridian(model.engine) else "kpi"


def name_of(model, config: Mapping | None = None) -> str:
    """What to call an outcome that is a count: the name someone gave it, or
    its column's when the label doesn't say what it counts. "" when neither
    does."""
    label = str(model.outcome or "").strip()
    return column_of(model, config) if _only_a_count(label) or label.lower() == "revenue" else label


def no_net(model) -> str:
    """Why spend can't be taken off a model's outcome, as a clause. For the
    models that ``MMMResults.money_outcome`` says no to."""
    name = name_of(model) or str(model.outcome or "").strip() or "not named"
    why = LOOKS if says_count(model) == "column" else "isn't recorded as revenue"
    return f"the outcome{' column' if why == LOOKS else ''}, {name}, {why}, so the spend can't be taken off it"


def counts_what(model) -> str:
    """What a model counts, where several are listed: what ``between`` reads,
    or its label when that is all it gives."""
    if as_revenue(model):
        return label_of(model)
    name = _says(model)[0].strip() or str(model.outcome or "").strip() or "not named"
    return f"{name} as a count" if says_count(model) and kind(name) == "money" else name


def as_revenue(model) -> bool:
    """A count that Meridian fitted as revenue."""
    return says_count(model) == "column" and _by_meridian(model.engine)


def _says(model) -> tuple[str, str | None]:
    """A model's outcome and its kind, as ``between`` needs them. A revenue
    that is only the default is nobody's word for money, so the name of a
    column that doesn't say either stands for it. An export made before
    0.12.4 doesn't record a choice, so its revenue is the default too, unless
    it is Meridian's, which comes from the model."""
    if says_count(model):
        return name_of(model), "count"
    said, column = str(model.outcome or ""), model.outcome_column
    by_default = model.outcome_from == "default" or not (model.outcome_from or _by_meridian(model.engine))
    if by_default and said.strip().lower() == "revenue" and column and kind(column) is None:
        said = column
    return said, kind(said)


def _one_name(a: str, b: str) -> bool:
    """Whether two columns have one name, but for its capitals and what stands
    between its words. Symbols and every alphabet count, unlike in ``plain``:
    Sales ($) isn't Sales (#)."""
    a, b = (re.sub(r"[\s_.'’-]+", " ", unicodedata.normalize("NFKC", str(name or "")).casefold()).strip()
            for name in (a, b))
    return a == b != ""


def between(a, b) -> str:
    """``compare`` for what two models count: "same", "different" or
    "unknown". Orders that Meridian fitted as revenue can't be set beside
    another model's figures (``label_of``). One column is one outcome, unless
    two exports say otherwise: ``kpi`` can hold revenue in one file and
    orders in another, and Meridian can turn orders into revenue
    (``revenue_per_kpi``). When only the column's name says that one of them
    is a count, that is "unknown"."""
    (name_a, kind_a), (name_b, kind_b) = _says(a), _says(b)
    one_column = _one_name(a.outcome_column, b.outcome_column)
    if as_revenue(a) != as_revenue(b):
        return "different"
    if kind_a and kind_b and kind_a != kind_b:
        return "unknown" if one_column and "column" in (says_count(a), says_count(b)) else "different"
    how, named_counts = compare(name_a, name_b), kind(name_a) == kind(name_b) == "count"
    return "same" if one_column and not (named_counts and how == "different") else how


def beside_data(model, column: str) -> str | None:
    """Whether a model counts what this column of a test's regional data
    holds: "different" when it doesn't, "unknown" when nothing shows it, None
    when nothing speaks against it. A model's figures are in the unit of the
    column it was fitted on, whatever its label. Only Meridian can turn a
    count into revenue (``revenue_per_kpi``), and its export doesn't say when
    it did."""
    (name, is_a), theirs = _says(model), kind(column)
    if _one_name(model.outcome_column, column):
        return "unknown" if is_a == "money" and theirs == "count" and _by_meridian(model.engine) else None
    if is_a and theirs and is_a != theirs:
        return "different"
    how = compare(name, column)
    return None if how == "same" or how == "unknown" and not model.outcome_column else how


def one_label(models: Mapping, column: str = "") -> tuple[str, list[str]] | None:
    """How to show that models count one outcome, when only their names leave
    it open: the ``--outcome`` to give, and the models to export again with
    it. ``column``: the regional data's, when that is what they are set
    beside. A Meridian export takes no ``--outcome``, so the others follow
    its name. None when no name says money or a count, or when it is
    Meridian's that would have to change."""
    said = {n: _says(r) for n, r in models.items()}
    # Meridian's first, and last a count that only its column's name shows.
    order = sorted(models, key=lambda n: (not _by_meridian(models[n].engine), says_count(models[n]) == "column"))
    names = [(column, kind(column))] if column else [said[n] for n in order]
    name, is_a = next(((name, is_a) for name, is_a in names if is_a and kind(name) == is_a), ("", None))
    if not is_a:
        return None
    label = "revenue" if is_a == "money" else name
    again = [n for n, (theirs, its) in said.items() if its != is_a or compare(theirs, label) != "same"]
    return None if any(_by_meridian(models[n].engine) for n in again) else (label, again)


@dataclass(frozen=True)
class Recorded:
    """What an export's model_info says about its outcome, for ``says_count``
    where the whole export isn't needed."""
    outcome: str
    outcome_column: str
    outcome_from: str
    engine: str

    @classmethod
    def of(cls, info: Mapping) -> Recorded:
        # The oldest exports name their engine only as the source of their health figures, as MMMResults reads it.
        engine = info.get("engine") or (info.get("health") or {}).get("source")
        return cls(*(str(info.get(key) or "") for key in ("outcome", "outcome_column", "outcome_from")), str(engine or ""))

    @classmethod
    def read(cls, export: Path, read: Callable[[Path], object]) -> Recorded:
        """The same for the export in this folder, with what ``MMMResults.load``
        finds beside an older one (``recorded``)."""
        info = read(export / "model_info.json")
        return cls.of({**info, **recorded(info, export, read)})


def compare(a: str | None, b: str | None, b_kind: str | None = None) -> str:
    """"same", "different" or "unknown" for two outcome names. Two names
    for money are the same outcome; two different counts (orders and
    sign-ups) aren't. ``b_kind`` is the kind where something other than the
    name states it (Meridian's ``kpi_type``), used when the name doesn't:
    it says that b is a count, not of what, so two counts are then
    "unknown", as they are when both names count the same thing (orders
    and order_count could be one column or two)."""
    if not a or not b:
        return "unknown"
    if str(a).strip().lower() == str(b).strip().lower():
        return "same"
    ka, kb = kind(a), kind(b) or b_kind
    if ka is None or kb is None:
        return "unknown"
    if ka == kb == "money":
        return "same"
    if ka == kb:
        ca, cb = _counted(a), _counted(b)
        return "different" if ca and cb and not ca & cb else "unknown"
    return "different"
