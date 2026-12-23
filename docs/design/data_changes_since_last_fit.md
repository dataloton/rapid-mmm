# What changed in the data since the last grades (0.13)

*Draft, 2026-12-22, for my approval. Design only, no code. The choices
marked **Decision** are open. Decided 2026-12-22: exports hold no weekly
figures, only a keyed fingerprint per week and channel; and `grades.json`
records when grading ran. Both belong to [the 0.12.2 part](#the-0122-part).
Decided 2026-12-23: the secret is copied by hand between machines.*

## The question for a buyer

**These grades were made last month. Has my data changed since, and do
they still hold?**

Data moves in two ways. New weeks arrive, which is normal. Past weeks are
also rewritten: a platform restates its spend, returns are booked, a
region is added. A grade says nothing about either today.

## What the fingerprints can and can't say today

Every export records `data_fingerprint`: one hash of the whole data file,
with line endings normalised. `grades.json` copies it for each model.

- **It can say whether** two files differ. The optimiser uses this to
  ignore grades made on other data than the loaded models'.
- **It can't say where.** One hash has no weeks or channels in it. It also
  changes when `0.00` is saved as `0`, though no number moved.
- **Nobody compares it with the data as it is now.** If the models and
  grades are both a month old, they match each other, and nothing
  mentions that the file has moved on.
- **Nothing says when.** `grades.json` records no date.

So "which weeks and which channels" needs a finer record, made when the
model is fitted. It can't be recovered later from the one hash.

## The method

A fingerprint per piece, beside the one for the file. The comparison is
ordinary file comparison, not a statistical method. The fingerprints are
keyed hashes (HMAC, Krawczyk et al. 1997, with SHA-256).

**`data_profile.json`, written beside each export at fit time:**

- for each week and channel, a fingerprint of that channel's spend in
  every region;
- for each week, a fingerprint of the outcome in every region;
- one fingerprint for all the file's other columns together (price, the
  other controls and anything else), so a changed price can be told from a
  file that was only saved again;
- the names only: weeks, regions, channels and columns;
- the label of the secret used (below), never the secret;
- the whole-file fingerprint, tying the profile to the export.

**No client figure is stored in this file:** no value, total or average, by
week or region. Other export files already hold some: period totals, each
channel's spend range and, with a holdout, the actual weekly sales of the
held-out weeks (`holdout_predictions.csv`). This design adds none and
removes none.

Values are read as numbers before hashing, and rows are sorted, so `0.00`
and `0` agree and row order doesn't matter. An empty cell has its own
mark: it never equals zero.

### The secret

A plain hash of one number can be guessed: with one national region,
someone holding the export could try likely amounts until one matched. So
each fingerprint mixes in a **secret kept only in the user folder**.
Without it, nobody can test a guess. Every dataset therefore keeps
week-by-week detail, however few regions it has.

- **What it is:** 32 random bytes, made the first time a profile is
  written, in a file of its own in rapid-mmm's user data folder. One
  secret serves all of a user's datasets.
- **Where it never goes:** an export, `grades.json`, a report, a tool's
  answer, a log or an error message. `doctor` may say that it exists and
  where, never what it holds.
- **What the profile keeps instead:** a short label computed from the
  secret, so the tool can tell whether two profiles used the same one. The
  secret can't be worked out from the label.
- **The week and channel are mixed in too,** so two weeks with the same
  figure get different fingerprints. Nobody can pick out the weeks a
  channel was off.
- **It is never overwritten.** If the file is there but can't be read, the
  tool says so and makes no new one.

**If the secret is lost** (a new computer, a deleted user folder):

- The next fit makes a new secret. Its profile, and today's data, **can't
  be compared week by week with older fits**, and the tool says so. It
  never shows a different secret as "everything changed".
- What needs no secret still works: whether the file changed at all, weeks,
  regions and channels added or gone (their names are stored as they are),
  and when grading ran. Only rewritten past weeks can't be found.
- If the old data file is still there and matches the export's whole-file
  fingerprint, the comparison is made from the file itself, and nothing
  is lost.
- From the next fit on, comparisons work again. Fits, grades and reports
  aren't affected.

**The same happens on another computer:** a colleague's, or the cloud
machine a Meridian fit ran on. Each has its own secret unless the file is
copied over by hand.

### The comparison

It gives one line per finding:

| Finding | Example |
|---|---|
| New weeks | 13 weeks added, 2025-12-29 to 2026-03-23 |
| Weeks gone | 4 weeks no longer in the file |
| Past weeks rewritten | TV spend changed in 3 weeks: 2025-03-03 to 2025-03-17 |
| Channel or column added or gone | Audio spend is new |
| Region added or gone | Halifax is new |
| Something else changed | Spend and sales are the same; another column, such as price, isn't |
| Saved again, same numbers | The file was rewritten; no value changed |

**What it can't say:**

