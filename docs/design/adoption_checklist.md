# Adoption checklist: topics, an awesome list, MCP registries

These are steps I do by hand. Each step gives the text to paste. Every
site was checked against its own page on 2026-12-21. A step marked
**to verify** is one whose page I couldn't read that day, or that
depends on a listing not made yet: check it on the site before doing
it, and don't take it from this page.

Order matters. The official MCP Registry reads a line in the description
of the PyPI release it points to, and PulseMCP and Glama pick servers up
from that registry. The line and the registry's `server.json` were added
to the repository with this page, so steps 3 and 4 wait for the first
release on PyPI whose description has the line, and for `server.json` to
be bumped to it. That is 0.12.1.post1: 0.12.1 never reached PyPI, because
TestPyPI's firewall refused the full README as its description, and from
0.12.1.post1 the PyPI description is `docs/pypi_description.md`.

## 1. GitHub topics

Checked against GitHub's
[topics page](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/classifying-your-repository-with-topics):
lowercase letters, numbers and hyphens; at most 50 characters a topic;
at most 20 topics; only repository admins can add them.

The repository has 12 topics today, including `marketing-mix-modeling`,
`mmm` and `mcp`. Only `bayesian` is missing, which makes 13.

1. Open https://github.com/dataloton/rapid-mmm.
2. Click the gear icon beside **About** ("Edit repository metadata").
3. Under **Topics**, type:

   ```
   bayesian
   ```

   and pick it from the list.
4. Click **Save changes**.

Or from a terminal (this adds the topic and keeps the others):

```powershell
& "C:\Program Files\GitHub CLI\gh.exe" repo edit dataloton/rapid-mmm --add-topic bayesian
```

## 2. An awesome list

