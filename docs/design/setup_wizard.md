# Design note: the setup wizard, first slice (0.12.4)

Status: **approved 2026-12-24**, with the choices [at the end](#decisions).
Changed on 2026-12-29, after I compared it with the code, and on 2026-12-31,
when the five screens were built.

The wizard is a page on the user's own computer that takes them from an
installed Rapid MMM to a checked data file, without typing commands. This
slice builds five screens of the approved mockup (14 screens):

1. **About you**
2. **System check** (`rapid-mmm doctor`)
3. **Your data**, with column mapping (`rapid-mmm init`)
4. **Data check** (`rapid-mmm check`)
5. **Dashboard**, a link

It installs nothing and fits nothing.

## What I recommend, in short

- **The command is `rapid-mmm wizard`**, and it opens by itself
  [the first time](#the-first-time). `rapid-mmm setup` is taken: it installs
  one engine.
- **A small server from Python's standard library**, on `127.0.0.1` only. The
  one new dependency is `charset-normalizer`, to read a CSV that isn't UTF-8.
- **The page holds no modelling logic.** It calls the functions behind
  `init`, `check` and `doctor`.
- **The wizard sends nothing.** The two consent boxes in the mockup wait
  until there is somewhere to send to.
- **The dashboard link opens the sample** (business F), and says so, until a
  model is fitted on the user's own data.

## Where the mockup goes further than the code

I read every screen of this slice against `origin/main` at `6657fb9`, and
again at `b4a4b53` on 2026-12-29.

| The mockup shows | What exists | In this slice |
|---|---|---|
| CSV or Excel, five kinds of file | `init` reads one CSV | One CSV. An `.xlsx` is refused, with how to save it as CSV |
| Roles such as "Media performance", "Internal factor", "External factor" | `init` knows date, outcome, region, population, media spend and control | Those six, plus "Don't use". Price, promotions and holidays are all "Control" |
| "High confidence" beside each guess | `init` guesses from the column's name | "Suggested from its name", or "Choose a role" |
| "156 weeks, Monday start" before the check | Only the check reads the dates | Shown on the check screen |
| Memory, disk and graphics card | `doctor` reports memory and disk since 0.12.3 | Those two. The graphics card is dropped, as no engine needs one |
| "R found, from an app store" | `doctor` finds R and whether it has Robyn | What `doctor` says |
| Issues marked serious, moderate or minor | The check has `block`, `warn`, `pass` and `not applicable` | "Fix first", "Weigh", "Passed", "Not checked" |
| "Why it matters" and "Suggested" per issue | One sentence per finding | That sentence |
| "12 weeks held back", missing Canadian holidays, spotting promotions | Not in the check | Left out |
| Checks on any file | National data (no region column) is checked too, each week of the outcome against the weeks around it | The same |
| "We'll connect Rapid MMM" to seven AI tools | `connect` knows Claude Desktop, Claude Code, Cursor and Antigravity | The last screen shows the command for those. The others are told there is no connection yet |
| Google account | Nothing uses one | Left out |
| Google Fonts | They contact Google on every load | Inter, from the copy already in the package |
| LinkedIn button | Its address is LinkedIn's home page | Links to [my profile](https://www.linkedin.com/in/youssefhakim/), on the last screen |

## 1. The local page

### The command

```text
rapid-mmm wizard [weekly.csv] [--out FOLDER] [--lang en|fr] [--no-open]
```

- It starts the server, opens the browser and prints the address.
  `--no-open` only prints it.
- `--out` is the models folder, as in `init` (default `rapid-mmm-models` in
  the folder it was started in). The page shows the full path and can't
  change it.
- A CSV named on the command line is read where it is. One chosen in the
  page is copied, and so is any file that has to be converted
  ([section 3](#3-what-is-stored)).
- It stops with Ctrl+C, with "Finish" on the last screen, or after two hours
  without a request. A copy being saved is finished first.
- It needs the `diagnose` extra for screen 4. Without it the other screens
  work, and screen 4 gives the install command.

### The first time

Plain `rapid-mmm` and `rapid-mmm start` open the wizard when all four are
true:

- a person is at the terminal, so a script or a scheduled task never opens
  it;
- a browser window can open;
- the models folder has neither `workspace.json` nor `models.json`;
- neither `MMM_MODELS` nor `MMM_DATA_DIR` is set.

The first is asked in two ways: the input is a terminal, and the output has a
size. On Windows a program whose output goes nowhere (`NUL`) counts as being at
a terminal, but it has no size.

The second is always true on Windows and macOS. Linux needs a display
(`DISPLAY` or `WAYLAND_DISPLAY`) or a browser named in `BROWSER`. On a server
without either, Python would start a text browser such as w3m in the terminal,
and the page needs a real one. `rapid-mmm wizard` starts none there either: it
prints the address and says that no browser opened.

The terminal then says: "Nothing is set up in this folder yet, so the setup
wizard is opening in your browser:". The address follows on a line of its own,
since inside a sentence a long one would break. Then come "For the list of
commands, run rapid-mmm --help." and how to stop the wizard. If no address can
be opened, the command does what it does today, and `rapid-mmm wizard` gives the
reason.

A missing `workspace.json` isn't enough on its own. `init` writes that file
only when it is given a language, so people already set up would get the
wizard every time. The wizard always writes it when it saves. From then on
both commands do what they do today, and `rapid-mmm wizard` opens it again.
Someone who closes it before saving anything gets it again next time.

### Only this computer

- The server binds to `127.0.0.1`, never `0.0.0.0` or a name, on a free port
  the system picks. There is no option to change the address.
- Every request must carry the exact `Host` it was started on. This stops a
  website that points its own name at `127.0.0.1` (DNS rebinding).
- Every request that does something is a `POST` with the session token in a
  header and the page's own `Origin`. No answer allows another origin, so
  another site can neither read nor act.

### The one-time key

```text
http://127.0.0.1:51734/#key=<43 random characters>
```

1. The command makes a 256-bit key (`secrets.token_urlsafe(32)`).
2. The key sits after the `#`. Browsers don't send that part to a server, so
   it can't reach a log.
3. The page posts the key once and gets a session token. The key is dead from
   then on, and the page removes it from the address bar.
4. The token lives in the tab's `sessionStorage`, so a reload works. It goes
   in a header on every request.
5. A second tab, or the same address again, gets: "This address has already
   been used. Run `rapid-mmm wizard` again; your answers are saved."

**No cookie.** Browsers share a host's cookies across all its ports, so
another local program on `127.0.0.1` (Jupyter, say) would receive ours.
`sessionStorage` is kept per origin, and the port is part of the origin.

**What this doesn't stop:** a program already running as the same user. It
can read the user's files anyway. On a shared computer, another account
could see the browser's command line for a moment; the key working only once
narrows that, and the user would notice, because their own page would be
refused.

### Limits

| | Rule |
|---|---|
| Files served | A fixed list from the package. No path from a request is ever opened |
| Upload | CSV only, 50 MB at most, written to a temporary name, then renamed |
| File name | Refused if it holds a folder, a drive letter, or a character or name Windows reserves. It never chooses the folder |
| Page policy | `default-src 'none'`; scripts, styles, fonts and requests from this server only; no framing; `Referrer-Policy: no-referrer`; `Cache-Control: no-store` |
| A dashboard's policy | Its own: the scripts and styles inside the file run, and no request goes anywhere |
| Text from the file | Column names and values are written as text, never as HTML |
| Request log | Off |
| Errors | The same three parts as every command (what, why, what to do). A bug writes the usual log and shows its path, never a traceback |

Python's documentation says `http.server` isn't for production and has only
basic security checks. I accept that here because one person uses it, on
their own computer, behind the rules above. We don't use its file handler,
which follows links out of its folder.

**Rejected:** a web framework (a dependency for eight routes); a desktop app
(signing and installers per system); a hosted page (client data would leave
the computer).

## 2. The same functions as the commands

**Rule: if the page needs a fact or a decision the command doesn't have, it
is added to the command's function first.** The wizard module may read a
request, call one function, and write its answer. A test holds it to that
([section 7](#7-tests)).

| Screen | Calls |
|---|---|
| System check | `doctor.gather()`, `doctor.for_page()` |
| The file | `plain_csv.look()` |
| Columns | `init.suggest_roles()`, `column_hints.kind()` |
| Money or count | `outcomes.kind()`, as `init.outcome_type()` does |
| Write the configs | `init.create()` |
| Data check | `wrappers.run_check()` |
| Dashboard | `dashboard.build()`, `models.fitted()`, `init.fit_line()`, `connect.command()` |

The functions behind `init`, `check` and `doctor` return data since 0.12.3, and
the commands print it:

- **The data check is a second call**, after `init.create()`. If it fails,
  the page can still say what was written.
- **`doctor.gather(say=print)`**: the page passes its own `say`, to show
  "Checking PyMC-Marketing…".
- **Memory and free disk space** have the limits in
  [requirements.md](../requirements.md): 8 GB of memory the minimum, 16 GB
  recommended; 5 GB of free disk for hb and PyMC-Marketing, 10 GB for all
  four engines. Neither is a fault: reading results needs less.

### What the commands need before the screens

On 2026-12-29 I compared this note with the code, and ran 35 files through
`init` and the check. What the commands still lack comes in two parts.

**In a pull request of its own, before the screens**, because it changes
commands people already use:

1. **Every fit uses the config's currency** when `--currency` isn't given, in
   all four engines and in the no-media benchmark
   ([issue 144](https://github.com/dataloton/rapid-mmm/issues/144)). If both
   are given and differ, the command stops and says so. Today only the option
   reaches the export. A currency set in the config, as the check advises,
   never does, so a business in euros can get a report in dollars. `init` gets
   `--currency` and writes it in the configs. The commands that export a saved
   fit again follow the same rule, so hb's and Robyn's get a `--config` option,
   as the other two have. The tests cover the four engines, and a config in
   euros from the fit to its export.
2. **French column names in `init`'s own lists**, so that the terminal
   suggests them too. Today `Semaine`, `Région`, `Chiffre d'affaires` and
   `Dépenses TV` get no suggestion.
3. **`check` says where a problem is**, as a fit does. For a missing row a
   fit says "missing in on_toronto (2023-03-13)", and the check says
   "1 missing geo-week in 1 geo".
4. **`check` names a region the config gets wrong**
   ([issue 116](https://github.com/dataloton/rapid-mmm/issues/116)).
5. **`health`, `dashboard` and the server read the engines fitted so far**
   ([issue 146](https://github.com/dataloton/rapid-mmm/issues/146)). Today
   they stop at the first one in `models.json` that isn't fitted yet.
6. **A gap in the weeks gives one finding**, and no passed line that is
   false ([issue 147](https://github.com/dataloton/rapid-mmm/issues/147)).
7. **A Robyn fit stops before R starts when R would change a column's name**, and
   names the column
   ([issue 155](https://github.com/dataloton/rapid-mmm/issues/155)).

**With the screens**, since nothing else uses it yet:

1. **A reader for a CSV as a spreadsheet saves it** (`plain_csv`). `init` still
   reads the first line its own way, and stops on such a file: it writes no
   copy, so it has nothing to convert into.
2. **Three examples from each column**, for the data screen: the first three
   values that differ. Zeros and empty cells fill in only where a column has
   fewer than three others, so a column of 0 and 1 shows both.
3. **The files already there, as a list**, so that the page can name them
   before it replaces them.
4. **The fit commands as data** (`init.fit_line()`), for the engines that are
   ready. An engine in an environment of its own gets that environment's
   program.
5. **Each engine's command as data**, apart from the reason, so that "Copy"
   copies the command and nothing else. `doctor` gives the right command for
   every state the system check shows, but some sit inside a sentence
   ("reinstall it: …"). What it prints doesn't change: its two commands for
   Robyn are [issue 107](https://github.com/dataloton/rapid-mmm/issues/107),
   for 0.13.
6. **A section in [engines.md](../engines.md#hold-weeks-back-to-test-the-models)
   on holding weeks back**, for all four engines, which the last screen links
   to.
7. **A short code and its values on a refusal**, so that the page can say it in
   both languages. The terminal prints what it did before.
8. **Two facts the data check left out of its details:** how many rows repeat a
   week, and the totals behind the warning on units.

**Slow steps.** `doctor` imports PyMC-Marketing, which took 47 seconds the
first time in a new environment, and stops waiting at 120. So the system
check, the data check and the two dashboards (about 20 seconds each) run as
jobs: the page starts one, then asks for its state every second. One job runs
at a time. A data check counts for the setup it was made on, so saving another
one makes its result count as none.

### Routes

| Route | Does |
|---|---|
| `GET /` and its fixed files | The page. It holds no user data |
| `GET /texts.json` | The page's words in every language, the same for everyone |
| `POST /api/session` | Swaps the key for the session token |
| `POST /api/state` | The saved answers, where the user got to, and the versions the question box adds |
| `POST /api/profile` | Saves screen 1, or deletes it |
| `POST /api/upload` | Stores the CSV; returns its columns, examples from each and suggested roles, or what the page must ask about the file |
| `POST /api/data` | The same for the file that is there, read again. Takes the answer about decimal commas |
| `POST /api/configs` | `init.create()` |
| `POST /api/job` | Starts, or asks after, `doctor`, `check` or one of the two dashboards |
| `POST /api/results` | The models fitted so far, and the commands the last screen shows |
| `POST /api/finish` | Stops the server |
| `GET /dashboard/<random>/` | A built dashboard, or a page that waits for it. Its address is made for this session and can't be guessed |

## 3. What is stored

| What | Where | Why there |
|---|---|---|
| Name, email, AI subscriptions, how they are used | `profile.json` in Rapid MMM's user folder (`errors.user_data_dir()`) | About the person. A models folder is often shared or committed to git |
| Report language | `workspace.json`, `language` | Where `init --lang` puts it today. The wizard always writes it |
| Currency | `currency` in each config | Where the check reads it, and [every fit will](#what-the-commands-need-before-the-screens) |
| The data file | `uploads/` in the models folder, byte for byte | A browser gives a page the file's contents, never its path, and the configs need a path |
| A converted copy, when the file needs one | Beside it, in `uploads/` | The engines read only plain CSV |
| Configs and `models.json` | Where `init` writes them | Unchanged |

- **Everything on screen 1 is optional.** "Skip for now" writes nothing.
- **`profile.json` holds four fields:**
  `{"name": "", "email": "", "ai_apps": [], "ai_use": ""}`.
- **"Delete my details"** removes `profile.json`.
- **The email has one use:** beside the name on the report's "prepared by"
  line. The field says so: "Optional. Shown beside your name on your reports'
  prepared by line. Kept on this computer; Rapid MMM never sends it." The
  report has that line from 0.12.4 ([commands](../commands.md#report)).
  Without a name there is no line, and without an email it shows the name.
- **Nothing else in the profile reaches a report**, and none of it goes into
  an error log, `doctor --report`, an export or a question. A test looks for
  a planted name, email and subscription in each.
- **The user's original file is never changed.** The browser hands over its
  contents, and only the copy is written. A file named on the command line
  is opened for reading only.
- **The copy's fingerprint is recorded** (its SHA-256, the original's name and
  the date, in `uploads/uploads.json`), so a later change to the copy can be
  noticed. The wizard hashes the bytes it received and the file it wrote, and
  refuses the upload if they differ.
- **The copy can go stale.** The screen says so: when the original changes,
  choose it again. Someone who refreshes weekly should start with
  `rapid-mmm wizard weekly.csv`, which copies nothing.
- A second upload with the same name and other contents gets a new name. It
  never overwrites.

### How a file is read

The engines read plain CSV: UTF-8, commas between columns, a point for
decimals and dates as YYYY-MM-DD
([decision](../DECISIONS.md#one-reader-and-the-check-before-every-fit-2026-12-28)).
Any other file is converted into a second copy, and the configs name that
one. The first copy stays as it came.

- **Encoding:** `charset-normalizer` finds it, Windows-1252 and UTF-16
  included. Several encodings can read the same file and differ in a letter or
  two. Of those that read it equally well, this computer's own comes first, then
  Windows-1252, because Excel saves a CSV in the computer's own.
- **Separator:** semicolons and tabs are read as well as commas.
- **Column names:** spaces at either end are removed, and names match
  whatever their case.
- **Decimal commas:** the page never guesses. It asks, and shows a number
  from the file.
- **Dates written day/month/year are refused**, with how to change them in
  Excel. The page will ask how to read them in [0.13](../DECISIONS.md#013).
- **A file with both problems shows both at once.** Business F saved with
  French settings was refused four times in a row, one reason at a time.
- **What can't be fixed is refused, and the message says what to change.** A
  title line above the column names is one case.
- A file named on the command line gets a copy too when it needs converting,
  and the page says so. The original is never changed.
- **A refused file leaves nothing chosen.** Under a refusal, the earlier file
  would look like the corrected one. The answers about its columns stay in the
  tab, and come back by the column's name.

## 4. What leaves the computer

**Nothing the user typed or uploaded, unless they tick a box or post it
themselves.** In this slice the wizard's code makes no request to any other
computer. A test blocks every outgoing connection and walks all five screens.

**The two boxes in the mockup** ("Email me about new releases" and "Share
anonymous setup results") have nowhere to send to: Rapid MMM has no server.
A box that does nothing is misleading, so I leave both out for now. The
last screen links to GitHub's release page instead. When a box is built:

- it is off by default, one box per purpose;
- the page shows the exact content before anything goes;
- the date of the consent is stored, and unticking stops it;
- all sending lives in one module, so it can be read in one place.

**Links open another site only on a click:** GitHub, the documentation, R's
own site and my LinkedIn profile. They carry no referrer. The LinkedIn button is a plain
link, with none of LinkedIn's own scripts or images.

**The dashboard contacts nobody either.** Up to 0.12.3 it loaded Chart.js
from cdn.jsdelivr.net, which told that service the reader's IP address,
though no data. From 0.12.4 Chart.js is in the package and inside each page.

## 5. Questions go to GitHub Discussions

- "Stuck? Ask the community" opens the "Q&A" category of the project's
  Discussions, in a new tab. The user signs in and posts there, under their
  own account. The wizard never holds a GitHub password or token.
- **The button says "Continue on GitHub"**, not "Post": nothing is public
  until they press GitHub's own button.
- Before they click, the page shows the whole text: what they wrote, the
  step's name, and the Rapid MMM version, Python version and operating
  system. Each added line can be removed.
- It never adds a file name, path, column name, finding, error text, name or
  email. The box reminds them that the post is public and not to name
  clients.
- **How the text gets there:** a link with `category`, `title` and `body` in
  the address. I found no GitHub documentation for this with Discussions, so
  it needs a try by hand, signed in, before the release. If the address would
  pass 4,000 characters, the button copies the text and opens the form with
  the title alone: GitHub's sign-in page puts the whole address into its own.

## 6. Screens

### Two skills, and what I took from each

- **UI/UX Pro Max** suggested a plain Swiss style for this kind of tool, with
  little motion. I keep the mockup's teal instead of its navy, and drop its
  Google Fonts. Its form rules are used below.
- **Liquid Glass** is written for Apple's native toolkits, so its code
  doesn't apply to a web page. Its main rule does: glass is for navigation
  that floats over content, never for the content.

### Look

- **Glass in two places only:** the header, and the bar at the bottom with
  "Back" and "Continue". Both are 85% white over a 16 px blur, with a
  hairline edge. Cards, tables, forms and findings are solid white.
- **Solid instead of glass** when the system asks for less transparency or
  more contrast, and in a browser without `backdrop-filter`. Not every
  browser reports the transparency setting, so text must also pass on the
  glass itself, over the darkest thing that can scroll under it.
- **A pale teal fade at the top of the page** (`#E9F2F1` to the page grey, over
  440 px). On plain grey the glass header has nothing to show through.
- **Checkboxes and radio buttons are the browser's own,** in teal. A keyboard,
  a screen reader and Windows' high contrast then work without extra code.
- **Type:** Inter for everything. 16 px body, 14 px in tables, 13 px the
  smallest.
- **Colours** are the mockup's. I computed their contrast: text and button
  pairs run from 5.2 to 9.6 to 1, above the 4.5 needed. **Field borders fail**:
  `#C9D0D8` on white is 1.6 to 1 against the 3 needed, so fields and
  secondary buttons use `#7A8594` (3.7 on white, 3.5 on the page grey).
- **Motion:** a 150 ms fade between screens, none when the system asks for
  less.
- Light only in this slice.

### On every screen

- **Header:** Rapid MMM, "Running on this computer only", and the language
  menu.
- **Step list:** the five steps, not 14, each with a number or a tick. No
  percentage. On a phone-width window it becomes "Step 3 of 5". Later steps
  can't be opened early. After "Continue anyway" the data check has the
  warning sign, since a tick would say that the file is ready.
- **Boxes over the page** (the question box, and the one that asks before
  replacing files) keep a margin to the window's edge and scroll inside, with
  their buttons always in view.
- **Focus** moves to the screen's heading when the screen changes. The focus
  ring is 2 px teal, and the bottom bar never covers it.
- **Status is never colour alone:** an icon and a word go with it.
- **Targets** are at least 44 px. Everything works by keyboard.
- **Errors:** a summary at the top takes focus and links to each field, and
  the message is repeated at the field. Nothing typed is lost. A field is
  checked when left, not while typing.
- **Waiting:** what is being done now, announced to screen readers, with the
  screen's layout already in place.

### 1. About you

- Your name and email; AI subscriptions (checkboxes); how they are used
  (desktop app, web, both). The mockup also asks for the business's name and
  category. Nothing reads them, so they wait until something does.
- One line at the top: "All optional. Your answers stay on this computer."
- Main button: "Check this computer". Second: "Skip for now".

### 2. System check

- Starts by itself, with `doctor`'s progress line.
- **Top line:** "You can read results on this computer", or that it can't
  show results yet, with the reason. This is `core_works()`. The first thing
  `doctor` lists to fix can be something else.
- **Cards:** processor (AVX2 yes, no or unknown), memory, disk, Python, R.
- **Engines table:** ready or not, why, and the command that fixes it, with
  "Copy". A note says the wizard doesn't install yet.
- **An engine that is missing or doesn't load gets `rapid-mmm setup ENGINE`,**
  which makes an environment of its own. Installing again would replace the
  installation the wizard runs from, and Windows refuses to replace a program
  that is running. The forecast has no such command, so a line above its own says
  to stop the wizard first.
- **Robyn's steps start with R,** since its package can't work without it.
- **Under the table, one line for the no-media forecast:** installed, or the
  command that adds it. `[standard]` includes it from 0.12.4. It isn't a row
  of the table, because it doesn't count towards the two engines. It can
  judge a model only on weeks left out of the fit, and these configs leave
  none out yet, so the line says that too.
- With fewer than two engines ready, a line says that agreement can't be
  checked, and that a grade above Unclear needs that check and others. Two
  engines alone aren't enough: see [the last screen](#5-dashboard).
- "Continue" works whatever the engines say, because the data can be checked
  without one. It stops only when `core_works()` is false.

### 3. Your data

- A drop area that is also a normal file button. "CSV, one row per week, or
  per week and region. It stays on this computer." A link to the
  [data requirements](../data_requirements.md).
- **Then a table, one row per column:** name, examples, role, and the
  channel's name when the role is media spend. The first three rows of
  business F would show one region three times, and only zeros for three
  columns. So the examples are the first three values that differ, and zeros
  and empty cells show only where a column has fewer than three others:
  `holiday` shows 0 and 1.
- **A column we don't recognise starts at "Choose a role".** The user must
  pick one, "Don't use" included. Otherwise a price column could be left out
  without anyone noticing.
- **A competitor's column** (`competitor`, `comp_`, `rival`) starts as
  "Control", never as media. Set as media, it shows `init`'s warning.
- "Is the outcome money or a count?" is preselected from `outcome_type()`
  when the name says so. When it doesn't, the user must choose: a wrong
  answer makes every return wrong.
- **The currency**, one field, always asked: the spend is money even when the
  outcome is a count. Without it a clean file always gets a warning that the
  user can't act on, and a report reads the amounts as dollars.
- **The hints on this screen are the page's own.** `init`'s name terminal
  options such as `--geo`.
- **A channel's name is checked at its field.** When a control already has
  it, the page suggests another.
- With a region column and no population, one line says what `init` does
  about it for Meridian.
- **Under "A count",** one line says that the client report needs an outcome in
  money, so it isn't available for a count yet, and that the dashboard is.
- **"Save and check the data"** calls `init.create()`. If configs are already
  there, it names them, says that settings changed in them by hand would be
  lost, and asks before replacing them.

### 4. Data check

- **Verdict first**, in the check's words: ready, ready with caution, or not
  ready. A check that stops with an error gets a fourth: the file couldn't be
  checked, with the reason and no figures.
- **Four figures from the check:** weeks, regions, channels, findings.
- **Findings in order:** "Fix first", "Weigh", then "Passed" and "Not
  checked", closed until opened. They are the page's own sentences, in both
  languages ([section 8](#8-english-and-french)).
- **The missing readiness questionnaire goes under "Not checked"**, though
  the command gives it as a warning, because the wizard doesn't ask its
  questions yet. The verdict stays the check's own, so a clean file is "ready
  with caution". A line below it then says that nothing in the file needs
  correcting, and what the caution is about. In [0.13](../DECISIONS.md#013)
  the wizard asks the questions itself.
- **Not ready:** the main button is "Choose the corrected file", or "Check
  again" for a file named on the command line. That one saves the same answers
  first, because a converted copy, and the copy with a population that Meridian
  gets, are made from the file. The user can still go on, and the last screen
  repeats that the engines won't fit this file as it is.
- **National data:** the checks that compare regions say "Not checked",
  never "Passed". The others run. The figure for regions says that there is
  no region column, in place of "1".

### 5. Dashboard

- **"Open the example dashboard"**, labelled "Business F, a made-up business.
  These are not your results." It opens in a new tab, in the page's language.
- If the models folder already holds a finished fit that loads, "Open your
  dashboard" comes first, and names the models fitted so far. It is built
  from those alone.
- **A dashboard's tab opens with the click and waits** until the page is built.
  A browser blocks a tab that a script opens 20 seconds later.
- **"To get your own results":** where the configs are, and the fit command
  for each engine that is ready. Hidden while the check says "not ready",
  with the reason. The commands carry the answer about money or a count where
  the column's name doesn't say it.
- **In place of Robyn's command, the column names that R would change,** with one
  that works. The command would only stop, so it comes back once the columns are
  renamed.
- **On Windows the page says "in PowerShell",** because a command that starts with
  `&` works nowhere else. On a Mac and on Linux it says "in a terminal".
- **A model fitted before the last save gets its command again,** since the setup
  has changed. Its results can still be opened.
- **Someone who comes back starts here,** when the folder has a setup and no file
  was named. The page gives the command to come back with.
- **Under the commands, how long a fit takes,** and that the terminal must
  stay open. The times are the recorded ones:
  [5 to 19 minutes on business F](../requirements.md#time), and up to 58
  minutes of sampling on business D, with 18 regions and 7 channels.
- **Then, while the configs hold back no weeks, what that means for the
  grades,** with a link to how to add a holdout by hand. A new config has
  none, so the predictive check can't run, and that alone keeps every channel
  at Unclear or below. A holdout by default comes
  [first in 0.13](../DECISIONS.md#013).
- **This screen doesn't mention `--skip-check`**, which gets past a few
  problems only. It says what to correct. The terminal still names the
  option.
- The `connect` command for the AI apps they named, a link to new releases,
  "Ask a question", a LinkedIn button, and "Finish", which stops the server.
  ChatGPT's desktop app is connected by hand, so it gets a link to the guide.

### Wording settled on 2026-12-29

Words in braces are filled in, and square brackets are buttons or links. The
French is a draft until a native speaker has read it. All the screens' sentences
are in the two catalogues, under `wizard.`.

| Where | English | French |
|---|---|---|
| System check: it fails | This computer can't show results yet: {reason} | Cet ordinateur ne peut pas encore afficher de résultats : {raison} |
| System check: no-media forecast | No-media forecast: installed. It can judge a model only on weeks left out of the fit, and this setup leaves none out yet. | Prévision sans médias : installée. Elle ne peut juger un modèle que sur des semaines exclues de l'ajustement, et cette configuration n'en exclut pas encore. |
| System check: no engine ready | No engine is ready. With fewer than two, agreement can't be checked. A grade above Unclear needs that check, and others. | Aucun moteur n'est prêt. Avec moins de deux moteurs, l'accord ne peut pas être vérifié. Un niveau de preuve supérieur à « Incertain » demande cette vérification, et d'autres. |
| System check: one engine ready | 1 engine is ready. With fewer than two, agreement can't be checked. A grade above Unclear needs that check, and others. | 1 moteur est prêt. Avec moins de deux moteurs, l'accord ne peut pas être vérifié. Un niveau de preuve supérieur à « Incertain » demande cette vérification, et d'autres. |
| Your data: decimal commas | Is the comma in {732465,70} a decimal comma? Your file isn't changed: the answer is applied to the copy. | La virgule dans {732465,70} est-elle une virgule décimale ? Votre fichier n'est pas modifié : la réponse s'applique à la copie. |
| Your data: dates | Write the dates as {2023-01-02}, not {02/01/2023}. In Excel, select the date column, choose Format Cells > Custom and enter yyyy-mm-dd, then save the file again. | Écrivez les dates sous la forme {2023-01-02}, et non {02/01/2023}. Dans Excel, sélectionnez la colonne des dates, choisissez Format de cellule > Personnalisée et saisissez aaaa-mm-jj, puis enregistrez à nouveau le fichier. |
| Your data: a title above the header | This file reads as a single column. Its first line must hold the column names: delete any title above them, then choose the file again. | Ce fichier se lit comme une seule colonne. Sa première ligne doit contenir les noms des colonnes : supprimez tout titre placé au-dessus, puis choisissez à nouveau le fichier. |
| Your data: currency | Which currency are the amounts in? Reports show it beside each amount. Nothing is converted. | Dans quelle devise sont les montants ? Les rapports l'affichent à côté de chaque montant. Rien n'est converti. |
| Your data: region hint | Looks like the region. Choose Region if the file has one row per week and region. | Semble être la région. Choisissez « Région » si le fichier compte une ligne par semaine et par région. |
| Your data: population hint | Looks like a population. Choose Population if the data is by region. | Semble être une population. Choisissez « Population » si les données sont par région. |
| Your data: a name already taken | {promo} is already a control. Give this channel another name, for example {promo_media}. | {promo} est déjà une variable de contrôle. Donnez un autre nom à ce canal, par exemple {promo_media}. |
| Your data: configs already there | This folder already has a setup. Saving replaces these files, with any setting changed in them by hand: [Replace them] [Go back] | Ce dossier contient déjà une configuration. L'enregistrement remplace ces fichiers, y compris les réglages modifiés à la main : [Les remplacer] [Revenir en arrière] |
| Data check: running | Checking your data. With many channels this can take a few minutes. | Contrôle de vos données en cours. Avec beaucoup de canaux, cela peut prendre quelques minutes. |
| Data check: it stopped with an error | This file couldn't be checked | Ce fichier n'a pas pu être contrôlé |
| Data check: not ready | The engines won't fit this file as it is. Correct it, then check it again. | En l'état, aucun moteur n'ajustera de modèle sur ce fichier. Corrigez-le, puis relancez le contrôle. |
| Data check: not ready, file named on the command line | Correct {weekly.csv} and save it. [Check again] | Corrigez {weekly.csv} et enregistrez-le. [Relancer le contrôle] |
| Data check: only the questionnaire is missing | Nothing in the file needs correcting. The caution is about what a file can't show: which brand measures your marketing aims to move. | Rien à corriger dans le fichier. La prudence porte sur ce qu'un fichier ne peut pas montrer : les indicateurs de marque que votre marketing cherche à faire évoluer. |
| Data check: national data | National: no region column | National : aucune colonne de région |
| Finding: a row missing | 1 week is missing in {on_toronto}: {2023-03-13}. Every region needs a row for every week. | Il manque 1 semaine pour {on_toronto} : {2023-03-13}. Chaque région doit avoir une ligne par semaine. |
| Finding: weeks missing everywhere | {4} weeks are missing from every region. The first gap is between {2024-09-02} and {2024-09-16}. Add those weeks with their real sales and spend. | Il manque {4} semaines dans toutes les régions. La première interruption se situe entre le {2024-09-02} et le {2024-09-16}. Ajoutez ces semaines avec leurs ventes et leurs dépenses réelles. |
| Finding: negative spend | {tv_spend} has a negative amount, {-20}, on row {7}. Put the week's real spend there, or 0 if there was none. | {tv_spend} contient un montant négatif, {-20}, à la ligne {7}. Indiquez les dépenses réelles de la semaine, ou 0 s'il n'y en a pas eu. |
| Finding: an empty cell | {tv_spend} has an empty cell on row {7}. Fill it in, with 0 if nothing was spent. | {tv_spend} contient une cellule vide à la ligne {7}. Remplissez-la, avec 0 si rien n'a été dépensé. |
| Finding: an empty cell in the outcome or a control | {price} has an empty cell on row {7}. Fill in the week's figure. | {price} contient une cellule vide à la ligne {7}. Indiquez le chiffre de la semaine. |
| Finding: a cell that says NA | {tv_spend} has {NA} on row {7}, which can mean none or not known. Write 0 if there was none, or the real figure. | {tv_spend} contient {NA} à la ligne {7}, ce qui peut vouloir dire « aucun » ou « inconnu ». Écrivez 0 s'il n'y en a pas eu, ou le vrai chiffre. |
| Finding: the region wasn't named | {1,716} rows repeat a week already in the file, for example {2023-01-02}. If the file has one row per week and region, go back and set the region column. | {1 716} lignes répètent une semaine déjà présente dans le fichier, par exemple {2023-01-02}. Si le fichier compte une ligne par semaine et par région, revenez en arrière et indiquez la colonne de la région. |
| Dashboard: your own models | Open your dashboard. Models fitted so far: {hb, PyMC-Marketing}. The dashboard says how far to trust each one. | Ouvrir votre tableau de bord. Modèles ajustés jusqu'ici : {hb, PyMC-Marketing}. Le tableau de bord indique quelle confiance accorder à chacun. |
| Dashboard: how long a fit takes | A fit takes roughly 5 to 20 minutes on a file the size of Business F's: 12 regions, 156 weeks and 4 channels. A larger one can take an hour. Keep the terminal open until it ends. | Un ajustement prend environ 5 à 20 minutes sur un fichier de la taille de celui de Business F : 12 régions, 156 semaines et 4 canaux. Un fichier plus grand peut demander une heure. Laissez le terminal ouvert jusqu'à la fin. |
| Dashboard: no weeks held back | This setup holds back no weeks to test the models on, so no channel can grade above Unclear yet. [How to hold weeks back] | Cette configuration ne réserve aucune semaine pour tester les modèles : aucun canal ne peut donc dépasser « Incertain » pour l'instant. [Comment réserver des semaines (page en anglais)] |

The date message uses Excel's own words in each language: in French the
dialog is "Format de cellule", its category "Personnalisée" and the code
`aaaa-mm-jj`.

## 7. Tests

Each is made to fail once before I trust it.

- **Same answers as the commands:** for business C's, D's and F's data and
  the awkward files from `scripts/make_messy_data.py`, the wizard's configs
  equal `init`'s byte for byte (dates and paths aside), and its verdict and
  findings equal `check`'s.
- **No logic of its own:** the wizard module imports no pandas, numpy or
  engine, and reads no CSV itself.
- **The commands didn't change:** the output of `init`, `check` and `doctor`
  before and after the split, `doctor`'s two new lines aside.
- **The door:** refused for a wrong or missing `Host`, `Origin` or token, a
  used key, `GET` on an action, a file over the limit, and a name with
  `../`, a drive letter or a reserved name. The socket is bound to
  `127.0.0.1` and nothing else.
- **The first time:** the wizard opens only when its four conditions hold,
  with each one in turn made false.
- **Reading a file:** business F saved with French settings, in UTF-16, with
  tabs, and with spaces in its column names gives the plain file's figures,
  or a refusal that names everything to change. The original's bytes don't
  change.
- **Nothing leaves:** outgoing connections blocked over the whole walk, and
  no outside address in the page except its links.
- **Hostile text:** a CSV with HTML in its header and values shows as text.
- **Languages:** the existing key, placeholder and made-up-language tests
  cover the new texts.
- **By eye:** every screen in both languages at 1280 and 390 px, by keyboard
  only, with transparency off, and one pass with a screen reader. The boxes
  over the page, in both languages at 1280 x 720 and on a short phone window:
  inside the window, buttons in view, and the last line reached by scrolling.
- **From an installed wheel**, in a folder with a space in its name.

## 8. English and French

- **The page's texts go in the existing catalogue**
  (`locales/en.json` and `fr.json`) under `wizard.*`, and the page writes them
  with the dashboard's `i18n.js`. No second system.
- **`doctor`'s answers are data**, so the page writes each state in its
  language. Commands and paths stay as they are.
- **The check's findings and `init`'s refusals are English sentences.** The
  [languages note](report_languages.md) keeps command text in English, and
  that stands. The page has its own: a refusal carries a short code with its
  values, and a finding is written from the check's data
  (`wizard/findings.py`). I had planned to match the English sentences by
  pattern, as the dashboard does (`known_text`), but the page's sentences say
  things in another way than the terminal's, in English too.
- A finding or a refusal without a sentence of its own is shown in English and
  marked as English, never half translated.
- **French starts as a machine draft.** The page's footer says so in the
  catalogue's words, and the texts join `docs/translations/fr.md` for review.
- **Which language opens:** `--lang`, then `workspace.json`, then the
  browser's, then English. The menu changes it at any time.

## 9. Order of work

1. The split in `init`, `check` and `doctor`, with no visible change.
2. Memory and disk in `doctor`.
3. The server and its door tests, with an empty page.
4. [What the commands need](#what-the-commands-need-before-the-screens), in a
   pull request of its own.
5. The five screens in English and French, the check's findings included, and
   opening by itself the first time.
6. Docs, then the checks by eye and from a wheel.

Steps 1 and 2 shipped in 0.12.3. The rest moved to 0.12.4 on 2026-12-25
([why](../DECISIONS.md#planned-for-0123-2026-12-24-changed-2026-12-25)).

The data check on national files, also needed first, shipped in 0.12.3 too.
With it `init` names every column it left out, with a hint for each, from
`rapid_mmm.column_hints`. The data screen starts from the same hints.

Two pieces still come before the screens, each in a pull request of its own:

- **Chart.js in the package**, with its licence notice in the wheel and in
  `THIRD_PARTY_NOTICES.md`.
- **The report's "prepared by" line** (name, and email when given), in
  English and French. It changes the report's code, and reads
  [`profile.json`](#3-what-is-stored).

No step touches an estimate or a grade.

## Not in this slice

Planned for [0.13](../DECISIONS.md#013): holding weeks back by default, running
the no-media forecast by default, reading dates written day/month/year, the
readiness questionnaire and a one-line installer.

Also out: installing engines, fitting, Colab, Excel, several files, other
factors, public data, region and product splits, approving fixes, model
settings, the workspace screen, the business's name and category, AI app
connection by button, dark mode, and the other nine languages.

## Decisions

Made on 2026-12-24, after the review:

1. **The command is `rapid-mmm wizard`**, since `setup` already installs
   engines. *Changed on 2026-12-29: it also opens by itself, see 10.*
2. **The email field stays**, optional, for the report's "prepared by" line
   only. I had first planned to leave it out until something used it.
3. **Chart.js ships in the package**, with its licence notice. Then the
   dashboard contacts nobody, and works offline.
4. **The uploaded file is copied into the models folder.** The original is
   never modified, and the copy's fingerprint is recorded.
   `rapid-mmm wizard weekly.csv` is for people who don't want a copy.
5. **The two consent boxes are left out** until there is somewhere to send to.
6. **The user can go past a "not ready" check**, with the fit commands hidden.

Added on 2026-12-25:

7. **Questions go to GitHub Discussions** ([section 5](#5-questions-go-to-github-discussions)).
8. **The LinkedIn button links to**
   [my profile](https://www.linkedin.com/in/youssefhakim/).

Added on 2026-12-28:

9. **The system check shows whether the no-media forecast is ready**, apart
   from the engines, since `[standard]` now includes it
   ([decision](../DECISIONS.md#the-no-media-forecast-is-in-the-default-install-2026-12-28)).

Added on 2026-12-29
([why, and what I rejected](../DECISIONS.md#the-wizard-opens-by-itself-the-first-time-and-asks-before-it-converts-a-file-2026-12-29)):

10. **The wizard opens by itself [the first time](#the-first-time).** This
    replaces 1.
11. **It asks about decimal commas and refuses day/month/year dates**
    ([section 3](#how-a-file-is-read)).
12. **It always asks for the currency, and keeps the check's verdict.** The missing
    questionnaire goes under "Not checked" ([screen 4](#4-data-check)).
13. **The commands change first**, in
    [a pull request of their own](#what-the-commands-need-before-the-screens).
14. **The last screen doesn't mention `--skip-check`.**
15. **`profile.json` holds four fields** ([section 3](#3-what-is-stored)).
16. **No business name or category** until something reads them
    ([screen 1](#1-about-you)).
17. **The last screen says that no weeks are held back**, what that does to
    the grades, and how long a fit takes ([screen 5](#5-dashboard)).

Added on 2026-12-31, with the screens
([why, and what I rejected](../DECISIONS.md#the-wizards-five-screens-2026-12-31)):

18. **The findings are written from the check's data**, not matched against its
    sentences ([section 8](#8-english-and-french)).
19. **`charset-normalizer` comes with the package,** not with an extra.
20. **A missing engine gets `rapid-mmm setup`,** never a reinstall
    ([screen 2](#2-system-check)).
21. **A dashboard's tab opens with the click and waits**
    ([screen 5](#5-dashboard)).
