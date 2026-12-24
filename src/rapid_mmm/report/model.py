"""The slide model: one list of typed slides that every format renders.

A slide holds its words and numbers as finished strings (made by ``fmt``)
and its charts as data with their labels already written, so the HTML, the
PDF and (stage 3) the PowerPoint can only draw what is here. ``headline_rule``
names the rule in ``business.py`` that wrote the headline.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from .. import i18n


@dataclass
class Slide:
    kind: str                       # layout: cover, agenda, exec, questions, ...
    section: str                    # "business" or "appendix"
    kicker: str
    headline: str
    headline_rule: str
    data: dict = field(default_factory=dict)
    footnotes: list[str] = field(default_factory=list)
    banner: str | None = None       # the illustrative-layout banner, when inputs aren't validated
    dark: bool = False


@dataclass
class Report:
    meta: dict
    slides: list[Slide]
    notes: list[str] = field(default_factory=list)   # slides left out, and why
    lang: str = i18n.DEFAULT

    def language(self):
        """The report's language and currency, for the renderers: some
        words are only written when a slide is drawn."""
        return i18n.use(self.lang, self.meta.get("currency"))

    def to_json(self) -> str:
        # An English report's model says nothing about language, as before.
        meta = self.meta if self.lang == i18n.DEFAULT else {
            **self.meta, "lang": self.lang, "dir": i18n.direction(self.lang)}
        return json.dumps({"meta": meta, "slides": [asdict(s) for s in self.slides],
                           "notes": self.notes}, indent=1, ensure_ascii=False) + "\n"


def texts(obj) -> list[str]:
    """Every string in a slide (headline, data, footnotes), for the checks."""
    out = []
    if isinstance(obj, Slide):
        obj = asdict(obj)
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("kind", "section", "headline_rule", "colour", "colours", "style", "id", "key"):
                continue
            out += texts(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out += texts(v)
    return out