**Best fit: [station-10/awesome-marketing-machine-learning](https://github.com/station-10/awesome-marketing-machine-learning)**
(150 stars, MIT). It has a "Media / Marketing Mix Models" section listing
Meridian's predecessor LightweightMMM, Robyn, PyMC-Marketing and four
others. It has no CONTRIBUTING file. Its README asks for a pull request
or an issue, says some packages fit more than one section, and says
entries are Python unless marked otherwise. Entries are bullets: a link,
a stars badge, then a sentence that ends with a full stop.

1. Fork the repository and edit `README.md`.
2. Add this line to the "Media / Marketing Mix Models" section, in
   alphabetical order (after pymc-marketing):

   ```markdown
   * [rapid-mmm](https://github.com/dataloton/rapid-mmm) ![GitHub stars](https://img.shields.io/github/stars/dataloton/rapid-mmm.svg?style=social) Ask Meridian, PyMC-Marketing, Robyn or hierarchical Bayesian models questions through an AI assistant (MCP), with intervals on every answer and an evidence grade for each channel.
   ```

3. Open the pull request with the title `Add rapid-mmm to Media / Marketing Mix Models`
   and this description:

   ```
   rapid-mmm (MIT, Python) loads exports from Meridian, PyMC-Marketing,
   Robyn and a hierarchical Bayesian engine, and answers questions about
   them through MCP: ROI, budget scenarios, model comparison, experiment
   design and calibration. Every answer carries its interval, and each
   channel gets an evidence grade. PyPI: https://pypi.org/project/rapid-mmm/
   ```

Before opening it, check the section's alphabetical order on the live
README; I read the section's entries, not their exact order.

**Second, for the same entry:**
[shakostats/Awesome-Marketing-Science](https://github.com/shakostats/Awesome-Marketing-Science)
(80 stars, MIT) has a "Marketing Mix Models (MMM) Libraries" section.
Its only rule is in the README: "feel free to contribute your own
favorite resources". Its entries read `* [name](url) <stars badge> - Description.`,
so there the line is:

```markdown
* [rapid-mmm](https://github.com/dataloton/rapid-mmm) ![GitHub stars](https://img.shields.io/github/stars/dataloton/rapid-mmm.svg?style=social) - Ask Meridian, PyMC-Marketing, Robyn or hierarchical Bayesian models questions through an AI assistant (MCP), with intervals on every answer and an evidence grade for each channel.
```

**For MCP users:** [punkpeye/awesome-mcp-servers](https://github.com/punkpeye/awesome-mcp-servers).
Its [CONTRIBUTING.md](https://github.com/punkpeye/awesome-mcp-servers/blob/main/CONTRIBUTING.md)
requires a backlink to the server's Glama listing in the pull request
(a badge in our README or a link from a website), checked before
merging. So this one waits for step 4. Entries stay in alphabetical order
within a category. The best category is "Data Science Tools" (there is
also "Marketing"). The legend gives 🐍 Python, 🏠 local service, and
🍎 🪟 🐧 for the operating systems. The line:

```markdown
- [dataloton/rapid-mmm](https://github.com/dataloton/rapid-mmm) [![dataloton/rapid-mmm MCP server](https://glama.ai/mcp/servers/dataloton/rapid-mmm/badges/score.svg)](https://glama.ai/mcp/servers/dataloton/rapid-mmm) 🐍 🏠 🍎 🪟 🐧 - Ask your marketing mix models (Meridian, PyMC-Marketing, Robyn, hierarchical Bayesian) about ROI, budgets and experiments, with intervals on every answer and an evidence grade for each channel.
```

**To verify:** the Glama listing's address. `dataloton/rapid-mmm` follows
the list's own example and may differ: copy it from the listing once it
exists. I read only the start of that README (it is 1.8 MB), so check
the category's current entries for the alphabetical place.

## 3. Official MCP Registry

Checked against the
[quickstart](https://modelcontextprotocol.io/registry/quickstart),
[package types](https://modelcontextprotocol.io/registry/package-types)
and the
[official registry requirements](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/server-json/official-registry-requirements.md).
The registry says it is in preview: "Breaking changes or data resets may
occur before general availability."

Requirements for a PyPI server:
- The name is `io.github.dataloton/rapid-mmm`: logging in with GitHub
  gives the `io.github.<username>/` namespace, and `dataloton` is a user
  account.
- The description published to PyPI holds the name as `mcp-name:`, which
  may be an HTML comment. The name must match `server.json` exactly and be
  followed by a space, a newline, a tag or `-->`.
- `description` is at most 100 characters.
- The PyPI version named in `server.json` must already be on pypi.org.

What is already in the repository (added 2026-12-21):
- [`docs/pypi_description.md`](../pypi_description.md), the PyPI
  description from 0.12.1.post1, ends with the line as plain text:

  ```markdown
  mcp-name: io.github.dataloton/rapid-mmm
  ```

  The wheel's `METADATA` holds it: 0.12.1.dev18, built with this file,
  uploaded to TestPyPI on 2026-12-22, and `tests/test_packaging.py` runs
  the registry's match on it. The README still carries the line as an
  HTML comment under the title (added 2026-12-21), but PyPI no longer
  shows the README. The registry's PyPI check
  ([`pypi.go`](https://github.com/modelcontextprotocol/registry/blob/main/internal/validators/registries/pypi.go))
  fetches `https://pypi.org/pypi/rapid-mmm/<version>/json` and searches
  `info.description`, the raw Markdown, not the rendered page, so a
  comment that PyPI's page hides still counts.
- [`server.json`](../../server.json) at the repository root, at the
  package's version (0.12.0 until the release bump). It validates
  against the 2025-12-11 schema, and its
  description is 88 characters. It isn't shipped in the sdist or wheel,
  and doesn't need to be: `mcp-publisher` reads it from the folder it
  runs in.

  The schema has no field for a command name, so `rapid-mmm-server`
  can't be named. A client runs the package's own command, `rapid-mmm`,
  with the arguments in `packageArguments`, as the registry's
  [examples](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/server-json/generic-server-json.md)
  do for a CLI that bundles a server (Snyk: `snyk` with `mcp`). So
  `server.json` gives `"identifier": "rapid-mmm"`, `"runtimeHint": "uvx"`
  and one positional argument, `server`, and a client starts
  `uvx rapid-mmm==<version> server`. `rapid-mmm server` is the
  subcommand that starts the server (`cli.SUBCOMMANDS`).

  `MMM_DATA_DIR` is declared as an optional environment variable, and
  `MMM_MODELS` isn't. `MMM_DATA_DIR` already covers one export or
  several (a folder with a `models.json`), and it is the one the README
  tells people to set. `MMM_MODELS` adds only a `models.json` kept
  elsewhere or inline `name=folder,name=folder` pairs, which aren't a
  file path, so it can't be declared with `"format": "filepath"`.
  Declaring both would also offer two fields where one silently wins
  (`MMM_MODELS` first, `rapid_mmm.models`).

**The release PR's version bump updates `server.json` too:** both its
`version` and `packages[0].version`, with `pyproject.toml`,
`rapid_mmm.__version__` and `CITATION.cff`. `tests/test_version.py`
fails until they match.

Steps, after 0.12.1 is on PyPI and `server.json` on `main` says 0.12.1:
1. Install `mcp-publisher` in PowerShell (from the quickstart), then
   move `mcp-publisher.exe` to a folder on PATH:

   ```powershell
   $arch = if ([System.Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture -eq "Arm64") { "arm64" } else { "amd64" }; Invoke-WebRequest -Uri "https://github.com/modelcontextprotocol/registry/releases/latest/download/mcp-publisher_windows_$arch.tar.gz" -OutFile "mcp-publisher.tar.gz"; tar xf mcp-publisher.tar.gz mcp-publisher.exe; rm mcp-publisher.tar.gz
   ```

2. Check the published description has the line (it should print 1):

   ```powershell
   (Invoke-RestMethod https://pypi.org/pypi/rapid-mmm/0.12.1.post1/json).info.description -split "`n" | Select-String -SimpleMatch "mcp-name: io.github.dataloton/rapid-mmm" | Measure-Object | Select-Object -ExpandProperty Count
   ```

3. From the repository root (where `server.json` is), check, log in,
   publish and look it up:

   ```powershell
   mcp-publisher validate
   ```

   ```powershell
   mcp-publisher login github
   ```

   (opens https://github.com/login/device for a code)

   ```powershell
   mcp-publisher publish
   ```

   ```powershell
   curl.exe "https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.dataloton/rapid-mmm"
   ```

If `publish` says "Registry validation failed for package", PyPI's
description lacks the `mcp-name` line. "You do not have permission"
means the name doesn't start with the logged-in account's namespace.

Later, a GitHub workflow can publish each tagged release with
`mcp-publisher login github-oidc` ([GitHub Actions page](https://modelcontextprotocol.io/registry/github-actions)).

## 4. Glama

Checked against Glama's [FAQ](https://glama.ai/mcp/faq) and its
[glama.json post](https://glama.ai/blog/2025-07-08-what-is-glamajson).
Glama lists local (stdio) servers. Its FAQ says a server on the official
registry needs no separate Glama submission, and that servers run from
source must be on GitHub.

1. After step 3, look for rapid-mmm at https://glama.ai/mcp/servers.
   If it isn't there, click **Add MCP Server** and enter:
   - Repository: `https://github.com/dataloton/rapid-mmm`
   - Name: `Rapid MMM`
   - Description: `Ask your marketing mix model anything, and know when not to trust the answer.`

   Glama runs its own checks (license, security scan, health test) while
   indexing.
2. Claim it: sign in with GitHub and open the listing's `/admin` page.
   A repository under a personal account is claimed straight away.
3. Optional, for its discovery score (the score checklist lists a
   `glama.json` in the repository root; a repository change, its own
   PR):

   ```json
   {
     "$schema": "https://glama.ai/mcp/schemas/server.json",
     "maintainers": [
       "dataloton"
     ]
   }
   ```

   After adding it, go through the claim again so Glama reads it.
4. Copy the listing's address and score badge for the awesome-mcp-servers
   entry in step 2.

## 5. PulseMCP

Checked against https://www.pulsemcp.com/submit (last updated
2026-09-03): submissions are paused, and the page says to publish to the
official registry, which PulseMCP will pick up once it reopens. Nothing
to do beyond step 3. Check the page again before the launch.

## 6. Smithery: to verify

I couldn't read Smithery's documentation: https://smithery.ai/docs and
its publish page returned 404 on 2026-12-21. A search result for its
publish page describes local stdio servers as a pre-built MCPB bundle
(`smithery mcp publish ./server.mcpb -n <org>/<server>`) and another
Smithery page calls hosted stdio deployment deprecated. Neither is
checked. Before doing anything, read the current docs from
https://smithery.ai (its docs index was given as
https://smithery.ai/docs/llms.txt), and find out whether a PyPI package
can be listed without building an MCPB bundle.
