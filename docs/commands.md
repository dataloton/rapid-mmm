# The `rapid-mmm` command

One command, with a subcommand for each thing to do. Back to the
[README](../README.md).

```
rapid-mmm                 the list of subcommands ("New here? Run: rapid-mmm start")
rapid-mmm start           a first look: this computer, the sample models, what to do next
rapid-mmm doctor          what's installed, what works here, and what to fix
rapid-mmm sample          the sample's four engines compared and graded, with no fitting
rapid-mmm --version
```

Every subcommand:

- answers `--help` with the extra it needs, an example and a link to its
  section here;
- reports a failure as what happened, why and what to do, never a
  traceback (`--debug` shows it);
- ends by saying what it made, with full paths, and the next step.

The older commands (`rapid-mmm-report`, `rapid-mmm-dashboard` and the
rest) still work.

## start

```powershell
rapid-mmm start
```

A first look, in two steps and under a minute, with nothing fitted:

1. **This computer:** `doctor` in a few lines, and anything to fix with
   its command.
2. **The sample models:** what `rapid-mmm sample` shows.

It ends with the two ways on: connect an AI app
(`rapid-mmm connect claude-desktop`, `claude-code` or `cursor`) and ask
it about the models, or set up your own data (`rapid-mmm init`). A
doctor finding doesn't stop it; the exit status is doctor's.

## sample

```powershell
rapid-mmm sample
```

The bundled sample is business C, a made-up business with four engines
fitted on the same weekly data. The command shows:

- each model's engine and health verdict;
- for each channel, every model's ROI with its interval, whether the
  models agree, and why;
- the comparison's summary in plain words;
- the evidence grades (A to D) per channel, with what would raise each.

Nothing is fitted and no engine is loaded: the figures are the saved
results, through the same functions as the `compare_models` and
`grade_models` tools. It always shows the sample, whatever `MMM_DATA_DIR`
or `MMM_MODELS` point at.

The grades need numpy and pandas (the `diagnose` extra) and take about
15 seconds. Without the extra the comparison still shows, and the grades
are listed as left out with the install command. The grade files
(`grades.json`, `grades_summary.md`) go to rapid-mmm's user folder, never
beside the sample.

## doctor

```powershell
rapid-mmm doctor
```

Read-only. It reports, each with the exact command for any gap:

- the version, the Python it runs on, and how it was installed (uv tool,
  pipx, uv pip or pip), since the install command differs for each;
- where the `rapid-mmm` command is, and whether typing `rapid-mmm` finds
  it (PATH);
- each engine and extra as **ready**, **not installed** (with the install
  command for this installation) or **can't run here**, with the reason
  and the way round it: an engine whose packages don't install on this
  Python, or Meridian on a CPU without AVX2;
- R for Robyn: where `Rscript` is and Robyn's version, or what to install;
- where the models come from (`MMM_MODELS`, `MMM_DATA_DIR` or the bundled
  sample) and whether they load;
- rapid-mmm's user folder, its error logs and the experiment registry,
  and whether each can be written to.

A gap never stops it. The exit status is 1 only when the core can't
work: an unsupported Python, models that don't load, or a user folder
that can't be written to.

`rapid-mmm doctor --report` also writes the findings and the last error
log to one file in the user folder, to attach to an
[issue](https://github.com/dataloton/rapid-mmm/issues). The file holds
folder paths from your computer, so read it before sending it.

When rapid-mmm runs from a source checkout that isn't installed in the
Python running it, there is no installed metadata to read. doctor says so
and looks for each extra's packages instead.
