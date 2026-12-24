# Design note: the report and dashboard in 11 languages

*2026-12-23. Approved the same day with two changes to what was first
proposed: Spanish is Latin American, and the CJK and Arabic fonts are
fetched on first use instead of shipped in the wheel. Section 1 lists the
decisions; the rest explains them.*

The client report and the dashboard are in English only. This note plans
French, Spanish, Portuguese, German, Italian, Dutch, Arabic, Simplified
Chinese, Japanese and Korean, in two PRs: the framework with French, then
the other nine. Command-line messages, the MCP tools' answers, the slide
model's keys and every JSON file rapid-mmm reads stay in English.

## 1. Decisions

| # | Question | Chosen | Rejected |
|---|---|---|---|
| 1 | Which Portuguese, and which Spanish? | Brazilian Portuguese (`pt-BR`: 1.234,5) and Latin American Spanish (`es-419`: 1,234.5) | European Portuguese; Spain's Spanish (1.234,5), which I first proposed |
| 2 | Digits in Arabic | 0–9, as in the other languages | Arabic-Indic digits (٠–٩) |
| 3 | What mirrors in Arabic | The page, cards, tables, legends and horizontal bars. Time and spend axes still run left to right | Mirror the axes too |
| 4 | Where the CJK and Arabic fonts live | Not in the wheel. Each is fetched the first time its language is used, checked against a fixed SHA-256 and kept in the user folder (section 8) | In the wheel (an estimated 10–12 MB more for everyone, which I first proposed); a separate fonts package on PyPI |
| 5 | New dependencies, `report` extra only | `uharfbuzz` (Apache 2.0) and `python-bidi` (LGPL, installed beside rapid-mmm, not bundled) | `arabic-reshaper` (MIT) in place of `uharfbuzz`: simpler, but letter positions are approximate and it still needs a bidi step |
| 6 | Which languages a dashboard page carries | All 11, with `--langs en,fr` to carry fewer | Only the run's language and English |
| 7 | Channel, region and client names | The run file can give them per language. Common channels have a built-in translation, used only when the run file gives no label | Always show them as written |

## 2. What there is today

Measured on `origin/main` at `2d73ae6`, on this laptop.

- **Business F's report:** 51 slides, 638 distinct texts, 564 once numbers
  are masked, about 4,400 words. Business E has 64 slides and 769 masked
  texts, so F alone doesn't exercise every sentence.
- **Business F's dashboard:** a 3.9 MB page with 309 distinct sentences in
  its data, plus about 220 written in `app.js`.
- **Text in the code:** about 850 pieces in `report/` and 140 in
  `dashboard.py`. The dashboard also shows sentences written in
  `results.py`, `compare.py`, `evidence.py`, `grades.py`, `grading.py`,
  `grade_limits.py` and `health_rules.py`. I expect 1,200 to 1,500
  catalogue entries.

Seven things in the code get in the way:

1. **Sentences are glued from English fragments**: inline plurals
   (`model{'s' if n != 1 else ''}`), `rules.join`, `fmt.count_word`,
   `a_or_an`, and `.capitalize()` or `.lower()` in mid-sentence. Word
   order, gender and German capitals break this.
2. **The slide builder reads its own output**: `fmt.tick` strips a unit
   off a finished string, `_signed` parses one, and the question pills
   take their colour from the words "Yes" and "Partly".
3. **Some words live in the renderers**: "THE DECISION", "PATH TO YES",
   "PAYS BACK" and "Return by region" are in `draw.py` and
   `draw_appendix.py`, so they never reach the slide model.
4. **Lines break only at spaces**, which Chinese and Japanese don't use.
5. **A slide's size is fixed and many labels are drawn on one line**, with
   no width limit. On F's slide 16 the label "28.4M revenue" already ends
   at the slide's edge in English. Longer German or French has to fit by
   wrapping or shrinking.
6. **"$1" is fixed text**, whatever the run's currency.
7. **Dashboard sentences also go to the MCP tools**, which stay English.

