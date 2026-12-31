# Rapid MMM

**Rapid MMM is the layer that makes your marketing mix models
accountable: it compares engines, grades the evidence behind each answer,
and closes the loop with experiments.**

It is a local [MCP](https://modelcontextprotocol.io) server, so Claude
Desktop, Claude Code or any other MCP client can use it. It runs on your
machine, with no account and no hosted service: your data and model files
stay where they are.

- **Every engine you fit, one view.** Meridian, PyMC-Marketing, Robyn and
  Rapid MMM's own engine export to one format, so the same questions get
  the same kind of answer from each, side by side.
- **It tells you what to trust.** Every channel gets a grade, and where
  the evidence is weak, it designs the test that would settle it.
- **A sample comes with it.** The package ships a made-up business with
  three fitted models, so every tool works before you bring your own data.

## Quick start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/),
then, in PowerShell or a terminal:

```
uv tool install --python 3.13 "rapid-mmm[standard]"
rapid-mmm doctor
rapid-mmm start
rapid-mmm connect claude-desktop
```

`[standard]` brings two engines (hb and PyMC-Marketing), the no-media
forecast to compare them with, and the client report. Fitting needs 8 GB of memory at least; 16 GB is recommended. To
add Google Meridian, run `rapid-mmm setup meridian`.

`doctor` says what is installed and what this computer can't run. `start`
opens the setup wizard, a page in your browser that only this computer can
reach. It has an example dashboard, and it takes you from a weekly CSV to
the commands that fit your models. `connect` adds the server to Claude
Desktop after showing you the change. Then ask, for example, "Do our models
agree on TV?" or "How far can I trust these models?". Rapid MMM needs
Python 3.12 or later; Python 3.13 is the newest on which every engine
installs.

## New in 0.12.3

- **National data works in the data check:** one row per week, with no
  region column.
- **No talk of regions the data don't have:** on national or one-region
  data, the report and dashboard say "from week to week", not "within
  regions". Run `grade_models` again to update an existing dashboard.
- **A region coded `NA` is a region.** If you fitted PyMC-Marketing or
  Meridian on data with one, refit it.
- **`rapid-mmm init`** names every column it leaves out, and no longer
  offers a competitor's spend as your own media.
- **`rapid-mmm doctor`** shows this computer's memory and free disk space.

## More

- [Full README](https://github.com/dataloton/rapid-mmm/blob/v0.12.3/README.md):
  install options, tools, sample data and an example conversation
- [Documentation](https://github.com/dataloton/rapid-mmm/tree/v0.12.3/docs)
  and the [changelog](https://github.com/dataloton/rapid-mmm/blob/v0.12.3/CHANGELOG.md)
- [Live dashboard](https://dataloton.github.io/rapid-mmm/) on synthetic data

Listed in the MCP Registry as:

mcp-name: io.github.dataloton/rapid-mmm
