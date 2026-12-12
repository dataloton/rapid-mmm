# Client report: plan (draft for approval, 2026-12-12)

Target: `docs/design/report_reference.html`, 53 slides built from business
E's committed exports. The report matches its slide order, chart types,
visual system and headline style. Every headline is generated from the
numbers by a named rule. None is hard-coded.

Nothing here is built yet. Four stages, each its own commit, each with
fail-once checks, the clean-clone suite and staging checks.

## 1. Architecture

```
exports + data + registry + grades + report.json
        │  (rapid_mmm.report.build: reads, never computes new statistics
        │   outside the scenario engine; never opens a truth file)
        ▼
slide model: [Slide(kind, section, kicker, headline, headline_rule,
              blocks=[Text | KPI | Table | Chart | GradeChip | Banner],
              footnotes)]
        │  numbers stored as floats + a format id; fmt() is the only
        │  place a number becomes text
        ├──► HTML renderer (stage 1; planner added in stage 4)
        ├──► PDF renderer, reportlab (stage 1)
        └──► PowerPoint renderer, python-pptx, native charts (stage 3)
```

- **Module layout (names checked free):** `src/rapid_mmm/report/` with
  `model.py` (slide and block types), `build.py` (exports to slides),
  `rules.py` (headline and sentence rules, the Yes / Partly / Not yet
  rules, grade wording), `scenarios.py`, `html.py`, `pdf.py`, `pptx.py`,
  `assets/` (CSS). Command: `rapid-mmm-report --run <report.json> --out
  <dir> --formats html,pdf,pptx`.
- **Run settings, `report.json`:**
  - the models to use;
  - optional data files (weekly data, media detail);
  - the margin;
  - white-label (agency name and logo, client name, colours);
  - the scenario presets (overridable; the defaults ship as package
    config, `report/presets.json`).

  Business E gets `data/business_e/report.json`.
- **Optional inputs:** a slide whose input is missing is left out, and a
  note says so. Vendor, funnel and creative slides need a media-detail
  file, and region slides need a model that exports regions. Sample A
  checks those paths.
- **The server stays light:** the report never runs inside the MCP server.

## 2. Honesty rules (every format; each is a test)

| Rule | Implementation | Test |
| --- | --- | --- |
| A model that fails health is never a number | models filtered by `health_rules.apply_standard` before `build` | a failed model's values appear in no slide; a copy with every model failing has no ROI anywhere |
| Sentence strength follows the grade | `rules.say(grade)`: A/B plain, C "likely", D "not decision-grade" | "clearly" (and a short list of absolutes) never within the same sentence as a D channel |
| Revenue vs profit | "per $1" is revenue; profit lines say "at a 40% margin (setting)" | every profit figure carries the margin label |
| Jargon only in the appendix | banned list (R-hat, posterior, adstock, divergence, ESS, prior) | business-section slides checked |
| Truth is never read | `build` opens files through one reader | an open() watcher fails on any path containing "truth" |
| Illustrative layout | a slide whose input hasn't passed validation shows the banner and example values only | banner present exactly when the validation file says not passed |

## 3. Slide list (the reference's order) and what feeds each

Stage 1 means the slide can be built from today's exports and data.
Stage 2 means it needs the new driver and creative exports; until those
pass validation it renders the illustrative banner, as the reference
does.