## 3. One catalogue

**Files.** `src/rapid_mmm/locales/en.json` is the source, with one file
per language beside it. The report and the dashboard read the same files.
Standard library only, since the dashboard needs no extra.

```json
"exec.headline.paid_back": {
  "text": "Les médias ont rapporté {amount} pour chaque {unit} investi.",
  "status": "machine draft, needs native review",
  "source": "3f9a1c"
}
```

- `en.json` has the English text and a note for the translator: where it
  appears, what each placeholder holds, and its length limit if any.
- `source` is a short hash of the English it was translated from. When the
  English changes, the entry is out of date and a test fails until it is
  translated again, which also returns its status to draft.

**Messages are whole sentences** with named placeholders, plurals and
choices, in a small subset of ICU MessageFormat:

```text
{n, plural, one {# model passes} other {# models pass}} the health standard.
```

The plural forms per language come from CLDR (Arabic has six; Chinese,
Japanese and Korean have one). A channel's name goes only where the
sentence works whatever its gender. Lists use each language's own joining
("A, B et C", "A、B、C").

**In the code**, `t("exec.headline.paid_back", amount=…)` returns a `Text`:
a string in the active language that also remembers its key and its raw
values. It behaves as a string everywhere, so the code around it barely
changes. The MCP tools never set a language, so they get the English they
get today.

- **Active language:** `build_report(run, lang="fr")` sets it for that
  build and restores it afterwards. `fmt` and `rules` keep their
  signatures.
- **`grades.json` stays in English.** The report already maps each grade
  reason to client wording through a table and stops on one it doesn't
  know. That table gives catalogue keys instead. The dashboard uses the
  same mapping.
- **Text saved in an export at fit time** (some health messages and engine
  notes) is rebuilt from the check's name and numbers where the export
  has them. Otherwise it shows in English, labelled "in the engine's own
  words".
- **Text someone wrote in a run file** (notes, footer, names) is never
  machine-translated. A run file can add a `translations` block per
  language. Without one the text shows as written, and the command says
  which texts those were.