- **How much** a week changed, or in which direction. That would need the
  figures.
- **Which region** changed.
- **Whether other regions changed too**, once a region is added or gone:
  every week's fingerprint covers all regions, so all of them differ. It
  reports the region and doesn't list the weeks as rewritten.

## Does a change matter?

| Level | When | What to do |
|---|---|---|
| **None** | Same numbers | Nothing |
| **Minor** | Under 13 new weeks | Carry on; refit at the usual time |
| **Check** | Past weeks rewritten, or something else changed | Ask what changed. Refit if it's more than a small correction |
| **Refit** | 13 or more new weeks; weeks, regions or channels added or gone | Refit and grade again before acting |

- **13 weeks** is a quarter, the period the buying limits already use.
- **"Check" replaces a size rule.** An earlier draft called a rewrite
  above 1% a refit. Without stored figures the size isn't known, and
  sending every small restatement to a refit would teach people to ignore
  the note. The tool names the weeks and channels; a person who knows the
  data judges the size.

## The 0.12.2 part

Two small records ship first, because neither can be added to old files
later. The comparison, the tool and the wording come in 0.13.

**1. The profile.** Every fit command writes `data_profile.json`, as
described above: keyed fingerprints per week and channel, per week for the
outcome, and one for all other columns. The first one also makes the
secret in the user folder. Nothing reads the profile yet. Every fit made
from then on, with the same secret, can be compared week by week. If the
secret can't be read or written, the fit still finishes: it writes no
profile and says why.

**2. When grading ran.** `grades.json` gains `graded_at`: the date and time
in UTC, to the second, such as `2026-12-22T21:14:05Z`. `grade_models`
returns it and `grades_summary.md` shows it.

- **It never affects a grade.** No rule reads it.
- **Tests that compare grades with a committed file** leave this one field
  out, or they would fail on every run.
- **Committed grades aren't given a made-up date.** They gain the field
  when they are next regraded. Until then, and for any older file, the
  wording leaves the date out: "since these grades were made".
- **Buyers see a date in their own time zone**, without the time.

**Tests:**

- F's profile holds no spend or sales figure: a search for every one of
  its values and national weekly totals finds none.
- Two fits of one file with one secret give the same profile. With two
  secrets, every fingerprint and the label differ.
- On a one-region copy of F, trying the true figure for every week without
  the secret matches nothing.
- Two weeks when a channel is off have different fingerprints.
- After a fit, the secret is in no file of the export, and not in the
  command's output.
- An unreadable secret file is left as it was, and the fit still finishes.
- Grading twice gives the same file except for `graded_at`.
- Grading a file from before the change still works, without a date.

## How it runs in rapid-mmm

| Engine | What it needs |
|---|---|
| hb, PyMC-Marketing, Meridian, Robyn | Each fit command writes the profile. It reads the CSV and the config, not the model, so all four use the same code. |

- **Code:** `src/rapid_mmm/data_changes.py`, standard library only, so the
  server can use it. `export_common.write_export` must treat the profile
  as an optional file and remove an old one, or another fit's profile
  could survive a re-export. `grading.write_grades` adds `graded_at`.
- **Tool (0.13):** a new read-only tool, `get_data_changes(config?)`, and
  `rapid-mmm changes`. The config defaults to the data the workspace names.
  Nothing is fitted.
- **Also shown in (0.13):** `grade_models`, `get_model_health`, the
  dashboard's grade header and the report's A19. Each reads the same
  result.
- **Models on different files:** each is compared with its own data. A
  recorded derivation, such as business C's Meridian file, is followed
  through its existing note.
- **Time:** under a second for a file of a few thousand rows (my
  estimate). No fits.

**Older exports have no profile.** When the old file is still there and
its fingerprint matches the export's, the profile is built from it.
Otherwise the tool says that the file changed and that it can't tell
where. It never guesses. Re-exporting doesn't help unless the old data is
there.

## How it feeds the four questions

It changes no letter. The grade was right for its data; the note says that
data has moved, and which answers to read again.

| Change | Questions it touches |
|---|---|
| New weeks | 1 (those weeks are a fresh check of the forecast) and 2 (spend may vary more now) |
| Sales rewritten | All four |
| One channel's spend rewritten | 2 for that channel, and 3 |
| Weeks of a geo test rewritten | 4 for that channel: read the test again |
| A new channel | All four: its sales were credited to something else |
| Something else changed | 1 and 2 |

At **Refit**, the grade is shown with "made on earlier data" beside it,
and the next step begins with "refit". At **Check**, the next step begins
with "check what changed". The buying limits stay, unless Decision 1 goes
the other way.

## Acceptance test

No fits, so it runs in seconds. Every case must give exactly the expected
findings and no others.

