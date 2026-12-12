# Client report

Back to the [index](../LEARNINGS.md).

## Browsers measure Inter wider than its own metrics

*2026-12-11, v0.11.* The layout wraps and places text using Inter's
advance widths, read through reportlab, and the PDF matches them exactly.
Chrome drew the same strings about 2% wider. A 17 px line measured at 334
px drew at 340 px, so styled runs placed end to end overlapped by a few
pixels. Each SVG `<text>` now carries `textLength` set to the layout's
width, with `lengthAdjust="spacingAndGlyphs"`. The browser then fits each
line to the width the layout gave it, so HTML and PDF place every line
the same way.

## A year comparison needs whole years

*2026-12-11, v0.11.* Business C's data run from July 2024 to June 2026.
Grouped by calendar year, its "2024" has 26 weeks and "2026" has 25, so
"revenue grew from 2024 to 2025" compared half a year with a full one.
When any calendar year has fewer than 52 weekly dates, the report
compares 52-week years counted back from the last week, and it labels
them wherever they stand in for years:

- headlines say "the 52 weeks to 22 Jun 2026";
- axes and columns say "To 22 Jun 2026";
- a footnote names each period.

Calendar years stay when every year is whole, as on business E. Business
D's 2025 has 51 Mondays, so D gets 52-week years too.

## Check generated text on every business, not only the one it was written on

*2026-12-11, v0.11.* The headline rules were written against business E.
Running them on A, C and D found four problems E couldn't show:

- "fell from 9.00M to 9.00M": D's yearly budget is flat. The rule now has a "held at" case.
- Channel names lower-cased ("tv") where a run file gave no labels.
- A middle value off the end of the returns axis (D's paid search, 15–18 against an axis ending at 10).
- Table headers too wide for their column once years became 52-week labels.

The snapshots of A, C, D and E were recorded only after each render had
been checked by eye. Recording first and looking later would have frozen
these problems into the tests.

## The wheel ships every file under the package folder

*2026-12-11, v0.11.* Hatchling's wheel target includes every file under
`src/rapid_mmm`, not only Python files. The fonts, `OFL.txt` and
`SHA256SUMS` therefore ship without a package-data setting. I confirmed
this by building a wheel and listing it. `tests/test_report.py` checks
that nothing in `pyproject.toml` excludes them.
