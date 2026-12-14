# Connect Rapid MMM to Claude Code

Last checked against the platform's docs: 2026-12-14. Not yet tested end to end on a clean machine.

Claude Code starts Rapid MMM as a local process and uses its tools in your sessions. Your data stays on your computer.

## What you need

- Claude Code installed and signed in.
- Python 3.12 or later.
- Rapid MMM installed:

```
uv tool install "rapid-mmm[diagnose]"
rapid-mmm doctor
```

(With pip, install `"rapid-mmm[diagnose]"` into a virtual environment and use the full path to its `rapid-mmm-server` below. On Windows that's `.venv\Scripts\rapid-mmm-server.exe`.)

`[diagnose]` adds what the evidence grades and the data check need. To fit your own models as well, install `"rapid-mmm[standard]"` instead.

## 1. Add the server

Run this in your terminal, not inside a `claude` session:

```
claude mcp add --scope user rapid-mmm -- rapid-mmm-server
```

- `--scope user` makes Rapid MMM available in every project. Leave it out to add it to the current project only.
- Everything after `--` is the command Claude Code runs to start the server.

If you have Rapid MMM 0.12 or later, `rapid-mmm connect claude-code` runs this for you with the server's full path: it shows the `claude mcp add` command, asks, and copies `~/.claude.json` to a dated backup first. If a server that runs Rapid MMM is already there under any name, it removes and re-adds that one and doesn't add a second. `--print-only` shows the command without running it, `--models PATH` adds `MMM_DATA_DIR` (step 3), and `--project` writes `.mcp.json` in the current folder instead. See [docs/commands.md](../commands.md#connect).

## 2. Check it's connected

```
claude mcp list
```

Look for `rapid-mmm` with a connected status. "Added" only means the setting was written; `claude mcp list` is what tests the connection.

Then start a session and ask:

> Using Rapid MMM, list the models and compare them on the sample.

With no other settings, Rapid MMM loads its built-in sample (business C, four engines on the same data). Claude asks for permission the first time it uses the tools. Inside a session, `/mcp` shows the server and its tools.

## 3. Use your own models

Pass the folder that holds your `models.json` as an environment variable. Put another option, such as `--transport stdio`, between `--env` and the server name, or Claude Code reads the name as another variable:

```
claude mcp remove rapid-mmm
claude mcp add --env MMM_DATA_DIR=<folder with your models.json> --transport stdio --scope user rapid-mmm -- rapid-mmm-server
```

Replace `<folder with your models.json>` with that folder's full path, without the angle brackets. On Windows it is a Windows path (a drive letter and backslashes); put it in double quotes if it has a space in it.

`rapid-mmm connect claude-code --models <folder with your models.json>` does both steps.

`rapid-mmm init` writes the fit configs and `models.json` for your own data; the models load once each engine's fit has been exported into that folder. See [docs/commands.md](../commands.md#init).

## If something goes wrong

| What you see | What to do |
|---|---|
| `claude mcp list` shows it as failed | Run `rapid-mmm-server` in a terminal. If it prints an error, fix that first. Run `rapid-mmm doctor`. |
| Command not found | Use the full path to `rapid-mmm-server` (`where.exe rapid-mmm-server` on Windows, `command -v rapid-mmm-server` on macOS and Linux) after the `--`. |
| A tool answers with an error | Rapid MMM's errors say what happened, why, and what to do next. Follow the last part. |

## Remove it

```
claude mcp remove rapid-mmm
```
