# Every engine, on any computer (0.13)

Status: **agreed on 2026-12-24. No code is written.** The answers are in
[Decisions](#decisions) at the end. Facts about other people's
software were read on 2026-12-23 from the pages linked beside them. "Not
measured" and "not confirmed" mean exactly that.

## The problem

Rapid MMM compares engines, and with one engine there is nothing to
compare. Today most people can install two of the four easily:

- hb and PyMC-Marketing need only Python;
- Meridian needs a processor with AVX2 (as Rapid MMM stands; see B5);
- Robyn needs R, its packages and a separate Python package.

This plan makes all four reachable from any computer, without sending a
client's data anywhere the user didn't set up.

## What `run` does today

**There is no `rapid-mmm run`.** Each engine has its own fit command, and
one existing command fits several: `rapid-mmm schedule run NAME`
(`cli/refresh.py`), which needs `rapid-mmm schedule add` first.

| | hb | PyMC-Marketing | Meridian | Robyn |
|---|---|---|---|---|
| Fit command | `rapid-mmm-fit-hb` | `rapid-mmm-fit-pymc` | `rapid-mmm-fit` | `rapid-mmm-fit-robyn` |
| Config `init` writes | yes | yes | yes | yes |
| Where it is looked for | `.venv-hb`, then beside `rapid-mmm` | `.venv-pymc`, then beside `rapid-mmm` | `.venv-meridian`, then beside `rapid-mmm` | `.venv-robyn`, then beside `rapid-mmm`; R by `find_rscript` |
| If it can't run | the extra is named | the extra is named | stops before loading when AVX2 is missing | stops naming R, Robyn or nevergrad |
| Exports the shared format | yes | yes | yes | yes |

What `schedule run` does with several engines:

1. It takes the engines that have a config **and** an export already. One
   with a config that was never fitted is left out, with a message
   (`schedule.chosen`). So the first fit of each engine is always by hand.
2. It fits them one at a time, in the order Meridian, PyMC-Marketing,
   Robyn, hb, and only where the data, config or command changed.
3. One engine that fails stops the whole refresh, and everything goes back
   as it was. Finished fits are kept in the work folder for the next try.
4. It grades again only if the run file already has grades.

Which engines were left out is said on screen at `schedule add`. It
isn't stored in the grades, the report or the dashboard.

## What I recommend, in order

| # | Part | Why this order |
|---|---|---|
| 1 | B1, the install plan; B2, `rapid-mmm run` | Everything else plugs into `run`'s list of engines and reasons |
| 2 | B6, Robyn's setup; from B5, Meridian with an older jaxlib | Both work on the user's own computer, and need no account |
| 3 | B3, the Colab handoff | Reaches Meridian on any computer for free; its bundle and fingerprint check are what B5 reuses |
| 4 | B4, the image | Runs every engine and the MCP server without installing them; the remote runner needs it later |
| After 0.13 | B5, the remote runner | The most setup for the user, and the fewest people who need it |

## B1. A plan before installing

`uvx rapid-mmm doctor` already runs without an install, and 0.12.2 ends it
with what is ready, what isn't and the fix. It doesn't yet say how large a
step each fix is.

**Options**
- **a.** `doctor` prints a plan per engine: the commands, the download and
  disk size, whether an administrator is asked for, and the time.
- **b.** A new `rapid-mmm plan` command.
- **c.** `setup` with no engine works the plan out and offers it.

**Recommendation: a and c.** `doctor --plan` prints it and changes
nothing. `rapid-mmm setup` with no engine prints the same plan, asks
once, then runs it. Both read one function, so they can't disagree. `setup
<engine>` stays as it is. The plan's default is hb and PyMC-Marketing.
Meridian appears only where it can run, otherwise as "use Colab". Robyn is
listed last, as the largest install.

**Risks**
- Sizes go stale. They come from a dated table that a scheduled CI install
  rewrites, and the plan prints the date.
- `uvx` runs from a temporary environment, so `setup` must never install
  into it. It already makes separate environments.

**Tests**
- Each combination of system, processor, Python and R gives the plan
  written down for it (a table of cases, with the seams `doctor`'s tests
  already replace).
- `--plan` starts no installer.
- Answering "no" changes nothing.

## B2. `rapid-mmm run`

**Options**
- **a.** A new `rapid-mmm run`, sharing `schedule run`'s code.
- **b.** Let `schedule run` work without a schedule.

**Recommendation: a.** `rapid-mmm run --models FOLDER` does the data
check, every engine that has a config and can run here, the grades, the
report and the dashboard. `schedule run` becomes the same function with
its saved settings. The rules:

1. **Every available engine is fitted by default,** including one that was
   never fitted.
2. **Leaving one out is explicit:** `"engines": {"robyn": {"skip": "why"}}`
   in the models folder's `run.json`. The reason is required. There is no
   flag for it, because a flag leaves no record.
3. **One engine failing doesn't throw the others away.** `run` keeps the
   fits that worked and says which failed. This differs from `schedule
   run`, which **stays all-or-nothing** (decided): nobody is watching a
   scheduled refresh, and replacing three models of four would change
   grades for a reason that isn't in the data.
4. **One heavy fit at a time** when memory is under 16 GB.
5. **Every engine gets a line, in every place the grades are shown.** The
   record goes in `grades.json`:

   ```json
   "engines": {
     "hb":       {"took_part": true},
     "pymc":     {"took_part": true},
     "meridian": {"took_part": false, "why": "no_avx2"},
     "robyn":    {"took_part": false, "why": "skipped", "said": "one region only"}
   }
   ```

   `why` is one of a fixed list (`not_installed`, `no_avx2`,
   `python_version`, `no_r`, `failed`, `unhealthy`, `other_data`,
   `skipped`), so each has a reviewed sentence in every language. `said` is
   the user's own text and is shown as written.

**Risks**
- An engine that fits badly pulls grades down. On business F, adding
  Robyn as configured would take three channels from B to C and one to D
  (branch `v0.12.2-robyn-business-f`). That is the comparison working, but
  people will ask why their grades fell when they installed something. The
  engines line and the reason both have to be on the page.
- People may drop the engine that disagrees. The report shows a skipped
  engine and its reason for that case.
- Total time. Adding up the logged times on business F (hb 6 minutes,
  PyMC-Marketing 18, Robyn 17, and Meridian 14 on Colab), all four take
  about 55 minutes one after another.

**Tests**
- Four stand-in fit commands: each subset available, each failing, each
  skipped; the record, the report, the dashboard and the PowerPoint all
  name every engine.
- A `skip` with no reason is refused.
- No engine can be absent from the record without a reason (a property
  test over all combinations).
- Committed samples keep their grades.

## B3. The Colab handoff

Today: copy the code or a zip into a notebook, change its settings cell,
run it, download a zip and unpack it at the repository's root. The
notebook is written for business F.

**Recommendation**

`rapid-mmm colab prepare --engine meridian` writes one folder:

| File | What it holds |
|---|---|
| `rapid-mmm-bundle.zip` | the data the config reads, the config, and `bundle.json` |
| `rapid_mmm_meridian.ipynb` | a notebook that installs exact versions (rapid-mmm, Meridian 2.2.2, and every other package from a lock file), asks for the bundle, fits, and offers the results |

`bundle.json` holds the data's fingerprint, the config's hash, the
versions and a random bundle id. The user uploads the bundle in their own
Google account.

`rapid-mmm colab import results.zip` accepts a fit only if:

1. the bundle id is one this folder prepared;
2. the export's data fingerprint equals the **current** data file's;
3. the config hash equals the **current** config's;
4. the file names are the export format's own, with no path that leaves
   the folder, no link and a size limit;
5. the export loads and its health is read, as for a local fit.

Otherwise it says which check failed and changes nothing. The two hashes
exist already: every fit writes `fit_identity` (`export_common.
record_fit_identity`). A saved model isn't loaded on import, since some
formats can run code when opened.

**What this proves, and what it doesn't.** It shows the results belong to
this data and config. It doesn't prove nobody edited them.

**Column names.** Data leaves the computer only when the user uploads it.
`prepare` says so and lists the columns first. An option to rename
channels to `channel_1…` and scale the money is possible, and should wait
until someone asks.

**Later options, checked now**

| Option | Does it exist? | Verdict |
|---|---|---|
| Drive sync | Through the Drive API, with a sign-in | Later. It needs an OAuth app and broad file access to save one download and one upload |
| Colab Enterprise's execution API | **Yes.** `projects.locations.notebookExecutionJobs` (`create`, `get`, `list`, `delete`), and `gcloud colab executions create`; the notebook can be sent directly or from Cloud Storage, and results go to Cloud Storage ([REST](https://docs.cloud.google.com/vertex-ai/docs/reference/rest/v1/projects.locations.notebookExecutionJobs), [gcloud](https://docs.cloud.google.com/sdk/gcloud/reference/colab/executions/create)) | Later, if at all. It needs a Google Cloud project with billing, and someone who has one is better served by B5 |
| Ordinary Colab, run from a command | Google published a [Colab CLI](https://github.com/googlecolab/google-colab-cli) on 2026-06-05. Linux and macOS only | Watch it. Whether free accounts may use it isn't stated, and Windows isn't supported. I found no documented public REST API |

**Risks**
- Colab changes its Python and packages. The notebook makes its own
  environment from the lock file, and the weekly workflow in B5 runs the
  same lock.
- The free tier can disconnect. The notebook offers the results as soon as
  the fit is saved.

**Tests**
- Round trip with a stand-in fit: prepare, fake results, import.
- One changed byte in the data, the config or the bundle id is refused,
  and the folder is unchanged.
- A zip with `../`, an absolute path, a link or an oversized file is
  refused.
- The notebook runs from top to bottom in CI with sampling set very low.

## B4. One image with all four engines

**One environment can't hold all four.** Meridian 2.2.2 needs ArviZ below
0.20 ([PyPI](https://pypi.org/pypi/google-meridian/2.2.2/json)) and
PyMC-Marketing needs a newer one. `pyproject.toml` already declares them in
conflict. So the image has the layout `rapid-mmm setup` makes: the server
and report, plus `.venv-hb`, `.venv-pymc`, `.venv-meridian` and
`.venv-robyn`, with R beside them.

**Options**
- **a.** One image with everything.
- **b.** One image per engine, and a small one for the server.
- **c.** One Dockerfile with a target per engine, and an `all` target.

**Recommendation: c, publishing `all` and `server`.** One file keeps the
versions together. The server image stays small for someone who only reads
results.

**x86_64 and ARM64**

| Package | Linux x86_64 | Linux ARM64 |
|---|---|---|
| jaxlib 0.12.2 | glibc 2.27+ | glibc 2.27+ |
| TensorFlow 2.21 | wheel | wheel |
| numba, llvmlite | glibc 2.27+ | glibc 2.27+ |
| PyTensor 3.4.1 | glibc 2.17+ | no compiled wheel; a pure-Python one |
| Robyn 3.12.1 | binary ([Posit Package Manager](https://packagemanager.posit.co/__docs__/admin/serving-binaries.html)) | binaries served for ARM64; Robyn itself not confirmed |

(PyPI's own file lists, read 2026-12-23.) So ARM64 looks possible for all
four, and nothing here has been built on it. Each is built on its own
kind of GitHub runner (`ubuntu-latest` and `ubuntu-24.04-arm`,
[both free for public repositories](https://docs.github.com/en/actions/reference/runners/github-hosted-runners))
rather than emulated.

**Size, build time and memory: the image isn't measured yet.** Docker's
engine wasn't running on this laptop, which has 8 GB of memory and 10 GB of
free disk, too little to be sure of building it. What I can measure is what
would go inside, from clean installs on Windows on 2026-12-24:

| Part | On disk | Install time | Peak memory of one fit of business F |
|---|---|---|---|
| hb environment | 0.4 GB | 38 s | 1.3 GB |
| PyMC-Marketing environment | 0.5 GB | 48 s | 3.4 GB |
| Meridian 2.2.2 environment | 2.2 GB | 2 min 24 s | 1.6 GB |
| R 4.6.2, its packages and Robyn's Python side | 0.9 GB (this laptop's existing install) | not timed | not recorded |
| **Sum** | **4.0 GB** | | |

So I expect the `all` image to be around 4 GB unpacked, plus the base system,
and smaller to download. Linux packages differ in size, so treat that as a
guess. The first piece of 0.13 work on B4 is a CI job that builds it on both
kinds of runner and records the size, time and memory, **before** the first
image is published. A free runner has 16 GB of memory.

**Where it is published (decided):** GitHub's registry, under `dataloton`,
where public images are
[free](https://docs.github.com/en/billing/concepts/product-billing/github-packages),
with a limit of 10 GB a layer and 10 minutes an upload.

**Only a CI workflow builds and pushes the published images, never a
laptop (decided).**
- The workflow builds from a release tag, runs the tests below on the image
  it built, and pushes that same image only if they pass.
- It signs in with the token GitHub gives the workflow run. There is no
  personal registry token to keep on a computer.
- A pull request can build and test an image. It can't push one.

**Each engine's licence notices are in the image (decided).** The build
collects the licence and notice files of every installed Python and R
package, of R and of the base system into `/licenses`, with a list of
names, versions and licences. It stops if hb's libraries, PyMC-Marketing,
Meridian, Robyn or R has no notice there, and lists any other package
without one. The licences' other terms, such as offering R's source under
the GPL, are read and met before the first push.

**Running it on your own computer**

| | Free for | Windows 10 | Windows 11 | macOS |
|---|---|---|---|---|
| Docker Desktop | Companies with fewer than 250 employees **and** under $10 million a year in revenue, personal use, education, non-commercial open source. Everyone else, government included, needs a paid plan ([licence](https://docs.docker.com/subscription/desktop-license/)) | 22H2 | 23H2 or later | Intel and Apple Silicon |
| Podman (Apache 2.0) | Everyone | Dropped in [6.0](https://github.com/podman-container-tools/podman/releases/tag/v6.0.0) | Yes | Apple Silicon; Intel Macs stay on [Podman 5](https://podman-desktop.io/blog/intel-mac-podman-6-transition), supported to June 2027 |
| Rancher Desktop (Apache 2.0) | Everyone | [Not listed](https://docs.rancherdesktop.io/getting-started/installation/) | Yes | 13 or later, Intel and Apple Silicon |
| Docker Engine (Apache 2.0) | Everyone | – | – | – (Linux only) |

An agency may well be over Docker's limits, so our guide shows Podman
first and says who needs a Docker licence. Paid plans start at
[about $9 to $16 a user a month](https://www.docker.com/pricing/faq/)
(that page describes prices from December 2024, so check before quoting).
**The gap: on Windows 10 there is no free, supported desktop option for a
company over the limit.** Docker's engine inside WSL is the way there, and
I haven't tested it.

**An image doesn't get round AVX2.** It uses the computer's own processor,
so Meridian in a container fails on an old one just the same.

**The MCP server through the image.** The AI app starts the container as
it would any program, and they talk over standard input and output:

```json
{"mcpServers": {"rapid-mmm": {
  "command": "docker",
  "args": ["run", "-i", "--rm", "--network", "none",
           "--mount", "type=bind,src=<your models folder>,dst=/work",
           "-e", "MMM_DATA_DIR=/work", "ghcr.io/dataloton/rapid-mmm:<version>"]
}}}
```

- It is [Docker's own pattern](https://www.docker.com/blog/the-model-context-protocol-simplifying-building-ai-apps-with-anthropic-claude-desktop-and-docker/)
  for an MCP server. `docker` becomes `podman` for Podman.
- `--network none` because the server never needs the network. That is a
  promise the user can check.
- `rapid-mmm connect --docker` would write the entry.

**On the user's own Cloud Run.** Fits go there as jobs (B5). The MCP
server can't: it talks over standard input and output, and Cloud Run
serves web requests. Hosting it needs an HTTP server with sign-in. That is
a separate decision, and I'd leave it out of 0.13. The report and
dashboard are files and can be served behind Google's own sign-in.

**The hosted demo doesn't change.** `deploy/demo` serves finished pages
from the synthetic sample, with no server, uploads or engines. It must
never be built from the `all` image. A test should check its Dockerfile
installs no engine.

**Risks:** image size; four sets of security updates (a monthly rebuild);
licences of what we redistribute (Robyn is MIT; R is GPL), which the
notices above are for.

**Tests:** in CI, per processor type: each engine's `doctor` check passes
inside the image, a small fit of each on synthetic data exports and
grades, the MCP handshake works with `--network none`, the size is
under a set limit, and `/licenses` holds a notice for each engine. The build
fails when one engine's notice is taken out. A test reads the workflow file:
only the release job may write to the registry, and no pull request starts
it.

## B5. Meridian without AVX2

### What exactly is required

The message on this laptop is "jaxlib was built using AVX2 instructions".
That is a recent change:

| Package | Needs | Source |
|---|---|---|
| jaxlib 0.12.0 and later (2026-10-19) | AVX2 and FMA (Haswell, 2013) | [changelog](https://github.com/jax-ml/jax/blob/main/CHANGELOG.md), [build flags](https://github.com/jax-ml/jax/blob/jax-v0.12.0/.bazelrc) |
| jaxlib 0.7.2 to 0.11.1 | AVX only | build flags at each tag. I didn't read 0.11.2's, but it ran here |
| TensorFlow 2.21 | AVX | [install page](https://www.tensorflow.org/install/pip), [build flags](https://github.com/tensorflow/tensorflow/blob/v2.21.0/.bazelrc) |
| Meridian 2.2.2 | `jaxlib>=0.7.2,<1`, `tensorflow>=2.21,<2.22` | [PyPI](https://pypi.org/pypi/google-meridian/2.2.2/json) |

**So Meridian 2.2.2 allows a jaxlib that needs only AVX,** and I tried it on
2026-12-24.

**It works on this laptop,** an AMD FX-9590 with AVX and no AVX2, on
Windows 10. It took two things: `jaxlib<0.12` (I used 0.11.2), and a current
Microsoft C++ runtime. The laptop's own runtime, 14.22 from 2019, stops
both jaxlib and TensorFlow with "DLL initialization routine failed", a
message easily mistaken for the processor. I skipped Rapid MMM's own AVX2
check for the test.

Business F, with the committed Colab fit's settings (2,000 tuning steps, two
seasonal controls):

| | This laptop | Colab |
|---|---|---|
| ROI: TV, online video, search, social | 2.807, 1.796, 5.315, 1.538 | 2.806, 1.795, 5.302, 1.540 |
| Health | REVIEW, 5 divergences | REVIEW, 12 divergences |
| Holdout R² | 0.982 | 0.982 |
| Fitting time | 1,014 s | 841 s |
| Peak memory | 1.6 GB | not recorded |

This is one fit on one processor. Linux, Intel processors of that age and
other jaxlib versions haven't been fitted (0.7.2 and 0.11.1 load and
multiply matrices correctly here).

**Decided: support it, as a compatibility route.** The docs, `doctor` and
`setup meridian` call it that wherever they mention it: it is for processors
with AVX and no AVX2, it uses an older jaxlib that gets no more fixes, and
the current jaxlib is the normal route for everyone else.
- Without AVX2 but with AVX, `setup meridian` adds `jaxlib<0.12` and
  `jax<0.12` to that environment. Everyone else gets the current one.
- The check becomes: AVX2, or AVX with a jaxlib below 0.12. The jaxlib
  version is read without importing it.
- On Windows, `doctor` reads the C++ runtime's version and links to
  Microsoft's download when it is too old. Rapid MMM doesn't install it:
  it is a system change that needs an administrator. The oldest version
  that works has to be found first.

**Risks:** the older jaxlib gets no fixes, and a later Meridian may stop
allowing it. The setup must then say so and offer Colab.

**Tests:** AVX2, AVX only, and neither, each with both jaxlib ranges and
with an old and a current runtime.

**CI check (decided):** the weekly workflow below also fits Meridian on
business F with `jaxlib<0.12`, as a job of its own, and records the version
it got. It is held to the same tolerance as the normal fit. This shows that
Meridian still fits with the older jaxlib. It doesn't show that it runs
without AVX2, because the workflow's runners have AVX2 (it stops on one that
doesn't). For that, I repeat the fit on this laptop before a release that
changes the Meridian or jaxlib version.

For a processor without even AVX there is no official build. JAX says you
[can still build from source](https://github.com/jax-ml/jax/blob/main/CHANGELOG.md).
The unofficial TensorFlow builds I found are old
([2.16.1](https://github.com/snowzach/tensorflow-multiarch/releases) at the
newest), below what Meridian needs. I'd support neither.

### The routes, in the order the message offers them

1. **An older jaxlib on this computer,** the compatibility route, where the
   processor has AVX.
2. **The Colab handoff** (B3). Free, and needs a Google account.
3. **A remote runner** in the user's own Google Cloud project, after 0.13.
4. **Not run, with the reason,** when none is set up.

### The remote runner

**Not in 0.13 (decided).** The design is kept here for later.

`rapid-mmm run --remote cloudrun`, for the engines that can't run here.

1. `rapid-mmm remote setup` prints every `gcloud` command it would run,
   asks, then creates in **the user's project**: a private bucket, a
   service account for the job, and the job, from the public image at an
   exact digest.
2. `run --remote` uploads the bundle from B3, starts the job, waits, and
   downloads the results.
3. The same check as `colab import` decides whether they are accepted.
4. The bundle and results are deleted from the bucket afterwards. A
   one-day expiry rule on the bucket covers an interrupted run.

Nothing is sent unless `remote setup` was run for that project. The
project's name and region are shown before each upload.

**Will it have AVX2?** Cloud Run's documentation says
[all its processors support it](https://docs.cloud.google.com/run/docs/container-contract).
It needs `linux/amd64`, so the ARM64 image isn't used there.

**Cost.** Prices are for us-central1
([pricing](https://cloud.google.com/run/pricing)): $0.000018 a vCPU-second
and $0.000002 a GiB-second. Business F's committed Meridian fit took 841
seconds on Colab. If Cloud Run takes as long (not measured):

| Size | Sum | Cost |
|---|---|---|
| 4 vCPU, 16 GiB | 841 × (4 × 0.000018 + 16 × 0.000002) | **$0.09** |
| 8 vCPU, 32 GiB | 841 × (8 × 0.000018 + 32 × 0.000002) | **$0.17** |

The free monthly allowance (240,000 vCPU-seconds and 450,000 GiB-seconds
for a billing account) covers about 33 fits of the first size, if nothing
else uses it. Keeping the image in the user's own registry would add about
$0.10 a GB a month after the first half
([pricing](https://cloud.google.com/artifact-registry/pricing)).

Two limits to set on purpose: a job stops after
[10 minutes by default](https://docs.cloud.google.com/run/docs/configuring/task-timeout)
(up to 168 hours), which would have cut this fit off, and files written
inside the job count against its memory.

**Permissions**

| Who | Role | On |
|---|---|---|
| The person, for setup | `run.developer`, `iam.serviceAccountUser`, and rights to create a bucket and a service account | project |
| The person, for each run | `run.developer` (needed to pass arguments; `run.invoker` can only start it as it is) | the job |
| The person, for each run | `storage.objectUser` | the bucket |
| The job's own account | `storage.objectUser`, and nothing else | the bucket |

([creating](https://docs.cloud.google.com/run/docs/create-jobs) and
[running](https://docs.cloud.google.com/run/docs/execute/jobs) jobs)

**It uses the user's `gcloud` sign-in.** Rapid MMM never sees or stores a
key. If `gcloud` isn't installed, the message says so and offers Colab.

### Refitting Meridian on synthetic samples, in GitHub Actions

`meridian.yml` already fits Meridian from a committed config when started
by hand, and stops if the runner lacks AVX2. I'd extend it:

- a weekly run on business F, with the versions the Colab notebook pins,
  and a second job with `jaxlib<0.12` for the compatibility route;
- it accepts only configs whose data is one of the committed synthetic
  samples, from a list in the workflow. A pull request can't start it;
- it compares ROIs with the committed export and opens an issue when they
  move outside a tolerance set before the first run;
- it commits nothing.

GitHub [switches off schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
in a public repository after 60 days without activity, so the release
checklist should ask whether it still runs.

### The message when nothing is set up

For a processor without AVX:

> Meridian wasn't run: this computer's processor doesn't have AVX, which
> Meridian's libraries need. The other engines were fitted, and the report
> says Meridian didn't take part. To add it, run: rapid-mmm colab prepare
> --engine meridian

With AVX and no AVX2, the message offers `rapid-mmm setup meridian` first,
and calls it the compatibility route.

**Risks of the remote runner:** a surprise bill (the job has one task, no retries and a time
limit); a changed Google price or default; an organisation that forbids
service accounts, which leaves Colab.

**Tests of the remote runner**
- Every `gcloud` call goes through one function that the tests replace. A
  test checks that nothing is uploaded without a saved project.
- Results with another fingerprint are refused, through the same tests as
  B3.
- The bucket is emptied after success, failure and an interruption.
- One real run by hand per release, in my own project, on business F.

## B6. Robyn without installing R by hand

### Which installer

| | Exact version? | Administrator? | Notes |
|---|---|---|---|
| winget `RProject.R` | Yes, of those listed | Yes | Newest listed is 4.6.1, [behind 4.6.2](https://github.com/microsoft/winget-pkgs/tree/master/manifests/r/RProject/R) |
| Homebrew | No, current only | No | The cask is now called [`r-app`](https://formulae.brew.sh/api/cask/r-app.json) |
| apt `r-base` | No, the system's own | Yes | From [4.1.2](https://launchpad.net/ubuntu/+source/r-base) on Ubuntu 22.04 to 4.5.0 on Debian 13 |
| [rig](https://github.com/r-lib/rig) 0.12.1 (MIT) | **Yes** | Not in [user mode](https://rig.r-lib.org/admin-vs-user-mode.html), which its docs call newer and less tested | One tool for Windows, macOS and Linux, on x86_64 and ARM64 |

**Decided: rig, with an exact R version and the user's consent.** The same version
everywhere is what makes a Robyn fit repeatable, and only rig does that on
all three. An R that is already installed and new enough (Robyn needs
[4.0 or later](https://cran.r-project.org/package=Robyn)) is used as it is
and never upgraded.

### `rapid-mmm setup robyn`, extended

It asks once, listing every step, then:

1. finds R as a fit does (`robyn_export.find_rscript`); if there is none,
   installs rig, then R;
2. installs Robyn 3.12.1 from CRAN into **a library of its own** beside
   `.venv-robyn`, so it never changes packages the user has for other work;
3. makes `.venv-robyn` with nevergrad, as today, and points reticulate at
   it (`RETICULATE_PYTHON`);
4. checks with **the same Rscript, library and Python a fit would use**
   that Robyn loads, is 3.12.1 and can import nevergrad;
5. writes the three paths in the environment's marker file, and the fit
   reads them from there.

Step 5 closes a gap: today setup checks one Rscript and a later fit looks
for it again, so a changed PATH can pick another.

- It must not use r-universe, whose Robyn is
  [older, 3.11.1](https://facebookexperimental.r-universe.dev/api/packages/Robyn).
- I found no Microsoft Store build of R in Microsoft's or CRAN's pages, so
  our wording should stay general: "an R whose Rscript can't be started
  from a terminal".

### Elsewhere

- **The image and the remote runner** get R at the same version, and Robyn
  from Posit's Linux binaries.
- **A workflow refits Robyn** on business F weekly, under the same rules
  as Meridian's. The logged fit took 17 minutes on this laptop with one
  core.
- **Colab's R runtime.** Not timed: it needs a Google sign-in in a
  browser. If you run this in a Colab notebook set to R, it answers the
  question:

  ```r
  system.time(install.packages("Robyn"))
  ```

### Meta's Python version of Robyn

| Question | Answer |
|---|---|
| Released? | Yes, as [`robynpy`](https://pypi.org/project/robynpy/). Meta's README calls it an "LLM-translated Beta version" ([source](https://github.com/facebookexperimental/Robyn)) |
| Version | 0.3.6, from 2025-04-03. Nothing newer in 20 months |
| Based on | R's 3.11.1, not 3.12.1 ([README](https://github.com/facebookexperimental/Robyn/blob/main/python/README.md)) |
| Does it remove R? | **No.** It still needs R and glmnet |
| Same results as R on business F? | Not tested. Meta publishes no comparison that I found |

**Recommendation: don't switch, and don't spend time on the comparison
now.** It wouldn't remove the R install, which was the reason to look.

**Risks:** a long install (Robyn brings prophet and rstan); a company
laptop that blocks installers (the plan prints the manual steps); two
copies of packages for people who already use Robyn.

**Tests**
- Each step replaced in turn by a failure: the message names the step, and
  running setup again carries on from it.
- With R already there, no installer is started.
- The Rscript recorded is the one a fit starts.
- CI installs Robyn from nothing on Windows, macOS and Ubuntu, monthly.

## What never changes

- No client data goes anywhere the user didn't configure. Colab gets it
  when they upload it, Cloud Run only after `remote setup`.
- The GitHub workflows and the hosted demo use synthetic samples only.
- Rapid MMM has no account, server or key of its own in any of this.
- An export from anywhere else is checked by the same function before it
  counts.

## Decisions

Made on 2026-12-24.

1. **A scheduled refresh stays all-or-nothing.** When one engine fails, the
   other models aren't replaced (B2).
2. **`setup` may install rig,** with the user's consent (B6).
3. **0.13 supports Meridian with an older jaxlib** on processors with AVX and
   no AVX2, labelled a compatibility route in the docs. A CI check fits
   Meridian with that jaxlib (B5).
4. **The Cloud Run runner waits until after 0.13.** With 3 in place it serves
   only people with neither AVX nor a Google account they can use for Colab,
   or who want fits off their own computer (B5).
5. **Images are published on GitHub's registry under `dataloton`,** built and
   pushed only from a CI workflow, never a laptop, with each engine's licence
   notices inside (B4).