| # | Kicker | Source | Stage |
| --- | --- | --- | --- |
| 1 | Cover (white-label) | report.json | 1 |
| 2 | Agenda | slide list | 1 |
| 3 | Executive summary: 4 KPIs + decision box | summaries, grades | 1 |
| 4 | Your questions (Yes / Partly / Not yet + path to yes) | rules on ranges and grades | 1 |
| 5 | Top 10 findings with grades | rules, grades | 1 |
| 6 | Market & business context (revenue, own spend, competitor spend, price, availability, awareness) | weekly data | 1 |
| 7 | Why revenue changed (due-to waterfall) | **weekly contributions** | 2 (banner until then) |
| 8 | Media investment by channel by year | weekly data | 1 |
| 9 | Channel returns: three-engine ranges, revenue and profit breakeven | exports | 1 |
| 10 | Investment map (log scale; C/D faded, D dashed) | exports, grades | 1 |
| 11 | Where the models diverge (grades' agreement rule) | compare, grades | 1 |
| 12 | Diminishing returns | response curves | 1 |
| 13 | Budget scenarios overview | scenario engine | 1 |
| 14 | Experiments: completed + recommended next | registry, recommend | 1 |
| 15 | Roadmap | grades' actions, readiness | 1 |
| 16 | Appendix divider | — | 1 |
| 17 | A1 revenue breakdown (base vs media, by model and region) | exports (regions: hb) | 1; driver split 2 |
| 18 | A2 seasonality | weekly data (shape); model share 2 | 1 |
| 19 | A3 media calendar | weekly data | 1 |
| 20–22 | A4 regions compared, A5 regions overview, A6 return by region heatmap | hb's regional rows; weekly data | 1 |
| 23–30 | each region: results slide, then its scenario slide | hb regional curves | 1 |
| 31 | A7 scenarios by channel | scenario engine | 1 |
| 32 | A8 revenue driven by channel | exports | 1 |
| 33 | A9 funnel view | media detail + exports | 1 |
| 34–43 | channel deep dives (facts, return by model, weekly spend by region, response curve, return by region, vendors with CPM, funnel split, Performance / Saturation / Data / Implication strip) | exports, media detail, grades | 1 |
| 44 | A10 price, promotion & availability | **driver effects** | 2 (banner) |
| 45 | A11 effectiveness vs cost | media detail (CPM) + exports | 1 |
| 46 | A12 vendors | media detail | 1 |
| 47 | A13 creative & message spend | media detail | 1 |
| 48 | A14 returns by creative | **hb creative rows** | 2 (banner) |
| 49 | A15 experiments register | registry | 1 |
| 50 | A16 data checks | diagnose_data | 1 |
| 51 | A17 model health | shared standard | 1 |
| 52 | A18 data overview | weekly data | 1 |
| 53 | A19 method & glossary | fixed text | 1 |

Regions: today only hb exports regional rows, so the region slides
(20–30) use hb alone and say so. The stage 2 exports add regions for
PyMC-Marketing and Meridian.

## 4. Headline rules

Each slide kind has one rule. It is a function of the slide's numbers
and grades that returns the sentence and records the rule id. Examples
from the reference, and the rule that would produce each:

- Channel returns: "{channels above profit breakeven in every model}
  clear profit breakeven in every model; {channels below} fall short".
  Under the honesty rules, a D channel in the first group is worded "TV
  (not decision-grade)".
- Deep dive: "{channel} returns {lo}–{hi} per $1, {above|below} {profit|revenue}
  breakeven in every model | on both sides … depending on the model;
  {grade words} ({grade})".
- Region scenario: "{region}: rebalancing the same {spend} a year adds
  {gain} revenue; the most profitable option here is {preset}".

Where the reference's wording breaks a rule, the rule wins. I list those
below (section 9).

## 5. Scenarios

- **Presets as config** (`report/presets.json`, overridable in
  report.json):
  - Budget cut: −20% total, each channel 0.5×–1.0×;
  - Optimized flat: same total, each channel 0.7×–1.3×;
  - Best case: +20% total, each channel 1.0×–1.5×.
- **Allocation:** greedy marginal allocation from each channel's lower
  bound, in fixed steps, to the channel with the highest marginal
  revenue on the pooled mean curve of the healthy engines. Ties break by
  channel order. `results.optimize_budget` already takes per-channel
  `min_spend` / `max_spend`. I reuse its greedy step and check that the
  two agree on one engine.
- **Scoring:**
  - spend and revenue change per engine, from every draw: the 90% range
    across all healthy engines' draws pooled, and each engine's median;
  - profit change = margin × revenue change − spend change, labelled
    with the margin;
  - annualised by 52 ÷ the export's `period_weeks`.
- **Regions:** scored only with engines that export regions (hb today).
- **Flags:** a move on a D-graded channel is marked "test first". Spend
  outside the training weeks' weekly range is marked as extrapolation,
  with the dashboard's rule.

## 6. New exports (stage 2) and their validation

**What each engine exports:**
- `contributions_weekly.csv`: date × region × driver, with the posterior
  mean and the 5% and 95% quantiles. Drivers cover every control, not
  just media: price, discount and promotion, availability, distribution,
  competitor activity, weather and holidays, brand metrics, trend and
  seasonality, the baseline, and the residual.
- `contributions_yearly_draws.csv`: draws of each driver's yearly total
  per region. Weekly draws for every driver would be about 3 million
  numbers per engine, over the 50 MB commit limit, while yearly draws
  are enough for the due-to's ranges.

**Due-to:** the year-on-year revenue change = Σ driver changes +
residual change. The residual step makes it sum exactly, and a test
checks that. Each step's 90% range comes from the yearly draws.

**Driver effects:** each one's elasticity (log-log drivers) or per-point
effect, with a 90% range and an agreement flag across models (the
grades' agreement rule).

**hb creatives:** hb's creative and message-theme split as its own rows
(`creative_summary.csv`), graded with the same rules.

**Per engine:**
- **hb:** computed from its posterior; regions are native.
- **PyMC-Marketing:** from the saved model's contribution functions. The
  saved model is git-ignored and exists only in the main checkout.
- **Meridian:** media contributions come from its `Analyzer`. Controls
  are computed from the posterior (the control coefficient × the
  standardised control), checked against its total fit. This must run
  on GitHub Actions (no AVX2 here), so a workflow run is needed.

**Validation on business E, fixed before any export is run (proposed):**

| Check | Truth (from the generator, read only by the validation script) | Pass |
| --- | --- | --- |
| Price elasticity | −1.2 (log-log, on base price) | the 90% interval covers −1.2 **and** the median lies in −0.9 to −1.5, in every healthy engine judged |
| Availability effect | the generator's coefficient on log(OSA) (`b['losa']`, recovered from the generator, not a summary) | the 90% interval covers it and the median is within 25% |
| TV creative returns | brand story 1.60, offer-led 1.92 (planted, per performance $) | each theme's 90% interval covers its planted value, judged against realised ROI recomputed by the generator, never the design value |
| OLV creative returns | brand story 1.50, offer-led 1.80 (planted) | as for TV |
| Due-to sums | — | Σ steps = revenue change to rel 1e-9 (a code check) |

A check that fails leaves its slide on the illustrative banner and is
reported. Criteria don't change after the exports are seen.

**A risk to state now:** the weekly data's `price` is a regional average
over 8 products. The planted elasticity acts on each product's base
price, and most of that variation is between years, where it moves with
trend. The 4–6× miss you saw may be identification, not a bug. If so,
the price slide stays illustrative and the report says why.

## 7. Formats

- **HTML:**
  - 1600×900 slides;
  - Inter named in CSS with fallbacks, no font download, as the
    dashboard does;
  - inline SVG charts;
  - no external requests;
  - the stage 4 planner as inline script.
- **PDF (stage 1):** reportlab draws each slide from the slide model on a
  16:9 page, in vector. It isn't printed from the HTML: the page breaks
  and number formatting would drift from the PowerPoint's.
  - New dependency, `reportlab` (BSD, pure-Python wheels for 3.12/3.13;
    needs Pillow and charset-normalizer). Tests read the PDF back with
    `pypdf`.
  - **Fonts:** reportlab can use Inter only from TTF files. Either I
    vendor Inter's OFL font files into the package (a download that
    needs your OK), or the PDF falls back to Helvetica.
- **PowerPoint (stage 3):** `python-pptx`, with native charts (bar,
  scatter, line, waterfall as stacked bars) and editable text. Same
  slide order as the PDF.
- **Optional extra `[report]`:** reportlab, pypdf and python-pptx. None
  of them pins numpy or ArviZ, so there should be no new `[tool.uv]`
  conflict. uv isn't installed here, so I check with `pip install
  --dry-run` against each of the pymc / meridian / causalpy extras and
  say the uv lock is unverified. CI would install `.[dev,report]`.
- **Number identity:** every number in the slide model appears as the
  same string in the HTML text, the PDF text (pypdf) and the PowerPoint
  (text frames and the native charts' data).

## 8. Tests

- **Snapshots:** the slide model as JSON for businesses A, C, D and E.
  It's small and diffable, and the renderers are tested from it. The E
  HTML is regenerated and hashed.
- **Business E against the reference:** the same 53 kickers in the same
  order, and each headline produced by the rule mapped to that slide.
  Text can differ where a rule overrides the reference.
- **Health and honesty:** the honesty-rule tests, the failed-health
  copies, the jargon guard, the truth-file watcher and the
  number-identity test.
- **White-label:** with a brand set, no product name appears. Margin: the
  profit lines move with it.
- **No client data:** fixtures come only from the synthetic businesses.
- **Scenarios:** the presets read from config, bounds respected, totals
  exact, the greedy step against `optimize_budget`, and annualisation.
- **Stage 4:** the planner's JS against the Python scenario engine
  within a stated tolerance: each allocation equal to the step, revenue
  and profit to rel 1e-9.
- Fail-once on each new check.

## 9. Where the reference conflicts with the truth or the rules

1. **A14 headline:** "On TV, brand-story creative returns more per dollar
   than offer-led" is the reverse of the planted truth (offer-led 1.92,
   brand story 1.60). It's illustrative, and the real slide will say what
   the validated export says.
2. **Executive headline:** "Media earned about $2 for every $1" rounds
   down 1.94, 2.63 and 2.70. The rule would give "about $2–3".
3. **Channel returns headline:** "TV and radio & print clear profit
   breakeven in every model" states a D channel (TV) plainly. Under the
   sentence-strength rule it becomes "Radio & print likely clears profit
   breakeven in every model; TV does too, but not decision-grade".
4. **Experiments headline:** "A real test proved TV works": I'd use
   "showed" and keep the measured −4.1% with its range.
5. **"One is left out of every number in this report":** that's
   `meridian_calibrated` (FAIL). It needs listing in report.json. E has
   no models.json, so the run file names hb_fit, pymc_fit, meridian_fit
   and meridian_calibrated.

## 10. Stages

1. **Slide model, HTML and PDF** for the slides marked 1. Slides 7, 44
   and 48 carry the illustrative banner. After this stage, I render
   business E and compare it side by side with the reference before
   committing.
2. **Driver and creative exports**, with validation on E against
   criteria fixed first. Slides 7, 44 and 48 go live only on a pass.
   Meridian's part runs on GitHub Actions.
3. **PowerPoint.**
4. **Interactive planner:** presets, plus sliders per channel and region.
5. **Brand to demand (v0.12).** Planned only; built after stages 1 and 2.
   - **Model:** media → brand metrics (awareness, consideration, branded
     search), then brand metrics → revenue, the second part taken from
     stage 2's driver contributions.
   - **Reporting:** each channel's short-term and long-term return side
     by side, each with a 90% range and a grade. The long-term grade is
     separate because it rests on more assumptions (the brand model, its
     carryover, the brand-to-revenue link).
   - **Validation:** on business E against the planted brand pathway,
     read only by the validation script. Pass criteria are written and
     fixed before the first run, and nothing reaches the report until
     they pass.
   - **Slides:**
     - business section: long-term against short-term return per
       channel, after channel returns;
     - appendix: a brand metrics deep dive (each metric over time, what
       moves it, and its link to revenue).

     Until validation passes, both render with the illustrative banner.
