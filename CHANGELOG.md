# Changelog

All notable changes to Rapid MMM. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [semantic versioning](https://semver.org/) while below 1.0. Entries
before v0.9.0 are short summaries of the
[GitHub Releases](https://github.com/dataloton/rapid-mmm/releases), which
have the details. All data in the repo is synthetic.

> **2026-12-10: former v0.10 renumbered to v0.11.** Released sections
> below are kept as published. In them, "v0.10" means the experiment-loop
> release, now v0.11, and "v0.9.1" items other than the CI fix moved to
> v0.10.0.

## [Unreleased]

### Fixed

- `rapid-mmm doctor` now explains that engine agreement alone cannot raise a grade above Unclear ([#161](https://github.com/dataloton/rapid-mmm/issues/161)).
- The sample B regeneration test now tolerates last-digit rounding in `truth.json` on macOS ([issue 190](https://github.com/dataloton/rapid-mmm/issues/190)).
- The doctor PyMC-Marketing timeout test now scopes its `subprocess.run` stub
  to the import command so macOS `sysctl` calls do not overwrite the recorded
  timeout ([issue 189](https://github.com/dataloton/rapid-mmm/issues/189)).
- The Windows install-command test now accepts wrapped pip help output
  ([issue 97](https://github.com/dataloton/rapid-mmm/issues/97)).
- **The report scenario tests now skip as a whole file without python-pptx**
  ([issue 124](https://github.com/dataloton/rapid-mmm/issues/124)).
  `tests/test_report_scenarios.py` needs the whole `report` extra, so without
  it the file reports a skip with the reason instead of most of its tests
  failing; the one calibration-refused test that loads a report skips the same
  way. CI still requires the extra through `REQUIRE_REPORT=1`.
- **The [`list_models` schema](docs/schemas/list_models.json) now accepts
  forecasts and multi-touch attribution entries** ([issue 163](https://github.com/dataloton/rapid-mmm/issues/163)).
  The [response guide](docs/tool_responses.md#list_models) also covers
  Robyn's Pareto models, creatives and channel synergies. The tool's
  answers are unchanged.

- `rapid-mmm check` no longer rounds a warning up to its own limit
  ([issue 148](https://github.com/dataloton/rapid-mmm/issues/148)). On
  business D, online video's variation now reads 0.097 instead of 0.10.
  The same fix applies to the share of weeks on air.

- **`init` and the data check now warn about French competitor spend**
  ([issue 162](https://github.com/dataloton/rapid-mmm/issues/162)).
  They warn when you set `Dépenses concurrent TV` as your own media.
  A name such as `concurrent_users` still gets no warning.

- **The client report now counts all of a channel's spend columns**
  ([issue 142](https://github.com/dataloton/rapid-mmm/issues/142)). For models
  fitted per creative, the media investment, business context, spend
  correlations, media calendar, channel deep dives and regional cost shares
  now use each channel's total rather than the last column in the config.
  The model's exported returns and whole-period figures are unchanged.

  Thank you to [@9jaDevo](https://github.com/9jaDevo), who wrote this fix
  ([pull request 150](https://github.com/dataloton/rapid-mmm/pull/150)).
- **A Robyn model could lose part of a channel's spend and return, and needs
  fitting again** ([issue 136](https://github.com/dataloton/rapid-mmm/issues/136)).
  This affects 0.6.0 to 0.12.3, and only a config that gives several columns
  one channel name, such as
  `"channel_columns": {"tv_brand": "tv", "tv_retail": "tv"}`. The report, the
  dashboard and every tool then showed the last column's figures as the whole
  channel's.

  After upgrading, an export like that no longer loads, and neither does any
  other model in its folder. The message names the channel and the export:
  - Give each column its own channel name in the config, or add the columns
    into one in the file. Then fit the model again. Exporting the old model
    again doesn't correct it.
  - To load the other models meanwhile, take the export out of `models.json`.
  - If you graded the model or compared it with others, do that again after
    the new fit.

  A Robyn fit now refuses such a config before it starts.
- **A channel and a control with the same name get a clear message**
  ([issue 137](https://github.com/dataloton/rapid-mmm/issues/137)). A
  `promo_spend` column beside a `promo` flag was enough to stop `init`,
  `check` and the PyMC-Marketing fit with a Python error, since `init` names
  that channel `promo`. They now say to rename the channel, and how.
  hb and Robyn accepted such a config in 0.12.3, and now stop with the same
  message. A test registered under the old name isn't used to calibrate the
  renamed channel.
- **PyMC-Marketing reads a file with an unused column named like a channel.**
  With that `promo` flag in the file and not in the config, its fit stopped
  with the same Python error.
- **The report says a channel is strongest "in every model" only when it is**
  ([issue 138](https://github.com/dataloton/rapid-mmm/issues/138)). It picked
  the channel by the middle value across the models. On business C, Robyn
  ranks TV above paid search, and on business E, hb ranks CRM above TV, yet
  slides 3 and 5 said "in every model".
  - When more than half the models rank a channel first, the report gives the
    count, such as "in 3 of 4 models". Otherwise it says the models don't
    agree. A model whose top two channels print the same return has no first
    choice. A channel that another model lacks counts too.
  - The budget map says above or below profit breakeven only when every model
    agrees. On sample A it said the largest budget sits below, and
    PyMC-Marketing puts it above. "Its next dollar returns less than
    breakeven" and the channel pages follow the same rule.
  - "Which channels deserve more budget?" says which channels clear
    breakeven, where it called them strongest. It no longer says no channel
    is graded A or B when one below breakeven is.
  - The map no longer says two channels are "worth testing first because they
    move the most money".
- **A channel that one model lacks stays in the report**
  ([issue 141](https://github.com/dataloton/rapid-mmm/issues/141)). When one
  model was fitted without a channel, versions 0.11.0 to 0.12.3 left it out
  of the whole report and didn't say so. Its spend was missing from the
  totals. With CRM missing from one of business E's three models, the report
  gave 74.3M of media spend for 75.6M. Now:
  - Spend, shares of spend and channel counts include every channel.
  - The summary, the top 10 and the budget map name the channel and the model
    that doesn't include it. The channel isn't ranked or graded beside the
    others.
  - Revenue from media, base sales, profit and the budget scenarios come only
    from the models with every channel. The report says so.
  - The dashboard shows "not in this model" where it showed 0%, and doesn't
    compare that model's totals or budget advice with the others'.
  - A region's page and the return by region map show the channel and don't
    rank it.
  - `compare_models` said a channel was "in only one model" when two of three
    had it. It now names the models that lack it.

  Thank you to [@AKT1017](https://github.com/AKT1017), who started this
  fix: the first commit names the channels left out of the spend totals
  and the models that lack them.
- **The report's revenue breakdown has room for every region**
  ([issue 85](https://github.com/dataloton/rapid-mmm/issues/85)). Slide 16 put
  all regions in one row, so from 12 regions on their cards covered each other
  and ran off the page. The cards now go in rows of three, at the same type
  size.
  - A long name such as "Provence-Alpes-Côte d'Azur" takes two lines.
  - Up to 18 regions have a card each, or 15 when a name needs two lines. A
    note on a missing model leaves room for three fewer.
  - When there are more regions, the smallest ones are together on the last
    card, for example "7 other regions". Its percentage is their media revenue
    together over their revenue together.
- **The notes on the diminishing returns slide stay inside their cards**
  ([issue 191](https://github.com/dataloton/rapid-mmm/issues/191)). A second
  line sat on the bottom edge of its card. The last figure under the axis no
  longer touches the edge either.
- **Slide 10 no longer shows "So what" with nothing under it**
  ([issue 84](https://github.com/dataloton/rapid-mmm/issues/84)). On business
  F's first run neither of its two sentences applied, and the heading stayed.
- **A channel with no return no longer stops the client report**
  ([issue 123](https://github.com/dataloton/rapid-mmm/issues/123)). From
  0.11.0 to 0.12.3 the report ended with a Python math error when a channel's
  middle return across the models was zero or below it. Robyn in particular
  can give a channel no effect at all.
  - Slide 10 puts such a channel on the bottom edge of its chart and says why.
  - A response curve that falls below zero is drawn that way, on slide 12 and
    on the channel's page.
  - The channel's page said a return of zero had "room to grow". It now says
    that nothing shows room to grow.
  - When no channel's return is above zero, the report stops and says so. Its
    slides rank the channels, and there would be nothing to rank.
- **The dashboard names no best channel when a model has none.** With no
  channel's return above zero, pages up to 0.12.3 still named the channel with
  the highest ROI, the largest media contributor and the channel to put most of
  the money into. The page now says that no channel's ROI is above zero, that
  none adds to the outcome, and how much spend the budget plan leaves unspent.
  A channel with a return below zero is also left out of the sentences on
  saturation and S-shaped curves, which describe curves that rise. A page with
  every channel above zero reads as before.
- The web page's cover read "prepared forBusiness F". The space is back.
- **The budget scenarios show how far each grade lets spend move in a
  quarter** (part of [issue 143](https://github.com/dataloton/rapid-mmm/issues/143)).
  Business E's best case raised TV, graded C, by 50% with no warning, while
  TV's own page allowed 5% a quarter. A move past its channel's limit now
  carries it, such as "C: at most 5% a quarter", on the scenarios slide and
  on each region's.
  - The limits are 30% for an A, 15% for a B and 5% for a C, or those in your
    `buying_limits.json`. A D still says "test first" or "evidence first".
  - The note says that the yearly figures apply once every move is complete,
    which can take several years. No scenario's figures change.
  - The region table on that slide shows fewer than four regions when four
    don't fit. Business D's shows three, and its note counts the other 15.
  - "Moves graded D are flagged" no longer appears on a slide with no D.
- **An old report may stop or show other totals when you build it again.**
  - It stops when no model has every channel. That happens when one model has
    `social` and another splits it into `facebook` and `instagram`: the
    report can't tell they are the same spend, and never adds them together.
    Give the channel one name in every fit config and fit again.
    A model left out for its health counts here: if only that model has a
    channel, the report stops and names both.
  - It stops when no channel is in every model, since there is nothing to
    compare.
  - It stops when the run file's `config` or weekly data lacks a channel's
    spend column, a creative's included, and says which one. It used to
    stop there with only a Python error.
  - Totals change when a model lacks a channel. The new figures count all the
    spend.
- **Grading no longer stops when the uncalibrated Meridian fit lacks the
  channel that was tested.** It stopped with "Unknown channel". The check
  that compares the calibrated fit with the uncalibrated one now reads "not
  assessed" for that channel, which caps its grade at C.
- **A weekly file with rows missing is no longer fitted** ([issue 120](https://github.com/dataloton/rapid-mmm/issues/120)). With 10
  region-weeks missing from business F, Robyn read 674.2M of revenue where
  the whole file has 681.9M, and PyMC-Marketing fitted the holes as weeks
  with no sales. Neither said so. Every engine and the ARIMA benchmark now
  stop and name the region and the weeks. They also stop when a week is
  missing from every region, because spend before the gap would carry over
  into the week after it as if no time had passed.
- **Every engine refuses the same files.** The data check, the four engines
  and the ARIMA benchmark now read your file through one reader, so a file
  the check stops can't reach a fit. Each refusal names the column and the
  row, and says what to write instead. What some engines used to accept:
  - negative spend (PyMC-Marketing, Meridian and Robyn) and a negative
    outcome (all five);
  - a week dated on another day than the others, which counted as an extra
    week (all five);
  - `$5,564.17`, `5564,17`, `3.5%`, stray letters, empty cells and `NA`
    codes, in PyMC-Marketing and Meridian;
  - dates that aren't written YYYY-MM-DD. PyMC-Marketing read some forms.
    With day/month/year dates its fit stopped with a Python error; it never
    fitted weeks in the wrong order;
  - several rows for one region and week, or a file by region read as
    national. Robyn and the benchmark added those up;
  - a column of `TRUE` and `FALSE` (PyMC-Marketing): write 1 and 0;
  - an empty line with data below it (all five), since it may be a week that
    was deleted;
  - a Meridian config that names a region column the file doesn't have,
    which was read as national data.
- **Designing or analysing a test stops on negative spend or a negative
  outcome** in the geo data, with the same message as a fit. Analysing a test
  also makes the checks designing one already made: one row per region and
  week, dates a week apart, and plain numbers.
- **A week larger than all the others put together stops the fit.** A week of
  business F's social spend typed as 5,145,330 for 5,144.33 passed the data
  check and every engine. Now a week that large stops the fit, for a channel's
  spend and for the outcome, by region or on national data, and the message
  gives the column, the region, the date and the row. If the spend is real,
  `--skip-check "<reason>"` fits anyway. An outcome that large can't be
  skipped, since the model would mostly describe that one week. A report stops
  on such a week too, and grades are capped at D. The report now also checks
  the spend columns of creatives, which it used to leave out.
- **A model fitted with `--skip-check` can be reported.** The report stopped on
  the same problem in its weekly data, so the reason never reached the health
  slide. It now builds when every model in the run was fitted past that problem.
- **Files that only looked wrong are read.** Empty rows at the end are
  skipped, with a note. Dates with a midnight time (`2023-01-02 00:00:00`)
  are read as dates, and a number followed by a no-break space, which Excel
  can write, as a number.
- **A model whose fit figures are missing is no longer called "Healthy"**
  ([issue 121](https://github.com/dataloton/rapid-mmm/issues/121)). A one-week
  holdout has no R², and an export can lack its fit figures altogether.
  The dashboard called both healthy. So did the report, except where the
  export was already marked as needing review, as PyMC-Marketing's is when
  its fit figures fail. Both now read "Usable with caution", with what is
  missing, for exports already made too. No export in the repository
  changes.
- **One health verdict for the report, the dashboard, the grades and the
  tools** ([issue 126](https://github.com/dataloton/rapid-mmm/issues/126)).
  The report could call a model "Healthy" that the dashboard called "Not
  reliable". The verdict is now the worst of the model's own figures, the
  checks in its export and the engine's overall status, everywhere. With no
  holdout, R² and MAPE are judged on the weeks the model was fitted on. An
  export with no overall status or no list of checks, or a Robyn export that
  doesn't say whether its search converged, can't be "Healthy". No verdict or
  grade changes for the models in the repository.
- **The report says when a model doesn't beat a forecast with no media**
  ([issue 128](https://github.com/dataloton/rapid-mmm/issues/128)), as
  `get_model_health` already did. The model health slide has a column for it
  and gives both errors, the channel returns slide says to read that model's
  returns with caution, and a "Healthy" model becomes "Usable with caution".
  A dashboard built from a run file does the same. The forecast is the folder
  the run file names under `"benchmark"`, or one listed in the `models.json`
  beside it. When there is none, the slide says that part of what the models
  credit to media may be trend or seasonality. The steps to make the
  comparison are printed by `rapid-mmm report`, never in the files it writes
  for a client: the command, the `[arima]` extra, and a refit first when the
  models left no weeks out.
  On sample A, Robyn doesn't beat the forecast; its verdict was already
  "Usable with caution".
- **A channel with the same name as another channel's column could get the wrong
  grade,** too high or too low, in 0.10.0 to 0.12.3. With `tv_spend` as channel
  `tv` and a column `tv` as channel `olv`, the data check read TV's spend for
  `olv`, and the grades use that check. Fitted returns weren't affected. If one
  of your channels has the name of another channel's column, run `grade_models`
  again.
- **A French dashboard with a no-media forecast showed its comparison summary
  in English**, because the forecast's sentence had no translation.
- **A report shows the currency your fit config names**
  ([issue 144](https://github.com/dataloton/rapid-mmm/issues/144)). From 0.10.0
  the data check asked for `currency` in the config, but a fit wrote only
  `--currency` into its export. So a business in euros that named it in the
  config got a client report in dollars. This affects client reports from
  0.11.0 to 0.12.3. The amounts were right; the symbol wasn't.
  - Every fit, the ARIMA benchmark and every export now use the config's
    currency. `--currency` is for a config that names none. If both are given
    and differ, the command stops before it fits or writes anything.
    `rapid-mmm schedule add` stops when a config differs from its last export or
    from `--fit-args`.
  - `rapid-mmm init --currency EUR` writes the currency in all four configs.
  - `rapid-mmm-export-hb` and `rapid-mmm-export-robyn` take `--config`, as the
    other two did.
  - An export that replaces one from the same fit keeps its currency, where it
    used to lose it. If it can't tell that the fit is the same, it says that the
    currency wasn't kept.

  If your amounts aren't in dollars, export every model of a report again, with
  `--config` and its fit config. They don't need a new fit. If you gave the fit
  an `--outcome` or a `--model-name`, give the same ones. An export that replaces
  one from the same fit keeps both by itself.

  Two gaps wait for 0.13. `rapid-mmm check` can name a currency that the models
  won't have ([issue 157](https://github.com/dataloton/rapid-mmm/issues/157)),
  and a model with no currency is compared as if it had another one
  ([issue 158](https://github.com/dataloton/rapid-mmm/issues/158)).
- **The report and the dashboard use the currency your models name, and never
  guess one** ([issue 144](https://github.com/dataloton/rapid-mmm/issues/144)).
  When the run file named no currency, the report asked only its first healthy
  model for one. If that model named none, the report was in dollars.
  - It now takes the currency from any model in the run. An older export with no
    currency beside a new one in euros gives a report in euros. The dashboard
    does the same.
  - Models in two different currencies stop the report and the dashboard. Both
    set the amounts side by side, and neither converts them. The message says
    which currency each model recorded. To correct one, change `currency` in its
    fit config and export it again with `--config`. It needs no new fit.
  - A run file that names another currency than its models stops them too. Until
    now it changed the symbol beside the models' amounts without a word.
  - A model left out for its health stops nothing, since none of its amounts is
    shown.
  - "$" beside a code such as CAD stops too, because "$" can be several
    currencies.
  - When nothing names a currency, amounts have no symbol: "2.40 for every unit
    spent". A note on the executive summary says why. Until now such a run was
    shown in dollars.
  - Outside dollars, English no longer says "the next dollar", but "the next €1"
    ([issue 98](https://github.com/dataloton/rapid-mmm/issues/98)).

  On the samples, only business D's pages change. One of its three models names
  Canadian dollars, so its labels now say "(CAD)". No figure changes.
- **Exports, the dashboard and the budget tools no longer take a count, such as
  orders, for money**
  ([issue 152](https://github.com/dataloton/rapid-mmm/issues/152)). From 0.9.0
  to 0.12.3, hb, PyMC-Marketing, Robyn and the ARIMA benchmark exported every
  outcome as revenue unless `--outcome` said otherwise. From 0.12.0 the budget
  tools then took the spend off the orders. The dashboard gave orders a currency
  and compared them with the spend, even when the label was right.
  - They now read the outcome from its column's name, in every fit and export.
    `orders` and `Commandes` are counts. `revenue`, `order_amount` and
    `Chiffre d'affaires` are money. A name that doesn't say, such as `sales` or
    `order_total`, is still exported as money, and a line says so and how to
    change it. `--outcome` always wins.
  - Meridian still goes by the `kpi_type` in its config. When that makes revenue
    of a column such as `orders`, the fit says so before it starts, and a
    scheduled refresh repeats it in its summary.
  - For a count, only spend has a currency on the dashboard. The page calls the
    outcome by its column's name, gives its returns three digits, and no longer
    says whether spend pays back: the models don't know what an order is worth.
  - An older export that says `revenue` for a column of orders is read as a count
    too, by the dashboard and the budget tools. They find the column in the files
    its fit left: `data_profile.json`, from 0.12.2, or the fit config beside the
    export, where `init` puts it. A Meridian export needs its config there: with
    `"non_revenue"` and a price for each order (`revenue_per_kpi`), its results are
    in revenue. The page has a note, the command that builds it says how to settle
    it, and `net_note` says why no spend is taken off.
  - A Meridian model fitted on orders as revenue can't be compared with a model of
    orders or of revenue, since Meridian gave the orders the default priors of
    money. The dashboard, `compare_models` and the budget tools say so, and call
    its outcome "orders fitted as revenue".
  - Each export records its outcome column, and whether someone chose the label.
    One that replaces an export from the same fit keeps an outcome and a model
    name that someone gave.
  - A scheduled refresh repeats an outcome only when someone gave it, to the fit
    or to a later export. A schedule you already have does the same from its next
    refresh.
  - The same names decide which tests calibrate a model. A test that counted
    `Commandes` was used for a model of `Chiffre d'affaires`, with a note, and is
    now left out. `sign_ups`, `inscriptions` and `reservations` are counts too.
  - From 0.12.0, `init` took amounts such as `order_amount` and `customer_spend`
    for counts. If it did for you, set `"kpi_type"` to `"revenue"` in
    `meridian.json` and export the other models again with `--outcome revenue`.

  If your outcome is a count, export each model again. Until then, an AI app that
  asks for a model's summary is still told it is revenue, and the spend is still
  taken off it when the files above aren't there. No new fit is needed, except for
  Meridian when its config has no `kpi_type` or says `"revenue"`: set it to
  `"non_revenue"` and fit it again. A column such as `bookings` can hold money.
  An export from before 0.12.4 doesn't record that you chose `--outcome revenue`
  for it, so export it once more with that option.

  In a Meridian config, `"revenue"` settles nothing for a name that `init`
  couldn't read before 0.12.4, such as `sign_ups`, `Commandes`, `Inscriptions` or
  `Réservations`: `init` wrote it there by itself. If such a column does hold
  money, rename it in the data file, then run `rapid-mmm init` and the fit again.
  No client report is built until then.
  [The rule](docs/engines.md#the-outcome-money-or-a-count).

  Three gaps wait for 0.13. Models of orders and of sign-ups are compared as if
  they counted the same thing
  ([issue 178](https://github.com/dataloton/rapid-mmm/issues/178)), a few
  sentences can round a count's return to 0.00
  ([issue 179](https://github.com/dataloton/rapid-mmm/issues/179)), and the check
  on starting assumptions says revenue for a model of orders
  ([issue 180](https://github.com/dataloton/rapid-mmm/issues/180)).
- **The client report stops when the outcome is a count, such as orders**
  ([issue 153](https://github.com/dataloton/rapid-mmm/issues/153)). It is written
  for money, and since 0.11.0 it called orders revenue and gave their return per
  $1, even when the export said they were a count.
  - It now stops before it writes anything, and says to build the dashboard
    instead. One model of a count is enough, also one left out for its health.
  - A scheduled refresh skips the report, still builds the dashboard, and says
    why in its summary.
  - If the outcome is money, the message says how to settle it: export the models
    again with `--outcome revenue` or, for Meridian, correct its config.

  A report written for counts comes later
  ([issue 154](https://github.com/dataloton/rapid-mmm/issues/154)).
- **Meridian can be fitted on a count with the config `init` writes**
  ([issue 169](https://github.com/dataloton/rapid-mmm/issues/169)). From 0.12.0
  to 0.12.3, `init` wrote `"kpi_type": "non-revenue"`. Meridian spells it
  `non_revenue` and stopped on the other. `init` now writes Meridian's spelling,
  and a config with the old one works as it is. The `kpi_type` of a test listed
  under `calibration` had the same fault from 0.9.0. With Meridian 2.2.2, a file
  of 151,970 orders now goes from `init` to an export with the same total.
  Meridian itself takes no test for a model of a count unless its config also
  names a `revenue_per_kpi` column
  ([issue 170](https://github.com/dataloton/rapid-mmm/issues/170)).
- **Health, the dashboard and AI apps work before every engine is fitted**
  ([issue 146](https://github.com/dataloton/rapid-mmm/issues/146)). `init` lists
  four engines in `models.json`, and all three stopped at the first one with no
  fit, even when others had one. They now read the models that are fitted and
  name the others, each with its fit command. With none fitted they still stop,
  and give a command to start with.
- **A gap in the weeks is one finding, and it names the weeks**
  ([issue 147](https://github.com/dataloton/rapid-mmm/issues/147)). When a week
  was missing from every region, the data check also said "Every geo has every
  week". On national data it counted the gap twice. The weeks missing from
  every region are now one finding, and the weeks that only some regions lack
  are another. By region, a week with a wrong date still gives two
  ([issue 159](https://github.com/dataloton/rapid-mmm/issues/159)).
- **`rapid-mmm check` stops on a region the file doesn't have**
  ([issue 116](https://github.com/dataloton/rapid-mmm/issues/116)). A misspelled
  region in `exclude_geo_weeks`, `event_geo_weeks` or a test showed up only when
  the fit refused it. The check now says "not ready" and names it. The grades
  don't change, since nothing is wrong with the data.
- **A Robyn fit stops before R starts on a column name Robyn can't use**
  ([issue 155](https://github.com/dataloton/rapid-mmm/issues/155)), such
  as `Dépenses TV` or `Chiffre d'affaires`. It takes only letters (accents are
  fine), digits, dots and underscores, with a letter first. A space used to end
  in an R error. An apostrophe or a hyphen ended in one that blamed the dates,
  or said that the column wasn't in the data. The message now names the column
  and suggests a name that works.
- **Meridian is compared with the no-media forecast on data by region without a
  population column too** ([issue 168](https://github.com/dataloton/rapid-mmm/issues/168)).
  For such data `rapid-mmm init` gives Meridian a copy of the file with
  `population` = 1, and the forecast reads the original. The two counted as
  different data, so a Meridian model that predicts no better than the forecast
  stayed "Healthy", where the other engines go down to "Usable with caution".
  The copy's record is now checked, as `compare_models` already did. A copy that
  doesn't check out is still refused, and the answer now says why. So is any
  other file. No sample changes its verdict.
  - The dashboard's Other evidence tab says in plain words that the two read
    different files. It used to show their names and hashes.
  - Its Model comparison tab has the client report's sentences on a copied or
    prepared file. It could show the file's name, hash and folder, or a raw error.
  - The page's data doesn't hold these details either. They stay in the answers of
    `get_model_health` and `compare_models`. Build a page made with 0.12.0 to
    0.12.3 again before you send it to a client.
- **Some PyMC-Marketing grades will drop, because a check that was skipped now
  runs** ([issue 171](https://github.com/dataloton/rapid-mmm/issues/171)).
  A model's starting assumptions give media a share of the outcome before the
  model has seen any data. When the 90% range of that share isn't inside 1% to
  30%, every channel gets D at most. From 0.12.1 to 0.12.3 this ran only on
  models that pool regions, with geometric adstock and logistic saturation. For
  the others, such as every model on national data, the channel's grade didn't
  say that it hadn't run.

  National PyMC-Marketing fits with the default settings will often go from C
  to D, and their buying limit from 5% to 0%. On business F's national totals
  those settings start with media at 145% to 690% of revenue. Fits by region
  that don't pool, as with the configs `rapid-mmm init` wrote until now, will
  often go to D too. The limits haven't changed.

  - **For a model you have already fitted,** export the saved model again with
    `rapid-mmm-export-pymc`, `--config` and the config it was fitted with, then
    grade it again. That adds the check, with no new fit.
  - **For a model that fails,** fit it again with starting assumptions about
    each channel's return. In PyMC-Marketing that is
    `"model_spec": {"geo_pooling": {"sd": 0.2}, "effect_prior": "roi"}`, by region
    and on national data. hb needs only `"model_spec": {"effect_prior": "roi"}`,
    and Meridian starts from returns by default. A business that spends more than
    about 8% of its revenue on media may still fail. These settings are for an
    outcome in money. I have none to recommend yet for a model of orders or
    sign-ups.
  - **For a model that pools regions, fitted on a file with an empty cell or
    with weeks missing for one region,** complete the file and fit it again.
    PyMC-Marketing had read the gap as zero, and the check gave no number,
    which counted as passed. Grading now lists such a check as not assessed.
  - **A saved model exported again with `--config` is checked as it was
    fitted.** A config or a data file changed since the fit could make a model
    pass that fails. The check now reads the data saved with the model. When the
    config no longer describes the model, the fit's own file is kept, or the
    model's own draws are read, and the command says so. A later export
    without `--config` then keeps the check. It used to remove it.
- **hb's check on starting assumptions now counts spend that's split by
  creative** ([issue 194](https://github.com/dataloton/rapid-mmm/issues/194)). It
  counted that spend as zero. So a model could fail that should pass, and pass
  that should fail. With every channel split by creative, media's share was
  always 0%, and every channel got D. This affects hb models with `creatives`:
  their grades since 0.12.1, the limits that the budget tools take from those
  grades by default, and fits with `"prior_gate": true` since 0.10.0. The fits
  and their returns were right.

  Export a model like that again with `rapid-mmm-export-hb`, then grade it again.
  It needs no new fit. If the check stopped a fit, run the fit again. On the
  sample in `data/hb`, the range goes from 1.6%–48.7% of revenue to 16.9%–87.8%,
  which fails either way.
- **hb and PyMC-Marketing no longer get D on every channel just because of the
  configs `init` writes** ([issue 175](https://github.com/dataloton/rapid-mmm/issues/175)).
  Without a setting for it, both start out assuming that media brings most of the
  revenue, or several times all of it. The check on starting assumptions refuses
  that, and every channel gets D, whatever the data say: from 0.12.1 for hb, and
  from this release for the PyMC-Marketing models that `init` sets up, which the
  check couldn't read before. A channel's grade is the lowest of its models', so
  one of the two was enough.

  For an outcome in money, `init` now writes settings that start each channel at a
  return of about 1.2 per 1 spent, Meridian's default. hb's are
  `"model_spec": {"effect_prior": "roi"}`, and PyMC-Marketing's
  `"model_spec": {"geo_pooling": {"sd": 0.2}, "effect_prior": "roi"}`. The example
  configs in `docs/engines.md` and `examples/pymc_config.example.json` have them too.
  - With them, media starts at 4% to 26% of revenue on business F and 7% to 27% on
    business E, with either engine, by region or national. The check accepts 1% to
    30%. Business C still fails, with 6% to 48%: it spends 11% of its revenue on
    media.
  - Passing this check doesn't make a fit healthy. That still depends on your
    data, so read the model's health before its results.
  - Your media budget decides too. On business F's national totals, both engines
    pass when media is about 2% to 7.5% of revenue with four channels, and about
    3% to 6.5% with two. With one channel, hardly any budget passes with both. On
    business E's, with ten channels, it's about 1.5% to 9%.
  - `geo_pooling` now works on national data too. The fit puts every row in one
    region for it. The model, its export, the dashboard and the report stay
    national.
  - `intercept_prior` works whatever your region column is called. The fit used to
    stop unless its name was `geo`.
  - By region, PyMC-Marketing's regions now share one curve per channel, and their
    effects differ a little from a shared one. Without the setting, each region has
    its own.
  - After a D for this reason, the next step in `grades.json` and in your AI app's
    answers now names the settings and the engine. The dashboard and the client
    report say "Refit the model with starting assumptions based on each channel's
    return." All of them said "Review the model's setup and refit it." For a
    PyMC-Marketing model you have already fitted, export it again with `--config`
    to get the new step.
  - The client report now gives the figures behind that D: "The model's starting
    assumptions put media at 6% to 42% of revenue, and this check accepts 1% to 30%."
    It said that they "would put media at most of revenue", which is false of a range
    like that one. The answer beside it says "the starting assumptions are out of
    range" and no longer "the model's setup needs review". `grades.json` and the
    dashboard name the fault "effect priors that allow media an implausible share of
    the outcome", which is also right for a model of orders (part of
    [issue 180](https://github.com/dataloton/rapid-mmm/issues/180)).
  - A range that fails the check is written with enough decimals to show it, on the
    dashboard and in `grades.json` too: 1.2% to 30.04% read "1% to 30%" there, the
    limits themselves.
  - Where no setting raises that D, the next step now says "None yet." and why, on
    the dashboard and in the client report too: the model already has these starting
    assumptions, they fail as well on its data, or the model explains a count, such
    as orders, and there are none to recommend for one. It used to ask for a refit
    that ends in the same D. The line on spend no longer asks to "fix the model or
    the data first" there.
  - To tell whether they would fail as well, hb and PyMC-Marketing now work the
    check out a second time with these settings when a model fails it, and
    `prior_check.json` holds the result as `with_effect_prior_roi`. It takes as long
    as the check itself, a few seconds on the samples, and no new fit. Export a model
    from before 0.12.4 again to add it, for PyMC-Marketing with `--config`.
  - A PyMC-Marketing fit whose config has `"seed": null`, or a seed for each chain,
    is checked with seed 0. From 0.12.1 the check of a model with `geo_pooling`
    stopped on such a seed, after the sampling and before the model was saved.
  - A config you already have stays as it is. Add the settings by hand and fit
    again. It is another model, so its returns will differ. `init --force` replaces
    an older config with one that has the settings, also when you run it only
    because your data file has moved or changed, and says so.
  - A model of a count, such as orders, keeps both engines' defaults and its D. The
    settings would make it worse, since 1 spent brings far less than one order.
- **The client report no longer promises "a path to yes"**
  ([issue 202](https://github.com/dataloton/rapid-mmm/issues/202)). On "Your
  questions", the headline said it of every question without a yes, and so did the
  heading over each next step. No figure showed that the step leads there. On
  business E, everything that would help the next test ends at a 28% chance of a
  clear answer, against a target of 80%. The headline now stops at the count, for
  example "Two of five questions are answered now.", and the heading is "What would
  help".
  - "Is media driving revenue?" also named a test on the largest channel when the
    report recommends another test or none. It then says to re-run the models on
    new data.
  - Reports from 0.11.0 to 0.12.3 have the old words. Build the report again to
    correct them.
- **The tools and the dashboard say when Robyn or the no-media forecast kept
  weeks that another model left out** ([issue 145](https://github.com/dataloton/rapid-mmm/issues/145)).
  `exclude_geo_weeks` takes unusual weeks out of an hb, PyMC-Marketing or
  Meridian fit. Robyn and the forecast read every week, and nothing said so when
  they were set beside such a model.
  - The forecast: "The forecast with no media kept three unusual weeks that hb
    left out (on_toronto). Without them, the comparison could come out
    differently." It is in `compare_models`, in the health of a model that doesn't
    beat the forecast, and on the dashboard.
  - Robyn: "Robyn kept three unusual weeks that hb left out (on_toronto). If their
    results differ, those weeks can be part of the reason." It is in
    `compare_models`, in every model's answer to a budget, in `design_experiment`
    and `recommend_next_measurement`, in `grades_summary.md` and on the dashboard.
  - No return, verdict or grade changes. Leaving the weeks out of those two fits
    too is planned for 0.13.
  - PyMC-Marketing's export now records the weeks it left out, as hb's and
    Meridian's do. For a model you have already fitted, export it again with
    `--config` and the config it was fitted with. It needs no new fit. Without
    that config, the command says that the export can't name them.
  - With that record, the dashboard's "Not compared" note can name the weeks left
    out when PyMC-Marketing is on the page, as it does for hb and Meridian. A week
    left out in several regions counts once there now, and more than five regions
    are given by their number.
  - If you build a Meridian model yourself and its `holdout` keeps a region back
    for several weeks in a row, its export records every one of them. It recorded
    only the first.
- **`rapid-mmm health MODEL` shows the comparison with the no-media forecast**
  when the model doesn't beat it, as the list of every model already did
  ([issue 174](https://github.com/dataloton/rapid-mmm/issues/174)). It left that
  out, even when the comparison was the only reason for "Usable with caution" and
  the explanation said "see the warnings".
- **A scheduled refresh says when the no-media forecast is out of date**
  ([issue 177](https://github.com/dataloton/rapid-mmm/issues/177)). `rapid-mmm schedule`
  fits the models again when the data changes, but not the forecast from
  `rapid-mmm-benchmark-arima`. No model could then be compared with it, so one
  that predicts no better than the forecast went from "Usable with caution" to
  "Healthy", and the summary didn't say why. The summary now says so and gives
  the command that makes the forecast again. The dashboard's Model health tab
  says when a verdict leaves that check out.
- **A Meridian fit names the column that is the same in every region**
  ([issue 205](https://github.com/dataloton/rapid-mmm/issues/205)), such as a
  national promotion or holiday. With data by region, Meridian has a knot for
  every week of its baseline, and it refuses such a column beside that. The
  message called it a bug in Rapid MMM. It now names the column and says to set
  fewer knots than there are weeks. `init` doesn't set the knots yet.
- **The test planner no longer takes spend off a count** ([issue 176](https://github.com/dataloton/rapid-mmm/issues/176)).
  For orders or sign-ups, `design_experiment` took the spend off the orders, as if
  each were worth 1, and `recommend_next_measurement` ranked tests by that cost, so
  switching a channel off always looked cheap. `get_channel_roi` and
  `get_model_summary` gave a chance of 0 that the ROI is above 1, which reads as a
  channel that never pays back.
  - `design_experiment` gives the spend and the outcome a test changes, and says
    why there is no net figure.
  - `recommend_next_measurement` says that the tests can't be ranked by cost.
    `rank`, `cost` and `reduction_per_1000_cost` are null, and each candidate gives
    its `spend_change` and `expected_outcome_change`. Its other figures have three
    digits, since with four decimals a test could seem to settle nothing.
  - `get_channel_roi` and `get_model_summary` leave that chance out for a count.
    `roi_note` says what its ROI counts.
  - The first two follow the budget tools' rule: only an outcome recorded as
    revenue gets a net figure. Costs and ranks for revenue haven't changed.
  - If you build on the tools: the [guide to their answers](docs/tool_responses.md)
    and its schemas now fit a count as well, the budget tools' answers included.
- **The test ranking gives a channel's return its own sign**
  ([issue 188](https://github.com/dataloton/rapid-mmm/issues/188)). For a test
  that switches a channel off, `model_roi` in `recommend_next_measurement` had a
  minus: −2.60 for a TV channel that brings in 2.60 per unit of spend. An AI app
  could repeat that as a loss. The sentences beside it left the minus out, even for
  a channel that every model says loses money. Both now give the sign as it is. If
  two models disagree on whether a channel brings in money at all, the sentence
  about it now names the right one. The order of the tests, their costs and their
  assurance were right and haven't changed.
- **The test planner calls a gain a gain** ([issue 197](https://github.com/dataloton/rapid-mmm/issues/197)).
  When the models say that a channel takes away more than it brings in, switching it
  off was "expected to lose -81,041 of outcome" in `design_experiment`. It now says
  "expected to gain 81,041". The figures were right.
- **The test planner no longer averages models of different outcomes or currencies**
  ([issue 185](https://github.com/dataloton/rapid-mmm/issues/185)). With one model
  of revenue and one of orders, `design_experiment` and
  `recommend_next_measurement` averaged a change in money with a change in orders.
  The expected effect and the chance of a clear answer were about neither. Both now
  stop, say what each model counts, and ask for models of one outcome. If you
  planned a test with such a mix, plan it again.
  - Models in different currencies stop them as well
    ([issue 186](https://github.com/dataloton/rapid-mmm/issues/186)): the average was
    in neither. Plan such a test again too. A model that names no currency doesn't
    count as different, as in the client report.
  - Regional data in another currency than the models stops them too, when
    `workspace.json` names one under `geo_data`
    ([issue 196](https://github.com/dataloton/rapid-mmm/issues/196)). The spend was in
    one currency and the outcome in the other, so the net figure was in neither.
    A test you planned with the wrong currency keeps it, so plan it again.
  - Orders that Meridian fitted as revenue stop them too: set `kpi_type` to
    `non_revenue` in its config and fit it again.
  - When nothing shows that two outcomes are the same, as with `revenue` and
    `sales`, the answer stays. A warning says so, and how to end it.
  - An export made before 0.12.4 says `revenue` whatever its column holds. If yours
    is of orders, export it again with `--outcome kpi`.
  - Regional data that counts something other than the models do gave false rates.
    With models of revenue and regional data in orders, a test looked certain to give
    a clear answer. `design_experiment` now leaves its reliability check out and says
    why, and `recommend_next_measurement` stops. To correct it, change
    `outcome_column` under `geo_data` in `workspace.json`.

### Added

- **The report's cover can say who prepared it.** Save your name, and your
  email if you like, as `profile.json` in Rapid MMM's user folder:
  `{"name": "Jane Smith", "email": "jane.smith@example.com"}`. The cover then
  reads "prepared by Jane Smith · jane.smith@example.com" under the client's
  name, in the web page, the PDF and the PowerPoint, in English and French.
  Without a name there is no such line. The steps are in
  [commands](docs/commands.md#report).
- **A setup wizard: `rapid-mmm wizard`.** It is a page in your browser that your
  own computer serves and no other computer can reach, in English or French. It
  takes you from an installed Rapid MMM to a checked data file and the commands
  that fit your models ([what it does](docs/commands.md#wizard)).
  - It opens by itself the first time you run `rapid-mmm` or `rapid-mmm start` at
    a terminal, in a folder where nothing is set up. `rapid-mmm --help` prints the
    list of commands at any time, and `rapid-mmm sample` shows the sample.
  - It reads a CSV as a spreadsheet saves it: with semicolons, with text that isn't
    UTF-8, and with commas in the numbers, after asking what they mean. The engines
    read a plain copy, and your file never changes.
  - Its last screen opens an example dashboard, and your own once a model is
    fitted.
  - It installs nothing, fits nothing and sends nothing.
  - The package needs one more library, `charset-normalizer`, to find the encoding
    of a file that isn't UTF-8.
- **The data check looks for figures that seem wrong,** and warns about:
  - a week of spend far above the rest of its column;
  - weeks of zero spend inside a channel that is nearly always on, when the gap
    is over twice as long as its others;
  - a channel that starts or stops abruptly;
  - an outcome and spend that don't seem to be in the same units;
  - on national data, a week of the outcome far from the weeks around it. The
    check used to say that it couldn't look for those.

  A fit prints the first of these too and goes on, and a scheduled refresh
  writes it to its `summary.txt`. [The rules](docs/data_requirements.md), and
  [what they can miss](docs/commands.md#what-the-check-can-miss).
- **`rapid-mmm init` knows common French column names,** such as `Semaine`,
  `Région`, `Chiffre d'affaires`, `Commandes` and `Dépenses TV`, and names that
  last channel `TV`. If you set up such a file before, run `init` with
  `--channels "Dépenses TV=Dépenses TV"` to keep the name your tests and earlier
  fits use.

### Changed

- **The data check runs before every fit,** in every engine and in the ARIMA
  benchmark, and a problem it blocks on stops the fit. It took about 1.4
  seconds on business F. The full check, `rapid-mmm check`, can take minutes
  with more than 12 channels
  ([issue 156](https://github.com/dataloton/rapid-mmm/issues/156)). To fit
  anyway on a short history, on weeks with an outcome of zero, on one very large
  week of spend, or (PyMC-Marketing only) with a channel that has no spend, add
  `--skip-check "<reason>"`. The reason is saved with the model and shown, as you
  typed it, on the report's model health slide and the dashboard, and the model
  is at best "Usable with caution". Nothing gets past a file the engines can't
  read right, such as one with negative spend.
- **`rapid-mmm schedule add --skip-check` takes a reason too,** and gives it
  to every fit. A schedule set up with the old flag stops before fitting and
  says how to set it up again with a reason.
- **`rapid-mmm doctor` ends with `rapid-mmm sample`** as the way to see the sample
  models, since `rapid-mmm start` opens the setup wizard the first time.
- **Empty and negative values are counted in rows.** "TV (3: 2 in column tv_a,
  2 in column tv_b)" now reads "TV (2 rows in column tv_a, 2 in column tv_b)".
- **The data check says where a problem is,** as a fit already did: the region
  and the date of a missing week, the row of a week dated on another day, and the
  row and column of an empty or negative value.
- **`--strict-data`** is no longer needed to stop a fit. It still writes the
  whole check to `diagnosis.json`.
- **The ARIMA benchmark runs on a config with no holdout,** as `init` writes
  it. It leaves out the last 13 weeks, or 8 when 13 would leave under two
  years to learn from, and names them.
- **The `[robyn]` extra includes numpy and pandas,** which the check needs.
- **`rapid-mmm[standard]` includes the no-media forecast** (the `[arima]`
  extra), so comparing models with it needs no further install. It adds
  43 MB. `rapid-mmm doctor` says what the extra is for, and the steps
  `rapid-mmm report` prints point to `doctor`: following them with
  `uv tool install "rapid-mmm[arima]"` would have removed hb and
  PyMC-Marketing.
- **A new hb, PyMC-Marketing or Robyn export records FAIL when its R² is
  below 0.** hb and PyMC-Marketing recorded REVIEW. Robyn recorded a pass
  when it had no holdout, whatever its fit was.
- **`get_model_health`'s `status` and `status_summary`** are those of the
  verdict. They used to be the export's own, which could say PASS beside
  "Usable with caution". For a model that fails, the summary says why
  and leaves out the engine's own if that says "Passed". "All checks passed"
  no longer stands on a model that needs review.
- **An older export with no list of checks reads "Usable with caution"** until
  you re-export or refit the model. Two kinds can lack the list. A
  PyMC-Marketing export from 0.4.0 to 0.11.3 has an empty one if none of its
  health figures could be computed, and 0.12.3 still called it "Healthy". A
  Meridian export from 0.3.0 to 0.9.1 has none if Meridian's own review
  didn't run; 0.12.3 already asked for caution there. Exports made with 0.12.0 or later
  always have the list, for every engine.
- **Exports already made from data with weeks missing read "Usable with
  caution"** at best, with the reason on the dashboard and on the report's
  model health slide. This works from the weeks an export records, so it can't show
  region-weeks missing inside the holdout or in a region with no spend, a
  gap in a Robyn fit that held weeks out, or anything in an export that
  doesn't record its weeks. If you fitted a model without running
  `rapid-mmm check` first, run it on that file.
- **The dashboard contacts nobody.** It used to load Chart.js from
  cdn.jsdelivr.net, which told that service the reader's IP address. Chart.js
  4.6.2 is now in the package, with its licence, and inside every page, so
  the charts also draw offline. Each page is about 215 KB larger. Pages built
  with an earlier version still load it from jsDelivr: build them again.

### Docs

- [What a model's health verdict means](docs/model_health.md) defines the
  four verdicts, with every threshold. The report's model health slide and
  the dashboard's model health tab link to it, as it was in the version that
  built them.
- [What I plan to build](docs/DECISIONS.md#planned-2026-12-25) gains four
  themes: tests run from start to finish, several outcomes in one model,
  alerts after each refresh, and daily results adjusted by tests.
- The [release checklist](docs/RELEASING.md) gives its checks before a
  commit as plain steps, and the MCP Registry tool's install command.
- **Removed:** the adoption checklist, the 0.12.1 plan and the 0.12 plan's
  distribution section. What the 0.12.1 plan still had open is now in
  [DECISIONS.md](docs/DECISIONS.md#planned-2026-12-25), beside a new entry
  for 0.13.2: Robyn per region.
- **The 0.12.3 release notes** now say the `NA` region fault is confirmed
  on Meridian's input: 1 of 12 regions was dropped.

## [0.12.3] - 2026-12-27

National data gets the same care as data by region: the data check reads
it, and the report and the dashboard no longer speak of regions it doesn't
have. A region coded `NA` is no longer read as an empty cell, which could
make a model's totals wrong. The
[release notes](docs/release/v0.12.3.md) are the short version.

### Added

- **`rapid-mmm doctor` shows this computer's memory and free disk space,**
  against the minimum and recommended amounts for fitting. Too little is a
  note, never a fault.
- **The data check reads national data** (one row per week, no region
  column), which it used to refuse. It doesn't look for anomalous weeks
  there, since it finds them by comparing regions, and says so.
- **`rapid-mmm init` names every column it left out,** with a hint for each
  (`price_a: looks like a price, usually a control`).

### Changed

- **A file with one region is checked like national data.** A missing week
  is named, and a control is flagged as moved by media only on the adjusted
  R², since the plain one often passes the limit by chance on one series.
  With too few weeks for the number of channels, the check says it couldn't
  tell. Results for two or more regions are unchanged.
- **A row with an empty region is refused, with its row number.** It used to
  be left out, or to stop a command with an internal error.
- **A region code keeps its spelling:** `01` stays `01`, where the data
  check and the PyMC-Marketing and Meridian fits read it as `1`.
- **A config that names a region the file doesn't have stops the fit,** in
  every engine, with a hint when only the spelling differs (`"1" (the file
  spells it "01")`). It covers `exclude_geo_weeks`, `event_geo_weeks`, and
  the regions in `calibration`, `roas_calibration`, `synergy_calibration`
  and `experiment_calibration`. Some of these used to be ignored, such as a
  lift test's `geo` in a PyMC-Marketing fit on national data. (Robyn still
  accepts that one, with its note.) A run file's `region_labels` stop the
  report and the dashboard the same way.
- **A PyMC-Marketing or Meridian fit stops before sampling** if its regions
  aren't the file's, and its export lists them. So does a re-export given
  `--config`; without it, a note says the regions weren't checked.
- **An experiment readout names a test or control region that isn't in the
  data,** and stops. A missing control used to be left out quietly.

### Fixed

- **A region coded `NA` is a region**
  ([issue 109](https://github.com/dataloton/rapid-mmm/issues/109)). `NA`,
  `N/A`, `null` and `None` were read as empty cells. In a PyMC-Marketing fit
  that region's rows could replace another region's, or be left out, so
  totals and returns were wrong with nothing saying so. **If you fitted
  PyMC-Marketing or Meridian on data with such a region, refit it with
  0.12.3.** Running `grade_models` again isn't enough. An older export whose
  record of regional spend names that region now loads as failed, and the
  tools, the dashboard, the grades and the client report say why. One
  without that record can't be recognised, so refit it too. hb and Robyn
  were not affected.
- **The report and the dashboard no longer speak of regions the data don't
  have.** On national data, or a file with one region, the grades said "its
  spend barely varies within regions", the report was headed "all regions",
  and the next step was to vary spend "by region". They now say "from week to
  week while on air" and "over time", in English and French, in every
  format. A file with one region is reported like national data: no region
  pages, and no region to pick on the dashboard. Advice about running a test
  still names regions, since a test needs them. No figure or grade changes,
  nor any wording for two or more regions. The dashboard repeats the grades
  file, so run `grade_models` again, then rebuild the dashboard, to update
  its wording.
- **On national data, a channel's page in the report drew no weekly spend,**
  under a heading that promised it, and the count of spend levels was
  missing there and in the data checks.
- **`rapid-mmm init` named a next step that refused the file:** the data
  check, on national data or without its extra installed.
- **`rapid-mmm schedule run` skipped the data check on national data** and
  went on to refit. A file that isn't ready now stops the refresh.
- **A control written as text** (`na`, `promo`), or a date that can't be read
  (a blank last row), stopped the data check with an internal error. The
  check now refuses it and names the column.
- **A typo in the data check:** "this share of its's variation", when one
  control was flagged as moved by media.
- **`rapid-mmm init` no longer offers a competitor's spend as your own
  media.** Any column ending in `_spend` was offered as a channel, so
  pressing Enter could have a model credit your sales to a competitor's ads.
  A column named for a competitor (`competitor`, `comp_`, `rival`) is now
  offered as a control, and `init` and the data check warn when one is set
  as media.

### Known issues

- **An older run on one region can still speak of regions.** A run with no
  weekly data, no export with one region and no grades from 0.12.3 doesn't
  say how many regions there are, so it keeps the wording for several. If you
  still have the weekly data, run `grade_models` again with it, or add
  `weekly_data` and `config` to the run file (this fixes the report only).
- **On national data, a channel's grade can be held down** over a control it
  has little to do with. It never raises a grade
  ([issue 110](https://github.com/dataloton/rapid-mmm/issues/110)).
- **`rapid-mmm check` doesn't notice a config that names a region the file
  doesn't have.** The fit does, and stops before sampling
  ([issue 116](https://github.com/dataloton/rapid-mmm/issues/116)).
- **The same PyMC-Marketing fit with the same seed can give different draws**
  in a new process. Seen in short test fits; the cause isn't known
  ([issue 115](https://github.com/dataloton/rapid-mmm/issues/115)).
- **0.12.2's known issues still apply,** and the new French sentences haven't
  been reviewed by a native speaker either.

## [0.12.2] - 2026-12-25

All four engines now have a fit of business F (Robyn's for review only),
and the client report comes in French (a machine draft, unreviewed) and as
PowerPoint. `rapid-mmm schedule` refreshes a project by itself. Models
count as agreeing only when two engines do, and the new standard install
brings two. A test confirms a channel only when it is precise enough, and
the report recommends one only when it can answer. The
[release notes](docs/release/v0.12.2.md) are the short version.

### Breaking

- **`rapid-mmm[standard]` no longer includes Meridian.** It is now hb,
  PyMC-Marketing, the data check, the grades and the client report, and it
  is the README's default install. Those two engines need only Python, so
  almost any computer can fit both and check whether they agree. Meridian
  and PyMC-Marketing can't share an environment.
  - **To get Meridian back,** run this; it makes a separate environment,
    `.venv-meridian`:

    ```
    rapid-mmm setup meridian
    ```

  - **If you installed with `uv tool`,** upgrading `[standard]` takes
    Meridian out of that install.
  - **If you named `meridian` or `causalpy` beside `standard`,** the two no
    longer install together. Install `"rapid-mmm[standard]"` again on its
    own, and give the other a separate environment.
  - **If you installed with pip,** put the new `[standard]` in a new
    environment. Adding it to one that has Meridian would break Meridian.
  - **ARIMA, PyFixest and Robyn's Python side also left `[standard]`.** To
    keep the first two: `uv tool install --python 3.13
    "rapid-mmm[standard,arima,pyfixest]"`. For Robyn: `rapid-mmm setup robyn`.

### Changed

- **The report names a test that can give a clear answer.** It used to name
  the biggest-spending channel that needed a test. It now looks for a
  channel whose grade a test would raise and whose budget decision it would
  change, the larger share of spend first, and recommends only a design
  that reaches the design tool's targets (80% assurance, at most 5% false
  alarms). When the channel that matters most has no such design, the
  report says so, gives the closest design's figures, says what a longer
  test, doubled spend or twice as many regions would do, and names the best
  test that can be read. In the sample reports, business C still names TV
  (an 8-week pause); D names paid search instead of online video (8 weeks),
  E recommends no test yet (see the next entry), and F still names TV
  (20 weeks) but says paid search matters more and can't be read yet. A
  channel that runs in flights is sized on its best-timed weeks of the last
  year, not as if it were on air every week.
- **A recommended test needs matched regions.** A design whose test and
  control regions differ by more than 0.25 standard deviations in level or
  trend before the test no longer counts as reaching the target. When none
  is left, the report says there is no test it can recommend yet, on a card
  of its own, and names what would help on that data: another split, a
  longer history to match on, or, when every split of a few regions fails,
  splitting the data into smaller ones. When leaving regions out would help,
  it gives the chance and false alarms worked out on the remaining regions,
  and says which regions the test wouldn't cover and their share of revenue.
  The scenario slides then flag weak moves "evidence first", not "test
  first". Business E, with four regions, is the sample this changes. Where
  no model gives a range for a test's effect, the report says its chance
  figure can't be trusted, and why. A region that can't be matched because it
  has no revenue in the weeks that count, such as one that closed or opened
  recently, is left out of the test, and the slide says which and why.
- **"A test is the only way to raise its grade" is written only when it is
  true.** When a refit comes first, the slide says so.
- **`optimize_budget` and `compare_models` say "One model: agreement not
  checked"** when they set limits from grades that rest on one engine: in
  `limit_note`, and as `max_change.agreement_unchecked`. The dashboard's
  optimiser shows the same note, in English and French.
- **Install messages keep clashing engines apart.** Asking for Meridian or
  CausalPy where PyMC-Marketing is installed gives the command for a
  separate environment, not one that can't be installed.
- **Two engines are the minimum for a grade above Likely (B).** Two fits of
  the same engine no longer count as models that agree: the same hb fit
  listed twice graded B on every channel of business F, and now grades C.
  One engine alone still grades C at best, as before. No committed sample
  changes grade.
- **The default sample, business F, has a third model: Google Meridian,**
  fitted on the same weekly data. It is "Usable with caution" (12 of 4,000
  draws diverged). It puts search's return above the other two models'
  ranges, so search is now graded C in every model, with a geo test as its
  next step and a 5% buying limit (it was B and 15%). TV, online video and
  social stay B; their first step is now a longer Meridian fit. The data is
  simulated: Meridian's ranges for search and TV sit above the true
  returns ([business F](docs/datasets/business_f.md#meridian-2026-12-23)).
- **Clearer descriptions for four tools:** `list_channels`, `get_channel_contribution`, `get_experiment` and `recommend_next_measurement` say what they return, when to use them rather than a neighbouring tool, and their main fields; `list_channels`' output schema describes its list of names instead of a bare "result" (the answers are unchanged). [The response pages](docs/tool_responses.md) now also show a test with a result, and correct four meanings: a contribution's outcome leaves synergy out, a test's spend is weekly, and the ranking's disagreement and uncertainty are a gap between models and a standard deviation.
- **Meridian 2.3 is supported:** the `meridian` extra now allows
  `google-meridian` below 2.4 (it was capped below 2.3). One saved fit of
  business F, exported with 2.2.2 and with 2.3.0, gives the same figures
  and the same health checks. A new install gets 2.3; the committed
  Meridian fits stay as they are.
- **The hosted demo's image** installs 0.12.2 and builds business F's
  three-model report.
- **Tests don't depend on the order they run in:** the server's cached models are emptied around every test, `scripts/` is on the path for all of them, and a test that starts the server has time limits and shows the server's own error text when it fails. No product code changed.
- **Plans and notes:** [DECISIONS.md](docs/DECISIONS.md#planned-2026-12-25) lists what is planned and in which release; business F's geo test moves to 0.13. The 0.12.1 plan (removed after 0.12.3)'s next lists gain, for 0.12.2, a prior predictive check for hb and PyMC-Marketing (a note only), keyed fingerprints per week, `graded_at` in grades.json and yearly seasonality terms for Meridian; and for 0.13, rolling holdouts labelled by how much spend changed, recovery on the user's own data, "what changed since the last fit" and reports in French. [The 0.12.1 release notes](docs/release/v0.12.1.md) are now the ones published with 0.12.1.post1.

### Fixed

- **The report no longer reads a percentage as a share.** Business D's
  slide 6 showed distribution as "On-shelf availability, from 7806% to
  8193%"; it now reads "Distribution, from 78% to 82%". A run file says
  which of the two a measure is: `"distribution": {"column":
  "distribution_acv", "unit": "percent"}`, or `"unit": "share"` for a column
  from 0 to 1. `distribution` is a new measure beside `availability`, in
  English and French. **A share above 1 stops the report, and so does a
  percent that never goes above 1** (it looks like a share), with what to
  write instead. A plain column name still works and is read as a share.
- **An English report uses the run's currency symbol** ("€1", "about
  €2.40"), as the French one does. It wrote "$1" for every currency.
  Reports in US, Canadian, Australian or other dollars don't change, and an
  amount under one unit reads "about £0.43" in a currency English doesn't
  count in cents.
- **A noisy test no longer confirms a channel (grade A).** A test counted
  as "Confirmed" when it didn't contradict the model, and a test too noisy
  to contradict anything always passed. The measured lift's own 90% range
  must now exclude zero, on the side the model predicts; otherwise the
  answer is "a test too imprecise to confirm the model" and the grade stays
  at most B, as with no test. When the model itself predicts no clear
  effect for the test, the answer says that, at B too. **A channel graded A
  on a noisy test drops to B.** No grade in this repository changes.
- **A test is read with its whole error, to confirm (A) and to contradict
  (D).** Both used the method's standard error alone. They now add the
  spread between places and weeks, as calibration does, and never use a
  range narrower than the one on the test's own record. **Some channels at
  D on a small or noisy test move to B.**
- **A test with a fault can't confirm or contradict a model.** A test that
  measured another outcome than the model explains, is in another currency,
  whose two methods disagree, or whose analysis failed its own checks could
  give A or D. The channel now reads "a test that can't count", with the
  reason, **at C** (such a test gives C, not the B of a channel with no
  test). It never lowers a channel that another valid test confirms. A test
  that calibration refused because it disagrees with the model still gives
  D.
- **Tests in several regions, and tests analysed with
  `analyze_experiment`, can now reach grade A.** The readout check read only
  one-region tests with a percentage lift on the record, so the designs
  `design_experiment` proposes could never be validated. It now reads every
  treated region against the test's own controls, and works out the
  percentage from the total lift. Such a test that contradicts the model
  now gives D too, **and one whose readout is flagged now holds its channel
  at C, where it was ignored (B) before**, as a one-region test already
  did. The check flags sound tests often: on business F, 31% to 41% of
  6-region windows with no test running, and 59% to 65% of one-region ones,
  on records as `analyze_experiment` writes them. Controls the data don't
  have are reported, never replaced by other regions. A cool-down recorded
  only as `cooldown_weeks`, or by a later `end_date`, now counts in the
  measured weeks.
- **The report never shows a test that can't count as proof.** The
  experiments slide and the key findings leave it out, and the count of
  tests used says how many can't count. A lift is shown in the test's own
  currency, and a count with none.
- **Meridian models with a `revenue_per_kpi` column are no longer
  calibrated on registered tests.** Such a model counts one thing (orders)
  and gives its ROI in revenue. A test measured in orders was read as
  revenue, so its ROI prior was too low by the revenue of one order: at 80
  per order, 0.025 instead of 2.0. Both routes did this: the test's lift
  over its spend, and the converted prior (new in 0.10.0).
  - **Affected:** every release from 0.9.0 to 0.12.1.post1, only for
    Meridian fits with this column that were calibrated on a registered
    test measured in orders (or another count). Up to 0.11.3 a test
    measured in revenue was read correctly; from 0.12.0 it was refused.
  - **What to do:** if you calibrated such a model, refit it without
    calibration (`"experiments": false`, and no `calibration_method`).
    Don't rely on the test's label: before 0.12 the tools recorded
    "revenue" whatever the data held. Exporting the old fit again doesn't
    correct it.
  - **Now:** a config that asks for calibration stops and says why; any
    other is fitted without it, with a note for each test left out. Fits
    and exports without calibration work as before. Calibrating these
    models on tests measured in revenue is planned for a later release
    ([issue 104](https://github.com/dataloton/rapid-mmm/issues/104)).
- **With one engine, the advice is a second engine, not a test.** When only
  one engine stands behind a grade (one model, or several fits of one), a
  test can't raise it, but the step read "Fit a second engine on the same
  data, or run a test" and the report recommended a test. The step is now
  "Fit a second engine on the same data", and the report's summary, next
  test, roadmap and channel pages say the same. When its spend also holds
  the grade, the second engine comes first, and varying spend more, or a
  test, comes after it. No grade changes.
- **The evidence line shows the range that decided.** When only a test's
  own recorded range, wider than its error suggests, stops it contradicting
  the model, the line gives that range and says so. A channel graded A this
  way used to show only the smaller error.
- **The report's experiments register** no longer says a test "raises no
  grade" when it contradicts or confirms another model, and says why a test
  that can't count isn't used, for every model or only for some.
- **`target_accept` in a Meridian fit config works** (`--target-accept` in
  the business F example). Earlier versions ignored it without saying so.
  My first version of it stopped the fit on Meridian's JAX backend with
  "Non-hashable static arguments are not supported"; that is fixed too.
  Checked on a real business F fit (Meridian 2.2.2, at 0.95): no error and
  0 divergences, but R-hat was 1.013. So 0.95 is not a cure for a REVIEW
  fit.
- **Two regressions from this release's own work,** never in a published
  version. A region with no revenue in the weeks a test is sized on, such
  as one that closed or opened recently, stopped the report; it is now left
  out of the test and named. And the budget headline said "test before
  moving" in a report that recommends no test; it now says "evidence
  first".
- **The slide on whether the engines agree on the budget says what they
  agree on:** "The engines agree on which way to move four channels'
  budget", not "agree on four channels", which read as agreement on their
  returns. Channels moved the same way by different amounts are in the
  count.
- **A report on one model says "across one model",** not "across one
  models".
- **The report's decision says which way to move each channel.** "Act on
  TV, paid search, paid social and online video" now reads "Add to paid
  search; cut paid social and online video; hold TV (it pays back on
  average, but its next dollar returns less than breakeven)": add where
  every model's next dollar returns more than profit breakeven, cut where
  every model's average return is below it, and hold the rest, including a
  channel the models put on both sides. "Which channels deserve more
  budget?" uses the same rule.
- **The comparison names each inconclusive channel's own reason**: an ROI
  range wider than the ROI in a named model, or the overlap it measured,
  instead of "overlap by less than half, or one is wider than its ROI".
- **Robyn's holdout message says which weeks chose the model.** It said
  Robyn chose models on the first half of the holdout only. Robyn 3.12.1's
  `error_score`, which picks the final model, also uses its error on the
  weeks reported as the test, so none of the held-out weeks is unseen. The
  selection and every number are unchanged. Every screen that prints the
  caveat now has it. Re-export a Robyn model to get the new message; the
  bundled sample A has it already.
- **`rapid-mmm check` reads business C's bundled PyMC-Marketing, Robyn and
  Meridian configs from an installed package**: they name their data from
  their own folder (`../weekly.csv`), as the diagnosis config does.
- **Smaller wording fixes:** the data check counts in the singular and
  plural ("1 finding", "4 findings"), never "finding(s)"; its readiness
  finding no longer names another sample business; `rapid-mmm sample`'s
  help no longer says "four engines"; and its
  progress line says grading takes under a minute, not "about 15 seconds"
  (17 to 19 seconds on my laptop).
- **An export's `.before` copies never ship.** The wheel listed five sample
  folders whole, which copies every file in them, so a `<name>.before` copy
  an export left beside a file it couldn't replace would have been
  packaged. `*.before` is git-ignored and excluded from the wheel and the
  sdist, and the samples are listed file by file.
- **A re-export no longer keeps another fit's `prior_check.json`.** An
  export that writes none (a PyMC-Marketing re-export without `--config`, a
  model the check doesn't cover, Meridian or Robyn) left the old file in
  the folder, and grading read its media share as the new model's. That
  could cap a model's grades at D, or clear it, on another fit's priors.
  The check now reads "not assessed" for such an export; for
  PyMC-Marketing, export again with `--config` to get it. Such a
  re-export keeps the file only when the fit itself wrote it, from this
  version on, and otherwise says it removed it.
- **A re-export that fails no longer costs the model its calibration
  record.** With a mistyped `--interactions` path (Robyn, Meridian,
  PyMC-Marketing), a config whose data file wasn't found (PyMC-Marketing)
  or a table open in Excel (all three; hb keeps the record with its saved
  model), the command failed after overwriting `model_info.json`. Running
  it again then dropped the calibration record and the spend range as
  another fit's, so a calibrated model could be graded as uncalibrated.
  A re-export now reads its interactions and data files before it
  overwrites anything, and one that fails or is stopped puts the old
  export's files back. If another program won't let go of a file, the
  message names it, its old contents are kept beside it as
  `<name>.before`, and the next export puts them back first. An
  interactions file with a missing column, or a lift that isn't a plain
  number, is refused with the reason. An export
  that already lost its record doesn't get it back: restore the folder
  from a backup or git, or fit again.
- **A refit whose export fails can't pass for the old fit** (hb, Robyn).
  The old fit's record stayed in the model folder until the new fit's
  export finished, so a re-export after a failure could give the new model
  the old fit's calibration. The fit now removes it before it replaces the
  model; a Robyn run that fails before R writes a result puts it back.
- **`rapid-mmm connect` and `rapid-mmm init` run by a script with no input on Windows** say which flags to give (`--yes`, `--print-only` or `--config` for connect; the column roles for init), instead of reporting a bug in rapid-mmm.
- **A Meridian fit with train-only KPI scaling says so:** the exporter reads the fit's `train_only_scaling.json`, checks it against the model, and says that no held-out revenue is in the KPI scaling and that Meridian's total-KPI prior inputs still use every week (`kpi_scaling_train_only: true`; `holdout_clean` stays false). Comparisons and grades put "Not a clean holdout." before it. Without the file, the label is unchanged.
- **The business F Meridian notebook runs on a Colab CPU runtime:** its GPU check prints "No GPU" instead of stopping when `nvidia-smi` is missing, and the fits no longer inherit Colab's inline plotting backend, which their environments don't have. New `TARGET_ACCEPT` and `TUNE` settings (defaults unchanged) reach every fit, and a Meridian fit config's `sampling` takes `target_accept`.
- **The client report's wording on business F:** "both models" for two ("all N models" from three), one value for a span across models whose ends round alike ("16%", not "16%–16%"; a model's 90% interval still shows both ends), an executive decision that names the channels it holds and drops "test the rest" when none are left, a roadmap aim of "confirm TV's return" where the test raises no grade (never "B → B" or "– → B"), and returns per $1 rounded to one decimal, so they match the range beside them: the headline's "about $2.40" beside 2.41–2.43 (a range is rounded inward: business C reads "about $0.70–4.30" beside 0.61–4.36), and the diminishing-returns slide's "the next dollar of paid search still returns about $2.60" beside 2.52–2.67 (it said "about $3").

### Added

- **[Requirements](docs/requirements.md): what Rapid MMM needs,** engine by
  engine and system by system: processor, memory, disk, fit times, Python,
  R, and what works offline. Measured where it could be, and marked
  "untested" where it wasn't. The README has the short version.
- **`rapid-mmm doctor` ends with the engines in short:** "Ready: …", "Not
  installed: …" with the reason and the fix for each, and a warning when
  fewer than two are ready. An engine that `rapid-mmm setup` put in its own
  environment in the current folder counts.
- **"One model: agreement not checked"** at the foot of every report and
  PowerPoint slide, at the top of the dashboard and beside its grades, and
  in `grades_summary.md`, when the grades rest on one engine. In English
  and French (the French is a draft that needs a native speaker).
- **`rapid-mmm connect antigravity`** adds the server to the config that
  Antigravity's app, IDE and `agy` command share (`--project`:
  `.agents/mcp_config.json` in this folder), and `rapid-mmm doctor` says
  whether it is connected. For every app, connect now says when the entry
  it updates is switched off (`"disabled": true`). Checked against
  Antigravity's docs, not yet run in the app.
- **A Robyn export's health notes list values near an end of their search
  range** (within 10% of the range's width), where the range may be setting
  the value. They change no check or grade.
- **A Robyn fit of business F** (`data/business_f/robyn_fit`, config
  `configs/robyn_f.json`), with [its results](docs/datasets/business_f.md#robyns-results-2026-12-23).
  It isn't in the default sample.
- **The client report and the dashboard in French.** `--lang fr` on
  `rapid-mmm report` and `rapid-mmm dashboard`, or `"language": "fr"` in
  the run file, or `rapid-mmm init --lang fr` once for everything built
  from that folder. The report's HTML, PDF and PowerPoint are all in the
  language. The dashboard has a language menu in its header
  (`?lang=fr`). Numbers, currency and dates follow the language; no figure,
  grade or chart value changes with it. The French is a machine draft that
  no native speaker has reviewed: every slide's and page's footer says so,
  and [the checklist](docs/translations/fr.md) is there for a reviewer.
  Command-line messages, the MCP tools' answers and the engines' own
  messages stay in English. Nine more languages are planned
  ([design](docs/design/report_languages.md)). The English report doesn't
  change.
- **The client report as PowerPoint.** `rapid-mmm report` (and
  `rapid-mmm-report`) writes `report.pptx` beside the HTML and PDF:
  `--formats` takes `html,pdf,pptx`, and all three are the default. The
  deck is drawn from the same laid-out slides, so it has the same slides,
  titles, numbers, grade colours and footers ("Demonstration on synthetic
  data" included). Its text stays editable, in the layout's own lines, and
  its headlines are the slides' titles. Charts are native PowerPoint
  charts where PowerPoint has the kind (columns, stacked columns, bars,
  lines, and scatters with log axes); range rows and heatmaps stay shapes.
  The fonts are named, not embedded: install Inter for the deck to look
  like the PDF. `python-pptx` joins the `report` extra.
- **`rapid-mmm schedule`** sets up, lists and removes a recurring refresh:
  monthly by default, or weekly, quarterly or on a cron expression, with
  Task Scheduler on Windows and cron on macOS and Linux. A refresh fits
  the models again when the data file has changed, then rebuilds the
  report and the dashboard. It shows the exact task or crontab lines and
  asks first (`--yes`, `--print-only`). Every run leaves a log and a short
  summary, and one that fails leaves the models, grades, report and
  dashboard as they were
  ([commands.md](docs/commands.md#schedule)). Checked with a real Windows
  Task Scheduler run: it refitted once, then skipped the refit when the
  data hadn't changed. Not yet run under cron on macOS or Linux.
- **`rapid-mmm setup <engine>`** installs Meridian, PyMC-Marketing, Robyn's
  Python side or hb in its own environment (`.venv-<engine>` in the current
  folder, or `--env PATH`) and checks that it imports. It shows the
  commands and asks first (`--yes`, `--print-only`), never changes the
  rapid-mmm you run it from, and ends with the full path of the engine's
  fit command. R and its Robyn package are checked, not installed
  ([commands.md](docs/commands.md#setup)).
- **A trial block in `prior_check.json`:** hb and PyMC-Marketing exports
  that write the file also record 1,000 sales histories simulated from the
  priors against the observed one, under `prior_predictive_trial`. Nothing
  shows or reads it: its acceptance test failed
  ([DECISIONS.md](docs/DECISIONS.md)). It makes these exports take longer
  (15 to 40 seconds more on the laptop I tried).
- **`seasonal_controls` in a Meridian fit config** adds that many yearly
  Fourier pairs as controls, held-out weeks included (default 0: nothing
  changes). The business F notebook has it as `SEASONAL_CONTROLS`; hb and
  PyMC-Marketing use 2 pairs there
  ([README](examples/meridian_business_f/README.md#yearly-seasonality-settings-cell)).
- **Every fit writes `data_profile.json`:** a keyed fingerprint per week
  and channel for spend, per week for the outcome, and one for all other
  columns, so a later version can say which weeks changed. It holds no
  figure. The key is a secret made by the first fit and kept in
  rapid-mmm's user folder, never in an export. Nothing reads the profile
  yet ([engines.md](docs/engines.md#the-data-profile-and-its-secret)).
- **Grades say when they were made:** `grades.json` and `grade_models`'
  answer have `graded_at` (UTC), and the summary shows it. No grade
  depends on it, and older files get no date.

### Known issues

- **The French report and dashboard are machine drafts.** No native speaker
  has reviewed them, and every page's footer says so.
- **English reports still say "dollar" in words** ("the next dollar")
  whatever the currency
  ([issue 98](https://github.com/dataloton/rapid-mmm/issues/98)), and an
  amount that rounds up to the next unit is written in full: 999,500 reads
  "999500", not "1.00M"
  ([issue 87](https://github.com/dataloton/rapid-mmm/issues/87)).
- **On the report's slides,** region cards overlap from about 12 regions up
  ([issue 85](https://github.com/dataloton/rapid-mmm/issues/85)), and
  business F's slide 10 has a "So what" heading with nothing under it
  ([issue 84](https://github.com/dataloton/rapid-mmm/issues/84)).
- **A region with only a few weeks of revenue** inflates a test's false
  alarms, and the slide doesn't name it
  ([issue 102](https://github.com/dataloton/rapid-mmm/issues/102)).
- **Robyn's final model is picked using its test weeks**
  ([issue 88](https://github.com/dataloton/rapid-mmm/issues/88)).
- **Not yet run for real:** `rapid-mmm schedule` under cron on macOS or
  Linux, and `rapid-mmm connect antigravity` in the app.
- The rest are in the
  [issue list](https://github.com/dataloton/rapid-mmm/issues?q=is%3Aissue%20state%3Aopen%20label%3Abug).

## [0.12.1.post1] - 2026-12-22

### Fixed

- 0.12.1 couldn't be uploaded: TestPyPI's firewall refused the full
  README as the package description; the package now has its own short
  description. TestPyPI answered with a bare 406. Every part of the README
  uploaded on its own, so the firewall scores the description as a whole,
  and no single line can be removed to get under it. The PyPI page is now
  [docs/pypi_description.md](docs/pypi_description.md) (about 60 lines:
  what Rapid MMM is, the quick start, what's new in 0.12.1, and links to
  the README and docs on GitHub, pinned to the release's tag). It ends
  with the `mcp-name` line the MCP Registry checks. The README on GitHub
  is unchanged. The sdist now includes the description file, which the
  wheel's metadata is built from. Nothing else changed: the code is
  0.12.1's.

## [0.12.1] - 2026-12-22

### Added

- **`rapid-mmm doctor` explains two install failures:** a PyMC-Marketing that won't import with "cannot import name 'compute_ecdf'" is put down to ArviZ 1.4, with the reinstall that brings `arviz<1.4` (an import that takes over 120 seconds is reported as not checked, with the import to run by hand); on Windows it shows the upgrade command and says that "Access is denied" or "being used by another process" means the AI app's rapid-mmm server is holding the files: quit the app, wait 5 seconds, then, for a uv tool, run `uv tool upgrade --reinstall rapid-mmm`, since a plain retry can report success while the install stays broken. The MCP SDK floor is now `mcp>=2.4`, and the tests workflow can be started by hand (`workflow_dispatch`).

- **A/A-style placebo checks.**
  - **Before a geo test:** `design_experiment` proposes running every group unchanged for 2 weeks, or 4 (recommended) when the design has a weak point. The aim is to catch tracking, region set-up or data-feed problems before spend changes. The planned test starts after those weeks. `analyze_experiment(aa="read")` checks them against past weeks at the same length and stores `aa_check` (passed, failed or skipped) on the test's record. Nothing calibrates or grades on it.
  - **An early read says it is one:** a test read over fewer weeks than designed starts with the weeks read, the weeks designed, the design's assurance and the read's own interval.
  - **For the model:** a channel that does nothing is added to businesses E and F, and the models are refitted to see what they give it (`scripts/aa_model_check.py`, [aa_checks.md](docs/design/aa_checks.md)).

- **Grades answer four questions.** Did the model pass its checks? Can
  the data separate this channel? Do the models agree? Has a test
  confirmed it? Each answer is a word with its reason beside it ("Mixed:
  ranges overlap 42%"), plus what was found, the evidence (with the run's
  own numbers) and the fix. A channel whose tests were all set aside
  before calibration reads "Set aside" instead of "None", as business E's
  online video, search and social do. The weakest answer is the grade: A
  Confident, B Likely, C Unclear, D Unreliable. No grade changes: on
  businesses C, D, E and F every grade equals the one before, and a test
  holds them there.
  grades.json, grades_summary.md and the grade tool carry the answers. Each
  headline also carries a buying action and limit: by default up to 30%,
  15%, 5% or 0% of the channel's current spend per quarter for A to D,
  configurable in `buying_limits.json` beside `models.json`. grading.json
  can leave an engine out of one channel's grade (`exclude`), with a
  written reason. The original grade stays in view, and the result can't
  rise above B. See
  [docs/design/grades_framework.md](docs/design/grades_framework.md).
  - **In the report:** each graded deep dive is followed by a page with
    the four answers in plain words: the answer, what we found, and what
    would settle it. Then come the grade, the buying line ("Move spend at
    most 5% per quarter (default) until the next step is done.") and the
    next steps ("Start with:", "Also needed:"). An answer above the
    grade's letter reads "Nothing needed." The report says "No test yet"
    where grades.json says "None". Every grade carries one standing line:
    "A grade measures the evidence behind a number, not the chance that
    it's right." Business E's report goes from 54 to 64 slides. A reason
    with no client wording stops the report, and a test parses every
    reason grading can give.
  - **On the dashboard:** a new Evidence grades tab shows each channel's
    four answers in grades.json's wording, with the page's names for
    models and channels, the evidence one click away, and the report's
    buying line and next steps. On a phone each answer stacks into a card.
  - **One set of grade words everywhere in the report.** The older words
    (decision-grade, usable, directional) are gone from every slide.
    Sentences name a channel's own grade and letter ("but it is graded
    Unreliable (D)"); before, "not decision-grade" covered every grade
    below A. Grade C's claims say "probably", since "Likely" is B's word. A
    test fails when a slide gives a channel a grade word other than its
    own.
  - Wording in [docs/design/grades_wording.md](docs/design/grades_wording.md).
    No grade changes.

- **Prior sensitivity, as a note.** `scripts/prior_sensitivity.py` refits
  an hb or PyMC-Marketing fit three times, each time loosening one prior:
  the ROI prior's spread doubled, the carryover prior's concentration cut
  to 4, or the saturation prior's spread doubled. The data and seed are
  unchanged. It writes `prior_sensitivity.json` beside the export, and the
  grades list, per channel, whether the return moved by more than 25% of
  its 90% range. A refit at REVIEW is rerun once with more tuning, and one
  that still doesn't pass is "not assessed". On business F, two of hb's
  three refits stayed at REVIEW. No judged refit moved any channel by more
  than 7% of its range, so online video, the one channel the check had to
  flag, wasn't flagged. The check therefore failed its acceptance test,
  fixed in advance, and as decided then it caps nothing in 0.12.1. No
  grade changes. hb and PyMC-Marketing configs can now set
  `model_spec.roi_prior_sigma`, hb's `half_saturation_sdlog` and
  PyMC-Marketing's `lam_prior`. Configs that don't set them fit exactly as
  before. A refit the model wouldn't read is refused, because it would be
  the original fit again: a wider ROI prior without the ROI-scaled effect
  prior, or a carryover prior already that wide. See
  [docs/design/prior_sensitivity_threshold.md](docs/design/prior_sensitivity_threshold.md).

- **Every tool's answer is documented, field by field.**
  [docs/tool_responses.md](docs/tool_responses.md) gives each of the 20
  tools' fields with their type, whether they are always present, and
  what they mean, and [docs/schemas/](docs/schemas/) has a JSON Schema
  per tool. An app built on the server read five field names wrong and
  drew 0 when a field was missing; it can now read the documented names
  and treat a missing field as missing. `scripts/tool_responses.py`
  generates both from real answers on business F, and a test validates
  every answer against its schema and fails when the committed files are
  out of date. Names that differ between tools for the same thing are
  listed on the page and kept as they are.

- **The "priors imply an absurd media share" check runs.** The hb and
  PyMC-Marketing exporters write `prior_check.json` beside the export:
  the fit gate's prior predictive calculation, on the data and the
  priors only, with no refit. Grading reads it, so the check is run
  instead of listed as not assessed; when media's prior share of the
  outcome has a 90% range outside 1% to 30%, every channel of that model
  is capped at D. Models the check doesn't cover (hb other than
  half-saturation logistic, PyMC-Marketing other than geo-pooled
  geometric/logistic, or a PyMC-Marketing export without `--config`)
  write none and say why. Meridian writes none: its prior draws need a
  Meridian run. Business F's two exports were re-exported from their
  saved models: media's prior share is 4% to 25% for both, the check
  passes, and no grade changes.

- **Experimental: a Colab notebook for Meridian on business F**
  ([examples/meridian_business_f/](examples/meridian_business_f/README.md)),
  on the same holdout as hb and PyMC-Marketing. It hasn't been run end to
  end yet; results and fixes follow in 0.12.2.

### Changed

- **Grade follow-ups:** a set-aside test reads as two facts ("Set aside: test X wasn't used to adjust the models. Its result's 90% range includes zero"); `next_step` and `raise_grade` come from one list of the weakest answers' fixes, so they always agree (`raise_grade.also_needed` replaces `unmapped`, and the report's plan moves with it on businesses D and E, with no grade letter changing: a channel whose test on record can't count gets "a new" test, and "an online video test" takes its article from the name); and grades record each model's `fit_identity`, so the optimiser refuses grades for a refit on the same data with other priors or another seed, and falls back to the data fingerprint where a fit records none.

- **The optimiser's default limit follows each channel's grade.** With no
  `max_change_pct`, each channel stays within its grade's buying limit of
  its share of the budget: A 30%, B 15%, C 5%, D 0% by default, or the
  values in `buying_limits.json` beside `models.json`. The grades are the
  headline grades `grade_models` last wrote by default for the models,
  else the models folder's own `grades.json`. Meridian's share rule and
  the floor are unchanged. A channel the grades don't list, or every
  channel when there is no grades file, keeps ±30%, and the answer says
  so; a channel listed without a grade (no model passes health) gets D's
  limit. Grades for other models, or fitted on other data, are ignored:
  every channel keeps ±30%, and the note says the grades on file are for
  other models. `grade_models` now records each graded model's data
  fingerprint in `grades.json`, which this check compares; grades written
  before 0.12.1 have none and can't be confirmed, so they get 30% too until
  the models are graded again. The committed grades of businesses C, D, E
  and F gain the fingerprints; no grade changes. `max_change_pct` still sets one limit for every channel. On business
  F, where every channel is graded B, both models now move olv and social
  down 15%, search up 15% (all three held at the limit) and tv up 5.2%,
  where ±30% moved them 30% and tv 10.4%; hb's expected gain is 2.61m
  instead of 4.60m, PyMC-Marketing's 2.50m instead of 4.36m. `limit_note` gives the limit per grade and names each
  held channel with its limit and grade, and `optimizer.max_change.by_channel`
  gives each channel's grade and limit; `share` is null when the channels'
  limits differ. `compare_models` does the same, and the dashboard's
  Optimiser tab gains a "By grade" choice and opens on it when the page has
  grades. Each plan card now shows its limit note.

- **The optimiser keeps each channel within ±30% of its share of the
  requested budget unless told otherwise.** With no limit,
  `optimize_budget` on business F cut social by 96% (hb) and 58%
  (PyMC-Marketing): too drastic for a default answer. The default follows
  Google Meridian's fixed-budget optimisation: each channel's bounds are
  (1 ± 0.3) × the requested budget × its share of today's spend. At
  today's budget that is ±30% of current spend; a bigger or smaller
  budget is always reachable, and the limit sets how far the mix shifts.
  `max_change_pct` changes it, and `"none"` removes it; an explicit limit
  is now measured the same way, against the requested budget. Every
  answer says the limit in plain words (`limit_note`) and names the
  channels held at it, where the model would go further. When an explicit
  limit with `min_spend`, `max_spend` or the curves' ends can't reach the
  budget, the answer is the closest plan, with `budget_reachable` false
  and a warning. `compare_models` and the dashboard's Optimiser tab use
  the same default; the tab now opens on ±30%.

### Fixed

- **The HTML report's slides were cut off on a phone.** Each slide now scales to the screen's width with its layout unchanged, and under 600 px a line above the slides says to turn the phone sideways or pinch to zoom (never in print). A table row with a grade badge is now tall enough for its text, which spilled below the last row on business E's TV grade page.
- **Carried the 0.12.0.post1 pins to main:** `arviz<1.4` and
  `arviz-stats<1.4` in the `pymc` and `hb` extras, `google-meridian<2.3`
  in the `meridian` extra.
- **The ARIMA benchmark refused a CSV saved as "CSV UTF-8".** Excel's
  byte-order mark stuck to the first column's name, so a date column
  there was reported missing. It now reads the file as utf-8-sig, as the
  other readers do.
- **A national calibration level from too few weeks was silent.** A
  national PyMC-Marketing fit sets each lift row at the channel's average
  over its last 13 on-air weeks before the test. The walk back already
  stopped at the start of the data, but when that left fewer than 13
  weeks it averaged them without a word. The calibration record now says
  how many on-air weeks the level is from.
- **`grade_models` named the bundled sample's grade files as `../../..`
  chains.** Its grades go to rapid-mmm's user data folder, outside the
  sample's folder, and the answer gave their paths relative to the
  installed package. Files written outside the folder given are now named
  in full; inside it, the paths stay relative.
- **A sample-data test failed when run on its own.** It imported business
  C's generator from `scripts/`, which only another test had put on the
  path; it now puts it there itself.
- **`grade_models` crashed on a planned test.** A test registered with
  `design_experiment(register_as=…)` has no lift until it is analysed,
  and grading stopped with a `KeyError` whenever it read the registry that
  test was in: your own models with their diagnosis config in
  `<models>/diagnosis/`, or `MMM_EXPERIMENTS` set. Planned tests are now
  left out of the grades and named in the answer's `not_graded_yet` and
  the summary, for example "1 planned test not graded yet: no results
  (planned-tv)."
- **On the bundled sample, analysed tests never counted in the grades.**
  `design_experiment` and `analyze_experiment` save to the registry in
  rapid-mmm's user folder, while grading read `experiments/` inside the
  installed package. Grading now finds the registry the same way the
  experiment tools do (`registry.registry_dir`), with `MMM_EXPERIMENTS`
  still overriding it. An `MMM_EXPERIMENTS` that isn't a folder yet now
  reads as no registry, where grading used to fall back to
  `<models>/experiments`, a folder the experiment tools weren't using.
  Records an earlier version left inside the package are moved to the
  user folder first, as the experiment tools already did, and then
  graded.

### Docs

- The 0.12.0 entry carries the corrections made to the published release
  notes: business C is the messy-data example (loaded through
  `BUSINESS_C_DIR`), and the figures from business C are labelled as its.
- README troubleshooting: what to do when an upgrade says Access is
  denied.
- DECISIONS: which checks that can't be done cap a grade, and which are
  notes.
- Two promises in [validation.md](docs/validation.md) move from 0.12 to
  0.13: the check for search that follows unmeasured demand, and
  PyMC-Marketing's reparameterized curve (a dated DECISIONS entry). A new
  adoption checklist (removed after 0.12.3) lists the GitHub topic,
  awesome-list entries and MCP registries to submit to by hand, each
  checked against its page on 2026-12-21. For the official MCP Registry,
  the README carries the `mcp-name` line and a `server.json` at the root
  starts the server as `rapid-mmm server`; `tests/test_version.py` holds
  its versions to the package's.

### Corrected

- **Why business F's online video is low.** 0.12.0 said both models use
  the same short-carryover prior. They don't miss because of it: their
  fitted carryover (0.29) is close to the true 0.35, and centring the
  carryover or the ROI prior on the truth closes under a tenth of the
  11–15% gap. The likeliest cause is how each model fits the curve's
  shape, possibly differently in each. See
  [business_f.md](docs/datasets/business_f.md#why-online-video-is-low-corrected-2026-12-21).
- The default sample's note (`list_models`, `compare_models`, `get_model_health`) now gives the corrected reason too.

## [0.12.0.post1] - 2026-12-21

### Fixed

- Pinned ArviZ below 1.4, whose release broke PyMC-Marketing's import
  (`ImportError: compute_ecdf from arviz_stats.ecdf_utils`): the `pymc`
  and `hb` extras (and `standard`, through `hb`) now ask for
  `arviz<1.4` and `arviz-stats<1.4`.
- Capped the `meridian` extra at `google-meridian<2.3`: the exporter is
  tested on 2.2.2, and 2.3.0 changes the model review results that
  `meridian_export.py` reads. The cap is lifted once 2.3 is tested.
  Nothing else changed.

## [0.12.0] - 2026-12-20

### Correction

- **The 0.11 sample's three models were generated, not fitted.** They
  were made to illustrate one story, not fitted on data, and 0.11's
  comparison output didn't say so. 0.12 says it, and switches the default
  sample to business F, whose two models (hb and PyMC-Marketing) were
  fitted on the same data, checked by fingerprint, and both pass health.
  Business C, with four engines that disagree, stays packaged as the
  messy-data example.

### Added

- **Sample business F.** Twelve regions, 156 weeks, four channels, planned
  so the data can tell them apart (`scripts/generate_business_f.py`, seed
  20261215). Every data check passes. hb and PyMC-Marketing, fitted with a
  12-week holdout, both pass health and the predictive check, and every
  channel grades B (no experiment backing; social's ranges overlap by
  less than half). Against the truth, TV, search and social are inside
  both models' 90% ranges; online video comes in 11% (hb) and 15%
  (PyMC-Marketing) low, the truth just above both ranges, because both
  use the same short-carryover prior. The grades can't detect a bias
  every engine shares; a geo test on online video would catch it. See
  `docs/datasets/business_f.md`.
- **The holdout's 90% predictive interval, and the predictive check that
  reads it.** The hb, PyMC-Marketing and Meridian exporters write each
  held-out week's 90% posterior predictive interval (`lower_90`,
  `upper_90`, the model's observation noise included) beside the point
  prediction in `holdout_predictions.csv`. Grading runs the approved
  check on it: k of n weeks covered (`coverage_check`) and holdout WMAPE
  against in-sample (`wmape_check`), from the export or from a
  `backtest` export named in `grading.json`. No graded fit on C, D or E
  was fitted with a holdout, so no grade changes until their backtest
  refits exist. Meridian's interval is untested on a real fit (it needs
  the cloud run).
- **Python 3.12 to 3.15.** `requires-python` is now `>=3.12`, and CI
  tests 3.12, 3.13, 3.14 and 3.15 on Ubuntu and Windows. The server,
  dashboard and report run on all four. Engine extras that can't install
  on a version carry a marker: Meridian below 3.14, and PyMC-Marketing
  and CausalPy below 3.15. On a newer Python such an extra installs
  nothing, and its commands name the versions it needs and give the
  commands for your install route (uv tool, uv environment, or pip on
  Windows, macOS or Linux). `rapid-mmm[standard]` installs every extra
  that can share one environment on the running Python.
- **An AVX2 check before Meridian loads.** Meridian's libraries need a
  CPU with AVX2, and without it their import fails with a message that
  doesn't name the CPU. Rapid MMM now asks the CPU first (Windows, Linux
  and macOS, Rosetta included). Without AVX2, the command or tool stops
  and says what to do instead.
- **A Docker image for the server and report.** A `Dockerfile` installs
  `rapid-mmm[report]` from PyPI on Python 3.12 and runs the server as a
  non-root user. It has no engines.
- **"Also limited by" beside "set by".** A grade names the cap that set
  it ("set by"), and now lists every other cap that applies as "also
  limited by" (`also_limited_by` in grades.json), so nothing true is
  hidden and a looser cap never reads as the grade. The grade tool's
  summary and the dashboard use these two terms.
- **The client report speaks plain language.** A channel deep dive gives
  each reason as one sentence under "What limits this grade" and "Also
  holding it back". Before, it said "Held by:" and listed terms such as
  "identifiability" and "prior knowledge". A test keeps analyst terms
  off the slides.
- **A readable Evidence column on phones.** On screens under 768 px, the
  dashboard's Evidence column keeps at least 35 characters a line while
  the table scrolls sideways. Before, it was a sliver about 107 px wide.
- **One `rapid-mmm` command, and `rapid-mmm doctor`.** `rapid-mmm` on its
  own lists its subcommands and where to start. `rapid-mmm doctor` says
  what is installed, how, and whether the command is on PATH; lists each
  engine and extra as ready, not installed (with the install command for
  your installation) or one this Python or CPU can't run (with the
  reason); and shows where the models, the experiment registry and the
  user folder are. `--report` writes it to one file for an issue. The
  older commands still work. See [docs/commands.md](docs/commands.md).
- **`rapid-mmm start` and `rapid-mmm sample`.** `sample` shows the
  bundled sample's models compared channel by channel, and its
  evidence grades, with nothing fitted and no engine loaded. `start`
  runs `doctor` in brief, then the sample, then says what to do next:
  connect an AI app, or set up your own data. Each next step names a
  `rapid-mmm` subcommand only once that subcommand exists.
- **`rapid-mmm init`.** From one CSV and its column roles (flags, or
  questions in a terminal), it writes a fit config for each of the four
  engines and a `models.json`, all reading the same data by its full
  path. It fits nothing. On regional data with no population column it
  builds Meridian's file with population = 1 through
  `rapid_mmm.derived_data` and writes the derivation note beside it, so
  the same-data check can rebuild the file and show the four fits read
  the same data; `--population` names a real one. A CSV with a
  byte-order mark (Excel's "CSV UTF-8") is accepted: the four configs
  read a copy without the mark, recorded the same way (a new
  `remove_byte_order_mark` step in `rapid_mmm.derived_data`). It never
  replaces a config without `--force`; with it, every file an earlier
  `init` wrote is replaced or removed, and nothing else is.
- **`rapid-mmm connect`.** Registers the server in Claude Desktop,
  Claude Code or Cursor. It shows the app's config path, the entry before
  and after and the servers it keeps, asks, copies the config to a dated
  backup, then changes its one entry; `--print-only` changes nothing. An
  entry under any name that already runs `rapid-mmm-server` (or
  `meridian-mcp`) is updated, never joined by a duplicate. For Claude
  Code it runs the documented `claude mcp add` and doesn't edit
  `~/.claude.json`. `doctor` lists which apps are connected. On Windows
  both find Claude Desktop from the Microsoft Store, which keeps its
  config in `%LOCALAPPDATA%\Claude-Data\claude_<id>`, and `doctor` gives
  the folder of its logs; with more than one Claude Desktop, `connect`
  lists them and asks which.
- **One user folder for the Store version and the terminal.** Windows
  gives a Store app, and the server it starts, a private copy of AppData
  for new files, so that server kept its records (the sample's experiment
  registry, error logs) where no `rapid-mmm` command in a terminal looked.
  For a Store install `connect` now sets `RAPID_MMM_HOME` in the entry to
  `.rapid-mmm` in the home folder, makes the folder and copies the
  terminal's records into it (every copy checked, originals left, never a
  merge). On Windows that folder, once it exists, is the user folder when
  `RAPID_MMM_HOME` isn't set. `doctor` says when a Store app's server
  still keeps its records apart.
- **`rapid-mmm check`, `health`, `report`, `dashboard` and `server`.**
  The data check, the client report, the dashboard and the server under
  the one name, running the same code as `rapid-mmm-diagnose`,
  `rapid-mmm-report`, `rapid-mmm-dashboard` and `rapid-mmm-server`, which
  stay installed. `health` is new on the command line: the verdict and
  warnings of the `get_model_health` tool for every loaded model, or
  every check for one. Each has three-part usage errors and ends with
  what it made and the next step, except `server`, which prints nothing
  on standard output because the app reads it. `check` exits with status
  1 when the data are "not ready" (`rapid-mmm-diagnose` still exits 0),
  and says plainly when a config's data file is gone. `init` now ends by
  naming `rapid-mmm check`.
- **Connection guides** for Claude Desktop, Claude Code, ChatGPT desktop
  and Codex, and Google's Gemini tools, in `docs/guides/`, checked
  against each platform's docs on 2026-12-14 and not yet tested end to
  end. They install `rapid-mmm[diagnose]`, which the evidence grades
  need.
- **A guide for Grok Build** (`docs/guides/grok.md`), xAI's command-line
  tool: `grok mcp add rapid-mmm -- rapid-mmm-server`, your own models
  through `~/.grok/config.toml`, and where it logs. Written from xAI's
  docs as read on 2026-12-14; I haven't run it. Grok in the cloud can't
  reach a server on your computer.
- **"Which AI apps work" in the README:** one table of the apps that can
  start Rapid MMM on your computer, with each guide, and the ones that
  need a hosted version, which doesn't exist yet.
- **`start` and `sample` without the `diagnose` extra** show the
  comparison, then say in three parts that the grades need the extra,
  with the install command for this installation.
- **The server is called `rapid-mmm` in every example** (the README said
  `mmm`). An entry called `mmm` keeps working, and `connect` updates it
  in place.
- **`rapid-mmm doctor` names fit configs whose data file is gone.** For
  each config beside your models it says when the CSV is no longer at the
  path the config names, and how to point the configs at it again.

### Changed

- **The quick start leads with uv.** uv installs a suitable Python, so
  nobody needs to install one first: `uv tool install --python 3.13
  "rapid-mmm[diagnose]"`, then `rapid-mmm doctor`, `start` and `connect
  claude-desktop`. The virtual-environment route stays as the second
  option, and a Troubleshooting section covers Windows' App execution
  aliases, which send `python` to the Microsoft Store.
- **With a holdout, every export covers the same weeks: the whole
  analysis period (2026-12-19).** hb's export left the held-out weeks out
  while PyMC-Marketing's covered every week, so business F's two models
  covered different periods and a budget question like "\$50k from TV to
  search" came back "not comparable". hb now follows the shared rule
  (`export_common.export_weeks`); its held-out weeks are out-of-sample for
  hb. Business F's hb export was re-exported from its saved model: its
  ROIs move by under 1%, its grades stay B, and the scenario now compares
  (both models gain revenue).
- **Two grading rules amended (2026-12-15).** The predictive check's
  WMAPE part now also passes when holdout WMAPE is at most 5%: a ratio
  alone failed excellent forecasts after a very close in-sample fit. The
  models "disagree" (D) only when their 90% ranges don't overlap at all,
  or their medians have opposite signs; ranges overlapping by less than
  half are "inconclusive" (B). Business C's search and social fall from C
  to D (ranges that don't overlap); business E's TV now reads
  "inconclusive" rather than "Meridian apart", its grade unchanged. The
  report and dashboard say "inconclusive" where they said "too wide to
  compare".
- **Numbers written as text are refused, not guessed.** A data file with
  `"1,234.50"`, `£1234` or `12%` in the outcome or a spend column is
  refused by `rapid-mmm init`, the data check (`rapid-mmm check`,
  `diagnose_data`, `grade_models`), the experiment tools and
  `rapid-mmm report`. The message names the column, the first such value
  and its row, and says how to save the file. Before, these paths stopped
  with an internal error, and `init` accepted the file.
- **Tools write only inside the models folder or rapid-mmm's user
  folder.** `grade_models` refuses an output folder anywhere else (an
  `out_dir`, or the default beside a dataset elsewhere), and
  `readiness_questionnaire` saves answers only beside a config inside one
  of the two. Paths are judged after `..` and links are resolved. Before,
  both wrote wherever the arguments pointed, and an AI app chooses those
  arguments. Reading isn't limited, and asking the questionnaire's
  questions works for any config. If you kept fit configs outside the
  models folder, connect the app to their folder:
  `rapid-mmm connect APP --models FOLDER`.
- **`rapid-mmm report --stem` takes a plain file name.** A stem with a
  folder or `..` is refused with the reason (the folder goes in `--out`);
  before, it ended in a misleading "couldn't find" message.
- **`rapid-mmm init` checks the data it was given.** After writing the
  configs it runs the data check and prints the verdict. A file that
  isn't ready (repeated rows, missing weeks, a 12-week history) gets each
  blocking finding listed and exit status 1; the configs are still
  written, since the column roles stay right. Before, `init` accepted
  such a file without a word. Without the `diagnose` extra it says the
  check wasn't run and how to add it. The check compares regions, so on
  national data `init` says it wasn't run, and `rapid-mmm check` on a
  config with no region column says why (it stopped with an internal
  error before).
- **The experiment tools refuse a history with missing weeks.**
  `design_experiment`, `recommend_next_measurement` and
  `analyze_experiment` count weeks by their position in the geo data, so
  the file's dates must be `YYYY-MM-DD` and a week apart. A file with
  weeks missing is refused, with the first gap named. Before, it was read
  as consecutive weeks and the design's assurance was wrong with no
  warning (95% for a test the full history gives 80%).
- **Errors say what happened, why and what to do.** Every message a tool
  or command gives for a problem has those three parts. Tool errors now
  reach the MCP client as errors: before, most arrived as a bare "Error
  executing tool", and a returned `{"error": …}` arrived as a success.
  `docs/design/error_inventory.csv`, generated from the code by
  `scripts/error_inventory.py`, lists every raise site.
- **Rapid MMM never writes inside its installed package.** With the
  bundled samples, the experiment registry and error logs go to a user
  folder (`RAPID_MMM_HOME` to choose another; README, "Where Rapid MMM
  keeps your files"). Records 0.11 kept inside the package are moved on
  first use, only when every copied file's hash matches. Nothing is
  overwritten or merged, and the message says where they went. With your
  own models, the registry stays next to them.
- **A check that can't be done never raises a grade.** A grading
  component that isn't assessed (agreement, convergence, a prior part, a
  data part, the predictive check) now caps the grade where weak measured
  evidence would, at C, and "set by" says "not assessed" and why.
  Before, leaving business D's Meridian fit out of agreement raised its
  social grades from C to B. No grade on businesses D or E changes. The
  committed grade files aren't regenerated.
- **A change in a budget scenario is read one way or refused.** Values
  between 0 and 1 are shares and whole numbers from 2 up are
  percentages. Exactly 1, or a non-whole number above 1, is refused with
  both spellings shown. -1 is a go-dark, and the result says so.
- **Business C's report includes the tuned hb.** Its report run is a new
  dated file, `report_2026-12-13.json`, which `workspace.json` names
  (`report_run`). The earlier run stays as it was. The report now covers
  four models and gains business C's regional slides.
- **The PyPI page links to the release.** Its images and links into the
  repository point at the release tag, not `main`, so the page keeps
  showing the files of the version it describes.

- **Business C is packaged as the messy-data example.** Its Meridian,
  PyMC-Marketing, Robyn and hb fits explain in plain words, in their
  first outputs (`list_models`, `compare_models`, `get_model_health`),
  what the sample is and what "Usable with caution" (REVIEW) means for
  each. hb's fit is a refit with more tuning (tune 3000, `target_accept`
  0.99, same seed), because the earlier settings failed the health
  standard on this data. Its intercept is the least settled part. To
  load it, set `MMM_DATA_DIR` to the folder this prints:
  `python -c "from rapid_mmm.models import BUSINESS_C_DIR; print(BUSINESS_C_DIR)"`.
  Sample A is still packaged too (`SAMPLE_A_DIR`). `grade_models` with no
  arguments grades the default sample and writes to rapid-mmm's user data
  folder. Each packaged sample keeps its experiment registry in its own
  user folder, so their records never mix. Sample A's stays where 0.11
  put it.
- **Same data through a recorded derivation.** Business C's Meridian fit
  read `weekly.csv` plus a constant population column. A dated note
  beside the export records the step, and `compare_models` and
  `grade_models` count the fit as fitted on `weekly.csv` only after
  rebuilding the file and matching both fingerprints. A file that differs
  in any other way is still refused. `grade_models` now refuses models
  fitted on different data, as `compare_models` already did.
- **A preprocessed input is named and left out.** Business D's Meridian
  fit read a preprocessed file (one more region-week left out, anomaly
  indicator and population columns added, awareness dropped).
  `compare_models` and `grade_models` name the changes and leave that fit
  out of same-data agreement. The engine-comparison slide of a report
  says so in its own data note. Business D's committed grades and report
  are not rewritten: a dated note beside them gives what changes.
- **Sample A's comparison says its models are generated.** When no model
  recorded a data fingerprint, `compare_models` says the same data can't
  be confirmed. For sample A it also says the models are generated
  sample models, not fits.

### Fixed

- **The experiments register called unused tests evidence.** A15 and the
  dashboard said "Used as evidence in the grades" for every test not set
  aside, including planned tests and factorials the grades never read.
  A test is now "used" only when the grades gave it a level; the others
  are "not used", with the reason.
- **The register called a test calibration refused evidence, with nothing
  more.** A test that calibration refused, and no model was calibrated on,
  now reads as a check on the models only. Grading marks such a test
  (`calibration_refused` on its record row), and every Meridian refusal
  note now names its test, as the other engines' notes already did.
- **A re-export could keep another fit's data.** Re-exporting a saved
  model into a folder kept the previous export's calibration record, data
  fingerprint and spend range whatever fit it came from, and any curve
  draws, interactions or creative tables it didn't write itself. Optional
  files are now removed before writing, and fields are carried only from
  an export of the same fit: every fit records its config and data hashes
  (`fit_identity`) beside the saved model and in the export. A model
  saved before 0.12 has no such record; its fields are kept when the
  re-export checks that the data are the same (Meridian's `--config`).
  A calibration
  record that isn't carried makes the calibration unknown
  (`calibration_unknown`), never absent: grading treats it as calibrated
  on those tests, and the tools say "calibration unknown". Every fit and
  re-export also adds its folder to the `models.json` above it, never
  removing an entry, so `models.json` no longer needs writing by hand.
- **A blocking data finding could raise a grade.** When the data check
  blocks (repeated or missing weeks, under a year of history, bad values,
  a channel that never spends), its other checks don't run, so nothing
  data-based capped the grades: on business C's weekly data with
  duplicate dates, missing weeks or 12 weeks of history, search's curve
  grade rose from D to C. A blocking finding now caps every grade at D,
  with the findings as the reason ("the data check blocks: ..."), listed
  at the top of `grades_summary.md` and as `data_blocked` in
  `grades.json`. What would raise it is "fix the data and refit the
  models", never a test.
- **The report could describe other data than its models.** It never
  checked its weekly data. Given business C's weekly file with eight
  repeated region-weeks, it said revenue "fell 1%" instead of "was flat"
  and put media spend at 634k instead of 630k, without a word. It also
  set side by side models that `compare_models` refuses to compare. The
  report now stops, saying why, when the weekly data aren't the data the
  models were fitted on, when the models were fitted on different data,
  or when the weekly data fail a blocking data check. When the models
  read a preprocessed version of the weekly file, it says to pass that
  preprocessed file instead.
- **An export with its calibration record as a list stopped the
  dashboard.** Older exports record the registry tests a fit used as a
  list. Loading one, the dashboard's calibration column and register,
  and the run history all read it as a dict and stopped. They now read
  both forms: a list counts as calibrated on its tests, with the
  registry searched.
- **Slides printed what was missing.** With no currency the cover's
  line ended in an empty item and labels read "Spend ()" and "CPM ()". A
  region with no spend showed "nan" for its return, and a readout
  without its method left the footnote "Readout: .". A value that can't
  be computed now reads "n/a", as elsewhere in the deck, and a label
  leaves out the part it doesn't have. A top-10 finding with no grade
  (media as a whole, the regions, the tests) drew an unexplained "•"
  chip. It now reads "–", not graded, with a note saying why, and the
  top 10 draws its footnotes, which it never did.
- **A calibrated export graded alone skipped a check without saying
  so.** Graded without the uncalibrated fit its prior was converted
  from, the check that a prior can't override confounded evidence
  couldn't run. It is now listed in the grade's notes as not assessed,
  and it caps the grade at C under the not-assessed rule ("prior check
  not assessed: ...").
- **Report claims went beyond their ranges.** A model without draws had
  its single estimate used as its 90% range, so a slide could say "pays
  back" on single estimates, and the pooled scenario ranges narrowed
  without saying so. Such a model now counts against a conclusion but
  never supports one, stays out of the pooled ranges, and is named on the
  slide. Robyn's spread across its candidate models is labelled as such
  wherever a slide calls the ranges 90%, and its R-hat reads "not
  applicable". A failed check of a rebuilt input now gets a data note, and
  a test whose range includes zero no longer "confirms the direction".
- **A report without grades showed grades.** A run with no grades file
  gave every channel a C chip, "likely" claims and moves graded C, and
  listed tests as used in grades that didn't exist. Such a report now
  says the channels aren't graded, shows "–" with a note, flags every
  move "test first", and lists tests as "not graded". A grades file that
  grades other models than the run stops the report. Business C's sample
  run now comes with its grades (`report_2026-12-14.json`); the
  2026-12-13 run file is kept as it was.
- **Client slides named files, hashes and analyst terms.** The model
  comparison's data note gave file names and hashes; some footnotes said
  "run", "draws" or "agreement rule". They now use plain wording. Also
  fixed: a deep dive's "Return by region" heading could start inside the
  grade chip, A16's headline read "no of three channels", and slide 13's
  region table shrank when Robyn's note took its own line.
- **Two dashboard sentences said "every" about things they hadn't
  checked.** "Every channel's next unit of spend still returns more than
  it costs" counted a channel with no marginal ROI as one that pays back;
  such channels are now named ("No marginal ROI for ..."), and the
  sentence claims only the channels that have one. "Every model predicts
  the held-out weeks better than a forecast with no media" (or "Both
  models") left out models that couldn't be compared with the benchmark;
  now the models that were compared are named and so are the ones that
  weren't. With none comparable it no longer gives "held out different
  weeks" as the reason, which was only one of four.
- **Robyn couldn't read a CSV saved from Excel as "CSV UTF-8".** The
  byte-order mark at its start became part of the first column's name.
  Robyn's reader and the spend range every export writes now read it,
  as hb already did.
- **Files written on Windows had CRLF line endings.** Exports, registry
  and run records, logs and other text files are now written in UTF-8
  with LF on every system. Older CRLF files aren't rewritten, and they
  still read and verify the same (data fingerprints ignore line endings).
- **Grading crashed on exports without per-chain summaries** (business
  C's older fits). The missing block now counts as "not assessed".
- **The core tests can't skip unnoticed in CI.** With `REQUIRE_CORE=1`,
  a skipped test fails the run unless the skip is for an engine extra
  that isn't installed, an opt-in fit or a git-ignored file.
- **A missing health diagnostic no longer reads as a pass.** A sampler
  check an export can't support (R-hat, divergences, bulk ESS), a missing
  engine status, and Robyn's missing convergence messages or MAPE.LIFT
  are "not assessed" and hold the status at REVIEW. PyMC-Marketing never
  writes "All checks passed." after a part of its health raised. A model
  whose health is unknown is left out of grading pools (its grades are
  capped at D) and of the report, which names it on the health slide.
  The PyMC-Marketing and Meridian exporters now compute bulk ESS (and
  Meridian R-hat, when its own gives none) from the posterior, as hb
  does, so a well-mixed new fit can pass. Exports written before this
  carry no ESS and are held at REVIEW; of the committed ones only the
  synthetic `pymc_sample` changes, from PASS to REVIEW.
- **A design's false positive rate came from one simulation.** With a
  `rope` given and no expected effect (a 2x2 test when no model has a
  synergy term), `design_experiment` ran its placebo simulation once, so
  the rate it printed was 0% or 100%. The null is now simulated on every
  draw whatever the number of effect draws, the alternative's rates are
  left empty when there is no effect to simulate, and a rate from a
  single simulation is refused.
- **The placebo readout's own checks were written and never read.** A
  test with one treated geo is read against placebo assignments, and
  the readout reports whether its intervals exclude zero too often
  where there was no test, and warns under 20 effective placebos.
  Nothing looked at either, so such a readout was registered and
  calibrated on. Now it is returned with the reason in its summary and
  isn't registered; a readout with neither check recorded is treated
  the same way. Business E's four readouts pass both.
- **An empty value in a declared driver let the data read "ready".** A
  driver named for the data check that isn't a control (on-shelf
  availability, say) with an empty value stopped the anomaly check,
  which answered "not applicable"; the verdict ignores that status. It
  is now a warning that says the check couldn't run, with the column
  and the count, and the verdict is "ready with caution".
- **A design showed no anomaly warnings when the anomaly check hadn't
  run.** `design_experiment` with a `diagnosis_config` got an empty list
  of events both when the check found nothing and when it couldn't run
  (empty values in the outcome or a driver). The result now has
  `anomaly_check` (`ran`, and the reason when it didn't), and a warning
  and the summary say that no anomaly was looked for.
  `diagnose.anomaly_events` refuses instead of returning an empty list
  for a check that didn't run.
- **An empty value in one column of a channel was added as zero.** When
  a channel's spend is several columns added together (two TV columns,
  or a creative's column), an empty value in one of them left the sum
  looking complete, and the data check's missing-values rule passed.
  The channel is now empty wherever any of its columns is, the check
  blocks, and it names the column the value is missing from.
- **A test with no structural spread calibrated without saying so.**
  Every calibration is described as `sqrt(se² + tau²)`, but a registered
  test whose estimate has no `structural_sd` (its design had no
  reliability check, or it was registered by hand) was used on its
  method's standard error alone, and nothing said so. It still
  calibrates; the fit's calibration record (`calibration_experiments`
  in `model_info.json`) now carries a note naming the test, for every
  engine and route. Business E's four readouts are such records.
- **Meridian's converted prior ignored a test's structural spread.**
  `calibration_method: "experiment_prediction"` drew the measured lift
  with the method's standard error, never `sqrt(se² + tau²)`, so a
  test with a `structural_sd` gave a narrower prior there than its
  design allows. It now uses the same figure as every other route, and
  the converted record states `se`, `structural_sd` and
  `calibration_se`. A record with no `structural_sd` converts exactly
  as before (business E's committed calibrated export still rebuilds),
  with the note above. A wider lift can also fail the route's own
  gate: the ratio must be positive on 90% of draws.
- **A national PyMC-Marketing model's lift test sat at the treated
  regions' spend.** A registry record holds the treated regions'
  weekly spend; a national model's curve is in national spend. The
  code could take the national figure but no fit ever passed it, so
  the lift row's `x` was the treated regions' total, a lower point on
  the curve than the test was run at, with no note. The fit now reads
  the channel's national weekly spend from its own data (the average
  of its last 13 on-air weeks before the test starts) and puts the row
  there. When that can't be read (an empty value in those weeks, no
  week before the test, or a figure below the record's own treated
  spend) the test is left out and the calibration record says why; a
  config that asks for calibration and has no other usable test stops,
  as it does whenever it finds none. Geo models, hb, Robyn (which doesn't use `x`), the
  ROAS mode and the in-model route are unchanged. This changes the
  numbers of a national PyMC-Marketing fit calibrated from the
  registry; no committed export is one.
- **The converted prior couldn't read a CSV saved as "CSV UTF-8".**
  `converted_prior.region_history` opened the weekly data as plain
  UTF-8, so a file starting with a byte-order mark gave "no column
  'date'" (a `KeyError`) when the date was the first column. It reads
  with `utf-8-sig` now, as the other readers on the fit's path do.
- **An experiments CSV saved as "CSV UTF-8" was refused.**
  `registry.records_from_csv` read the file as plain UTF-8, so one
  starting with a byte-order mark was said to be missing its first
  column. It reads with `utf-8-sig` now.
- **A placebo readout registered before 0.12 still calibrated.** The
  fix above keeps a failing placebo readout out of the registry from
  now on; a record already there kept feeding every engine's next fit.
  Calibration now reads the readout stored in the record's analysis
  and skips the test, with the reason, when its false positive check
  failed, it rests on fewer than 20 effective placebos, or either
  check is missing, whichever method's estimate was registered. A
  config that asks for calibration and is left with no usable test
  stops, as before. A record entered by hand, with no analysis, is
  still a manual decision and is used.
- **A budget question got one model's answer, even when the models
  contradict each other.** `run_budget_scenario` and `optimize_budget`
  now put the budget to every loaded model and say whether they agree
  (`every_model`). On business C, \$50,000 from TV to search gains
  revenue for three models and loses it for Robyn; on business F, both
  models gain.
- **A budget that loses money could read as a sure gain.** When total
  spend changes, the answer now gives what is left after the extra spend
  (`net_change`), with its interval and probability, beside the change in
  revenue. The dashboard's planner shows it too. \$50,000 more on TV
  brought in \$40,442 at "probability 1.0" on business C.
- **The cautious optimiser could spend more than the budget.** With
  `objective="p10"` or `min_prob_gain` and a `total_budget` below today's
  spend, the plan could stay at today's spend and report nothing
  unallocated. It now never exceeds the budget, by rounding either.
- **`min_prob_gain` could pass a plan that loses money.** It was judged
  on the rise in revenue, before the extra spend. It is now judged on what
  is left after it, the figure the answer shows, so plans made with a
  floor and a bigger or smaller budget change, and part of a bigger budget
  can stay unspent to keep the floor. A warning says when a plan is under
  the floor or within 5 points of it. When no plan found reaches the
  floor, the answer is now the plan with the best average gain, and the
  warning says so, with the highest probability any plan found reaches.
- **The default optimiser could return a plan worse than today's split.**
  On a smaller budget, Robyn's plan on business C put everything on one
  channel for less than half of what today's split scaled down makes. It
  now starts from that split when it is better. Spend kept in millions
  was planned in steps of the whole budget; the step is now a share of it.
- **Answers from the bundled sample didn't say so.** Only `list_models`,
  `get_model_health` and `compare_models` did. Every model answer, test
  design and grade from the sample now starts by saying it is about a
  made-up business.
- **`rapid-mmm connect` dropped the models when it updated an entry.**
  Run again without `--models`, it removed `MMM_DATA_DIR`, and the app
  went back to the sample. It now keeps the entry's settings and names
  them. The `claude mcp add` line it prints is quoted, so a folder with a
  space in its name works.
- **Printed install commands failed in PowerShell.** A command that
  starts with a quoted path now starts with `&` on Windows.
- **A test record could leave out a treated region's spend.** The return
  then came out too high (1.0 read 2.0 with half the spend missing). Such
  a record is refused, naming the region, and one registered earlier is
  no longer used for calibration.
- **A test could calibrate a model of something else.** An orders test in
  euros calibrated a revenue model in dollars. Calibration now compares
  the test's outcome, currency and source with the fit config's, leaves
  out a test that differs, and says what it couldn't compare. New optional
  config keys: `currency` and `data_source` (`real` or `simulated`).
  Results registered from the geo data carry its outcome column; they
  always said "revenue".
- **`rapid-mmm init` wrote an orders column as revenue.** Without
  `--kpi-type` it now reads the column's name and prints what it took it
  for.
- **A test was planned on models that can't be relied on.** Test designs
  and the ranking counted every loaded model equally. They now leave out
  one that fails its health check, whose health is unknown or that has no
  draws, while others remain, and name it.
- **A test's design didn't look at other tests.** Placebo weeks that
  overlap a registered test in the same geos are now left out. The
  `rapid-mmm-analyze` command leaves them out too, as the tool did.
- **A large change wasn't checked against the data.** Search at +300% on
  business C means 15,319 a week against a highest week of 4,884, and
  nothing said so. A design now flags it.
- **Factorial and creative-swap designs didn't say carryover is left
  out.** They do now.
- **A synthetic control that failed its sampler still counted as a second
  opinion.** CausalPy's R-hat, divergences, effective sample size and fit
  before the test are now recorded and checked; a result that fails isn't
  registered, and one in the registry isn't used. One stored before 0.12
  has no such figures: it stays in use, and the fit's notes say so.
- **A test design was silent when anomalies weren't checked.** Without
  `diagnosis_config` it now says so.
- **The data check passed over what it couldn't check.** A column the
  config names but the file lacks, media with no spend column, an anomaly
  check on one region, a readout with no other region to compare with and
  an event without dates are now reported, and count in the verdict.
- **A channel the journeys can't see got a return of 0.** Spend with no
  touchpoint in any journey now gets no multi-touch return, with a
  warning that this isn't evidence of zero effect.
- **A no-media benchmark that didn't converge was used without a word.**
  The benchmark now records it, and the comparison with each model says
  so. The forecasts don't change.
- **The dashboard hid tests that calibration refused.** Only tests set
  aside by hand were listed; the channel read "not calibrated". Every
  refused test is now named with its reason, also beside one that was
  used.
- **`get_run_history` answered for names it doesn't hold.** An unknown
  channel read as "no estimate moved". An unknown channel or model is now
  refused, with the names that are recorded.
- **A creative-swap test couldn't be registered.** The record was refused
  because its spend doesn't change. It is now accepted and never used for
  calibration, since it says nothing about the return on spend. It needs a
  JSON record: `experiments.csv` has no columns for the creatives, and now
  says so.
- **The report blamed the spend for grades the spend didn't set.**
  Business C's search and social deep dives said the channel's spend
  "didn't change enough on its own" beside a DATA line saying it "varies
  on its own". Their data part was A: identifiability was C because the
  prior part couldn't be assessed. The grade text now names the part
  that set the level (the spend, or a prior part that is weak or wasn't
  assessed). The DATA line reads the data part, the pairs and whether
  the spend levels can trace a curve, and without grades it claims
  nothing. A16 said "the data doesn't hold the grades back" on business
  C, whose search and TV curves are capped for too few spend levels; its
  heading now counts every data limit, and says when blocked data caps
  every grade.
- **A15 said every test is read with two methods.** Business E's
  records each name one. The footnote now counts the methods each
  record holds and the tests the drift check reached.
- **A test registered by the analysis tool showed no lift.** Its record
  has the lift in money and no percentage (`lift.pct`), so the test
  slide, the top 10 and A15 left the lift blank, and the tested region's
  page stopped with a KeyError. The report now shows such a lift in money
  with its range. A factorial test, which has no single channel, no
  longer stops the test slide, A15 or the region pages.
- **Grading didn't check that its data checks were on the models'
  data.** Grades put the data checks of the diagnosis config's CSV
  beside the models' results, and nothing checked that the CSV was the
  file the models were fitted on. Grading now stops when it isn't, as
  the report does. A model matches when the file is the one it read, or
  the source of its checked derivation or preprocessing (business D's
  11C). A model whose export records no data fingerprint is listed under
  `not_assessed` as `diagnosis_data_match`.
- **Grading found tests only beside the dataset.** Tests registered
  anywhere but `experiments/` two levels above the diagnosis config read
  as "no experiment on the channel". Grading now takes the registry
  folder (`experiments`), else `MMM_EXPERIMENTS`, and a folder given that
  doesn't exist stops it. With no registry found, `not_assessed` says
  where it looked.

## [0.11.3] - 2026-12-13

### Fixed

- **Dollar amounts on the PyPI page.** PyPI runs MathJax over the page,
  so text between two dollar signs (the example conversation's
  intervals) showed as maths. The README and the docs it links to write
  every dollar as `\$`, and the PyPI build turns that into `\\$`, which
  MathJax shows as a plain dollar. A test fails on any unescaped dollar.

### Changed

- **The quick start leads with `pip install rapid-mmm`**, says first
  that it needs Python 3.12 or 3.13 (pip on 3.14 finds no version) and
  gives the commands for a 3.12 environment on Windows and on macOS or
  Linux. The Windows steps call the environment's `python.exe`, so a
  blocked `Activate.ps1` doesn't stop them. Cloning the repo stays the
  route for contributors and for businesses B to E.
- The v0.11.x plan has an item for Python 3.14: check every dependency
  and engine, and widen the supported versions only if the full suite
  passes there.

## [0.11.2] - 2026-12-13

### Fixed

- **An installed wheel finds its sample models.** With no `MMM_MODELS`
  or `MMM_DATA_DIR`, the server and dashboard looked for
  `site-packages/../data` and stopped. The wheel now ships the five
  sample exports and sample A's run file as `rapid_mmm/sample_data`
  (read-only: registering a test there is refused with what to set
  instead). A checkout still uses `data/`.

### Changed

- **Ready for PyPI, not yet published.** The package has its licence,
  author, links and classifiers; the README's relative links become
  GitHub links on the PyPI page, and its diagram a link. The sdist holds
  the source and the samples only (1.7 MB, was 33 MB with `.claude/`,
  `.github/` and the synthetic businesses).
- `scripts/smoke_wheel.py` checks an installed package with no checkout:
  every command, the server over stdio, the dashboard, the report as
  HTML and PDF, and the read-only samples.

### Added

- **A publish workflow** (`.github/workflows/publish.yml`): a published
  GitHub release builds the package, stops unless the tag is `v` + the
  built version, smoke-tests the wheel on Linux and Windows, publishes to
  TestPyPI and checks the install from there, then publishes to PyPI
  after my approval. Trusted publishing, no API token.
- **Design note: backtesting** ([docs/design/backtesting.md](docs/design/backtesting.md)):
  a single 13-week holdout, graded under the approved check, with rolling
  origin later as an ungraded view; no code.

## [0.11.1] - 2026-12-13

### Changed

- **The dashboard's return charts read on a phone.** Below 600 px each
  row of the ROI and marginal ROI charts is labelled on short lines
  (channel, model, grade, and "holdout not clean" where it applies), with
  the same words as the one-line desktop label, and the chart grows
  taller to fit every row. Before, Chart.js cut the labels off on the
  left. On business E the chart is about 1,600 px tall on a phone: every
  label shows, at the cost of scrolling.
- **The Experiments table becomes cards on a phone.** Below 600 px each
  test is a card, with each value under its column's name. The text is
  the same as the desktop table's.
- **Negative numbers use the minus sign "−", not the hyphen "-",** in the
  report and on the dashboard: A15's and the Experiments tab's "drifted
  −2.20%", every scenario's "−2.58M", the calibration note's "measured
  lift −177,364" and an export's own health text ("R-squared = −2.19").
  40 slides across the four sample runs changed; in each, the sign is the
  only difference. A number that rounds to zero has no sign.

### Added

- **A run file's notes reach the reader.** A run file's `"notes"` (a text
  or a list of texts) appear as "Data note:" footnotes on A19 (method and
  glossary) and at the top of the dashboard's Overview. Business D's note,
  the Calgary week only Meridian masks, is now on both.

- **A docs link test** (`tests/test_docs_links.py`): every relative link
  and `#anchor` in the README and `docs/` must resolve. It found none
  broken.

### Fixed

From the live check of v0.11.0's pages:

- **The Geo picker names regions.** Business E's picker and subtitle read
  "Atlantic", not "atlantic": the run file's `region_labels`, through the
  same function as the report (`report.data.region_label`). Without names,
  a key is written in words as the report writes it (D's "ab_calgary"
  reads "AB Calgary", sample B's "central" reads "Central"). `?geo=` still
  takes the key.
- **No grey scrollbar under the tab bar.** The bar still scrolls sideways
  (swipe, trackpad, Shift+wheel, arrow keys on a focused tab), and the
  selected tab is brought into view, so a tab opened from a link (`#health`
  on a phone) is visible.
- **The colour-theme button stays in the title's row on a phone.** Below
  768 px the title and the button share the first row and the pickers
  take the next; before, the button could sit alone on its own line.
- **Business D's data note is written for a client:** region names, dates
  in words and each masked share of revenue (0.08% and 0.05%), with no
  export, region-key or file names. It also says that Meridian uses each
  region's population (its fit config maps the column; the other two
  models' configs don't), where it used to say the models use the same
  data. A test holds every committed run file's notes to that. Only D's
  A19 changed.
- **The "Not compared" note says what differs, not which file.** When fits
  used different data, the Overview names the extra weeks one group of
  fits left out, if every export records them; otherwise it says "The
  models were fitted on different data", pointing to the data note when
  the run has one. Business D's note is the plain one: PyMC-Marketing's
  export doesn't record the weeks it left out, and D's two data files
  differ in their columns, which no export records.

## [0.11.0] - 2026-12-13

**Learn from experiments.**

### Added

- **A client report, stage 1a: the business section as HTML and PDF**
  (`rapid-mmm-report`, the `report` extra). It follows
  [docs/design/report_reference.html](docs/design/report_reference.html):
  the same slide order, chart types and look, with Inter vendored under
  its OFL licence.
  - **Headlines:** written by rules from the numbers, and their strength
    follows each channel's evidence grade.
  - **What's never shown:** a model that fails health; any return when no
    model passes; jargon in the business section.
  - **Formats:** HTML and PDF draw the same layout, and a test checks
    every number is identical in both.
  - **Run files:** for businesses A, C, D and E (`report.json`), with
    snapshots of each slide model.
  - **Still to come:** driver contributions (stage 2), PowerPoint
    (stage 3), the planner (stage 4). [The plan](docs/design/report_plan.md).

- **The client report, stage 1b: budget scenarios and the appendix.**
  The report now has all of the reference's 53 slides, plus one more.
  - **Budget scenarios:** three presets (cut, flat, best case), each
    solved exactly on the healthy models' mean curves and scored on
    every model's draws. Profit is labelled with the margin. Moves on
    D-graded channels are flagged "test first".
  - **Business constraints:** these go in the run file. You can lock
    spend, set channel bounds, give vendor minimums by media column, set
    region totals and set funnel-group shares. A scenario that can't
    meet them names the conflict. A7 shows the unconstrained and
    constrained plans side by side, with the cost of the constraints
    and of each binding one. Funnel and regional splits use historical
    shares and say so.
  - **A7b:** a new slide asking whether the engines agree on the
    allocation. It checks direction, size and order, and scores each
    engine's plan under the others.
  - **Appendix:** region pages and region scenarios; deep dives per
    channel; effectiveness, vendors and creative (from the media detail
    file); the experiments register; data checks; and model health,
    where a failed model is named with its failing check and never
    given a number. Price and promotion (A10) and returns by creative
    (A14) carry the illustrative banner until their exports exist.
  - Business A's decision box no longer says to wait for a test when
    there is none.
  - **Region pages are capped** (`region_pages` in the run file,
    default 6). The largest regions by revenue get results and
    scenario pages. The rest share one summary table of revenue, media
    share, revenue per $1 and each scenario's revenue change, so every
    region still appears once. Business D goes from 36 region slides to
    13. Slide 13 lists up to four regions; with all 18 of business D's,
    its table ran into the footer.
  - Slide 13's region table is drawn at the reference's 15 px (it had
    shrunk to 10 px). The scenario cards above it are more compact, and
    no table text on a business slide goes below 13 px.
  - A5 (regions by year) shows a panel per region up to four regions
    and a table of the same figures beyond that. D's A5 previously drew
    no bars for more than four regions: its 18 panels shared one row,
    and every bar came out with a negative width.

- **A readout for a test with one treated geo** (`placebo_did`).
  PyFixest's CRV3 errors can't be computed with a single treated geo, so
  such a test used to be read by CausalPy alone and never registered.
  - The new readout keeps the same difference in differences and takes
    its interval from placebo assignments: the untreated geos in the
    test's weeks, and every geo over past windows clear of other tests.
  - `analyze_experiment` runs it in PyFixest's place, so a one-region
    test is registered when it and CausalPy don't disagree (the existing
    rule).
  - Each readout reports its placebo counts and a held-out
    false-positive check.
  - On business E's tests its 90% interval covers the true lift in all 3
    that have one; CausalPy's covers 1. All four verdicts are
    `differ_in_certainty`
    ([experiments](docs/experiments.md#the-placebo-readout-for-one-treated-geo-v011)).
- **A hand-started Meridian fit on GitHub's runner**
  (`.github/workflows/meridian.yml`). It pins Meridian 2.2.2, records
  every installed version, stops without AVX2, runs the `-m meridian`
  checks, fits a committed config and uploads the export
  ([RELEASING](docs/RELEASING.md#6-a-meridian-fit-meridianyml)).
- **hb simulates a registered test inside the model**
  (`"calibration_method": "experiment_likelihood"`). The model predicts
  the test's lift (its treated geos, weeks and spend change, through the
  fit's adstock and curve, over the measured weeks) and observes it
  against the measured lift. The export lists each test's measured lift
  beside the fit's prediction (`calibration.experiments`). A test whose
  measured weeks overlap the holdout is refused, unless
  `"experiment_holdout_overlap": true`, which marks the holdout as not
  clean
  ([decision](docs/DECISIONS.md#hb-simulates-each-test-inside-the-model-2026-12-11)).
- **PyMC-Marketing simulates a registered test inside the model too,**
  with the same switch, config list and holdout rule as hb. Its built-in
  lift calibration ignores when a test ran, so it isn't used for these
  tests. On two planted checks the experiment brings the fit's
  prediction of the test to within 0.06σ. On seed 14 both runs failed
  the convergence standard (1.85% divergent draws at target_accept
  0.95), so that check isn't judged. On seed 15, where hidden demand
  drives search, it met all three criteria
  ([decision](docs/DECISIONS.md#pymc-marketing-simulates-each-test-inside-the-model-too-2026-12-11),
  [learnings](docs/learnings/experiments.md#pymc-marketing-the-test-graph-must-not-follow-a-data-swap)).
- **A second planted check: search confounded with hidden demand.** The
  simulator takes an optional demand driver (off by default; every
  existing seed gives byte-identical data). On seed 15 hb and
  PyMC-Marketing both met their written criteria: without the
  experiment their fits overstate the test's effect by 134% and 200%,
  and with it they land within 0.05σ. `diagnose_data` didn't flag search
  on this data, a limitation now in the
  [limitations table](docs/validation.md#limitations).
- **Planted checks save their posteriors and sampler statistics** under
  the git-ignored `results/planted/`, and hb's fit now writes
  `sample_stats.npz` beside its posterior.
- **The dashboard reads a report run file** (`rapid-mmm-dashboard --run
  report.json`). It loads the run file's models under the report's names
  (for business E: Hierarchical Bayesian, PyMC-Marketing, Meridian,
  Meridian (calibrated)). It also reads the run file's grades, registered
  experiments and readout checks, all through the report's reader, which
  refuses truth files. `--run` can't be combined with `--models` or
  `--dataset`.

### Changed

- **The dashboard leaves out models that fail the shared health
  standard**, as the report does. Before, a "Not reliable" model drove
  the overview, ROI, comparison, optimiser and planner, with only a badge.
  - **On the page:** a failed model is in no card, chart, comparison,
    optimiser or planner, and the default model is the first one that
    passes.
  - **What it says:** the overview opens with "Left out: <model> fails
    <checks>, so none of its results are on this page. Its checks are
    under Model health." The health tab ends with a "<model>: left out"
    card: "Fails the shared health standard, so none of its results are
    on this page." The failing checks are listed under it, with no
    results.
  - **When every model fails:** the page shows only the health tab, under
    "No model passes the health checks, so no results are shown".
  - **The published samples** (A and B) have no failing model and are
    unchanged. Business E's calibrated Meridian fit fails the standard,
    as in the report's A17, so it drops out of business E's page.
- **The dashboard's health tab follows the shared standard.** The R-hat
  line no longer says "below 1.2 is converged". It reads, for example,
  "1.015 (effect_at_ref). Converged at 1.01 or below; up to 1.05 needs a
  closer look; above 1.05 fails", with the thresholds taken from the
  standard. Each model's card adds a "Shared standard" line with its
  status (pass, review or fail) and the standard in full. An undefined
  R-hat reads "undefined for N parameter elements, so the Convergence
  check fails", where before the line dropped out.
- **The dashboard's calibration table names the test and how it was used.**
  - **Calibrated:** "calibrated by <test id>, in-model", "…, as a prior" or
    "…, in model selection" (Robyn), as text rather than only on hover. A
    test with no id is named by its dates ("the lift test of 2026-03-02
    to 2026-04-12").
  - **Refused:** "refused: no usable test" when the fit searched the
    registry and set aside every test for the channel. The reasons are
    listed under the table as "Tests set aside".
  - **Not calibrated:** "not calibrated" for a channel with no registered
    test, and "not calibrated (calibration off for this fit)" for every
    channel of a fit run with calibration switched off.
- **The dashboard flags a holdout that isn't clean wherever that model's
  ROIs and fit figures appear** (Meridian and Robyn leak the held-out
  weeks). The flag "holdout not clean" now also appears:
  - on the overview card, with the engine's caveat;
  - on every ROI and marginal ROI chart point;
  - in the Compare tab's ROI headers and ranking;
  - in the benchmark chart and table;
  - in the health tab's test-fit rows and "what media adds" line.

  It shows with or without a Compare tab. The Compare tab's fit rows said
  "(not clean)" and now say "(holdout not clean)".
- **An Experiments tab on the dashboard** when the page is built with
  `--run` and the run file names a registry. It lists each registered
  test with its lift (percent and revenue, with 90% ranges), whether it
  was used or set aside, and why, worded as the report's A15 (one shared
  function). It also says which models on the page it calibrated.
- **Grades beside every channel number on the dashboard.** Every ROI chart
  point carries the channel's ROI grade ("grade C"), and every marginal
  ROI point its curve grade. Each response curve's heading and legend
  carry the curve grade, and the curve card says what would raise it.
  The ROI table gains an Evidence column. Without a grades file each of
  these says "not graded", and the Channels tab says "Not graded: this
  page was built without a grades file, so no channel's evidence is
  graded." The published samples have no grades file, so their pages now
  show "not graded".
- **A truth file is now a name in which "truth" is a whole word**
  (`truth/`, `truth.json`, `test_truth.json`, `planted_truth_v6.json`),
  in both the report's reader and the dashboard. Only what the run file
  names, below its own folder, is checked: a run kept in `truth-studies/`
  loads. Before, any path containing the letters was refused, so a folder
  named `truthful-brand`, or any folder above the run, couldn't be read.
- **The dashboard's health tab names channels as the rest of the page
  does.** Warnings, check messages and notes use the run file's channel
  labels (or the usual spelling without one). Business E's Curve shape
  warning said "crm, display_programmatic, ooh_dooh, …" and now says
  "CRM, Display, Out of home, …".
- **A test set aside from calibration is explained in the register's
  words.** The dashboard's "Tests set aside" list gives the reason from
  the experiments register (as on the report's A15: set aside before
  calibration, a range that includes zero, the region's drift), not the
  export's own note. Those notes are written for the analyst and on
  business E quoted the data's answer key. The Evidence tab's closing
  line now says lift tests "remain the strongest evidence" (it said
  "the ground truth"), so no page uses the word.
- **R-hat never prints as a threshold it is above.** It shows 3 decimals,
  and more only when 3 would round onto 1.01 or 1.05: business E's
  PyMC-Marketing fit (1.0103, REVIEW) read "1.010" beside REVIEW and now
  reads "1.0103", in the health check, the dashboard and the report's A17.
- **`--run` builds a page for a run whose fits used different data
  files.** Business D's Meridian fit was trained on its region-masked
  `meridian_weekly.csv`, the others on `weekly.csv`. The report read that
  run, but the dashboard stopped with an error from the model comparison.
  Now the page shows each model, leaves out the Compare tab, and says on
  the overview which models were fitted on which file.
- **Business E's report and dashboard use the PyMC-Marketing fit
  calibrated with the TV go-dark** (`pymc_likelihood`, in-model), in place
  of the uncalibrated fit (`pymc_fit`), and its grades were rerun to match.
  TV's grade rises from D to C: with this fit Hierarchical Bayesian and
  PyMC-Marketing agree on TV and Meridian is the outlier, where before all
  three disagreed. Every other channel's grade is unchanged.
- **A synthetic business says so at the top of its Overview.** A run file
  with `"synthetic": true` and an https `"case_study"` link opens the
  dashboard's Overview with "Synthetic business: the true returns are
  known. The case study shows where these models are wrong." and the
  link. Business E's run file carries both; a page without the flag
  has no note.
- **The report's cross-check slide names an outlier engine.** When the
  grades find one engine apart from the others on a channel, the slide
  tags it ("Meridian apart") and the headline says so ("Meridian sits
  apart from the other models on TV; the models agree on radio &
  print."). Before, that verdict fell through to "not compared" and the
  headline called the channel too wide to compare. Business D's and E's
  slide 11 change. The dashboard's Channels tab uses the same wording:
  on business E it said "they disagree on TV" and now says "Meridian
  sits apart from the other models on TV", and channels it can't call
  are "too wide to compare" (it said "too uncertain to call"). The
  Compare tab's plain-English line uses the same words: on business E
  and sample A it said "disagree on TV" while its own detail named the
  outlier.
- **The Compare tab's intro names the models on the page.** It said
  "Meridian, PyMC-Marketing and Robyn report this directly; hb adds its
  synergy" on every page. It now lists the page's own models by their
  labels, split by what they do: business E's reads "Hierarchical
  Bayesian, PyMC-Marketing and Meridian report this directly"; sample
  A's says Meridian adds its synergy, as a synergy was supplied with it.
  `compare_models` writes the same sentence with model keys, and adds
  `basis_models`.
- **The dashboard fits a phone screen.** At 390 px no tab is wider than
  the screen: long words in a card (a sampler parameter's name in Model
  health) break instead of widening the page, the Compare tab's cards
  shrink to the screen (their wide tables scroll inside them), and the
  Dataset dropdown stays inside the header.
- **`rapid-mmm-dashboard --link TEXT HREF`** adds links to other pages
  under the subtitle (repeat for each). An href is relative to the page
  (`business-e/`, so it works under a GitHub Pages project folder) or
  https.
- **The published dashboard gains business E's page** at `business-e/`,
  linked from the sample page's header: its three engines, grades and
  experiments register, with the synthetic-business note. Pages deploys
  from `main` only, so it goes live when v0.11 is merged.

- **hb now samples at target_accept 0.95 by default, matching the shipped
  configs.** Every shipped hb config already set 0.95; a config without a
  value got 0.9. PyMC-Marketing's default is now set to 0.95 in rapid-mmm
  too (PyMC-Marketing 1.5 already applied 0.95, so nothing changes), and
  the example config moved from 0.9 to 0.95. A test keeps each engine's
  default and every example and sample config in step.
- **Stricter R-hat in PyMC-Marketing's health check.** Before, every
  parameter whose R-hat was undefined (NaN) was dropped, so a one-chain
  fit had no R-hat check and could pass. Now only elements constant across
  every draw are left out, and they are listed in `health.r_hat_constant`.
  An undefined R-hat on an element that varies (one chain, or a chain that
  didn't move) is listed in `health.r_hat_undefined` and fails the
  convergence standard, as its own check, "Convergence (undefined
  R-hat)". The thresholds are unchanged. Where:
  `pymc_export.rhat_summary`, used by `extract_health` and the planted
  checks; `health_rules.sampler_checks`.
- **The same R-hat rule in hb.** hb skipped every non-finite R-hat, so a
  one-chain hb fit reported R-hat 0.0 and passed health. hb's
  `diagnostics` now uses the shared rule (`health_rules.rhat_summary`,
  which PyMC-Marketing's `rhat_summary` also calls): constant elements
  are left out and listed in `r_hat_constant`, and an undefined R-hat on
  a varying element is listed in `r_hat_undefined` and fails health as
  "Convergence (undefined R-hat)". `max_r_hat` is left out when no
  element has a finite R-hat. It is never written as 0.0. The scripts
  that read it (`hb_coverage.py`, `numpyro_timing.py`) count an absent
  or undefined R-hat as a convergence failure
  (`health_rules.rhat_status`). Committed exports and timings carry
  `max_r_hat` and none of the new keys, so they load with the status
  they had. A test checks every one.
- **A calibrated fit that finds no usable test stops, in every engine.**
  A config asks for calibration when it names a `calibration_method` or
  sets `"experiments"` itself. Before, hb and PyMC-Marketing fitted
  uncalibrated in silence when the registry had no usable test: with
  `"experiments": "auto"`, the registry is read beside the output folder,
  so an export written elsewhere found none. Meridian stopped only for
  an empty registry, and had its own message. Now every engine refuses
  with one error that names the folder it looked in and how it chose it,
  and gives each registered test's reason for not being used.
  `"allow_uncalibrated": true` lets the fit run uncalibrated, with a note
  in the export. A config without `"experiments"` still searches the
  registry quietly. Each run record now gives the registry folder the fit
  read (`calibration_registry`; null when the config switched it off).
  Where: `calibrate.pull`, `calibrate.calibration_requested`,
  `history.build_record`.
- **Meridian's converted prior: the family is a choice, and recorded.**
  `converted_prior_family` in a fit config chooses it:
  - `"lognormal_median"` (the default): a LogNormal with the product
    draws' median exactly and their 90% log width, both tails' errors
    reported. On business E's TV: 1.57, 4.79 and 14.66 against draws of
    0.98, 4.79 and 9.21 (both tails 59% off).
  - `"truncated_normal"`: a Normal truncated at zero fitted to the 5th,
    50th and 95th percentiles, refused beyond 5% on any of them (E's TV:
    0.987, 4.78, 9.24, worst 0.3%). Its one Meridian fit on E had 3.9%
    divergent transitions, so it isn't the default.
  - `"lognormal"`: v0.10's, to reproduce its exports.
  - Meridian gets the converted channel's prior and every other channel's
    default LogNormal, as one prior per channel.
  - The export's `calibration_experiments` records the family and the
    prior's fitted quantiles beside the draws'.
  - A Meridian config with `"calibration_method": "experiment_prediction"`
    now stops when no registered test is found or none converts. It used
    to fit uncalibrated without a word (for example with the registry
    looked for beside an export folder that has none).
- **Re-running a v0.10 `experiment_prediction` config now uses fallback
  (c); committed exports keep their LogNormal.** Business
  E's `meridian_calibrated` export was built with the LogNormal and
  stays as published. Set `"converted_prior_family": "lognormal"` to
  rebuild it.

- **`differ_in_certainty` registers the more uncertain method.** When the
  two methods agree on the size but only one interval excludes zero, the
  registered lift is the method with the larger se (the uncertainty
  calibration uses, not the interval's width), with
  `chosen_because` saying so. It used to be PyFixest's whenever PyFixest
  ran. `agree` is unchanged.
- **`analyze_experiment` reads a record's measured weeks by default**:
  the test weeks plus the cool-down, the window a test's true lift and
  phase 2's check cover. A new revision always keeps `weeks` as the weeks
  spend changed.
- **Only a read of the whole measured window is registered.** A read that
  found fewer weeks than the record's measured window (an interim read,
  or cool-down weeks not yet in the geo data) comes back as a readout
  with the reason, like a single-method result. Before, it was
  registered with `weeks` set to the weeks read. Every later revision
  then divided the spend change by too few weeks: an interim 6-of-8-week
  read would have overstated a calibrated ROI by 8/6.
- **A new revision records its own pre-period:** the weeks before the
  start that its methods compared against (26 by default). An earlier
  revision's `pre_period` described an earlier readout, so it isn't
  carried forward. On business E that means a re-analysed record's
  readout checks use the 26 weeks before its start, holiday weeks
  included, instead of the dataset readout's chosen weeks. Search's
  pre-trend flag depends on that choice (−2.37% against −0.01%).
- **Every method must read the whole window**, and a revision keeps the
  record's own `end_date` (the test weeks' end; engines read spend up to
  it) unless dates were passed. A hand-entered record whose dates span
  more weeks than it counts is read and registered over its own dates.

### Fixed

- **A Meridian channel calibrated through a converted prior was reported
  as not calibrated.** The export's `calibration.channels` was empty, so
  business E's calibrated fit said TV's ROI came "from the model alone".
  New exports list the channel, and older ones are read the same way
  (the committed export isn't rewritten), with the prior's median and
  90% range computed from its parameters (E's TV: 4.09, 1.15 to 14.61;
  the record's stored quantiles are the draws', 4.79).
- **A re-analysed record kept out of calibration came back in.** Each new
  revision from `analyze_experiment` (or `rapid-mmm-analyze-experiment
  --register`) dropped the record's `exclude_from_calibration`, and
  recorded no `pre_period`. The exclusion is now carried forward, and the
  revision records its own pre-period (see Changed).
  - **In 0.10.0 and 0.10.1** this happens when all of these hold:
    - a record carries `exclude_from_calibration`, set by hand (no tool
      or CSV column sets it);
    - every group has at least two geos;
    - both PyFixest and CausalPy run;
    - the verdict isn't `disagree`;
    - `register` is left at its default (true).

    The new revision then calibrates every engine's next fit. Without a
    `pre_period`, the readout checks fall back to the generic pre-period
    rule, and they say so. Reproduced with both releases' code
    on a two-geo record. There is no v0.10.2: the case needs a hand-added
    exclusion. It is a known issue noted on the v0.10.1 release page,
    with the workaround (`register=false`, or re-add the field after
    analysing).
  - **Not affected in those releases:** one-region tests (such as
    business E's), which were never registered. Records without an
    exclusion only lose `pre_period`.
  - **In 0.11** the placebo readout made one-region tests registrable,
    so business E's OLV, social and search records would have
    calibrated. On a copy of E's registry only TV calibrates now.

## [0.10.1] - 2026-12-11

Docs and packaging: the 0.10.0 notes were tidied and a broken link in
0.9.0 was repointed; no wording of 0.9.0 changed. Installing with uv
works again, and the server introduces itself as "rapid-mmm" with its
version (see Fixed). No tool's behaviour changed. The version number is
0.10.1.

### Changed

- **Which extras can share an environment** is documented
  ([docs/engines.md](docs/engines.md#which-extras-can-share-an-environment),
  and the README's quick start). Meridian and PyMC-Marketing need
  separate environments, and so do CausalPy and PyMC-Marketing. pip
  refuses both pairs (`ResolutionImpossible`), and uv refuses them by
  their declared conflicts.
- **The 0.10.0 entry reads as release notes.** The same changes and
  figures, without the working history; that stays in the fitting plans
  and [DECISIONS.md](docs/DECISIONS.md).

### Fixed

- **Installing with uv.** rapid-mmm supports Python 3.12 and 3.13; uv
  sync failed on the unbounded range.
  - `requires-python` is now `>=3.12,<3.14`, the versions CI tests. The
    README says so too.
  - uv resolves every extra together, and two pairs of engine extras
    can't be installed together on any Python:
    - pymc and causalpy: PyMC-Marketing 1.5 needs PyMC 6.4 or later,
      CausalPy 0.9 needs PyMC below 6;
    - pymc and meridian: PyMC-Marketing 1.5 needs ArviZ 1.2 or later,
      Meridian needs ArviZ below 0.20.

    They are declared as conflicts (`[tool.uv]`). Each engine already
    runs in its own environment.
  - The bound alone didn't fix it: the same conflict failed at 3.12. In
    a fresh clone, `uv lock` and `uv sync` now resolve (177 packages),
    and `uv run rapid-mmm-server` starts and lists its 20 tools.
- **The server's name in the MCP handshake.** It reported the old name
  "meridian-mmm" with an empty version; it now reports "rapid-mmm" and
  the package version. Directories such as Glama show both.
  `tests/test_server_handshake.py` runs the real server over stdio and
  checks them. The old command, `meridian-mcp`, still starts the server.
- **The knowledge base's size.** The 0.10.0 entry said 19 entries in one
  place and 20 in another. It has 20: 17 observed, 3 hypotheses, none
  validated yet.
- **A broken link in 0.9.0's entry.** The link to the v0.9.1 list in
  docs/experiments.md now points to its current heading, "Planned for
  v0.10", which was renamed when v0.10 was renumbered.

### Next

v0.11, "Learn from experiments":
- experiments enter hb and PyMC-Marketing as a likelihood on each
  model's prediction of the test;
- a readout for tests with one treated region;
- a test-sizing rule that doesn't rely on any one engine being right;
- grades round 3;
- the `advise` tool;
- a CI step that runs `uv lock`, so an unresolvable range or extra is
  caught before a release;
- testing Python 3.14, once CausalPy supports PyMC 6.

Brand-to-demand attribution moves to v0.12.

## [0.10.0] - 2026-12-11

**Trust the inputs.** Rapid MMM now checks the data before a fit and
says, after it, how far each channel's numbers can be trusted:

- `diagnose_data` and a readiness questionnaire say whether the data is
  ready for a mix model;
- `grade_models` grades each channel's ROI from A to D and names the
  action that would raise it;
- a knowledge base of modelling problems and their fixes feeds both.

Two new synthetic businesses, D and E, test it all against a known
truth. The experiment loop first planned for this release moved to
v0.11.

**Results on the new businesses.**
- On business D the three engines disagree on TV, and only Meridian's
  third fit (11C) meets P1 and P2. hb and PyMC-Marketing agree with each
  other and miss TV low, and the TV + OLV total differs too.
- On business E every engine over-credits TV (6.1–8.1 against a true
  direct ROI of 1.36), though M1 and M2 are met.

Details: [business D](docs/fitting_plans/business_d.md#results),
[business E](docs/fitting_plans/business_e.md#results).

### Promised for this release

v0.9.0 promised these for v0.9.1, which shipped the CI fix only
([docs/experiments.md](docs/experiments.md#planned-for-v010)).

- **Evidence grades on real exports:** done (see Added).
- **A "too little spend variation" check:** done, as `diagnose_data`'s
  `identifiability.spend_levels`.
- **The knowledge base's MCP side:** in part. `diagnose_data` attaches
  matching entries to its findings and `grade_models` applies their
  caps; the `advise` tool moved to v0.11.
- **Curves over short windows:** moved to v0.11.

### Added

- **Businesses D and E** (synthetic, with known truth).
  - Business D (`scripts/generate_business_d.py`) has a brand pathway
    through awareness, an outage and a spike. Its `truth.json` gives three
    ROIs per channel (direct, switch-off, long-term).
  - Business E is a synthetic FMCG dataset: 156 weeks, 4 regions and 13
    paid media channels, with planted data issues and four geo
    experiments. `scripts/business_e_generate.py` rebuilds it from its
    seed.
  - Fitting plans, written before the refits:
    [business D](docs/fitting_plans/business_d.md),
    [business E](docs/fitting_plans/business_e.md).
  - Plan fits with hb, PyMC-Marketing and Meridian, each with
    `recovery.json`. Results are reported against direct ROI.
- **Evidence grades: `grade_models`**
  ([docs/tools.md](docs/tools.md#grade_models); rules and thresholds in
  [phase3_evidence.md](docs/fitting_plans/phase3_evidence.md)).
  - Every channel's ROI and curve get a grade from A to D, built from:
    - health, on the repo's convergence standard;
    - identifiability and agreement between engines;
    - experiments, through the combined contradiction test;
    - prior contraction and the knowledge base's caps.

    Each grade comes with the cap that set it and the one action that
    would raise it.
  - **What you give it:** a dataset (a folder with a `grading.json`), or
    a list of export folders with their fit configs and the diagnosis
    config.
  - **What it writes:** `grades.json` and `grades_summary.md`, by default
    into a git-ignored `grades_output/` inside the folder given, never
    over a dataset's committed files unless asked.
  - **What it returns:** the summary and a "where to start" list, with
    paths relative to the folder given.
  - **It never reads a truth file.** Only `scripts/validate_grades.py`
    does, afterwards.
  - **The rules are pure functions** in `rapid_mmm.grades`:
    - holdout coverage (a binomial tail);
    - the combined contradiction test;
    - log-scale contraction and prior sensitivity;
    - Shapley mediator shares (exact up to 12 channels, sampled above);
    - the caps, the ROI and curve grades, and the headline per channel.

    `rapid_mmm.grading` builds each component from committed outputs.
  - **Contraction** uses 1,000 prior and 1,000 posterior draws per
    channel. A grade that holds in fewer than 80% of bootstrap resamples
    is labelled "borderline".
  - An inconclusive agreement verdict is C, and the collinear-pair blind
    spot needs a flagged pair.
  - **Actions** are ranked by spend share, one per channel.
    - A cap with its own action keeps it, e.g. "run flights in off-peak
      weeks, or run a test" for flighting in high-sales weeks.
    - Several different actions merge into "run a test", which lifts
      them all.
    - Binding reasons with no mapped action are named beside it.
- **Grades for businesses D and E.** `scripts/grade_businesses.py` writes
  each business's `grades.json` and `grades_summary.md` through the
  tool's own code, from its `grading.json`. Every component's value is
  in them ([results](docs/fitting_plans/phase3_evidence.md#results-2026-12-10)).
  - **Validation, first round.** Criterion 2 (A/B channels err less than
    C/D) **failed**: median error 0.49 on 3 A/B units, against 0.40 on 48
    C/D units. Criteria 1, 3 and 4 passed, and no rule or threshold was
    changed.
  - **Criterion 2 from the second round.** 3 units can't separate
    anything, and the criterion measured point error, which the grades
    don't claim. So it is now A/B interval coverage (at least 80%),
    judged once there are 8 A/B units. There are none yet, so it isn't
    judged.
  - **C/D coverage.** C/D intervals cover the true direct ROI 36 times
    in 51 (71%) and the true switch-off ROI 23 times (45%); the criterion
    reads direct.
  - **Contraction.** D's social stays B. D's display and E's social,
    search, PMax and CRM are graded D: PyMC-Marketing's posterior there
    is its prior. For E's social, search and PMax, Meridian's contraction
    is −0.00, −0.02 and −0.01.
  - `posterior-wider-than-prior` fires on Meridian's CRM: −0.45, and
    −0.48 calibrated.
  - **Not assessed:** the predictive check, since no export has a
    holdout.
- **Prior ROI draws in every exporter.**
  - hb, PyMC-Marketing and Meridian write `prior_roi`: 1,000 ROI draws
    sampled from the fit's priors through the exporter's own ROI path,
    with no refit.
  - Meridian also records each channel's `roi_m` prior and its family (a
    lift-test-calibrated channel's prior is a Gamma).
  - Business D's and E's exports were re-exported with them, and only
    `prior_roi` changed. Meridian's three graded fits were re-exported in
    the cloud; their headlines are unchanged.
- **Health summaries say when the shared standard raised a status,**
  keeping the engine's own text as `engine_summary`. The four re-graded
  exports' summaries were rewritten in place, with no refit.

- **`diagnose_data`: is the data ready for a mix model?**
  ([plan and results](docs/fitting_plans/phase2_diagnosis.md)). An MCP
  tool and the `rapid-mmm-diagnose` command run six groups of checks on a
  fit config's weekly panel:
  - structure: cadence, history tiers, currency, gaps, duplicates, values,
    long dark runs;
  - anomalies, after the known drivers;
  - identifiability per channel;
  - collinearity, in plain words;
  - confounding (demand-following channels, controls that may sit between
    media and sales);
  - registered experiments' readouts.

  Each check gives a status, a plain finding and the knowledge-base
  entries it matches. Above them sit a verdict (ready, ready with caution,
  not ready) and a short summary.
  - `--strict-data` (or `"data_readiness": "strict"`) makes the hb,
    PyMC-Marketing and Meridian fit commands refuse "not ready" data
    before sampling, writing `diagnosis.json`.
  - The mediator check reports Shapley shares per control
    (`mediator_shares`). The identifiability and confounding checks list
    the channels they flag (`flagged`).
  - A registry record's `pre_period` sets the readout check's
    pre-period. Business E's records carry theirs (revision 3), so E's
    search pre-trend is caught.
  - `design_experiment` (argument `diagnosis_config`) names anomaly
    events that fall in its matching pre-period or placebo windows.
  - The checks that lived in `scripts/data_checks.py`, the anomaly rule
    and business E's readout checks are now `rapid_mmm.diagnose`. The
    scripts wrap them, and a test holds their committed outputs
    unchanged.
  - New `diagnose` extra (numpy, pandas); `dev` gains pandas.
  - Business D's undeclared awareness isn't flagged (see Known issues).
    Longer mediator memories were tried and failed their guard.
- **Readiness questionnaire** (`readiness.json` next to the config;
  `--readiness`, the `readiness` argument of `diagnose_data`). Ten questions
  are answered in a file, and each answer feeds the diagnosis: brand
  metrics, known drivers, dated events and quirks, media buying,
  experiments, seasonality and competitor data. A new
  `readiness.questionnaire` check reports unanswered and unusable answers.
  The `readiness_questionnaire` MCP tool asks the questions one group at a
  time (or takes every answer at once). It refuses unusable answers
  without writing, writes the file next to the config, and returns the
  rerun diagnosis's verdict and summary.
- **Data requirements and templates**
  ([docs/data_requirements.md](docs/data_requirements.md),
  `templates/data/`): what each weekly file and the experiments file
  need, tested against `diagnose_data`. `registry.records_from_csv` reads
  the experiments template.

- **A modelling knowledge base** (`src/rapid_mmm/knowledge/`, packaged
  with the library; [docs/knowledge.md](docs/knowledge.md)). It holds 20
  entries: 17 observed and 3 hypotheses, none validated yet.
  - Each entry has a machine-checkable symptom (a pure-Python signal
    naming the tool output it reads, with thresholds), a plain-language
    diagnosis, ranked fixes, the engines, evidence and links to the
    decisions that made its rules. Entries also carry `grade_cap` and
    `shared_blind_spot`, which the grades apply.
  - `tests/test_knowledge.py` checks the schema. It also checks that each
    signal fires on the data or run that showed it and stays silent on a
    clean case, and that no entry fires on sample A.
  - `diagnose_data` and `grade_models` read it; an `advise` tool that
    matches any run's outputs to entries moved to v0.11.
- **A per-chain block in every Bayesian export** (`model_info.json`
  `chains`, from hb, PyMC-Marketing and Meridian). It holds carryover and
  switch-off ROI means by channel, log-density mean and sd, and
  divergences, per chain, with no draws. The stuck-chain and carryover-swap
  symptoms read it. `tests/test_chain_summary.py` checks each exporter's
  block on a planted two-mode case and business D's fits.
  - hb's log-density is the outcome's log-likelihood at the exported
    draws, since hb saves none.
  - hb fits record divergences per chain.
- **Meridian's converted ROI prior** (`rapid_mmm.converted_prior`;
  `calibration_method: "experiment_prediction"`). A go-dark calibrates
  Meridian through the uncalibrated fit's own prediction of that
  experiment, draw by draw, as a labelled sensitivity. Business E's
  calibrated config uses it for TV only.
- **Meridian masks region-weeks** (`exclude_geo_weeks`, through its
  per-geo holdout), as hb and PyMC-Marketing do. Business D's point 11C
  config masks the four anomaly weeks instead of giving them indicator
  controls.
- **R-hat on identified quantities in Meridian's health**
  (`identified_r_hat`: ROI, and `mu_t` + `tau_g` per region), beside the
  raw parameters. The verdict stays on the raw parameters.
- **Experiment readouts checked against the exact test, for business E**
  (`scripts/business_e_test_truth.py`,
  `scripts/business_e_readout_checks.py`).
  - Each readout is compared with the generator's true lift for that
    test, and its window and the drivers the test didn't change are
    checked.
  - TV's go-dark matches its true lift (−177,364 against −176,028).
  - OLV, social and search are excluded from calibration with reasons
    (`exclude_from_calibration`, which the registry honours).
- **The full NumPyro timing, on a GitHub runner.**
  `data/business_c/numpyro_timing_gha.json` is
  [run 48647847791](https://github.com/dataloton/rapid-mmm/actions/runs/48647847791)
  of commit a49d303.
  - **The machine:** an AMD EPYC 9V45 with AVX2, 4 vCPU (2 cores) and
    15.6 GB.
  - **The run:** sample business C, 500 + 500 draws, 4 chains, a warm-up
    and 3 repeats.
  - **The table:** median sampling time, min–max in brackets.
  - **NumPyro's chains may have run sequentially,** so the two columns
    aren't a like-for-like comparison, and neither backend is shown to be
    faster.

  | Engine | PyMC | NumPyro |
  |---|---|---|
  | hb | 54.0 s (53.6–54.2) | 39.8 s (38.3–39.9) |
  | PyMC-Marketing | 124.0 s (121.4–124.9) | 225.3 s (222.7–227.2) |

  - **How the chains ran isn't settled.**
    - PyMC's own log says "4 chains in 2 jobs": two chains at a time on
      the runner's 2 cores.
    - For NumPyro, both rows carry the note that JAX was already loaded.
      The job log doesn't say how its chains ran: there's no
      chain_method, and no NumPyro warning about running them
      sequentially.
    - The timing sets one JAX device per chain before importing anything
      else, but the file doesn't record JAX's device count.
  - Every fit used the sampler it asked for, and the repeats drew the
    same samples. None of these short fits meets the convergence
    standard (R-hat 1.02–1.06, divergences 5–75): they time the
    samplers and don't judge the models.
  - The partial v0.9 run, `data/business_c/numpyro_timing.json` (a
    2-core Linux machine, NumPyro's chains one after another, no
    PyMC-Marketing on NumPyro), stays as recorded.
  - `.github/workflows/timing.yml` is started by hand only
    (`workflow_dispatch`). It pins the v0.9 run's library versions and
    uploads the JSON and the runner's `lscpu`, even after a failed run.
    `tests/test_timing_workflow.py` checks it, and checks the committed
    run against the pins.
  - The script records AVX2 and, under GitHub Actions, the runner image,
    run link and commit. Its default output moved from
    `data/business_c/numpyro_timing.json` to the git-ignored
    `results/numpyro_timing.json`, so a run with no `--out` can't write
    over a committed timing (a test checks).
  - How to run it and commit the result:
    [docs/RELEASING.md](docs/RELEASING.md#5-the-numpyro-timing-when-the-release-reruns-it).

### Fixed

- **hb's totals leave the holdout out** (`hb_export.export_weeks`).
  - With a holdout inside the analysis period, hb's totals, ROI,
    contributions, curves, `period` and `period_weeks` covered every
    week, held-out ones included. They now cover the training weeks
    only, as every other engine's do.
  - The strict xfail that watched for this is removed and passes, and a
    fast test checks the window without sampling.
  - Business C's, D's and E's hb fits have no holdout. Re-exported from
    their saved models with the old and the new code, every file comes
    back byte-identical, so the committed exports aren't rewritten.
  - **`data/hb/hb_sample` stays the v0.9 export:** its totals cover every
    week of its period (2026-01-05 to 2026-06-29), including the 8
    holdout weeks from 2026-05-11. It has no saved model to re-export
    from ([docs/engines.md](docs/engines.md)).
- **`analyze_experiment` reads a test with one treated geo**
  (`analysis.cannot_run`).
  - **The bug:** PyFixest's CRV3 errors leave out one geo at a time, so
    with a single treated geo it stopped on a raw collinearity error.
    That error stopped CausalPy too, so none of business E's tests (one
    treated region each) could be analysed.
  - **The fix:** PyFixest is skipped up front with the reason (it needs
    at least two geos in every group), and CausalPy reads the test alone.
  - A method that fails never stops the other. If no method can run, the
    error gives every method's reason.
  - The inference is unchanged.
- **A result from one analysis method no longer calibrates**
  (`analysis.single_method_note`, `registry.matching`).
  - **The bug:** calibration needs both methods to agree, but
    `analyze_experiment` registered a `single_method` result (CausalPy
    alone, or PyFixest alone when CausalPy wasn't installed), and every
    engine calibrated on it. Only `disagree` was skipped.
  - **The fix:** such a result is returned as a readout with a
    `calibration` note, not registered, and calibration skips any
    single-method revision.
  - Calibrating on one anyway is a manual decision: a record entered by
    hand.
  - No committed record was affected: none has a single-method analysis.
- **Export health status follows the shared convergence standard.**
  - **The bug:** Meridian's exporter took `status` from Meridian's own
    review, which said PASS at R-hat 1.025, 1.038 and 1.057; the last one
    is a FAIL on the standard.
  - **The fix:** `health_rules.apply_standard` raises `status` to the
    worst of the engine's status and the shared checks, keeping the
    engine's as `engine_status`. hb and PyMC-Marketing already used the
    shared checks.
  - **Four saved exports were re-graded in place,** without refitting
    (recorded in `health.regraded`):
    - business D's meridian_plan_11c, now REVIEW;
    - business D's pymc_fit, an older export, from REVIEW to FAIL at
      R-hat 3.8;
    - business E's meridian_fit, REVIEW;
    - business E's meridian_calibrated, FAIL.
  - No verdict changed: `model_health` already applied the standard on
    load.
  - Business C's meridian_before stays lenient, because its data is
    frozen. A strict xfail marks it.
- **Masked region-weeks are no longer scored as a test set.**
  - Meridian's holdout carries them, so business D's 11C fit was graded
    "Not reliable" on 4 anomaly weeks (R² −2.19).
  - Fit metrics now keep the fitted weeks (`results.masked_fit`). Saved
    exports are re-graded without refitting, and `health.regraded`
    records it.
- **Meridian's ROI prior is read through every layer.** The exporter read
  it only from the outer BatchBroadcast. It now unwraps every layer and
  records each channel's family (a lift-test-calibrated channel's prior
  is a Gamma).
- **The converted prior's quantiles are the fitted LogNormal's**: median
  4.09 on business E's TV. The product draws' quantiles are kept apart;
  4.79 had been the draws' median.
- **Exports record the registry relative to the repository**
  (`calibrate.portable_path`), not by absolute path.
- **Meridian's per-chain block says when it has no log-density**
  (`log_density_missing`): saved models carry no `target_log_prob`.

### Changed

- **A clear answer needs a false positive rate of at most 5%**
  (`design.MAX_FPR`, was 10%). Assurance stays at 80%.
- **Test designs use every placebo window by default**
  (`fold_strategy="all"`).
  - This covers `design_experiment`, `recommend_next_measurement` and
    both server tools, as the carryover grid already did.
  - `fold_strategy="random"` (6 random windows, v0.9's default) stays,
    to reproduce v0.9's designs. It's no longer faster.
  - Each false positive rate now comes with its **effective windows**
    (the non-overlapping windows it rests on). Below 20 (a rule of
    thumb, not a derived limit) the caveat and summary say the rate rests
    on too few windows to tell 5% from 10%. On business C, 8-week designs
    rest on 9.
  - The server rejects an unknown `fold_strategy` with an error listing
    "all", "random" and "sequential"; before, a typo came back as a quiet
    "not assessed" design.
  - Sample A's figures (its models on business C's geo panel, 8-week
    go-dark, before → after): TV assurance 99.8% → 99.95%, FPR 0.3% →
    0.03%; search 99.4% → 99.75%, 1.5% → 0.4%; social 62.2% → 55.0%, 4.8%
    → 1.9%. Verdicts unchanged (TV and search "clear answer likely",
    social "risky"), and the 5% rule alone changes none.
    `recommend_next_measurement` still ranks TV first; search now ranks
    above social. Details in
    [docs/experiments.md](docs/experiments.md#the-v0100-defaults-5-and-every-placebo-window).
  - **The placebo null model's grid is 20–80 times faster.** It's the
    same sum regrouped per tau, equal to v0.9's loop within 1e-12, and
    the loop is kept as the test's reference. With every window,
    `recommend_next_measurement` takes 4.4 s on business D's plan fits
    (75 s before) and 2.0 s on business C.
- **Meridian reads a go-dark as ROI (lift ÷ spend change) only when
  named** (`calibration_method: "lift_over_spend"`). Otherwise the
  registry skips it, with a note pointing to the converted prior.
- **Business E's experiment records are revision 2:**
  - `measured_weeks` is the test plus the readout's 2 extra weeks;
  - three records are excluded from calibration, with reasons.
- **Business D's pass criteria target direct ROI** (decided 2026-12-09,
  after the first unconverged fits and before any refit).
  - P1 and P2 keep their thresholds. Their target changes from each
    channel's switch-off ROI to its direct ROI (`truth.json`
    `roi_split`).
  - Switch-off ROI is reported alongside as the upper reference, not as
    pass or fail.
  - **Reason:** the refits give every engine a smooth baseline, so they
    measure media's short-term effect.
  - Recorded in `data/business_d/fit_plan.json` (`criteria_revisions`,
    with the original wording kept).
- **hb's creative-scores message** says numeric creative scores come in
  v0.11 (`hb_export.SCORE_NOTE`).

### Known issues

The first three are strict xfails, so the suite fails if one changes.

- **Business D's undeclared awareness isn't flagged** as a mediator by
  `diagnose_data` (R² 0.13 against the 0.3 fixed in advance); declare
  brand metrics in the readiness questionnaire
  (`tests/test_diagnose.py`).
- **Business C's Meridian "before" export still says PASS** where the
  shared standard gives REVIEW: its data is frozen, and `model_health`
  applies the standard on load (`tests/test_health.py`).
- **Meridian's and Robyn's holdouts leak** inside the engines (Meridian's
  KPI scaling, Robyn's Prophet terms and model choice), so their holdout
  fit is labelled "not clean" (`-m meridian`, `-m robyn`).
- **`analyze_experiment` reads a test with one treated geo with CausalPy
  only**, as a readout that doesn't calibrate (see Fixed); a single-geo
  readout is planned for v0.11.

### Moved to v0.11

As planned at release. The v0.11 plan has since moved brand attribution
to v0.12 (see 0.10.1).

- **Experiments as an in-model likelihood:** the experiment enters the
  fit as a likelihood on the model's prediction of the test. A prior
  can't override strong confounded evidence: business E's TV moved only
  from 8.12 to 8.24.
- **A readout for a single treated geo:** difference in differences with
  its null from placebo assignments over the untreated geos and past
  windows, reusing `placebo.py`, so a one-region test gets a frequentist
  reading beside CausalPy's
  ([docs/experiments.md](docs/experiments.md#planned-for-v011)).
- **A `differ_in_certainty` test calibrates on the wider interval.**
  Today it calibrates on PyFixest's estimate and se, which the registry
  takes whenever PyFixest ran.
- **The converted prior's LogNormal, fitted by quantiles:** match the
  product draws' 5th, 50th and 95th percentiles, with a test that the
  prior reproduces them. On business E's TV the moment fit gives median
  4.09 and 90% 1.15–14.6, against the draws' 4.79 and 0.98–9.21.
- **The false positive rate's own uncertainty** (e.g. a bootstrap over
  placebo windows) instead of the below-20 rule of thumb, and **one "too
  few windows" rule** for the carryover grid (below 6) and designs
  (below 20).
- **Holdout over-coverage on the 50% interval.**
  - The approved rule (the 90% interval, a 2.5% tail, from 26 weeks)
    can't fail below 36 weeks (0.9^35 = 0.025).
  - On the 50% interval it can: 23 or more of 26 weeks covered has
    probability 0.00004 for a calibrated model, and the 2.5% tail falls
    at 19 of 26 (0.014).
- **The `advise` tool:** match a run's outputs to knowledge-base entries
  and return their fixes
  ([docs/knowledge.md](docs/knowledge.md#phase-2-the-mcp-side-planned-not-built)).
- **Curves over short windows:** the places that still read a curve as a
  sustained level over a short window (see v0.9.0's known issues).
- **A clean Robyn holdout.**
  - Robyn 3.12.1 has no predict function and recomputes its Prophet
    terms over the whole input, so its holdout stays labelled "not
    clean".
  - A fallback is recorded, not built: drop the holdout rows, extend a
    training-only Prophet fit, and predict from the exported parameters,
    accepted only if it reproduces Robyn's training fit within 1e-6
    ([learnings](docs/learnings/holdout-leakage.md#robyn-3121-cant-predict-outside-its-window)).
- **Brand attribution to media:** crediting each channel with the
  awareness-mediated part of its effect (business D's
  `roi_split.<channel>.brand_in_window`).

## [0.9.1] - 2026-12-10

A fix release: CI on `main` failed after the v0.9.0 merge (PR #1). No
model, data values or results changed.

### Fixed

- **CI installs only `.[dev]`, which didn't list numpy**, so collecting
  the tests that import it aborted the run. numpy is now in the dev
  extras.
- **Saved models stored absolute local paths**, so they loaded only on
  the machine that fitted them. hb saves `base_dir` relative to the model
  folder and resolves it on load (an older save falls back to the
  longest tail of its path found under the model folder's parents);
  Robyn's fit blanks `python` in `job.json` and keeps only
  `plot_folder`'s last folder name. Business C's three saved files were
  rewritten the same way, with no refit.

### Added

- `tests/test_portable_paths.py`: loads a saved hb model copied to a
  temp folder, and scans committed data for absolute local paths.
- `docs/RELEASING.md` has the same scan, and requires CI to be green on
  a pull request before merging.

## [0.9.0] - 2026-12-09

"Close the loop": design and analyse experiments, remember them, and feed
them back into every engine. Scope (decided 2026-12-09): v0.9 ships the
tools, business C's "before" arm and the carryover finding (a short
go-dark test measures the experiment, not switch-off ROI; no practical TV
design on business C meets the sizing rule). No test is registered in
v0.9; the rest of the loop is in "Moved to v0.10" below.

### Moved to v0.10

- Business C's data-only and calibrated arms and the three-arm loop demo,
  moved to business D (the configs `data/business_c/configs/*_data_only.json`
  and `*_calibrated.json` stay committed as v0.10 inputs, not run in v0.9).
- Calibration that targets what an experiment measures, per engine: hb and
  PyMC-Marketing with an in-model likelihood on the simulated experiment
  (never PyMC-Marketing's `add_lift_test_measurements` for a go-dark test);
  Robyn left uncalibrated by default, as a scenario (its `"total"` scope
  overstates a go-dark by counting carryover from spend before the window;
  `"immediate"` misses carryover lost after it, so `"immediate"` over the
  dark weeks may appear only as a labelled lower-bound sensitivity); Meridian with a
  converted ROI prior shown only as a labelled sensitivity. Plus the
  acceptance test: a simulated experiment moves each engine towards the
  truth.
- A sizing rule that doesn't rely on one engine being right ("the most
  pessimistic engine" isn't conservative when the engines share a bias).
  An open question; nothing proposed yet.
- Meridian's TV carryover sits below the generator's: `alpha_m` 0.52 (90%
  0.41 to 0.62) against 0.6, so it expects more of a go-dark's effect
  inside a short window than the truth does. Both are geometric and
  normalised (Meridian over 9 weights, the generator over 8). The upper
  end of the interval just covers 0.6. To look at with the calibration
  work.
- Consider defining the ROPE from a business threshold (e.g. breakeven
  ROI) instead of from the engines' estimates. Today `design_experiment`
  sets it to 20% of the median expected lift over the usable engines'
  pooled draws, so adding an engine moves it. Meridian's re-export raised
  business C's TV ROPE by up to 7%, which moved every cell's false
  positive rate and assurance, the truth's included.

### Added

- **Release checklist** (`docs/RELEASING.md`): the
  full suite and the marker suites, CHANGELOG and version, a scan for
  client data and files over 50 MB, docs figures checked against the
  generated outputs. The user tags the release.
- **Carryover in designs.** Exporters write each channel's adstock in the
  engine's own convention (`model_info.json` `carryover`): PyMC-Marketing's
  `adstock_alpha` and hb's `alpha` draws on the curve draws' indices
  (`notes.exported_draw_indices`), with l_max and normalisation from the
  saved model; Meridian's `alpha_m` draws with `max_lag` (max_lag + 1
  weights), decay function and `hill_before_adstock`; Robyn's selected
  model's theta as a point estimate. `design_experiment` runs a spend change
  through each model's adstock and then its curve, draw by draw, and takes
  `cooldown_weeks` to measure after spend resumes; a model without usable
  adstock is left out with the reason, never given zero carryover.
  `design.carryover_grid` and `scripts/business_c_tv_grid.py` size dark
  weeks × cool-down. Plans with a cool-down keep `weeks` (spend changed)
  apart from `measured_weeks`. The server's `design_experiment` tool takes
  `planned_on_air`, `planned_weekly_spend` and `cooldown_weeks`.
- **Test calendar and planned flighting** in `design_experiment`: the
  output's `calendar` says how many test weeks are on air (planned, or
  assumed all) with the channel's flight history, and warns when the window
  includes off-air weeks (planned) or is longer than the median flight (no
  plan). `planned_on_air` (one flag per week) and `planned_weekly_spend`
  (per geo) replace the last-13-on-air-weeks proxy; planned spend outside
  the observed weekly range raises the extrapolation flag. `spend.scaling`
  states how each model's effect was scaled (national curves by the treated
  geos' share of on-air spend, not revenue or population).
- **Bias check in `recommend_next_measurement`**: a go-dark test of a
  channel a model flags for potential confounder bias (Meridian's review)
  says when the disagreement ranking understates it, and gives the power to
  show a true ROI half the models' average.
- **Meridian divergences**: the exporter counts divergent draws from the
  posterior's sample stats, so the shared divergence rule applies to it.
- **Re-exporting a saved Meridian model** (`rapid-mmm-export --model
  model.binpb [--config ...]`) without refitting keeps the original
  export's calibration record, registry stamp and data fingerprint, adds
  the divergence count and (with `--config`) the spend range, and refuses
  a config whose data differs from the fit's.
- **Experiment design**: `design_experiment` (go-dark, scale-up, creative
  swap and 2×2 factorial) with pre-period geo matching, balance checks,
  re-randomisation and a placebo-in-time reliability check (assurance and
  false-positive rate), plus suggestions when a design is weak.
- **Experiment analysis**: `analyze_experiment` with PyFixest (difference in
  differences, CRV3 by geo) and CausalPy (synthetic control), and a verdict on
  whether the two methods agree.
- **`recommend_next_measurement`**: which test would most reduce the models'
  disagreement, per unit of cost.
- **Experiment registry and run history**: one JSON file per record, so runs
  from different machines never conflict in git.
- **Calibration from the registry**: every engine's fit pulls matching
  registered tests into its calibration (PyMC-Marketing through ROAS
  calibration; factorial results calibrate hb's synergy).
- **Speed**: an optional NumPyro sampler for hb and PyMC-Marketing that falls
  back to PyMC with a note, thread pinning, and `scripts/numpyro_timing.py`
  (warm-up, three repeats, median and min–max, machine details).
  `data/business_c/numpyro_timing.json` is **partial**: it has hb on PyMC
  and on NumPyro and PyMC-Marketing on PyMC, but not PyMC-Marketing on
  NumPyro. The full rerun is on the v0.9.1 list
  ([docs/experiments.md](docs/experiments.md#planned-for-v010)).
- **Sample business C** (`data/business_c/`): 16 geos × 104 weeks simulated
  from known parameters for the loop demo, with true own-effect and
  switch-off ROI in `truth.json`.
- **ROI definition fields**: every ROI answer carries `roi_definition`; for a
  channel in a synergy, `own_effect` gives its own-curve ROI, labelled.
  `compare_models` reports each model's `synergy` (estimated or supplied) and
  takes `curves_only` for a labelled secondary view without synergy.
- hb exports `switch_off_outcome`, `switch_off_roi` and `switch_off_mroi` in
  `channel_summary.csv`.
- **Extrapolation flags**: exports record each channel's weekly spend range
  over the training weeks (nationally and per geo), and scenarios and plans
  flag a channel whose implied average on-air week falls outside it ("the
  prediction rests on the prior").
- **Identification checks in hb** (thresholds fixed before use; see
  docs/validation.md): per channel, curve shape "not identifiable from this
  data" (too few spend levels) or "weakly identified" (weak posterior
  contraction), reported separately and carried into scenario messages,
  `get_channel_roi` and the health check; regional differences read "none",
  "can't be distinguished" or "regions differ" (with per-geo estimates).
- `recommend_next_measurement` adds scale-up candidates for channels whose
  curve shape isn't identifiable, names wide model splits (opposite signs
  always), and reports a close runner-up.
- PyMC-Marketing `model_spec.geo_pooling`: geo coefficients partially pooled
  around a shared channel effect, shared curve shapes, per-geo scaling from
  the training weeks.
- `.gitattributes` forces LF line endings for data and text files.
- hb exports record the model version (`notes.model_version`); fits from
  before half-saturation are marked superseded, and `design_experiment`
  warns when one feeds a design.

### Changed

- **Placebo windows in the carryover grid**: each cell's error comes from
  every eligible window (overlapping, stride 1), with each window's
  likelihood weighted by separate ÷ overlapping windows, so the null model
  sees the separate windows' worth of evidence. Each cell also reports the
  separate (non-overlapping) count as the honest sample size, a
  separate-windows sensitivity, and two flags: fewer than 6 separate
  windows, and noise estimates differing by more than 25%. This replaces
  6 random windows (`placebo.choose_folds(strategy="all")`,
  `null_posterior(weight=...)`). In v0.9 only the grid uses it:
  `design_experiment` and the server tool keep 6 random windows by default
  (`fold_strategy="all"` opts in). Making it the default is planned for
  v0.9.1, and that release's CHANGELOG will list how sample A's figures
  change. On business C no TV design
  meets the rule either way; the best truth assurance is 9% (23% with six
  random windows).
  the old names still work through a shim.
- **ROI is switch-off ROI everywhere** (intended definition change, not a
  data change). ROI and mROI, `compare_models`, the MTA cross-check, the
  dashboard and budget decisions all use the outcome lost if the channel were
  switched off for the whole period, synergy included. Engines without a
  synergy term already reported this; hb reported its own effect, which isn't
  comparable. Contributions and revenue splits still use own effects plus a
  separate synergy line, so shares add up to 100%. Published numbers that
  moved, all from the sample models:
  - Meridian sample (supplied TV × search synergy of 30,000): TV ROI 1.20
    (0.77 to 1.83) → 1.35 (0.92 to 1.98), mROI 0.64 → 0.72, P(ROI > 1) 0.725
    → 0.905; search ROI 3.5 (2.88 to 4.13) → 3.8 (3.18 to 4.43).
  - `compare_models` on sample A: the search overlap is 75% (was 91%), and
    the summary quotes Meridian's TV as 1.35 (0.92 to 1.98). A new warning
    says Meridian's synergy is supplied. Verdicts are unchanged.
  - MTA cross-check: search ratios are 1.4–2.1× (were 1.5–2.1×); Meridian's
    Markov search ratio is 1.43, now read as "similar" (was 1.55, "MTA
    credits more"). The 1.5 / 0.67 thresholds are unchanged.
  - hb sample B, TV in the north geo: switch-off ROI 1.06 against own-effect
    ROI 1.15, because its estimated synergy is negative.
- **`compare_models` uses each model as loaded**, synergy included, for both
  ROI rows and the optimiser. Since v0.4 it compared channel curves only;
  that compared hb's own effect with other engines' switch-off ROI.
- **Run history** records the ROI definition and marks a change
  ("definition changed: own-effect → switch-off") instead of flagging drift.
- Business C fit configs: hb `tune` 1,000 and `target_accept` 0.95,
  PyMC-Marketing `target_accept` 0.95, Meridian `knots` 10 (config fixes).
- **PyFixest uses CRV3, not the wild cluster bootstrap** (a change to the
  approved plan). The plan named PyFixest's wild cluster bootstrap for small
  numbers of geos. In PyFixest 0.70.1 `wildboottest()` needs a separate
  package that `pyfixest` doesn't install, and it returns a p-value, not the
  interval calibration needs. CRV3 (the cluster jackknife, t with G − 1
  degrees of freedom) is the standard small-cluster alternative and gives an
  interval. The recovery study's PyFixest coverage will use CRV3, as every
  PyFixest analysis does.
- **One convergence standard for every engine** (approved criteria
  decisions, made after seeing results): R-hat ≤ 1.01 pass, ≤ 1.05 review,
  above fail; divergences none pass, ≤ 1% review, above fail (any divergence
  indicates possible bias; set knowing it makes hb on business C "Not
  reliable"); minimum bulk ESS ≥ 400 pass, ≥ 100 review, below fail. It
  replaces Meridian's 1.2 / 10 R-hat limits in `get_model_health` and the
  PyMC-Marketing exporter, and applies to older exports too. Two committed
  verdicts changed, both on business C: hb (2.3% divergent) and the pooled
  PyMC-Marketing fit (R-hat 1.093), "Usable with caution" → "Not reliable".
  A refit with tune 1,500 replaced the latter: "Usable with caution".
- **hb model change: half-saturation parameterisation.** The logistic curve
  is described by its half-saturation spend (prior centred on the channel's
  median on-air week, from spend alone) and the effect at that spend. The
  geo spread prior stays HalfNormal(0.2): HalfNormal(0.1) failed the checks
  fixed in advance.
- **PyMC-Marketing on business C uses geo pooling** (config change approved
  by the user, made after seeing results), with `tune` 1,500. The unpooled
  fit is kept in docs/experiments.md as a comparison point.

### Fixed

- Meridian's business C "before" export now has `period_weeks` (104) and
  its adstock draws (TV `alpha_m` 0.52, 90% 0.41 to 0.62). It was
  re-exported from the saved model without refitting, and ROIs, curves and
  every draw match the earlier export exactly. It records 20 divergent
  draws out of 4,000 (0.5%). `pytest -m meridian`: 7 passed, 2 skipped,
  1 strict xfail (the KPI-scaling leak). With Meridian's adstock in,
  `recommend_next_measurement` ranks two engines again, so the bias-ranking
  test that waited on this re-export passes and is no longer an xfail.
- NumPyro chains now run in parallel: JAX gets one CPU device per chain
  before it loads (`numpyro.set_host_device_count` in the timing script).
  Earlier timings ran the chains one after another.
- Meridian on business C failed to build (`promo` doesn't vary across geos,
  so `n_knots = n_time` was unidentifiable); 10 knots fixes it.
- The docs' `compare_models` example said Robyn's sample beats the no-media
  forecast (41% lower MAPE); the real output says it doesn't (9.0% vs 8.7%).
- `design_experiment` counted a flighted channel's off-air weeks. Spend
  came from the last 13 calendar weeks (TV: 6,667 a week against 9,367 on
  air) and each model's response was spread over every week of its period
  (104, not TV's 45 on-air weeks), so go-dark effects came out at about
  0.61 of switch-off ROI × spend. Both now use on-air weeks: the effect per
  unit of spend equals the switch-off ROI. The earlier TV sizing is marked
  superseded in docs/experiments.md.
- A model period given as weekly row dates (2024-07-01/2026-06-22) counted
  as 103.1 weeks instead of 104, so design effects were about 0.8% high.
  Every exporter now writes `period_weeks`, the weeks its totals cover
  (recomputed on re-export from the model's own dates). An export without
  it is read as a calendar range, as before, with a logged warning to
  regenerate it; the length is never guessed from the dates' weekdays.
  Sample A's figures are unchanged.
- PyMC-Marketing's in-sample fit statistics came from an unseeded
  posterior-predictive draw, so each export of a fit differed slightly. The
  draw now uses the fit's own seed (recorded in the saved model; older
  saved models take it from `--config`). Business C's pooled fit re-exported
  with seed 1: national MAPE 2.649% → 2.642%, R² 0.9108 → 0.9112; ROI,
  intervals and curves are unchanged.
- Business C's hb before export now records its health as FAIL ("Not
  reliable"): the same 46 divergent draws (2.3%) under the shared 1%
  divergence standard, not a model change.
- Design outputs now state how many placebo windows the error rests on
  (`reliability.placebo_windows`, a caveat in the summary).

### Known issues

- hb on business C is **"Not reliable"**: 2.3% divergent draws (above the
  1% line), R-hat 1.013. TV airs in the same weeks in every geo at 2.0–2.6×
  its mean spend, so **TV's curve shape is not identifiable from this
  data**; the divergences come from that, not from geo pooling (a pooled
  variant had 4.8%). **No fully converged posterior model of TV exists for
  this data.** The TV go-dark test is designed from TV's return at its
  observed spend level, from the engines that pass health.
- ~~**`design_experiment` ignores carryover**.~~ *Superseded 2026-12-09:*
  designs now run the spend change through each engine's exported adstock
  (see Added). On business C no TV go-dark design of 2 to 5 weeks, with a
  cool-down of 0 to 6, reaches the rule (FPR ≤ 5%, assurance ≥ 80%) under
  Meridian, PyMC-Marketing or the truth. The best, 5 dark weeks with no
  cool-down, reaches 63%, 48% and 9%. Meridian joined after its
  re-export; the grid was rerun with it, and its added expected lift
  raises the ROPE by up to 7%, which moves the other columns slightly
  (truth's best 9.4% → 8.6%).
- **A short go-dark test doesn't measure switch-off ROI.** On business C 4
  dark weeks return 0.61 per unit of spend inside the window and 0.80
  eventually, against a switch-off ROI of 1.30: a short dark period only
  partly drains TV's adstock, and the part drained first is the flat top of
  a concave curve. Calibrating against switch-off ROI would pull every
  engine down; calibration must target each model's prediction of the same
  experiment. The approach per engine is decided for v0.10 (see "Moved to
  v0.10"); no test is registered in v0.9.
- Still reading a curve as a sustained level over a short window: factorial
  designs (`interaction_change`, the main effects), `creative_swap` (ROI ×
  spend × weeks), the design's suggestions (effects scaled with length; now
  suppressed when adstock is used), `recommend_next_measurement` (inherits
  the design; its bias check compares switch-off ROI with an in-window
  test), lift-test calibration rows (`registry`: per-week lift at x → x+Δx,
  read by PyMC-Marketing, hb and Meridian as a sustained change) and
  PyMC-Marketing ROAS rows (`calibrate.roas_rows`), and hb's factorial
  synergy likelihood (`lift_per_week`).
- hb's totals with a holdout cover its analysis period, holdout weeks
  included, unlike the other engines (a strict xfail; v0.9.1).
- Three strict xfails watch known issues, all in opt-in markers, so the
  default run shows none: `test_hb_fit` (hb's holdout window, `-m hb`),
  `test_meridian_fit` (the KPI-scaling leak, `-m meridian`) and
  `test_robyn_fit` (Robyn's holdout leak, `-m robyn`). "0 xfailed" in the
  default run doesn't mean they are fixed. ~~A fourth, the bias ranking in
  `test_experiments`, waited on Meridian's re-export.~~ *Superseded
  2026-12-09:* it passes now (see Fixed).
- ~~No TV go-dark design on business C reaches 80% assurance.~~ That
  finding came from the off-air weeks bug (see Fixed); the carryover issue
  above is separate.
- The TV test can't separate Meridian's TV estimate (1.33) from
  PyMC-Marketing's (1.04): at most 50% with business C's 16 geos. It
  answers "does TV pay back?", and would barely narrow either interval.
- The committed hb fit on business C predates half-saturation (v0.8's
  `lam` parameterisation). It was re-exported to add the new labels and is
  marked superseded (`notes.model_version`); `design_experiment` warns if
  it's used. ~~The TV test design waits for the half-saturation refit,
  after the recovery tests pass.~~ *Superseded 2026-12-09:* no TV test is
  registered in v0.9, and the calibrated arms moved to v0.10.
- **Per-geo differences are weakly identified at ~25% noise under either
  prior** (sample B, noise sd 0.25 on the log scale): fitted geo deviations
  don't track the true ones. hb's per-region figures carry a note saying
  regional differences may not be distinguishable.
- **Curve shapes are usually only weakly identified at realistic noise**,
  even with varied spend (sample B).
- The README and docs screenshots still show Meridian's TV ROI as 1.20; they
  need retaking from the deployed dashboard.
- PyMC-Marketing on business C overstates search (7.0 against a true 3.6)
  while hb understates it (1.7): search follows the season, and models that
  fit the season differently credit search differently. Pooling didn't fix
  it: the pooled fit (tune 1,500, "Usable with caution") puts search at 8.98
  and moves social, which isn't confounded, from 3.15 to 5.56 (truth 2.00).
  The first pooled fit (tune 500) didn't converge and is kept out.
- ~~Meridian's business C "before" arm needs a re-export off this machine to
  gain `period_weeks` and adstock draws; until then it's left out of
  carryover designs.~~ *Superseded 2026-12-09:* re-exported (see Fixed).
  (Its data-only and calibrated arms moved to v0.10.)
- CausalPy's intervals looked too narrow on one simulated test; the recovery
  study will measure it.

## [0.8.0] - 2026-12-06

### Added

- The hb engine: Rapid MMM's own hierarchical Bayesian model in PyMC, with
  geo-level curves, estimated synergies, creative effectiveness and health
  checks; a `geo` argument on the tools, `get_creative_effectiveness`, and a
  dataset switcher in the dashboard.
- Data fingerprints on every export; comparisons refuse models fitted on
  different data.
- Sample business B, simulated from known parameters.
- A 50-dataset coverage study: every parameter's 90% coverage is consistent
  with nominal.

### Fixed

- hb leaked about 0.4% of the holdout through its outcome scaling.
- PyMC-Marketing holdout predictions are now seeded.

### Known issues

- Robyn 3.12.1 and Meridian 2.2.2 leak the holdout inside the engine; their
  figures are labelled "not a clean holdout".

## [0.7.0] - 2026-12-06

### Added

- A no-media ARIMA benchmark (`rapid-mmm-benchmark-arima`) and "what media
  adds" in model health and the comparison.
- An MTA cross-check (`rapid-mmm-import-mta`, `get_mta_crosscheck`), never
  part of the verdicts.
- `holdout_predictions.csv` from every exporter; an Other evidence tab.

### Fixed

- v0.6.1: the optimiser tab's "No limit" option; knock-on budget conflicts
  merged into one sentence; Robyn's spread read as a range.

## [0.6.0] - 2026-12-06

### Added

- Robyn as a third engine, through `Rscript`; its draws are model-selection
  spread, reported as a range.
- A risk-aware optimiser (`objective: "p10"`, `min_prob_gain`).
- Smooth monotone (PCHIP) response curves, with non-concave curves flagged.
- Pairwise verdicts and an outlier in `compare_models`.

## [0.5.0] - 2026-12-06

### Added

- A static dashboard (`rapid-mmm-dashboard`) on GitHub Pages, with the
  scenario maths ported to JavaScript and a Node parity test.

## [0.4.0] - 2026-12-06

### Added

- A PyMC-Marketing exporter, several models at once (`list_models`) and
  `compare_models`.

### Changed

- Sample data moved to `data/meridian_sample/` and `data/pymc_sample/`.
- `get_model_health` returns `status` and `status_summary`.

## [0.3.0] - 2026-12-06

### Added

- `get_model_health`, holdouts and lift-test calibration for Meridian,
  verified against Meridian's own `Analyzer`.

## [0.2.0] - 2026-12-06

### Added

- Credible intervals, channel synergies, `optimize_budget`, and Meridian fit
  and export commands.

[0.9.0]: https://github.com/dataloton/rapid-mmm/compare/v0.8.0...release-v0.9
[0.8.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.8.0
[0.7.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.7.0
[0.6.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.6.0
[0.5.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.5.0
[0.4.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.4.0
[0.3.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.3.0
[0.2.0]: https://github.com/dataloton/rapid-mmm/releases/tag/v0.2.0