**English doesn't change.** The committed snapshots for A, C, D and E must
pass as they are, and I add one for F before touching any wording. A run
in euros reads "1 €" in French and still "$1" in English: that older fault
gets its own pull request ([DECISIONS](../DECISIONS.md#open-no-decision-yet)).

**Rejected:**

- **gettext `.po` files**, keyed by the English sentence: every English
  edit would orphan its translations, and JavaScript would need its own
  reader.
- **Translating the finished slide model:** the sentences already hold
  numbers and names, so there is one per business and nothing to review
  once.
- **Calling a translation service when a report is built:** client data
  would leave the machine, and no one could review the text first.

## 4. Numbers, currency and dates

One table per language, in the catalogue, read by both `fmt.py` and
`app.js`, so the two can't disagree and a browser's version doesn't change
a figure. The values come from CLDR, and a test compares them with Babel
(a test dependency only). Rounding stays half up.

| | 75.6M | 1.23B | 950k | −16% | 22 Dec 2025 |
|---|---|---|---|---|---|
| en (unchanged) | 75.6M | 1.23B | 950k | −16% | 22 Dec 2025 |
| fr | 75,6 M | 1,23 Md | 950 k | −16 % | 22 déc. 2025 |
| es-419 | 75.6 M | 1230 M | 950 mil | −16% | 22 dic 2025 |
| pt-BR | 75,6 mi | 1,23 bi | 950 mil | −16% | 22 dez. 2025 |
| de | 75,6 Mio. | 1,23 Mrd. | 950.000 | −16 % | 22. Dez. 2025 |
| it | 75,6 Mln | 1,23 Mld | 950.000 | −16% | 22 dic 2025 |
| nl | 75,6 mln. | 1,23 mld. | 950.000 | −16% | 22 dec 2025 |
| ar | 75.6 مليون | 1.23 مليار | 950 ألف | −16% | 22 ديسمبر 2025 |
| zh-Hans | 7560万 | 12.3亿 | 95万 | −16% | 2025年12月22日 |
| ja | 7560万 | 12.3億 | 95万 | −16% | 2025年12月22日 |
| ko | 7560만 | 12.3억 | 95만 | −16% | 2025년 12월 22일 |

- Chinese, Japanese and Korean count in ten-thousands, so the same figure
  has different digits. Tests therefore compare raw values, not printed
  digits.
- "B" for billion must never reach a Spanish or German reader, whose
  *billón* and *Billion* are a thousand times larger.
- Italian and Dutch thousands are written out: CLDR's short form there is
  "950K", which isn't business usage. Latin American Spanish takes "950
  mil", because CLDR mixes "950 k" with "9.5 K". These and the negative
  sign (always "−", as now) are the deliberate differences from CLDR,
  listed in the test.
- "43 cents" becomes a decimal amount outside English ("0,43 $").

## 5. Choosing the language

In this order: `--lang`, then `"language"` in the run file, then
`"language"` in the `workspace.json` beside the run file, then English.

- **At setup:** `rapid-mmm init --lang fr` writes `"language": "fr"` to
  the models folder's `workspace.json`, keeping what is already there. In
  a terminal, `init` asks, offering English. The prompt itself is English.
- **Per report:** `--lang` on `rapid-mmm report` and `rapid-mmm-report`,
  and on both dashboard commands for the language the page opens in.
- An unknown code is refused, with the list of codes. `es`, `pt` and `zh`
  are accepted for `es-419`, `pt-BR` and `zh-Hans`.
- The slide model's `meta` records `lang` and `dir`, and the HTML and PDF
  declare the language.

## 6. The dashboard's language switch

- **One page, still offline.** Numbers are stored once. *Built differently
  from what was approved:* the plan was to store each sentence as its key
  and values, for `app.js` to write. Instead the page keeps its English
  data as it was, plus a list per language from each English sentence to
  its translation, made by building the page's texts once per language on
  the same computed numbers. The build stops if a language changes a value
  that isn't text, or gives one English sentence two translations. Only
  the sentences `app.js` itself writes (as a slider moves, say) come from
  messages embedded in the page. The English data doesn't change, so
  whatever reads it still works.
- **A tool's own sentences** (a grade's reason, a comparison's summary)
  are recognised by the catalogue's `tool.*` patterns. One with no pattern
  stays in English, marked as English, rather than half translated.
- **Size:** I estimate 0.6–1 MB for all 11 languages, on a 3.9 MB page.
- **A menu in the header**, each language named in itself (Français,
  العربية, 日本語). It sets `?lang=fr` and keeps the tab, dataset and region,
  as the dataset switch does, so a link opens in the same language.
- **Fonts:** the page still downloads none. Each language names the fonts
  Windows, macOS, iOS and Android already have.
- `mmm.js` does the planner's maths and isn't touched.

## 7. Arabic, right to left

**Report.** Every shape and line of text passes through one list before
the HTML or PDF is drawn, so mirroring happens once, there: `x` becomes
`1600 − x` and left-aligned becomes right-aligned. A plot's own area is
moved to its mirrored place but not flipped inside.

- **HTML:** the browser joins and orders the letters. Two traps: the font
  subsetter now keeps only kerning, which would leave Arabic letters
  unjoined, and each line's width is pinned from the font's metrics, which
  must be the joined width. The letter spacing on small headings is
  dropped, because it breaks joined script.
- **PDF:** reportlab's own right-to-left option needs `rlbidi`, which
  isn't on PyPI. `python-bidi` puts each line in visual order instead, and
  `uharfbuzz` shapes it through reportlab's shaping support. The text has
  to stay selectable, not become outlines.
- **Not yet proven.** I read reportlab's source but haven't drawn Arabic
  with it. The second PR starts with a one-slide trial in both formats, and
  stops there if it fails.

**Dashboard.** `dir="rtl"`, with the stylesheet's left and right rules
changed to start and end. Charts take Chart.js's right-to-left legends and
tooltips; time and spend axes stay left to right.

## 8. Fonts in the report

| Script | Font | Source |
|---|---|---|
| Latin | Inter, as now | already vendored; has every character I checked for the seven Latin-script languages |
| Arabic | Noto Sans Arabic | Google Fonts, OFL 1.1 |
| Chinese, Japanese, Korean | Noto Sans SC, JP and KR | Google Fonts, OFL 1.1 |

- **TrueType builds only.** reportlab refuses the `.otf` builds (it stops
  on PostScript outlines), so I use Google's variable `.ttf` files (17.8,
  9.6 and 10.4 MB, and 0.8 MB for Arabic).
- **Fetched, not shipped.** The first report in Arabic, Chinese, Japanese
  or Korean downloads that language's one file from a fixed address: a
  pinned commit of the Google Fonts repository, never "latest". The other
  seven languages never fetch anything, and neither does a dashboard.
- **Checked before it is used.** The file's SHA-256 is a constant in the
  code. A file that doesn't match is deleted and the report stops, saying
  so. It downloads to a temporary name and takes its real name only once
  it matches, so an interrupted download is never used.
- **Kept in the user folder** (`fonts/`, under `RAPID_MMM_HOME` when that
  is set), and checked again on every use.
- **Offline**, the report stops with a message naming the file, its
  address, its SHA-256 and the full path of the folder to put it in.
- **The command says it is downloading**, with the file's name and size,
  before it starts. Nothing about the report or its data is sent.
- **The hosted demo's Docker build can include them:**
  `rapid-mmm fonts --lang ja` (or `--all`) fetches and checks them ahead
  of time, so the running container needs no network.
- **Two weights**, regular and bold, cut from the variable file on this
  machine when it is first fetched, and cached beside it. Inter's six
  weights map to them. Each report still embeds only the characters it
  draws.
- **The whole character set is there**, so a client's own channel name has
  its glyphs.
- **A character no font has stops the report**, naming the character and
  the text. An empty box never reaches a client.
- Latin letters and digits inside those lines stay in Inter.
- `THIRD_PARTY_NOTICES.md` names the four fonts and their licence, and
  the OFL text is cached beside each file. The CJK fonts reserve the name
  "Source", which I don't use.
- Fetching the four files while building this needs my go-ahead at the
  start of the second PR.
- **Tests** use a small stand-in file and a local address, never the
  network: a wrong checksum, an interrupted download, no network, and a
  file put there by hand.

**Line breaking:** Chinese and Japanese break between characters, never
starting a line with closing punctuation. Korean breaks at spaces.

**Fit:** text drawn on one line gets a width limit. It wraps if there is
room, otherwise it shrinks, never below 13 px in a business table (the
rule there today).

## 9. Translations and their review

- I draft every language's catalogue by machine, against a glossary of
  about 40 fixed terms per language: the grade words, breakeven, margin,
  "90% range", "test". ROI, mROI, R-hat and product names stay as they are.
- **Every entry is marked "machine draft, needs native review".**
- **Claims must not get stronger in translation.** The glossary fixes the
  words for "probably", "can't tell" and "not graded". A test checks that
  every sentence hedged in English is hedged in the translation, and that
  each language's own absolute words ("prouve", "garantiert") don't
  appear.
- **Checklist:** `docs/translations/<lang>.md`, generated from the
  catalogue: a tick box, the key, the English, the translation, and where
  it appears. A test keeps it in step.
- **Recording a review:** corrections go in the catalogue,
  `src/rapid_mmm/locales/fr.json`. Then `scripts/translations.py review fr
  --by <initials> --keys <start> …` (or `--all`) sets those entries to
  "reviewed". Editing an entry later, or its English, returns it to draft.
  *Built differently from the plan:* it was to read ticked boxes from the
  checklist and record a date. The checklist is generated, so ticks and
  edits in it would be lost at the next run, and git has the date.
- **The report says so.** Every slide's footer has one of these, in its
  own language, counted over the sentences that report uses:
  - "Machine translation, not yet reviewed by a native speaker"
  - "Machine translation, 412 of 564 texts reviewed by a native speaker"
  - "Translation reviewed by a native speaker"

  A run file's own footer note doesn't replace it. The dashboard's footer
  says the same, counted over that language's dashboard texts. English
  shows nothing.

## 10. Tests

| Asked for | How it is checked |
|---|---|
| No client string bypasses the catalogue | A made-up language wraps every catalogue text in ⟦ ⟧. Every sample business is built in it, and any word drawn on a slide or shown on the page outside the marks fails, unless it is a name from the run file. A scan of the source also fails on a sentence written outside the catalogue |
| Every language has every key | Same keys as English, same placeholders, the plural forms that language needs, no stale source hash, a status on every entry |
| Numbers per locale | The table in section 4 for every language, in Python and in `app.js` through Node, checked against Babel |
| Right to left renders | Arabic slides: mirrored positions, no text outside the slide, joined letters in the HTML's font and in the PDF, and the text readable back from the PDF |

Also:

- **Same numbers in every language:** each slide carries the same raw
  values in the same places as the English one.
- **Fit:** in every language, no text leaves the slide, enters the footer
  or runs past its box. The made-up language is also 30% longer than
  English, so most overflow shows before any translation exists.
- **English is unchanged:** the snapshots.

Each new check is made to fail once before I trust it.

*Built differently from the plan:* one test file takes the language as a
parameter (`tests/test_languages.py`, `-k fr` runs one), since one file per
language would repeat the same tests. The numbers are checked against a
table written by hand, not against Babel, which saves a dependency for two
languages; PR 2 decides again for eleven. The made-up language is built on
every sample business's report, and on business F's dashboard. The source
scan covers the modules that draw slides: elsewhere, the English left is
patterns that match a tool's words, and messages to whoever runs the
command.

**By eye:** business F in all 11 languages, 51 slides each, so 561 slides,
plus every dashboard tab in each language on desktop, and on a phone for
French, German and Arabic. I can check layout, clipping and joined letters
by eye. Whether the wording is right is for native reviewers.

## 11. The two PRs

**PR 1: framework, English and French** (`v0.12.2-languages`)

1. F's English snapshot, then the catalogue and `t()`.
2. The report's text moved to the catalogue, a module at a time, with the
   snapshots passing after each.
3. The dashboard's text, then the switch.
4. Number tables, `--lang`, `init`, the footer and the checklist script.
5. French, the tests in section 10 except right to left, and F checked by
   eye in English and French.

**PR 2: the other nine languages**

1. My go-ahead to fetch the fonts, then the one-slide Arabic trial in HTML
   and PDF. If it fails, the work stops there. Then the fetch, its checks
   and `rapid-mmm fonts`.
2. Mirroring, shaping, line breaking.
3. The nine catalogues and checklists, then all of F by eye.

Both update the CHANGELOG, `docs/LEARNINGS.md`, `docs/DECISIONS.md` and
`docs/commands.md`. Neither changes an estimate, a grade or a threshold.

**Overlap with other work:**

- **PowerPoint output** (`v0.12.2-pptx`, in progress) reads the same slide
  model. If it draws only what the model holds, it gets every language
  without extra work. Any word written in its renderer would need moving,
  as with `draw.py`. PowerPoint uses the reader's installed fonts and has
  its own right-to-left setting, so Arabic, Chinese, Japanese and Korean
  there are a follow-up. Whichever merges second rebases.
- **`rapid-mmm schedule`** (in progress) needs nothing if it builds
  reports from the run file, since the language is read from there.
- **The hosted demo** keeps its English report. Its dashboard gets the
  switch when it is next rebuilt.

## 12. Not in this work

- Traditional Chinese, other regional variants, and languages beyond
  these 11.
- Command-line messages, errors, MCP tool answers and the documentation.
- Translating what people write in their own files.
