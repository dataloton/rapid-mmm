# Connect Rapid MMM to ChatGPT (desktop app and Codex)

Last checked against the platform's docs: 2026-12-14. Not yet tested end to end on a clean machine.

## Where it works

| ChatGPT product | Works with Rapid MMM? |
|---|---|
| ChatGPT desktop app | Yes. It runs local servers through its Codex side. |
| Codex CLI and the Codex IDE extension | Yes. They share the desktop app's settings. |
| ChatGPT on the web (chatgpt.com) | Not yet. The web app only connects to servers hosted at a URL, and Rapid MMM runs on your computer. |

The desktop app, Codex CLI and the IDE extension share one configuration, so set it up once in any of them.

## What you need

- The ChatGPT desktop app, or Codex CLI.
- Python 3.12 or later.
- Rapid MMM installed:

```
uv tool install "rapid-mmm[diagnose]"
rapid-mmm doctor
```

(With pip, install `"rapid-mmm[diagnose]"` into a virtual environment and use the full path to its `rapid-mmm-server` below. On Windows that's `.venv\Scripts\rapid-mmm-server.exe`.)

`[diagnose]` adds what the evidence grades and the data check need. To fit your own models as well, install `"rapid-mmm[standard]"` instead.

`rapid-mmm connect` doesn't set up ChatGPT or Codex; it covers Claude Desktop, Claude Code and Cursor. Use the steps below.

## Option A: the desktop app

1. Open **Settings** → **MCP servers** → **Add server**.
2. Name it `rapid-mmm`, choose **STDIO**, and enter the command `rapid-mmm-server`. If it isn't found later, use the full path (`where.exe rapid-mmm-server` on Windows, `command -v rapid-mmm-server` on macOS).
3. Save, then select **Restart**.

## Option B: Codex CLI

```
codex mcp add rapid-mmm -- rapid-mmm-server
```

To use your own models instead of the built-in sample:

```
codex mcp add rapid-mmm --env MMM_DATA_DIR=/path/to/rapid-mmm-models -- rapid-mmm-server
```

## Recommended: allow more time

Rapid MMM's grading takes under a minute on the built-in sample (17 to 19 seconds on my laptop), and some tools take longer on large models. The defaults allow 10 seconds to start and 60 seconds per tool call. Raise them in `~/.codex/config.toml` (on Windows, `%USERPROFILE%\.codex\config.toml`):

```toml
[mcp_servers.rapid-mmm]
command = "rapid-mmm-server"
startup_timeout_sec = 30
tool_timeout_sec = 300

[mcp_servers.rapid-mmm.env]
MMM_DATA_DIR = "/path/to/rapid-mmm-models"
```

Leave out the `env` table to use the built-in sample. On Windows, write paths with forward slashes or doubled backslashes inside the quotes.

## Check it works

- Codex CLI: `codex mcp list` shows the configured servers.
- Desktop app: the server list shows whether it's enabled. In a conversation, type `/mcp`.

Then ask:

> Using Rapid MMM, list the models and compare them on the sample.

With no `MMM_DATA_DIR`, Rapid MMM loads its built-in sample (business C, four engines on the same data).

## If something goes wrong

| What you see | What to do |
|---|---|
| The server fails to start | Run `rapid-mmm-server` in a terminal. If it prints an error, fix that first. Run `rapid-mmm doctor`. |
| It starts but times out | Raise `startup_timeout_sec` and `tool_timeout_sec` as above. |
| Command not found | Use the full path to `rapid-mmm-server`. |
| You're on chatgpt.com | Use the desktop app or Codex instead; the web app can't reach servers on your computer. |

## Remove it

Delete the server in the desktop app's **MCP servers** list, or remove the `[mcp_servers.rapid-mmm]` tables from `config.toml`.
