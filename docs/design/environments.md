# Environments: where rapid-mmm runs today, and the support tier for each

Checked 2026-12-13 against each platform's live documentation (links in
each row) and, where this Windows 10 laptop allows, by running it. "Tried
here" means I ran it on this machine for this audit. Anything not tried is
taken from the platform's docs and says so. The gaps referred to as G01–G32
are in the [readiness gap register](readiness_gap_register.md).

## Tiers

| tier | meaning |
|---|---|
| **1** | tested automatically on every release (CI, fresh runner, from PyPI) |
| **2** | verified by hand on every release, with a dated checklist |
| **3** | a dated step-by-step guide, checked when the guide is written |
| **not yet** | not supported, with the reason; the guide says so honestly |

## Summary

| environment | works today? | Python it gives you | what's missing | proposed tier |
|---|---|---|---|---|
| Windows, pip | yes on 3.12/3.13, if you pick the version (tried here) | 3.15 by default (Python install manager) | refused on 3.14/3.15 (G02); scripts not on PATH; Activate.ps1 often blocked (G10) | **1** |
| Windows, uv | yes (tried here); installs even on 3.15 | uv picks the first Python it finds (3.15.2 here) | PATH needs `uv tool update-shell` and a new terminal (G10) | **1** |
| macOS, pip/uv | not tried (no Mac) | Homebrew `python` 3.15.3; system 3.9.6 | same Python and PATH issues as Windows | **1** (CI runner) |
| Linux, pip/uv | yes on 3.12 (my clean uv install; Docker run) | distro Python; uv picks the first it finds | the confirmed blockers (G03, G06–G10) | **1** |
| Anaconda / conda | yes in a 3.12 env (tried here); no in base | base 3.14.6 | base refused (G02); not on conda-forge (G32) | **2** |
| Jupyter | yes (tried here through nbclient) | the kernel's | undocumented API, relative paths, log flood (G22, G23) | **2** |
| Google Colab | not tried | 3.13.18 (2026.10 runtime) | a Colab notebook; MCP doesn't apply | **2** (once the notebook exists) |
| VS Code (Copilot) | not tried | none bundled | a guide; the old `.vscode/mcp.json` harness ends Feb 2027 | **3** |
| Docker | yes (tried here, image built from PyPI) | the image's (3.12) | an official image; `--help` silent in a container (G07) | **1** |
| Claude Desktop | not tried in the app for this audit | none bundled (Node is) | attachments don't reach local servers (G15); real config path and restart (G12) | **2** |
| Claude Code | not tried for this audit | none bundled | a plugin; `connect` (G12) | **2** |
| ChatGPT desktop / Codex | not tried | none bundled | timeouts (G31); a guide | **3** |
| Gemini CLI | not tried | none bundled | a guide | **3** |
| Cursor | not tried | none bundled | a guide; its docs URL now redirects (below) | **3** |
| Google Cloud Run | no | the image's | an HTTP transport: Cloud Run can't host stdio servers | **not yet** (the hosted demo is the first step) |
| Azure | no | the image's | an HTTP transport | **not yet** |
| AWS | no | the image's | an HTTP transport | **not yet** |
| Databricks | notebook: should work (not tried); MCP: no | 3.12.3 (DBR 18 LTS) | a notebook guide; MCP needs an HTTP app | **3** (notebook), **not yet** (MCP) |

## Python 3.14 and 3.15

| check | 3.12 | 3.14.6 (Anaconda) | 3.15.2 |
|---|---|---|---|
| `pip install rapid-mmm` | installs | **refused** ("Could not find a version") | **refused** |
| `uv pip install` / `uv tool install` | installs | installs (uv ignores the upper bound) | installs 0.11.2 (seen with no `--python`) |
| core: import, 16 commands, server `list_models`, dashboard, report HTML+PDF, read-only samples (0.11.3 wheel with `[report,diagnose]`) | pass | **pass** | **pass** |
| full test suite (`[dev,report,diagnose]`) | 1180 passed, 56 skipped, 2 xfailed (0.11.3 clean clone) | see below | see below |

What uv did on 3.15.2, in detail:
- `uv tool install "rapid-mmm[report]"` with no `--python` used
  `cpython-3.15.2`, "first executable in the search path".