| # | Old file → new file | Must report |
|---|---|---|
| 1 | Business F → the same file | None |
| 2 | F → the same, with other line endings, rows shuffled and `0.00` written as `0` | Saved again, same numbers; None |
| 3 | F without its last 13 weeks → F | 13 new weeks; Refit |
| 4 | F without its last 4 weeks → F | 4 new weeks; Minor |
| 5 | F → TV up 10% in Toronto in one week | TV and that week, no other; Check |
| 6 | F → sales down 2% in every week of 2025 | Sales, those 51 weeks (F has 51 in 2025); Check |
| 7 | F → one region gone, one channel added | Both, with no weeks listed as rewritten; Refit |
| 8 | F → 1,000 moved from Toronto to Ottawa in one week of search | Search and that week, though the national total is the same; Check |
| 9 | F → one spend cell emptied | That channel and week, now with an empty cell; Check |
| 10 | F → price changed in one week | Something else changed; spend and sales the same; Check |
| 11 | Business D: `weekly.csv` → `meridian_weekly.csv` | Four indicator columns and population added, awareness gone, and no sales or spend changed |
| 12 | F with its regions added up to one national region → TV up 10% in one week | TV and that week, no other; Check |
| 13 | Case 5 with the secret deleted in between, and no old file | The file changed; it can't be compared week by week, and why. No week or channel listed |
| 14 | Case 13 with the old file still there | The same as case 5 |

- **Case 11 is a real pair**, compared by hand in the pooled-fits note, so
  its answer is known. None of those columns is a channel, so they are
  listed without setting a level.
- **An export with no profile and no old file** must say it can't tell
  where.
- **Each case is seen failing once**, for example by hashing the text
  instead of the number (case 2), or the national total instead of the
  regions (case 8).
- **If a case fails, it is a bug.** There is no statistics here, so
  nothing ships until all fourteen pass.

## What a buyer sees

**Nothing changed.**
> Your data hasn't changed since these grades were made on 15 December.

**Minor.**
> Four new weeks have arrived since these grades were made on 15 December.
> They still hold. Refit at your usual time.

**Check: past weeks rewritten.**
> TV spend for three weeks in March was changed after these grades were
> made on 15 December. We can see which weeks changed, but not by how
> much. Ask whoever supplies your data. If it was more than a small
> correction, refit before you move TV money.

**Refit: new weeks.**
> These grades were made on 15 December and don't include your last 13
> weeks (from 29 December). Refit before you make the next plan.

**Can't tell where.**
> Your data file has changed since these grades were made. The model was
> fitted before we kept a week-by-week record, so we can't say which
> weeks. Refit to be safe.

**The secret is missing or different.**
> Your data file has changed since these grades were made on 15 December.
> We can't say which weeks, because the key this computer used to compare
> them is missing, or the model was fitted on another computer. Refit to
> be safe. Comparisons will work again after that.

## Open decisions

1. **Decision 1: should old data lower a grade or its buying limit?**
   *Recommended: no*, a note only. New weeks arrive for every user, so a
   cap would mark every grade down each quarter.
2. **Decision 2: the 13 weeks, and "Check" for any rewrite.**
   *Recommended: as above.*
3. **Decision 3: a new tool, or part of `diagnose_data`?** *Recommended: a
   new tool.* `diagnose_data` judges one file; this compares two.
4. ~~**Decision 4: a team that shares models.**~~ *Decided 2026-12-23,
   below.*

**Decided 2026-12-23:** the secret is copied by hand from one machine to
another: the docs say how, and rapid-mmm builds nothing to move it.
Whoever has both the secret and an export can test guesses, so it travels
apart from the exports.

**Decided 2026-12-22:**

- No weekly totals in exports; a fingerprint per week and channel instead.
- The fingerprints are keyed with a secret kept only in the user folder,
  for every dataset. Rejected: 4-week blocks for one national region,
  which lose the week.
- One extra fingerprint covers all other columns.
- `graded_at` in `grades.json`.
- The profile and `graded_at` ship in 0.12.2.

## Assumptions I made

- "The data behind the last grades" means the data each graded model was
  fitted on, as `grades.json` records it, not the data on the day grading
  ran.
- "Per week and channel" leaves regions out, so a changed region isn't
  named.
- Names of regions and columns aren't client figures. Exports hold region
  and channel names already.
- The current data is the file the workspace or fit config points to.
- "The user folder" is rapid-mmm's own data folder, the one that
  `RAPID_MMM_HOME` moves. An AI app's server and a terminal on one
  computer must find the same one, or they would hold two secrets; the
  label shows when that happens.
- The engines rapid-mmm runs may be named here; no other product is.

## Source

- Krawczyk, H., Bellare, M. and Canetti, R. (1997). HMAC: Keyed-hashing for
  message authentication. RFC 2104.

In this repository: [pooled fits and their data](pooled_fits_data_fingerprint.md),
[the grades framework](grades_framework.md) and
[data requirements](../data_requirements.md).
