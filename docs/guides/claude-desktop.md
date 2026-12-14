# Connect Rapid MMM to Claude Desktop

Last checked against the platform's docs: 2026-12-14. Not yet tested end to end on a clean machine.

Claude Desktop starts Rapid MMM on your computer and talks to it over MCP. Your data stays on your computer.

## What you need

- Claude Desktop on Windows or macOS.
- Python 3.12 or later.
- Rapid MMM installed (next step).

## 1. Install Rapid MMM

The simplest route is uv, which installs Rapid MMM in its own environment and puts its commands on your PATH:

```
uv tool install "rapid-mmm[diagnose]"
```

If you use pip instead, install it into a virtual environment. On Windows, call the environment's Python directly, because PowerShell often blocks `Activate.ps1`:

```
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install "rapid-mmm[diagnose]"
```

On macOS:

```
python3.13 -m venv .venv
.venv/bin/python -m pip install "rapid-mmm[diagnose]"
```

`[diagnose]` adds what the evidence grades and the data check need (numpy and pandas). To fit your own models as well, install `"rapid-mmm[standard]"` instead, which adds the engines that can share one environment.

Check that it works:

```
rapid-mmm doctor
```

## 2. Find the full path of the server command

Claude Desktop doesn't always see the same PATH as your terminal, so give it the full path.

Windows (PowerShell; use `where.exe`, because `where` on its own means something else in PowerShell):

```
where.exe rapid-mmm-server
```

macOS:

```
command -v rapid-mmm-server
```

Copy the path it prints. With pip on Windows it ends in `.venv\Scripts\rapid-mmm-server.exe`. The examples below call it `<full path from step 2>`.

## 3. Add Rapid MMM to Claude Desktop's config

If you have Rapid MMM 0.12 or later, one command makes this change for you:

```
rapid-mmm connect claude-desktop
```

It finds the server's full path itself (so you can skip step 2), shows the entry before and after and the servers it keeps, asks before it writes, and copies your config to a dated backup beside it first. If an entry already runs Rapid MMM under another name, it updates that entry and doesn't add a second. Add `--print-only` to see the change without making it, `--models PATH` to point it at your own models (step 5), or `--config PATH` if Claude Desktop keeps its config somewhere else. Then quit Claude Desktop completely and open it again. See [docs/commands.md](../commands.md#connect).

To do it by hand:

1. Open Claude Desktop, then **Settings** → **Developer** → **Edit Config**. This opens `claude_desktop_config.json`, creating it if needed. Use this button rather than looking for the file yourself: the file's location depends on how Claude Desktop was installed.
2. Add a `rapid-mmm` entry under `mcpServers`. Keep any servers already there.

```json
{
  "mcpServers": {
    "rapid-mmm": {
      "command": "<full path from step 2>"
    }
  }
}
```

Replace `<full path from step 2>` with the path you copied, without the angle brackets and inside the quotes. On Windows, double every backslash inside JSON: a path that ends in `.venv\Scripts\rapid-mmm-server.exe` is written `.venv\\Scripts\\rapid-mmm-server.exe`. On macOS and Linux the path is written as it is.

3. Save the file and **quit Claude Desktop completely**, then open it again. Closing the window isn't enough; on Windows, quit it from the system tray.

With no other settings, Rapid MMM loads its built-in sample (business C, four engines on the same data), so you can try it straight away.

## 4. Check it works

In a new chat, ask:

> Using Rapid MMM, list the models and compare them on the sample.

Claude should call Rapid MMM's tools (it asks for your permission the first time) and answer with the four models' comparison and grades.

## 5. Use your own models

Point Rapid MMM at the folder that holds your `models.json` by adding an `env` block:

```json
"rapid-mmm": {
  "command": "<full path from step 2>",
  "env": {
    "MMM_DATA_DIR": "<folder with your models.json>"
  }
}
```

Replace `<folder with your models.json>` with that folder's full path, without the angle brackets. On Windows, double the backslashes here too.

Or run `rapid-mmm connect claude-desktop --models <folder with your models.json>` (in a terminal the backslashes are single, and a path with a space goes in double quotes), which writes the same `env` block.

Restart Claude Desktop after any change. `rapid-mmm init` writes the fit configs and `models.json` for your own data; the models load once each engine's fit has been exported into that folder. See [docs/commands.md](../commands.md#init).

## If something goes wrong

| What you see | What to do |
|---|---|
| Rapid MMM doesn't appear at all | Check the JSON is valid (a missing comma is the usual cause), then quit and reopen Claude Desktop fully. |
| "Server disconnected" or it fails to start | Run the full command path from step 2 in a terminal. If it prints an error, fix that first. Run `rapid-mmm doctor`. |
| The command isn't found | Use the full path from step 2, not just `rapid-mmm-server`. |
| A tool answers with an error | Rapid MMM's errors say what happened, why, and what to do next. Follow the last part. |

Claude Desktop writes MCP logs here, including one file per server:

- Windows: `%APPDATA%\Claude\logs`
- macOS: `~/Library/Logs/Claude`

## Remove it

Delete the `rapid-mmm` entry from the config and restart Claude Desktop.