- It read `https://pypi.org/simple/rapid-mmm/` and logged
  `Selecting: rapid-mmm==0.11.2 [compatible]`.
- The installed RECORD matches the PyPI wheel's file for file (sha256 of the
  wheel: `127068f6…a14ecf`).
- No `UV_*` or index settings were set.

uv's docs explain why: "uv only considers lower bounds and ignores upper
bounds entirely" ([resolution](https://docs.astral.sh/uv/concepts/resolution/)).
pip enforces the bound.

### Engine extras by Python

Each extra was installed with binary wheels only (`--only-binary :all:`) and
then its main module imported.

| extra | 3.12 | 3.14 | 3.15 |
|---|---|---|---|
| hb (PyMC, ArviZ) | ok | ok | ok |
| pymc (PyMC-Marketing) | ok | ok | **no**: "h5py==3.16.0 has no usable wheels" |
| meridian (google-meridian, JAX) | installs; import fails on this laptop only: "jaxlib was built using AVX2 instructions" (this CPU has no AVX2) | **no**: "tensorflow==2.21.0 has no wheels with a matching Python ABI tag (e.g., `cp314`)" | **no**: no matplotlib wheels |
| robyn (nevergrad; R is separate) | ok | ok | ok |
| arima (statsmodels) | ok | ok | ok |
| diagnose (numpy, pandas) | ok | ok | ok |
| report (reportlab, pypdf, fonttools, pandas, scipy) | ok | ok | ok |
| pyfixest | ok | ok | ok |
| causalpy | installs; **import fails**: `module 'numpy' has no attribute 'row_stack'` | installs; **import fails** (same) | ok |

**Engines that work on 3.14 and 3.15 today:**
- **3.14:** hb, PyMC-Marketing, Robyn's Python side, ARIMA, the data
  checks, the report and PyFixest. Not Meridian, and CausalPy installs but
  doesn't import.
- **3.15:** the same, minus PyMC-Marketing (h5py has no wheels yet). CausalPy
  imports.

"Binary wheels only" is what a user without a compiler gets. pip would try
to build h5py or matplotlib from source and fail on most laptops.

**Meridian:** its README says Python 3.11–3.13. On this laptop it imports
on no Python, because jaxlib needs AVX2. That is a hardware limit, already
in LEARNINGS.

**CausalPy:** the failure on 3.12 and 3.14 is new. A fresh resolve of
`causalpy>=0.9,<0.10` pulls a numpy that has removed `row_stack`; on 3.15
an older resolution imports. It needs a numpy cap in that extra, or
CausalPy's fix. It matters for `analyze_experiment`'s second method, which
runs in its own environment, not for the core.

## Each environment

### Windows: pip and uv (tier 1)

