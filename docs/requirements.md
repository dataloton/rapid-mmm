# Requirements

What Rapid MMM needs on your computer, engine by engine. Back to the
[README](../README.md). To see what *your* computer has, run:

```powershell
rapid-mmm doctor
```

It changes nothing, and ends with which engines are ready, which aren't,
and how to fix each.

Every fact here comes from the code, from a package's own published files
or documentation, or from a measurement on a named computer. **Untested**
means just that: it may work, and I haven't tried it. Checked 2026-12-24.

## In short

- **To read results** (the server, dashboard and report): Python 3.12 or
  later, on any recent Windows, macOS or Linux computer.
- **To fit models: set up two engines.** hb and PyMC-Marketing are the
  simplest pair, because they need only Python. One install brings both,
  with the report:

  ```powershell
  uv tool install --python 3.13 "rapid-mmm[standard]"
  ```

  On Python 3.15 this installs hb without PyMC-Marketing, which has no
  packages for it yet. The `--python 3.13` above avoids that.

- **Memory: 8 GB is the minimum, 16 GB is recommended.** With 8 GB, fit one
  engine at a time with other apps closed ([why](#memory)).
- **Meridian** needs an AVX2 processor, or Google Colab. **Robyn** needs R.

| | hb | PyMC-Marketing | Meridian | Robyn |
|---|---|---|---|---|
| Python | 3.12 to 3.15 | 3.12 to 3.14 | 3.12 or 3.13 | 3.12 to 3.15, beside R 4.x |
| Processor | any 64-bit | any 64-bit | AVX2, on Intel and AMD | any 64-bit |
| [Install size](#disk) | 0.4 GB | 0.5 GB | 2.2 GB | 0.9 GB, R included |
| [Peak memory](#memory), business F | 1.3 GB | 3.4 GB | 1.6 GB | not recorded |
| [Time](#time), business F | 5 minutes | 13 to 19 minutes | 14 to 18 minutes | 17 minutes |
| Set it up | in `[standard]` | in `[standard]` | `rapid-mmm setup meridian`, or [Colab](#meridian) | [R first](#robyn), then `rapid-mmm setup robyn` |

### Why two engines

A grade says how far to trust a result, and part of that is whether
independent models agree. With one engine there is nothing to compare, so
**no grade can go above "Likely" (B)**. Today a separate rule holds it
lower still, at "Unclear" (C), because a check that couldn't be done never
helps a grade. The report, dashboard, PowerPoint and budget answers then say
"One model: agreement not checked" wherever they show a grade. Two fits of
the same engine count as one ([decision](DECISIONS.md#two-engines-are-the-minimum-for-more-than-likely-2026-12-23)).

## By operating system

| | Works once installed | Needs an extra step | Not supported |
|---|---|---|---|
| **Windows 10 and 11, Intel or AMD** | server, dashboard, report, hb, PyMC-Marketing | Robyn (install R); Meridian (AVX2, or Colab) | |
| **Windows on ARM** (untested) | probably the server, dashboard and report | hb and PyMC-Marketing: PyTensor has no compiled ARM package, only a plain Python one | Meridian: no JAX or TensorFlow package. Use Colab |
| **macOS on Apple Silicon** (untested) | server, dashboard, report, hb, PyMC-Marketing, Meridian | Robyn (install R) | |
| **macOS on Intel** (untested) | dashboard and report | the server: the newest `cryptography`, which it installs, has no Intel Mac package | hb and PyMC-Marketing (no current numba package) and Meridian (no JAX or TensorFlow package) |
| **Linux, x86_64** | server, dashboard, report, hb, PyMC-Marketing | Robyn (install R); Meridian (AVX2, or Colab) | |
| **Linux, ARM64** (untested) | server, dashboard, report, hb, Meridian | PyMC-Marketing and hb use PyTensor's plain Python package; Robyn (install R) | |

- **Tested automatically** on every change: the core on Ubuntu and
  Windows with Python 3.12 to 3.15 (`.github/workflows/tests.yml`). The
  engines aren't fitted there. No Mac is tested.
- **Fitted for real:** hb, PyMC-Marketing and Robyn on Windows 10 (Intel
  and AMD builds, on an AMD processor), Meridian on Linux and Colab, and
  once on that Windows computer in [a test](#processor).
- **"No package"** means PyPI has no ready-made file for that system, so
  an install would try to build from source, and usually fail.

## Hardware

### Processor

Any 64-bit Intel, AMD or ARM processor runs the server. No engine needs a
graphics card.

**AVX2** is a set of processor instructions that Intel added in 2013 and AMD
in 2015. Only Meridian needs it, and only on Intel and AMD: its ARM builds
don't use it. The requirement comes from two libraries under Meridian:

| Library | What it needs | Source |
|---|---|---|
| jaxlib 0.12.0 or later (October 2026) | AVX2 and FMA; stops with "built using AVX2 instructions" | [JAX changelog](https://github.com/jax-ml/jax/blob/main/CHANGELOG.md) |
| jaxlib before 0.12.0 | AVX | [JAX's build settings](https://github.com/jax-ml/jax/blob/jax-v0.11.1/.bazelrc) |
| TensorFlow 2.21 | AVX | [TensorFlow install page](https://www.tensorflow.org/install/pip) |

So the version of jaxlib decides it. **Rapid MMM itself still asks for
AVX2,** and `rapid-mmm-fit` stops without it, whichever jaxlib is installed.

I tested whether that is stricter than it has to be. On 2026-12-24
Meridian 2.2.2 fitted business F on a laptop with AVX and no AVX2, with
that check skipped, jaxlib 0.11.2 and a current Microsoft C++ runtime. Its
four returns were within 0.3% of the same fit on Colab, with the same
health verdict. jaxlib 0.12.2 stopped on the same laptop. Until Rapid MMM
supports that route, use Colab.

**On Windows, Meridian also needs a current Microsoft Visual C++ runtime,**
with or without AVX2. With version 14.22 (2019), jaxlib and TensorFlow
failed with "DLL initialization routine failed". With 14.51 they loaded.
I don't know the oldest version that works. Microsoft has
[the current one](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist).
To see yours, in PowerShell:

```powershell
(Get-Item C:\Windows\System32\msvcp140.dll).VersionInfo.FileVersion
```

PyMC's optional JAX samplers (NumPyro, BlackJAX) need the same as jaxlib.
Rapid MMM never uses them unless a config asks for one with
`sampling.nuts_sampler`; if it can't run, the fit goes back to PyMC's own
sampler and says so (`src/rapid_mmm/speed.py`).

**To check for AVX2:**

- **Windows** (10 version 2004 or later), in PowerShell; `True` means yes:

  ```powershell
  (Add-Type -MemberDefinition '[DllImport("kernel32.dll")] public static extern bool IsProcessorFeaturePresent(uint f);' -Name Cpu -Namespace Win32 -PassThru)::IsProcessorFeaturePresent(40)
  ```

- **macOS on Intel;** `1` means yes. Apple Silicon doesn't need it:

  ```bash
  sysctl -n hw.optional.avx2_0
  ```

- **Linux;** any output means yes:

  ```bash
  grep -m1 -o avx2 /proc/cpuinfo
  ```

`rapid-mmm doctor` runs the same checks.

### Memory

| | |
|---|---|
| Minimum | 8 GB, fitting **one engine at a time**, with other apps closed |
| Recommended | 16 GB |

**PyMC-Marketing sets this:** its fit of business F peaked at 3.4 GB.

I measured the most memory each fit held at once, on 2026-12-24, on the
8 GB laptop [below](#time):

| Engine | Its peak | Least memory left free on the laptop |
|---|---|---|
| hb | 1.3 GB | 2.2 GB |
| PyMC-Marketing | 3.4 GB | 0.36 GB |
| Meridian 2.2.2 | 1.6 GB, in [the test above](#processor); its Colab run recorded none | 1.3 GB |
| Robyn | not recorded in its run | |

Windows and other programs already used about 5 GB before each fit, so
PyMC-Marketing only just fitted. That is why 8 GB means one engine at a
time, and why I recommend 16 GB.

On an 8 GB computer a third fit running at the same time ran out of memory
([what happened](learnings/tooling.md#memory-at-most-two-fits-at-once)).
More regions, weeks and channels need more: business F is 12 regions, 156
weeks and 4 channels.

### Disk

**Installs.** I measured each in a new environment on 2026-12-24, on the
same laptop with Python 3.13 and an empty download cache. Every one
includes Rapid MMM itself:

| Engine | Size on disk | Time to install |
|---|---|---|
| hb | 0.4 GB | 38 seconds |
| PyMC-Marketing | 0.5 GB | 48 seconds |
| Meridian 2.2.2 | 2.2 GB | 2 minutes 24 seconds |
| Robyn | 0.9 GB: R 0.2, its packages 0.4, the Python side 0.3 | not timed |

The Robyn figure is the laptop's existing install, so its packages may
include some that Robyn doesn't need. The times depend on your connection.

**Your work.** The sample businesses, with their data, model exports and
reports, take 6 MB (business F) to 37 MB (business D). A **saved PyMC-Marketing
model** is much larger: 0.7 GB for one fit of business F, kept beside its
export as `pymc_model.nc`.

**Free space I recommend:** 5 GB for hb and PyMC-Marketing, 10 GB for all
four. That leaves room for a few saved models.

### Time

One fit of business F with its committed config:

| Engine | Time | Computer |
|---|---|---|
| hb | 5 to 6 minutes; 13 to 18 with longer sampling | Laptop: AMD FX-9590 (2013), 8 GB, Windows 10 |
| PyMC-Marketing | 13 minutes on 2026-12-24; 17 to 19 in earlier runs | the same laptop |
| Robyn 3.12.1 | 17 minutes (2,000 iterations × 5 trials, one core) | the same laptop, R 4.6.2 |
| Meridian 2.2.2 (2,000 tuning steps, two seasonal controls) | 14 minutes to fit | Google Colab, processor only |
| The same | 18 minutes in all, 17 of them fitting | the same laptop, in [the test above](#processor) |

Loading an engine takes time too. After a new install, PyMC-Marketing
took 18 seconds to load on that laptop, and PyMC (for hb) 7.

## Software

### Operating system

| | Oldest version the engines' packages allow | Why |
|---|---|---|
| Windows | Windows 10, 64-bit | AVX2 can be checked from version 2004 on |
| macOS | 12 (Monterey), Apple Silicon | numba, SciPy and TensorFlow |
| Linux | glibc 2.27, for example Ubuntu 18.04 or Debian 10; 2.28 for PyMC-Marketing | numba, SciPy and jaxlib; h5py |

These are read from the packages' file names on
[PyPI](https://pypi.org), not tried on each system. Linux without glibc
(Alpine) is untested. I use Windows 10. Windows 11 is untested by hand.

### Python

- **3.12 or later.** 3.13 is the best choice: every engine's extra installs
  on it.
- **uv** or **pip** both work. uv also installs Python for you.
- **`uvx rapid-mmm doctor`** checks a computer without installing anything
  for good.
- Meridian and PyMC-Marketing can't share an environment, since they need
  different versions of ArviZ. `rapid-mmm setup meridian` makes Meridian's.

### A C compiler: not needed

PyMC and PyMC-Marketing build their models with PyTensor. Since
[version 3.0](https://github.com/pymc-devs/pytensor/releases/tag/rel-3.0.0)
(May 2026) PyTensor compiles them with Numba, which installs with it and
needs no compiler.

- **A clean Windows has no C compiler,** and PyTensor then prints
  "g++ not available". You can ignore it.
- **The [times above](#time) were measured without one.** I didn't time a fit with a
  compiler: the laptop has none, and PyTensor's default wouldn't use it.
- **PyTensor before 3.0** did use one, and was slow without it. If you
  have an older version, update it rather than adding a compiler.

If you want one anyway:

| System | How |
|---|---|
| Windows | `conda install gxx`, in a conda environment (what PyTensor's own message suggests) |
| macOS | `xcode-select --install` |
| Linux | your system's `g++` package, for example `sudo apt install g++` |

None of the three is needed or tested here.

### hb

Rapid MMM's own engine. It is a PyMC model, so it runs through PyTensor and
Numba, needs no particular processor, and uses PyMC's own sampler.
`[standard]` includes it. `rapid-mmm setup hb` puts it in an environment of
its own instead.

### PyMC-Marketing

`[standard]` includes it, beside hb. Its own extra is `rapid-mmm[pymc]`
(PyMC-Marketing 1.5 or later, below 2). It can't share an environment with
Meridian or CausalPy. `rapid-mmm setup pymc` puts it in an environment of
its own instead.

### Meridian

The extra is `rapid-mmm[meridian]`. It accepts Meridian 2.0 up to, but not
including, 2.4. **2.2.2 and 2.3.0 are the versions tested:** the two
exported one saved fit with the same numbers
([details](learnings/tooling.md#meridian-23-one-saved-fit-exported-by-both-versions)).

```powershell
rapid-mmm setup meridian
```

Google recommends a graphics card ([its
README](https://github.com/google/meridian/blob/v2.2.2/README.md)). It
isn't required: the times above are without one.

**Without AVX2, use Google Colab.** It needs a Google account.

1. Open
   [`examples/meridian_business_f/meridian_business_f.ipynb`](../examples/meridian_business_f/meridian_business_f.ipynb)
   in Colab.
2. In the settings cell, set `SOURCE = "github"`. `SEASONAL_CONTROLS`,
   `TARGET_ACCEPT` and `TUNE` change the model and the sampler, and
   `USE_GPU` uses a graphics card
   ([what each does](../examples/meridian_business_f/README.md)).
3. Run every cell, and download the zip it makes.
4. Unzip it at the top of the repository, and add the export's folder to
   `models.json` by hand.

This notebook fits the sample, business F. For your own data, copy it and
change the config and data it names. Your data is then in your Google
account, so check that you're allowed to put it there.

### Robyn

Robyn runs in R. Rapid MMM starts it, and never installs R for you.

1. Install **R 4.x** from [CRAN](https://cran.r-project.org). Robyn needs
   [4.0 or later](https://cran.r-project.org/package=Robyn); 4.6.2 is the
   version tested.
2. In R, run `install.packages("Robyn")`. **3.12.1** is the version tested.
3. `rapid-mmm setup robyn` adds its Python side: Robyn calls a Python
   package, nevergrad, through R's reticulate. The setup prints the fit
   command, with the `--python` it needs.

**Rapid MMM must be able to start `Rscript`.** It looks at `--rscript`, then
the `RSCRIPT` setting, then PATH, then `C:\Program Files\R`. If R came from
an app store, or works only from its own window, `Rscript` may not start
from a terminal. Check with:

```powershell
Rscript --version
```

If that fails, install R from CRAN, or set `RSCRIPT` to the full path.

### Reports and the dashboard

`[standard]` includes the report. To make reports without any engine:

```powershell
uv tool install --python 3.13 "rapid-mmm[diagnose,report]"
```

| Output | To make it | To open it |
|---|---|---|
| Dashboard, HTML report | nothing more | any current browser |
| PDF | ReportLab, in the extra. No browser or other program | any PDF reader |
| PowerPoint | python-pptx, in the extra. No PowerPoint | PowerPoint or LibreOffice |

- **Fonts:** the Inter font comes with Rapid MMM. The HTML and PDF carry it
  inside them. The PowerPoint only names it, so a computer without Inter
  shows another font.
- **No font is downloaded.** English and French, the two languages today,
  both use Inter.

### The AI app

The server runs on your computer and is started by the app. It works with
any app that can start a local MCP server.

```powershell
rapid-mmm connect claude-desktop
```

This writes the app's config file for you; `claude-code` and `cursor` work
the same way ([where each file is](commands.md#connect)).

### Network

| When | What it reaches |
|---|---|
| Installing | [PyPI](https://pypi.org); [CRAN](https://cran.r-project.org) for Robyn; GitHub, when uv installs Python |
| Viewing the dashboard | jsdelivr.net, for the chart library |
| Colab | Google, with your account |

**Works offline once installed:** fitting, the server, grading, the report
and building the dashboard. An offline dashboard shows its tables without
the charts. Your AI app needs its own connection, and what the server
answers goes to that app.

Rapid MMM itself sends nothing anywhere.
