# Design note: the setup wizard, first slice (0.12.4)

Status: **approved 2026-12-24**, with the choices
[at the end](#decisions).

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

- **The command is `rapid-mmm wizard`.** `rapid-mmm setup` is taken: it
  installs one engine.
- **A small server from Python's standard library**, on `127.0.0.1` only. No
  new dependency.
- **The page holds no modelling logic.** `init` and `doctor` first need a
  small change, so that a function returns what the command now prints.
- **The wizard sends nothing.** The two consent boxes in the mockup wait
  until there is somewhere to send to.
- **The dashboard link opens the sample** (business F), and says so: with no
  fitting, the user's own data has no results to show.

## Where the mockup goes further than the code

I read every screen of this slice against `origin/main` at `6657fb9`.

| The mockup shows | What exists | In this slice |
|---|---|---|
| CSV or Excel, five kinds of file | `init` reads one CSV | One CSV. An `.xlsx` is refused, with how to save it as CSV |
| Roles such as "Media performance", "Internal factor", "External factor" | `init` knows date, outcome, region, population, media spend and control | Those six, plus "Don't use". Price, promotions and holidays are all "Control" |
| "High confidence" beside each guess | `init` guesses from the column's name | "Suggested from its name", or "Choose a role" |
| "156 weeks, Monday start" before the check | Only the check reads the dates | Shown on the check screen |
| Memory, disk and graphics card | `doctor` reports none of them | Memory and disk are added to `doctor`. The graphics card is dropped, as no engine needs one |
| "R found, from an app store" | `doctor` finds R and whether it has Robyn | What `doctor` says |
| Issues marked serious, moderate or minor | The check has `block`, `warn`, `pass` and `not applicable` | "Fix first", "Weigh", "Passed", "Not checked" |
| "Why it matters" and "Suggested" per issue | One sentence per finding | That sentence |
| "12 weeks held back", missing Canadian holidays, spotting promotions | Not in the check | Left out |
| Checks on any file | National data (no region column) is checked, except for anomalous weeks, which need regions to compare | The same |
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
  page is copied ([section 3](#3-what-is-stored)).
- It stops with Ctrl+C, with "Finish" on the last screen, or after two hours
  without a request.
- It needs the `diagnose` extra for screen 4. Without it the other screens
  work, and screen 4 gives the install command.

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
| File name | The last part only, checked for characters and names Windows reserves. It never chooses the folder |
| Page policy | `default-src 'none'`; scripts, styles, fonts and requests from this server only; no framing; `Referrer-Policy: no-referrer`; `Cache-Control: no-store` |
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

| Screen | Calls | State today |
|---|---|---|
| System check | `doctor.gather()`, `doctor.engine_summary()`, `doctor.core_works()` | Return data. `gather` prints progress |
| Columns | `init.read_header()`, `init.suggest_roles()` | The guesses exist, inside the terminal questions |
| Money or count | `init.outcome_type()` | Ready |
| Write the configs | `init.create()` | The work is inside `init.main()`, between its arguments and its prints |
| Data check | `wrappers.run_check()` | The refusals for a missing config or data file are inside `main_check()` |
| Dashboard | `dashboard.build()` | Ready |

Changes to make before any page exists, each with the command's output
unchanged:

1. **`init.create(csv, roles, out, kpi_type, lang, force)`** does the role
   checks, the number check, the plan, the "already there" refusal and the
   writing, and returns what it made. `init.main` prints that. The data
   check stays a second call, so that if it fails, the caller can still say
   what was written.
2. **`init.suggest_roles(columns)`** gives the guess for each column. The
   terminal questions use it too.
3. **`wrappers.run_check(config)`** holds the two refusals and calls
   `diagnose`. `main_check` prints its answer.
4. **`doctor.gather(say=print)`**: the page passes its own `say`, to show
   "Checking PyMC-Marketing…".
5. **`doctor` reports memory and free disk space**, with the limits in
   [requirements.md](../requirements.md): 8 GB of memory the minimum, 16 GB
   recommended; 5 GB of free disk for hb and PyMC-Marketing, 10 GB for all
   four engines. The command shows them too. Neither is a fault: reading
   results needs less.

**Slow steps.** `doctor` imports PyMC-Marketing, which took 47 seconds the
first time in a new environment, and stops waiting at 120. So the system
check, the data check and the dashboard build each run as a job: the page
starts one, then asks for its state every second. One job runs at a time.

### Routes

| Route | Does |
|---|---|
| `GET /` and its fixed files | The page. It holds no user data |
| `POST /api/session` | Swaps the key for the session token |
| `POST /api/state` | The saved answers and where the user got to |
| `POST /api/profile` | Saves screen 1, or deletes it |
| `POST /api/upload` | Stores the CSV; returns its columns, first values and suggested roles |
| `POST /api/configs` | `init.create()` |
| `POST /api/job` | Starts, or asks after, `doctor`, `check` or `dashboard` |
| `POST /api/finish` | Stops the server |
| `GET /dashboard/<random>/` | The built dashboard. Its address is made for this session and can't be guessed |

## 3. What is stored

| What | Where | Why there |
|---|---|---|
| Name, email, AI subscriptions, how they are used | `profile.json` in Rapid MMM's user folder (`errors.user_data_dir()`) | About the person. A models folder is often shared or committed to git |
| Business name and category | `workspace.json` in the models folder, under `business` | About this client. `init` already keeps what it finds there |
| Report language | `workspace.json`, `language` | Where `init --lang` puts it today |
| The data file | `uploads/` in the models folder, byte for byte | A browser gives a page the file's contents, never its path, and the configs need a path |
| Configs and `models.json` | Where `init` writes them | Unchanged |

- **Everything on screen 1 is optional.** "Skip for now" writes nothing.
- **"Delete my details"** removes `profile.json`.
- **The email has one use:** beside the name on the report's "prepared by"
  line. The field says so: "Optional. Shown beside your name on your reports'
  prepared by line. Kept on this computer; Rapid MMM never sends it." The
  report has no such line today, so it is [a step of its own](#9-order-of-work).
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

**Links open another site only on a click:** GitHub, the documentation and
my LinkedIn profile. They carry no referrer. The LinkedIn button is a plain
link, with none of LinkedIn's own scripts or images.

**One existing exception: the dashboard loads Chart.js from
cdn.jsdelivr.net.** Opening it tells that service the reader's IP address,
though no data. That is so today for every dashboard. Chart.js will ship in
the package instead, with its licence notice, before the wizard does.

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
  I try it by hand first. If it fails, or the text is too long for a link,
  the button copies the text and opens the empty form.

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
  can't be opened early.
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

- Business name and category; your name and email; AI subscriptions
  (checkboxes); how they are used (desktop app, web, both).
- One line at the top: "All optional. Your answers stay on this computer."
- Main button: "Check this computer". Second: "Skip for now".

### 2. System check

- Starts by itself, with `doctor`'s progress line.
- **Top line:** "You can read results on this computer", or the first thing
  to fix. This is `core_works()`.
- **Cards:** processor (AVX2 yes, no or unknown), memory, disk, Python, R.
- **Engines table:** ready or not, why, and the command that fixes it, with
  "Copy". A note says the wizard doesn't install yet.
- With fewer than two engines ready, `doctor`'s own warning about grades.
- "Continue" works whatever the engines say, because the data can be checked
  without one. It stops only when `core_works()` is false.

### 3. Your data

- A drop area that is also a normal file button. "CSV, one row per week, or
  per week and region. It stays on this computer." A link to the
  [data requirements](../data_requirements.md).
- **Then a table, one row per column:** name, first three values, role, and
  the channel's name when the role is media spend.
- **A column we don't recognise starts at "Choose a role".** The user must
  pick one, "Don't use" included. Otherwise a price column could be left out
  without anyone noticing.
- **A competitor's column** (`competitor`, `comp_`, `rival`) starts as
  "Control", never as media. Set as media, it shows `init`'s warning.
- "Is the outcome money or a count?" is preselected from `outcome_type()`
  when the name says so. When it doesn't, the user must choose: a wrong
  answer makes every return wrong.
- With a region column and no population, one line says what `init` does
  about it for Meridian.
- **"Save and check the data"** calls `init.create()`. If configs are already
  there, it names them and asks before replacing them.

### 4. Data check

- **Verdict first**, in the check's words: ready, ready with caution, or not
  ready.
- **Four figures from the check:** weeks, regions, channels, findings.
- **Findings in order:** "Fix first", "Weigh", then "Passed" and "Not
  checked", closed until opened.
- **Not ready:** the main button is "Choose the corrected file". The user can
  still go on, and the last screen repeats that no model should be fitted on
  this file yet.
- **National data:** the checks that compare regions say "Not checked",
  never "Passed". The others run.

### 5. Dashboard

- **"Open the example dashboard"**, labelled "Business F, a made-up business.
  These are not your results." It opens in a new tab, in the page's language.
- If the models folder already holds a finished fit that loads, "Open your
  dashboard" comes first.
- **"To get your own results":** where the configs are, and the fit command
  for each engine that is ready, from `init.fit_lines()`. Hidden while the
  check says "not ready", with the reason.
- The `connect` command for the AI apps they named, a link to new releases,
  "Ask a question", a LinkedIn button, and "Finish", which stops the server.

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
- **Nothing leaves:** outgoing connections blocked over the whole walk, and
  no outside address in the page except its links.
- **Hostile text:** a CSV with HTML in its header and values shows as text.
- **Languages:** the existing key, placeholder and made-up-language tests
  cover the new texts.
- **By eye:** every screen in both languages at 1280 and 390 px, by keyboard
  only, with transparency off, and one pass with a screen reader.
- **From an installed wheel**, in a folder with a space in its name.

## 8. English and French

- **The page's texts go in the existing catalogue**
  (`locales/en.json` and `fr.json`) under `wizard.*`, and the page writes them
  with the dashboard's `i18n.js`. No second system.
- **`doctor`'s answers are data**, so the page writes each state in its
  language. Commands and paths stay as they are.
- **The check's findings and `init`'s refusals are English sentences.** The
  [languages note](report_languages.md) keeps command text in English, and
  that stands. The page translates them as the dashboard does, through
  `known_text` patterns (`tool.*`). None exists yet for the check: about 40
  findings need one, and it is the largest piece of French here.
- A sentence with no pattern is shown in English and marked as English, never
  half translated.
- **French starts as a machine draft.** The page's footer says so in the
  catalogue's words, and the texts join `docs/translations/fr.md` for review.
- **Which language opens:** `--lang`, then `workspace.json`, then the
  browser's, then English. The menu changes it at any time.

## 9. Order of work

1. The split in `init`, `check` and `doctor`, with no visible change.
2. Memory and disk in `doctor`.
3. The server and its door tests, with an empty page.
4. The five screens in English.
5. French, and the patterns for the check's findings.
6. Docs, then the checks by eye and from a wheel.

Steps 1 and 2 are merged and ship in 0.12.3. The rest moved to 0.12.4 on
2026-12-25 ([why](../DECISIONS.md#planned-for-0123-2026-12-24-changed-2026-12-25)).

Three pieces get pull requests of their own, all before the wizard's:

- **The data check on national files** (no region column). The check
  refused them, and `init` still named it as the next step. It now reads
  them, and `init`'s "Next" line never suggests a command that will refuse
  the file. `init` also names every column it left out, with a one-line hint
  for each ("price_a: looks like a price, usually a control"); the data
  screen shows the same hints (`rapid_mmm.column_hints`).
- **Chart.js in the package**, with its licence notice in the wheel and in
  `THIRD_PARTY_NOTICES.md`.
- **The report's "prepared by" line** (name, and email when given), in
  English and French. It changes the report's code; the 0.12.2 work on the
  report it waited for was merged on 2026-12-25.

One pull request for 1 and 2, one for 3 to 6. **Nothing is merged until
0.12.2 is on PyPI.** No step touches an estimate or a grade.

Business D's slide 6, which showed distribution as "7806% to 8193%"
availability, was fixed in 0.12.2, so it is off the list.

## Not in this slice

Installing engines, fitting, Colab, Excel, several files, other factors,
public data, region and product splits, approving fixes, model settings, the
workspace screen, AI app connection by button, dark mode, and the other nine
languages.

## Decisions

Made on 2026-12-24, after the review:

1. **The command is `rapid-mmm wizard`**, since `setup` already installs
   engines.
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
