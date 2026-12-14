# Connect Rapid MMM to Claude Desktop

Last checked against the platform's docs: 2026-12-14. `connect --print-only` and `doctor` were run, and the settings path in step 3 read, on one Windows 10 laptop with Claude Desktop from the Microsoft Store. Not yet tested end to end on a clean machine or on macOS.

Claude Desktop starts Rapid MMM on your computer and talks to it over MCP. Your data stays on your computer.

## What you need

- Claude Desktop on Windows or macOS (the regular installer or, on Windows, the Microsoft Store version).
- Python 3.12 or later.
- Rapid MMM 0.12 or later (next step).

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

## 2. Connect it

```
rapid-mmm connect claude-desktop
```

This one command:

- finds Claude Desktop's config file, wherever your version keeps it (see [the Microsoft Store version](#the-microsoft-store-version-on-windows) below);
- finds the server's full path, which Claude Desktop needs because it doesn't share your terminal's PATH;
- shows the entry before and after, and the servers it keeps;
- asks before it writes, and copies your config to a dated backup beside it first.

If an entry already runs Rapid MMM under another name, it updates that entry and doesn't add a second. If the computer has more than one Claude Desktop, it lists them and asks which one.

Useful additions: `--print-only` shows the change without making it; `--models PATH` points it at your own models (step 4); `--config PATH` names the config file yourself. See [docs/commands.md](../commands.md#connect).

Then **quit Claude Desktop completely** and open it again. Closing the window isn't enough; on Windows, quit it from the system tray.

With no other settings, Rapid MMM loads its built-in sample (business C, four engines on the same data), so you can try it straight away.

## 3. Check it works

First, see that Claude Desktop started the server. Where to look depends on the app's version:

- **Current layout:** **Settings** → **Desktop app** → **Extensions** → **Manage** → **Local MCP servers**. `rapid-mmm` should be listed as running.
- **Older layout:** **Settings** → **Developer**. If your Settings has no Developer entry, you have the current layout.

Then, in a new chat, ask:

> Using Rapid MMM, list the models and compare them on the sample.

Claude should call Rapid MMM's tools (it asks for your permission the first time) and answer with the four models' comparison and grades.

`rapid-mmm doctor` also shows, under "AI apps", each Claude Desktop it finds and whether Rapid MMM is connected to it.

## 4. Use your own models

```
rapid-mmm connect claude-desktop --models <folder with your models.json>
```

Replace `<folder with your models.json>` with that folder's path; a path with a space goes in double quotes. This adds an `env` block to the entry that points the server at your folder. Restart Claude Desktop after any change.

`rapid-mmm init` writes the fit configs and `models.json` for your own data; the models load once each engine's fit has been exported into that folder. See [docs/commands.md](../commands.md#init).

## The Microsoft Store version on Windows

Claude Desktop installed from the Microsoft Store is a packaged app, and it keeps its files in other folders than the regular installer:

| | Regular installer | Microsoft Store version |
|---|---|---|
| Config | `%APPDATA%\Claude\claude_desktop_config.json` | `%LOCALAPPDATA%\Claude-Data\claude_<id>\claude_desktop_config.json` |
| Logs | `%APPDATA%\Claude\logs` | `%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Local\Claude\logs` |

`<id>` is a short code that is part of the package's name. These Store locations aren't in Claude Desktop's documentation; they were read from a real install on 2026-12-14 and could change. `rapid-mmm connect` and `rapid-mmm doctor` find both versions on their own, and `doctor` prints the Store version's logs folder.

To tell which version you have, run `rapid-mmm doctor`: it names the Store version "Claude Desktop (Microsoft Store)".

**One thing differs for the Store version.** Windows gives a packaged app, and the programs it starts, a private copy of the AppData folder for new files. Rapid MMM keeps its own records (error logs, and the experiment registry for the built-in sample) in `%LOCALAPPDATA%\rapid-mmm`. When the Store version starts the server, those records go to `%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Local\rapid-mmm` instead, so:

- an experiment you register in a chat on the built-in sample isn't seen by `rapid-mmm` commands in a terminal, and the other way round;
- the server's error logs are in that folder, not the one `rapid-mmm doctor` shows;
- uninstalling Claude Desktop removes that folder.

With your own models (step 4) the experiment registry is the `experiments` folder beside your `models.json`, which is outside AppData, so the app and the terminal share it.

## Do it by hand

If you'd rather edit the config yourself, or `connect` can't find it:

1. Find the full path of the server command. Windows (PowerShell; use `where.exe`, because `where` on its own means something else in PowerShell):

   ```
   where.exe rapid-mmm-server
   ```

   macOS:

   ```
   command -v rapid-mmm-server
   ```

   With pip on Windows it ends in `.venv\Scripts\rapid-mmm-server.exe`. `rapid-mmm connect claude-desktop --print-only` prints the whole entry, path included, and changes nothing.

2. Open the config file. `rapid-mmm doctor` prints its path under "AI apps". In the older settings layout, **Settings** → **Developer** → **Edit Config** opens it.

3. Add a `rapid-mmm` entry under `mcpServers`. Keep any servers already there.

   ```json
   {
     "mcpServers": {
       "rapid-mmm": {
         "command": "<full path from step 1>",
         "env": {
           "MMM_DATA_DIR": "<folder with your models.json>"
         }
       }
     }
   }
   ```

   Replace `<full path from step 1>` with the path you copied, without the angle brackets and inside the quotes. Leave the `env` block out to use the built-in sample. On Windows, double every backslash inside JSON: a path that ends in `.venv\Scripts\rapid-mmm-server.exe` is written `.venv\\Scripts\\rapid-mmm-server.exe`. On macOS and Linux the path is written as it is.

4. Save the file, quit Claude Desktop completely, and open it again.

## If something goes wrong

| What you see | What to do |
|---|---|
| Rapid MMM doesn't appear at all | Run `rapid-mmm doctor`: under "AI apps" it says which config it found and whether the server is in it. If you edited the file by hand, check the JSON is valid (a missing comma is the usual cause). Then quit and reopen Claude Desktop fully. |
| `connect` says it changed the config, but the app doesn't show the server | You may have two Claude Desktop installs. `rapid-mmm doctor` lists each; connect the one you use with `--config`. |
| "Server disconnected" or it fails to start | Open `mcp.log` in the logs folder (below). Run the server's full path in a terminal: if it prints an error, fix that first. Run `rapid-mmm doctor`. |
| The command isn't found | Use the server's full path, not just `rapid-mmm-server`; `connect` writes it for you. |
| A tool answers with an error | Rapid MMM's errors say what happened, why, and what to do next. Follow the last part. |

Claude Desktop writes MCP logs here, including one file per server:

- Windows, regular installer: `%APPDATA%\Claude\logs`
- Windows, Microsoft Store version: `%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Local\Claude\logs` (`rapid-mmm doctor` prints the full path)
- macOS: `~/Library/Logs/Claude`

## Remove it

Delete the `rapid-mmm` entry from the config and restart Claude Desktop.
