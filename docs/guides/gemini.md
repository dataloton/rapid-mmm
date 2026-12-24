# Connect Rapid MMM to Google's Gemini tools (Antigravity)

Last checked against the platform's docs: 2026-12-24. Not yet tested end to end on a clean machine.

## Which Gemini product

| Product | Works with Rapid MMM? |
|---|---|
| Antigravity (desktop app, IDE and the `agy` CLI) | Yes. They run local servers and share one configuration. |
| Gemini CLI | Google stopped serving Gemini CLI for personal accounts (free, Google AI Pro and Ultra) on June 18, 2026 and moved them to Antigravity. If your organization still runs Gemini CLI, see the last section. |
| The Gemini app (gemini.google.com and mobile) | Not yet. Its custom Connected Apps reach servers hosted at a URL, and Rapid MMM runs on your computer. |

## What you need

- Antigravity installed and signed in.
- Python 3.12 or later.
- Rapid MMM installed:

```
uv tool install "rapid-mmm[diagnose]"
rapid-mmm doctor
```

(With pip, install `"rapid-mmm[diagnose]"` into a virtual environment and use the full path to its `rapid-mmm-server` below. On Windows that's `.venv\Scripts\rapid-mmm-server.exe`.)

`[diagnose]` adds what the evidence grades and the data check need. To fit your own models as well, install `"rapid-mmm[standard]"` instead.

## 1. Add Rapid MMM to the shared config

```
rapid-mmm connect antigravity
```

It shows the change, asks, backs up the config and adds the server with its full path. To use your own models instead of the built-in sample, add `--models` and the folder that holds your `models.json`. `--print-only` changes nothing, and `--project` writes `.agents/mcp_config.json` in the current folder instead (Antigravity reads it only once you trust that folder). More in [connect](../commands.md#connect).

**Or by hand.** The Antigravity desktop app, IDE and CLI read MCP servers from one file:

- macOS and Linux: `~/.gemini/config/mcp_config.json`
- Windows: `%USERPROFILE%\.gemini\config\mcp_config.json`

Add a `rapid-mmm` entry under `mcpServers`, keeping any servers already there:

```json
{
  "mcpServers": {
    "rapid-mmm": {
      "command": "rapid-mmm-server"
    }
  }
}
```

If the command isn't found, use the full path (`where.exe rapid-mmm-server` on Windows, `command -v rapid-mmm-server` on macOS and Linux). On Windows, double the backslashes inside JSON.

To use your own models instead of the built-in sample, add the folder that holds your `models.json`:

```json
"rapid-mmm": {
  "command": "rapid-mmm-server",
  "env": {
    "MMM_DATA_DIR": "/path/to/rapid-mmm-models"
  }
}
```

## 2. Check it works

- Antigravity desktop: quit it completely and start it again, then look under **Plugins** → **Installed** → **MCP Servers**. If MCP Servers isn't there, set **Settings** → **General** → **Interface Layout** to Software Engineering.
- Antigravity IDE: in the agent side panel, **…** → **MCP Servers** → **Manage MCP Servers**.
- Antigravity CLI: run `agy`, then type `/mcp`, which reads the config again.

Then ask:

> Using Rapid MMM, list the models and compare them on the sample.

With no `MMM_DATA_DIR`, Rapid MMM loads its built-in sample (business F).

## If something goes wrong

| What you see | What to do |
|---|---|
| The server doesn't appear | Check the JSON is valid and the entry doesn't say `"disabled": true`, then restart the app or `agy`. |
| A tool call stops after 3 minutes | That is Antigravity's own limit. Add `"timeoutSeconds": 600` to the entry; `connect` keeps it. |
| It fails to start | Run `rapid-mmm-server` in a terminal. If it prints an error, fix that first. Run `rapid-mmm doctor`. |
| Command not found | Use the full path to `rapid-mmm-server`. |

## If you still use Gemini CLI

`rapid-mmm connect` doesn't set up Gemini CLI. Where it still runs (for example in an organization account), add Rapid MMM for your user:

```
gemini mcp add -s user rapid-mmm rapid-mmm-server
```

Check with `gemini mcp list`, or `/mcp` inside a session. Gemini CLI only connects to local servers in a folder you've trusted; run `gemini trust` in that folder if Rapid MMM shows as disconnected.

## Remove it

Delete the `rapid-mmm` entry from `mcp_config.json` (or run `gemini mcp remove rapid-mmm` for Gemini CLI).