- **Python:** the Python install manager now replaces the `py` launcher.
  With nothing installed it installs "the latest stable release", 3.15 today
  ([docs](https://docs.python.org/3/using/windows.html)). The legacy .exe
  installer won't be produced after 3.15.
- **Tried here:**
  - `py -3.12 -m venv .venv` then `& .venv\Scripts\python.exe -m pip install
    rapid-mmm` works with no activation.
  - The same on 3.15 is refused (G02).
  - `uv tool install` works, then warns that `…\.local\bin` isn't on PATH
    (G10).
  - conda's pip install also warned that the scripts folder isn't on PATH.
- **Missing:** a Python version that works without choosing one (G02); a
  PATH check; one `rapid-mmm` command (G06).

### macOS (tier 1, through CI)

- **Python:**
  - `/usr/bin/python3` is Apple's 3.9.6, too old.
  - Homebrew's `python` is 3.15.3 ([formula](https://formulae.brew.sh/formula/python@3.15));
    `python@3.12` is 3.12.16.
  - Homebrew Python is "externally managed", so packages go into a venv or
    a tool install ([Homebrew](https://docs.brew.sh/Language-Runtimes-and-Packages)).
- **Not tried here.** The CI install job (plan item 11) covers it on
  `macos-latest`.
- **JAX** (Meridian) has CPU wheels for Apple Silicon, but not for Intel
  Macs ([JAX install](https://docs.jax.dev/en/latest/installation.html)).

### Linux (tier 1)

- My clean install with uv found G03 and G06–G10.
- Docker (Debian bookworm) runs the same package (below).
- Distro Pythons vary and are often externally managed, so the guide is
  uv-first.

### Anaconda / conda (tier 2)

- **Python:** Anaconda 2026.07 ships Python 3.14.6
  ([release notes](https://www.anaconda.com/docs/getting-started/anaconda/release-notes));
  Miniconda 26.9 ships 3.14.10.
- **Tried here:**
  - `pip install rapid-mmm` in base 3.14.6 is refused with "Ignored the
    following versions that require a different python version: 0.11.2
    Requires-Python >=3.12,<3.14".
  - `conda create -p env312 python=3.12` then `pip install
    "rapid-mmm[report]"` installed 0.11.2. The report from the packaged
    sample wrote `report.json`, `report.html` and `report.pdf`.
- **Missing:**
  - rapid-mmm isn't on conda-forge. Meridian isn't either (its feedstock
    returns 404). PyMC-Marketing 1.5.0 and reportlab are.
  - No conda package is planned for v0.12; the guide uses pip inside a conda
    env.

### Jupyter (tier 2)

- **Tried here:** a 3.12 venv with the 0.11.3 wheel and `[report]`, notebook
  run headless with nbclient and ipykernel.
  - `server.list_models()` and `server.get_model_health()` work as plain
    functions.
  - `report.render(report.build_report(path), "out", formats=("html",))`
    returned `out/report.json` and `out/report.html`, as relative paths.
  - `dashboard.build(None, "site")` returned `site\index.html`.
- **Problems:**
  - `render` printed hundreds of fontTools subsetting INFO lines into the
    cell (G23).
  - None of this is documented (G22).
- **MCP:** I found no first-party Jupyter MCP client. Third-party projects
  expose Jupyter as a server, the other direction. Notebooks use the Python
  API.

### Notebook-friendly Python API: exists, undocumented

| step | what works today | what's needed |
|---|---|---|
| load | `from rapid_mmm import models, server`; `models.PACKAGED_SAMPLES`; `server.list_models()` | a documented `rapid_mmm.open(path=None)` that returns a workspace object (samples when no path) |
| health | `server.get_model_health(model=...)` returns a dict | `ws.health()` returning a dict that displays as a table in a notebook |
| report | `report.build_report(run_path)` then `report.render(rep, out_dir, formats)` | `ws.report(out_dir)` returning absolute paths, quiet logging (G23) |
| dashboard | `dashboard.build(source, out_dir)` | `ws.dashboard(out_dir)` returning an absolute path; `IPython.display` of the page link |
| data check | `diagnose` functions with `[diagnose]` | `ws.check(spreadsheet)` |

The functions behind the MCP tools stay the single source of numbers. The
API wraps them; it doesn't reimplement them. Plan item 6 makes it public
and ships a Colab notebook on the bundled sample.

### Google Colab (tier 2 once the notebook exists)

- **Python:** runtime 2026.10 is Python 3.13.18; 2026.07 was 3.12.13. You
  can pin a past runtime but not choose a Python
  ([runtime FAQ](https://research.google.com/colaboratory/runtime-version-faq.html)).
  3.13 installs today. The next runtime will probably be 3.14, which G02's
  fix covers.
- **Not tried here** (it needs a Google sign-in).
- **Files:** uploads land on the VM's disk, so paths work.
- **MCP:** Colab isn't an MCP client.

### VS Code with Copilot (tier 3)

- **Config:**
  - The new Copilot harness reads `~/.copilot/mcp-config.json` (shared with
    Copilot CLI) or a workspace `.mcp.json`, under `mcpServers`.
  - The local harness (`.vscode/mcp.json`, `servers`) "is deprecated and
    will be removed in February 2027"
    ([config reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)).
- **Files:** workspace files are on disk, so a path works. Chat attachments
  aren't documented as reaching tools.
- **Not tried here.**

### Docker (tier 1)

- **Image:** pin `python:3.12-slim-bookworm` (or 3.13), never `latest`,
  which is 3.15.3 ([tags](https://hub.docker.com/_/python)). There are no
  Windows Server Core tags for 3.12.
- **Tried here** (Docker Desktop, engine 29.10, linux/x86_64), with an image
  built from PyPI (`rapid-mmm[report]==0.11.2`, the latest there):
  - build took 2 min 57 s; the image is 753 MB;
  - `rapid-mmm-server --help` in the container printed nothing and exited 0
    (G07);
  - with a bind mount, `rapid-mmm-report` on the packaged sample wrote
    `report.json`, `report.html` and `report.pdf`, and
    `rapid-mmm-dashboard` wrote `site/index.html`.
- **As an MCP server:** `docker run -i --rm <image>` works as a stdio
  command in any client config. Outputs need a bind mount.
- **Missing:** a published image and a guide (plan item 8). Glama builds
  servers from a Dockerfile, so the same file serves both.

### Claude Desktop (tier 2)

- **Config:** Settings, Developer, Edit Config. The file is
  `%APPDATA%\Claude\claude_desktop_config.json`,
  `~/Library/Application Support/Claude/…` or `~/.config/Claude/…`. It needs
  a full restart. Logs are `mcp-server-<name>.log`
  ([connect local servers](https://modelcontextprotocol.io/docs/develop/connect-local-servers)).
- **Desktop extensions (MCPB):**
  - A `.mcpb` still installs by double-click or drag-and-drop.
  - The `uv` server type lets the host install the Python dependencies
    ([MCPB](https://claude.com/docs/connectors/building/mcpb)).
  - Checked on the live page 2026-12-13: "Desktop extension listings in the
    directory are deprecated, and the directory no longer accepts local MCP
    servers packaged as desktop extensions (MCPB)."
    ([Publish to the directory](https://claude.com/docs/directory/publish)).
  - So an MCPB is a download from our own release page, not a directory
    listing.
- **Directory:** takes plugin bundles and remote connectors; a submission
  "needs a paid plan and a proven domain, and a person at Anthropic decides
  it" (same page).
  - A plugin's local MCP server is ignored in chat on the web, desktop and
    mobile. It loads in Claude Code and in Cowork on your computer
    ([platform support](https://claude.com/docs/plugins/platform-support)).
- **Files:** see [below](#how-a-spreadsheet-reaches-the-tools); attachments
  don't reach a local server.

### Claude Code (tier 2)

- **Setup:** `claude mcp add --transport stdio --scope user rapid-mmm --
  <command>`; scopes local, project (`.mcp.json`) and user
  ([MCP](https://code.claude.com/docs/en/mcp)).
- **Output limits:** a warning at 10,000 tokens and a default maximum of
  25,000 (`MAX_MCP_OUTPUT_TOKENS`). Large tool answers need to stay under
  that.
- **Plugin requirements:** the plugin directory blocks a Python server
  started from a PyPI version. Checked on the live
  [pre-submission checklist](https://claude.com/docs/plugins/pre-submission-checklist)
  2026-12-13:
  - "Start Python code with uv run from a lockfile, not with a PyPI version
    such as uvx <package>==1.2.3" (Blocks).
  - The required entry uses `uv run` with `--frozen`, `--isolated`,
    `--no-dev`, `--no-build`, `--no-config` and `--no-python-downloads`, and
    a committed `uv.lock`.
  - With `--no-python-downloads`, the user must already have a Python that
    satisfies the plugin's bound. That is one more reason for G02.
- **Files:** the project is on disk, so a path works.

### ChatGPT desktop and Codex (tier 3)

- **Codex:** the CLI, the IDE extension and the ChatGPT desktop app share
  `~/.codex/config.toml` (`[mcp_servers.<name>]`: `command`, `args`, `env`,
  `startup_timeout_sec` default 10, `tool_timeout_sec` default 60)
  ([Codex MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)).
  - The 10 s start is tight for a cold Windows start (3–7 s seen) (G31).
  - Whether ordinary ChatGPT desktop chats, as opposed to Codex sessions,
    use local stdio servers isn't stated.
- **ChatGPT on the web:** remote MCP servers only (developer mode), and it
  doesn't read local Codex configuration
  ([developer mode](https://developers.openai.com/api/docs/guides/developer-mode)).
  So the web needs the hosted server, which is not yet supported.
- **Not tried here.**

### Gemini CLI (tier 3)

- **Config:** `~/.gemini/settings.json` or the project's
  `.gemini/settings.json`, `mcpServers`, `timeout` default 600,000 ms; add
  with `gemini mcp add`.
  - "Do not use underscores in server names", so the name is `rapid-mmm`
    ([MCP servers](https://geminicli.com/docs/tools/mcp-server/)).
- **Files:** the CLI reads local files, so paths work.
- **Not tried here.**

### Cursor (tier 3)

- **Docs moved:** checked on the live page 2026-12-13,
  `https://cursor.com/docs/context/mcp` redirects to
  [docs.grok.com/build/agents-window/mcp](https://docs.grok.com/build/agents-window/mcp).
  That page is titled "Model context protocol (MCP) | SpaceXSI Docs" under
  "Grok Build".
- **Config:** servers live in `mcp.json`, and "The Terminal UI also reads
  .cursor/mcp.json for compatibility". It supports stdio, SSE and
  Streamable HTTP.
- The guide cites the page as it is, notes the redirect, and is rechecked
  each release.
- **Not tried here.**

### Google Cloud Run, Azure, AWS (not yet)

- **Cloud Run:** "supports hosting MCP servers with streamable HTTP
  transport, but not MCP servers with stdio transport"
  ([Cloud Run](https://docs.cloud.google.com/run/docs/host-mcp-servers)).
  The free tier is 2M requests and 180,000 vCPU-s a month.
  - Custom domain mapping is a Preview, "not production-ready", in a few
    regions ([mapping](https://docs.cloud.google.com/run/docs/mapping-custom-domains)).
    A load balancer or Firebase Hosting is the production route.
- **Azure Container Apps and Functions:** streamable HTTP, Entra or function
  keys ([Container Apps](https://learn.microsoft.com/en-us/azure/container-apps/mcp-overview),
  [Functions](https://learn.microsoft.com/en-us/azure/azure-functions/functions-mcp-tutorial)).
- **AWS Bedrock AgentCore:** streamable HTTP at `0.0.0.0:8000/mcp`, with
  ARM64 containers by default
  ([AgentCore](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-mcp.html)).
  App Runner is closed to new customers.
- **Why not yet:** rapid-mmm speaks stdio only, and its tools read and
  write local files. A hosted server needs an HTTP entry point and a
  read-only file model. The v0.12 hosted demo (plan item 13) builds both,
  read-only on the bundled sample. Running your own data on a cloud host
  stays "not yet" until the file model is designed.

### Databricks (tier 3 notebook, not yet for MCP)

- **Notebook:** Runtime 18 LTS has Python 3.12.3
  ([DBR 18](https://docs.databricks.com/aws/en/release-notes/runtime/18)),
  so `%pip install rapid-mmm` fits today's bound. Not tried here.
- **MCP:** custom servers run as Databricks Apps over streamable HTTP with
  OAuth only ([custom MCP](https://docs.databricks.com/aws/en/generative-ai/mcp/custom-mcp)).
  This is not yet supported, for the same reason as the cloud hosts.

## How a spreadsheet reaches the tools

| app | attachment reaches a local tool as a file? | what works instead |
|---|---|---|
| Claude Desktop (chat) | **no**: file transfer is a beta for directory-listed remote connectors only; "Custom connectors and MCP servers you add yourself don't work with file transfers" ([files](https://claude.com/docs/connectors/building/files)) | a path on disk; the `start` inbox folder; small sheets inline as CSV text |
| Claude Code (terminal, desktop Code tab) | the project is on disk | a path |
| ChatGPT desktop / Codex | Codex sessions work in a folder on disk; chat attachments to tools not documented | a path |
| ChatGPT web | remote servers only | hosted server (not yet) |
| Gemini CLI | local files | a path |
| Cursor, VS Code | workspace on disk; attachments not documented | a path |

Plan item 5 turns this into the start-here flow:
- the assistant asks where the file is, or tells the user to drop it into
  the inbox folder that `rapid-mmm start` created and printed;
- a tool takes small sheets inline and saves them there, saying so.
