# Connect Rapid MMM to Grok Build

Last checked against the platform's docs: 2026-12-14 ([MCP servers](https://docs.x.ai/build/features/mcp-servers), which redirected to `docs.grok.com/build/features/mcp-servers` that day). Not tested: I don't have Grok Build installed, so every command below is from that page, not from a run.

## Which Grok product

| Product | Works with Rapid MMM? |
|---|---|
| Grok Build (xAI's command-line tool, `grok`) | Yes. It starts local servers on your computer. |
| Grok in the cloud (the Grok app and website, Grok on X, cloud agents such as Grok Bot) | Not yet. Nothing running in the cloud can start a program on your computer, and Rapid MMM has no hosted version at a URL. The docs page above covers the terminal tool only and doesn't mention the cloud products. |

## What you need

- Grok Build installed and signed in (the `grok` command).
- Python 3.12 or later.
- Rapid MMM installed:

```
uv tool install "rapid-mmm[diagnose]"
rapid-mmm doctor
```

(With pip, install `"rapid-mmm[diagnose]"` into a virtual environment and use the full path to its `rapid-mmm-server` below. On Windows that's `.venv\Scripts\rapid-mmm-server.exe`.)

`[diagnose]` adds what the evidence grades and the data check need. To fit your own models as well, install `"rapid-mmm[standard]"` instead.

`rapid-mmm connect` doesn't set up Grok Build; it covers Claude Desktop, Claude Code and Cursor. Use the steps below.

## 1. Add Rapid MMM

```
grok mcp add rapid-mmm -- rapid-mmm-server
```

Everything after `--` is the command Grok runs to start the server. If the command isn't found, use its full path (`where.exe rapid-mmm-server` on Windows, `command -v rapid-mmm-server` on macOS and Linux).

This stores the server for your user in `~/.grok/config.toml`. To store it for one project instead, add `--scope project` before the name, which writes `.grok/config.toml` in the current folder. The docs give only the `~/.grok` form of these paths and say nothing about where the folder is on Windows.

**If Rapid MMM is already connected to Claude Code or Cursor,** Grok may show it without this step: it also loads servers from `~/.claude.json`, `.cursor/mcp.json` and a project's `.mcp.json`, at lower priority than its own `config.toml`. `grok inspect` shows each loaded server and where it came from.

## 2. Check it works

```
grok mcp list
```

`rapid-mmm` should be listed. `grok mcp doctor rapid-mmm` checks its configuration and whether it connects.

Then start `grok` and ask:

> Using Rapid MMM, list the models and compare them on the sample.

With no other settings, Rapid MMM loads its built-in sample (business C, four engines on the same data). Grok names each tool `<server>__<tool>`, so Rapid MMM's appear as `rapid-mmm__compare_models` and so on.

## 3. Use your own models

`grok mcp add` has no option for environment variables on the docs page, so point Rapid MMM at your models in the config file. Open `~/.grok/config.toml` and add an `env` line to the entry:

```toml
[mcp_servers.rapid-mmm]
command = "rapid-mmm-server"
env = { MMM_DATA_DIR = "<folder with your models.json>" }
```

Replace `<folder with your models.json>` with that folder's full path, without the angle brackets. On Windows, either double every backslash or put the path in single quotes instead of double quotes, which TOML reads as written.

`rapid-mmm init` writes the fit configs and `models.json` for your own data. See [docs/commands.md](../commands.md#init).

## If something goes wrong

| What you see | What to do |
|---|---|
| The server isn't listed | Run `grok mcp add` again and check `~/.grok/config.toml` has a `[mcp_servers.rapid-mmm]` entry. |
| It starts but doesn't connect | Run `grok mcp doctor rapid-mmm`. For a local server that starts but fails to connect, Grok saves what the server printed in `~/.grok/logs/mcp/rapid-mmm.stderr.log`. |
| It fails to start | Run `rapid-mmm-server` in a terminal. If it prints an error, fix that first. Run `rapid-mmm doctor`. |
| Command not found | Use the full path to `rapid-mmm-server`. |
| A tool answers with an error | Rapid MMM's errors say what happened, why, and what to do next. Follow the last part. |

## Remove it

```
grok mcp remove rapid-mmm
```
