"""rapid-mmm connect: register the rapid-mmm server in an AI app.

    rapid-mmm connect claude-desktop
    rapid-mmm connect cursor --models C:\\results
    rapid-mmm connect claude-code --print-only

Where each app keeps its servers, as its own documentation gave it on
2026-12-14 (docs/commands.md#connect has the links):

- **Claude Desktop:** `claude_desktop_config.json` in
  `~/Library/Application Support/Claude` (macOS), `%APPDATA%\\Claude`
  (Windows) or `~/.config/Claude` (Linux); servers under `mcpServers`.
  The Microsoft Store version on Windows keeps it in
  `%LOCALAPPDATA%\\Claude-Data\\claude_<id>` instead (`desktop_configs`,
  from a real install, not from the docs); with more than one install
  connect lists them and asks.
- **Cursor:** `~/.cursor/mcp.json`, or `.cursor/mcp.json` in a project;
  servers under `mcpServers`, a local one with `"type": "stdio"`.
- **Antigravity** (read 2026-12-24): `~/.gemini/config/mcp_config.json`,
  which its app, IDE and `agy` command share, or `.agents/mcp_config.json`
  in a project; servers under `mcpServers`, with no `type`.
- **Claude Code:** the documented way is its own command, `claude mcp add`,
  which stores a user-scope server in `~/.claude.json`. That file also
  holds the app's own state, so connect runs the command and never edits
  the file. `--project` writes `.mcp.json` in this folder, which the docs
  give as a plain file.

For a JSON config it: reads the file (and refuses one it can't read,
leaving it alone); shows the path, the entry before and after, and the
servers it keeps; asks; copies the file to a dated backup beside it, never
over an earlier backup; then writes the file with only its own entry
changed. `--print-only` stops after showing. `--config PATH` names the
file when the app keeps it somewhere else.

Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import sysconfig
from datetime import date
from pathlib import Path

from .. import errors
from ..errors import UserFileNotFoundError, UserRuntimeError, UserValueError
from ..textfiles import write_text
from .common import end_block, parser

APPS = {"claude-desktop": "Claude Desktop", "claude-code": "Claude Code", "cursor": "Cursor",
        "antigravity": "Antigravity"}
# The config an app reads from a project folder. Claude Desktop has none.
PROJECT_CONFIGS = {"claude-code": (".mcp.json",), "cursor": (".cursor", "mcp.json"),
                   "antigravity": (".agents", "mcp_config.json")}
DEFAULT_NAME = "rapid-mmm"                 # the name the connection guides use (docs/guides/)
SERVER = "rapid-mmm-server"
SERVER_COMMANDS = (SERVER, "meridian-mcp")  # meridian-mcp: the command's name before the rename, still installed
CHECKED = "2026-12-14"                     # when each app's config location was last read in its own docs
# Cursor: https://cursor.com/docs/context/mcp, which on that date redirected to
# https://docs.grok.com/build/agents-window/mcp ("Grok Build"); that page still
# gives ~/.cursor/mcp.json and .cursor/mcp.json, and "type": "stdio" as required.
# Antigravity: https://antigravity.google/docs/mcp, read 2026-12-24. The page
# writes the user's config as ~/.gemini/config/mcp_config.json for every system.
FIRST_QUESTION = "\"Compare the models\""


# ---------------------------------------------------------------- seams the tests replace

def interactive() -> bool:
    return bool(sys.stdin and sys.stdin.isatty())


def ask(question: str) -> str:
    return input(question).strip()


def home() -> Path:
    return Path.home()


def this_platform() -> str:
    return sys.platform


def claude_program() -> str | None:
    """Claude Code's own command, when it is on PATH."""
    return shutil.which("claude")


def run(cmd: list[str]) -> tuple[int, str]:
    """Run another program; its exit status and what it printed."""
    done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120, check=False)
    return done.returncode, (done.stdout + done.stderr).strip()


def server_command() -> str:
    """The full path of the rapid-mmm-server command. An app started from
    the desktop doesn't share the terminal's PATH, so the bare name isn't
    enough. Installed commands are in the scripts folder, not next to
    Python (docs/learnings/testing.md)."""
    name = SERVER + (".exe" if os.name == "nt" else "")
    beside = Path(sysconfig.get_path("scripts")) / name
    if beside.is_file():
        return str(beside)
    found = shutil.which(SERVER)
    if found:
        return str(Path(found).resolve())
    raise UserFileNotFoundError(
        what=f"rapid-mmm connect couldn't find the {SERVER} command to give the app.",
        why=(f"it isn't in this Python's scripts folder ({beside.parent}) or on PATH, which is "
             "what happens when rapid-mmm runs from a source folder without being installed."),
        next_step="install rapid-mmm (rapid-mmm doctor shows how it is installed), then run this again.")


# ---------------------------------------------------------------- where, and what

def desktop_configs(platform: str | None = None, env: dict | None = None,
                    home: Path | None = None) -> list[dict]:
    """Every Claude Desktop on this computer: kind ("regular" or "store"),
    label, config path and logs folder.

    The regular installer keeps `claude_desktop_config.json` in the folder
    the app's docs give. The Microsoft Store version doesn't: on Windows it
    is in `%LOCALAPPDATA%\\Claude-Data\\claude_<id>`, and its logs in
    `%LOCALAPPDATA%\\Packages\\Claude_<id>\\LocalCache\\Local\\Claude\\logs`
    (read from a real install on Windows 10, 2026-12-14; the app's docs
    don't give it). An app counts as installed when its folder is there;
    the regular one must hold more than the Store version's marker.
    With none, the regular location is returned, as the place a new config
    goes.
    """
    platform = platform or this_platform()
    env = os.environ if env is None else env
    base = home or globals()["home"]()
    if platform == "darwin":
        folder = base / "Library" / "Application Support" / "Claude"
    elif platform == "win32":
        folder = Path(env.get("APPDATA") or base / "AppData" / "Roaming") / "Claude"
    else:
        folder = Path(env.get("XDG_CONFIG_HOME") or base / ".config") / "Claude"
    regular = {"kind": "regular", "label": APPS["claude-desktop"],
               "path": folder / "claude_desktop_config.json", "logs": folder / "logs"}
    if platform != "win32":
        return [regular]
    local = Path(env.get("LOCALAPPDATA") or base / "AppData" / "Local")
    try:
        ids = sorted(p for p in (local / "Claude-Data").glob("claude_*") if p.is_dir())
        packages = {p.name.lower(): p for p in (local / "Packages").glob("Claude_*")}
    except OSError:
        ids, packages = [], {}
    store = []
    for data in ids:
        package = packages.get(data.name.lower(), local / "Packages" / ("C" + data.name[1:]))
        store.append({"kind": "store", "label": f"{APPS['claude-desktop']} (Microsoft Store)",
                      "path": data / "claude_desktop_config.json",
                      "logs": package / "LocalCache" / "Local" / "Claude" / "logs"})
    # The Store version leaves `.user-data-left.claude_<id>` in the regular
    # folder when it takes the data over: a folder with nothing else in it
    # is not a regular install.
    try:
        used = folder.is_dir() and any(not p.name.startswith(".user-data-left.") for p in folder.iterdir())
    except OSError:
        used = False
    found = ([regular] if used else []) + store
    return found or [regular]


def choose_desktop(found: list[dict]) -> dict:
    """The one Claude Desktop to connect. With several, list them and ask;
    with nobody to ask, say how to name one."""
    if len(found) == 1:
        return found[0]
    print(f"There is more than one Claude Desktop on this computer ({len(found)}):")
    for n, c in enumerate(found, start=1):
        state = "has a config" if c["path"].is_file() else "no config yet"
        print(f"  {n}. {c['label']}: {c['path']}  ({state})")
    answer = ""
    if interactive():
        try:
            answer = ask(f"Which one should rapid-mmm connect? [1-{len(found)}]: ")
        except EOFError:            # Windows calls its null device a terminal
            print()
    if answer.isdigit() and 1 <= int(answer) <= len(found):
        print()
        return found[int(answer) - 1]
    named = "; or ".join(f'--config "{c["path"]}"' for c in found)
    raise UserValueError(
        what=f"rapid-mmm connect found {len(found)} Claude Desktop installs and wasn't told which to connect.",
        why=("each keeps its own config (the regular installer and the Microsoft Store version use "
             "different folders), and connect changes one file at a time"
             + (f"; the answer {answer!r} names none of them." if answer else ".")),
        next_step=f"run it again with the config of the one you use: {named}. Nothing was changed.")


def config_path(app: str, *, project: bool = False, platform: str | None = None,
                env: dict | None = None, home: Path | None = None) -> Path:
    """The JSON file the app reads its servers from (for Claude Desktop,
    the first of `desktop_configs`)."""
    platform = platform or this_platform()
    env = os.environ if env is None else env
    base = home or globals()["home"]()
    if project:
        return Path.cwd().joinpath(*PROJECT_CONFIGS[app])
    if app == "cursor":
        return base / ".cursor" / "mcp.json"
    if app == "antigravity":
        return base / ".gemini" / "config" / "mcp_config.json"
    if app == "claude-desktop":
        return desktop_configs(platform, env, base)[0]["path"]
    return base / ".claude.json"           # Claude Code's own file: backed up, never edited


def models_env(models: Path | None) -> dict[str, str]:
    """The environment that points the server at the user's models."""
    if models is None:
        return {}
    path = Path(models)
    if path.is_dir():
        return {"MMM_DATA_DIR": str(path.resolve())}
    if path.is_file():
        return {"MMM_MODELS": str(path.resolve())}
    raise UserFileNotFoundError(
        what=f"rapid-mmm connect couldn't find the models at {path}.",
        why="--models takes the folder that holds the model exports, or a models.json file, and nothing is at that path.",
        next_step="check the path, or leave --models out to connect with the bundled sample models.")


def entry(app: str, models: Path | None) -> dict:
    """The server's entry in the app's config."""
    out: dict = {"type": "stdio"} if app == "cursor" else {}
    out["command"] = server_command()
    env = models_env(models)
    if env:
        out["env"] = env
    return out


MODEL_KEYS = ("MMM_DATA_DIR", "MMM_MODELS")      # where the server looks for models; MMM_MODELS wins


def keep_settings(old, new: dict) -> tuple[dict, list[str]]:
    """`new` with what the entry it replaces was set up with, and what to
    say about it. connect changes how the server is started (its command
    and arguments); the models it was pointed at, and any other setting,
    stay unless --models names new ones."""
    if not isinstance(old, dict):
        return new, []
    env = old.get("env") if isinstance(old.get("env"), dict) else {}
    # Another program's entry, or one reached by address, is replaced whole:
    # its settings aren't this server's.
    if not (is_server(old) or any(k.startswith(("MMM_", "RAPID_MMM_")) for k in env)):
        return new, []
    given = new.get("env") or {}
    if any(k in given for k in MODEL_KEYS):      # one or the other, never the old beside the new
        env = {k: v for k, v in env.items() if k not in MODEL_KEYS}
    kept = [k for k in env if k not in given]
    rest = {k: v for k, v in old.items()
            if k not in ("type", "command", "args", "env", "url", "serverUrl", "headers")}
    out = {**new, **rest}
    if env or given:
        out["env"] = {**env, **given}
    said = []
    if rest.get("disabled") is True:
        said.append("Note: this entry is switched off (\"disabled\": true) and stays so. Switch it on in the "
                    "app's list of servers, or the app won't start it.")
    if kept:
        said.append(f"Settings this entry already had are kept: {', '.join(kept)}.")
    beside = [k for k in ("MMM_EXPERIMENTS", "MMM_GEO_DATA") if k in kept]
    if beside and any(k in given for k in MODEL_KEYS):
        said.append(f"Check {' and '.join(beside)}: set for the models this entry had, and read with the new "
                    "ones too. Remove what doesn't belong to them from the entry.")
    models = next((k for k in ("MMM_MODELS", "MMM_DATA_DIR") if k in kept and env[k]), None)
    if models:
        said.append(f"So the server still loads the models {models} names, {env[models]}. Name others with "
                    f"--models; to go back to the bundled sample, remove {models} from the entry.")
        # MMM_MODELS may also be a list of name=folder pairs, which is no path.
        if not (models == "MMM_MODELS" and "=" in str(env[models])) and not Path(str(env[models])).exists():
            said.append(f"Note: nothing is at that path now ({env[models]}), so the server won't find the "
                        "models until it is back, or --models names where they are.")
    return out, said


def command(app: str, models: Path | None = None) -> str:
    """The command that connects ``app``, as a terminal takes it. ``models``: the folder of one's own models."""
    return f"rapid-mmm connect {app}" + (f" --models {shell_word(str(models))}" if models else "")


def shell_word(text: str) -> str:
    """One argument as a printed command needs it: quoted when the shell
    would split it or read something into it. PowerShell on Windows, a
    POSIX shell elsewhere."""
    if this_platform() != "win32":
        return shlex.quote(text)
    # PowerShell reads curly quotes as it reads straight ones.
    single = "".join(map(chr, range(0x2018, 0x201C)))
    curly = single + "".join(map(chr, range(0x201C, 0x201F)))
    if text and not re.search(rf"[\s'`$\"(){{}};,&|<>@#{curly}]", text):
        return text
    # Windows PowerShell hands a program its arguments without escaping the
    # quotes inside one, or a backslash before the closing quote it adds.
    sent = re.sub(r'(\\*)"', r'\1\1\\"', text)
    if re.search(r"\s", text):
        sent = re.sub(r"(\\+)$", r"\1\1", sent)
    if re.search(rf"[$`\"{curly}]", text):       # only single quotes stop PowerShell reading these
        return "'" + re.sub(f"(['{single}])", r"\1\1", sent) + "'"
    return f'"{sent}"'


def read_config(path: Path) -> dict:
    """The config as it is, {} when the file isn't there yet. Refuses a
    file it can't read: it is never overwritten on a guess."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise UserValueError(
            what=f"the app's config {path} isn't JSON rapid-mmm can read ({exc}).",
            why="connect changes one entry and keeps the rest, which it can only do for a file it can read.",
            next_step="fix the file in a text editor (or move it aside to start a new one), then run this again; "
                      "--print-only shows the entry to add by hand.") from None
    if not isinstance(data, dict):
        raise UserValueError(
            what=f"the app's config {path} isn't a JSON object.",
            why="the app reads its servers from an object with an mcpServers key.",
            next_step="fix the file in a text editor, then run this again; --print-only shows the entry to add by hand.")
    if not isinstance(data.get("mcpServers", {}), dict):
        raise UserValueError(
            what=f"in the app's config {path}, mcpServers isn't an object of server name to entry.",
            why="connect adds its entry to that object and keeps the others, and can't tell what is there.",
            next_step="fix the file in a text editor, then run this again; --print-only shows the entry to add by hand.")
    return data


def is_server(entry) -> bool:
    """Whether a config entry starts the rapid-mmm server, whatever the
    entry is called: its command, or one of its arguments (`uvx --from
    rapid-mmm rapid-mmm-server`), is the server command under its present
    or its old name, with or without a folder and `.exe`."""
    if not isinstance(entry, dict):
        return False
    args = entry.get("args") if isinstance(entry.get("args"), list) else []
    for word in [entry.get("command"), *args]:
        if not isinstance(word, str):
            continue
        base = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
        for ending in (".exe", ".cmd"):
            base = base.removesuffix(ending)
        if base in SERVER_COMMANDS:
            return True
    return False


def same_server(servers: dict, name: str | None) -> list[str]:
    """Other entries that start the rapid-mmm server (the README once called it "mmm")."""
    return [k for k, v in servers.items() if k != name and is_server(v)]


def choose_name(servers: dict, asked: str | None, where: str) -> tuple[str, bool]:
    """The entry to write, and whether it is an existing entry under another
    name. A name given with --name is used as it is. Otherwise an entry
    that already runs the server is updated rather than joined by a second
    one, which would show the app every tool twice."""
    if asked:
        return asked, False
    if DEFAULT_NAME in servers:
        return DEFAULT_NAME, False
    twins = same_server(servers, None)
    if len(twins) > 1:
        quoted = ", ".join(f'"{t}"' for t in twins)
        raise UserValueError(
            what=f"{where} already runs the rapid-mmm server under more than one name: {quoted}.",
            why="connect updates the entry that is there rather than add another, and can't tell which of these you use.",
            next_step=(f"say which to update with --name, e.g. --name {twins[0]}, and remove the other from "
                       "the app's config by hand; or give a new name with --name to add one more."))
    return (twins[0], True) if twins else (DEFAULT_NAME, False)


def connected() -> list[dict]:
    """For doctor: each app's user config and the entries in it that run
    the rapid-mmm server. Read-only, and never an error: a config that
    isn't there or can't be read has no entries."""
    rows = []
    for app, label in APPS.items():
        if app == "claude-desktop":
            found = desktop_configs()
            places = [{**c, "several": len(found) > 1} for c in found]
        else:
            places = [{"kind": "regular", "label": label, "path": config_path(app), "logs": None,
                       "several": False}]
        for place in places:
            path = place["path"]
            try:
                servers = json.loads(path.read_text(encoding="utf-8-sig")).get("mcpServers")
            except (OSError, ValueError, AttributeError):
                servers = None
            names = same_server(servers, None) if isinstance(servers, dict) else []
            envs = [(servers[n].get("env") or {}) if isinstance(servers[n], dict) else {} for n in names]
            rows.append({"app": app, "label": place["label"], "path": str(path), "there": path.is_file(),
                         "names": names, "kind": place["kind"], "several": place["several"],
                         "apart": place["kind"] == "store" and any(not e.get("RAPID_MMM_HOME") for e in envs),
                         "logs": str(place["logs"]) if place["kind"] == "store" else None})
    return rows


def backup_path(path: Path) -> Path:
    """A dated name beside the file that no earlier backup has."""
    stem = f"{path.name}.backup-{date.today().isoformat()}"
    candidate, n = path.with_name(stem), 1
    while candidate.exists():
        n += 1
        candidate = path.with_name(f"{stem}-{n}")
    return candidate


def confirm(question: str, yes: bool, print_only_hint: str) -> bool:
    if yes:
        return True
    if interactive():
        try:
            return ask(f"{question} [y/N]: ").lower() in ("y", "yes")
        except EOFError:            # Windows calls its null device a terminal
            print()
    raise UserValueError(
        what="rapid-mmm connect needs a yes before it changes an app's config, and there is nobody to ask.",
        why="it was started by another program, not typed in a terminal.",
        next_step=f"add --yes to make the change shown above, or --print-only to {print_only_hint}.")


def _json(value) -> str:
    return json.dumps(value, indent=2)


def _indent(text: str, by: str = "    ") -> str:
    return "\n".join(by + line for line in text.splitlines())


# ---------------------------------------------------------------- a JSON config

# ------------------------------------------- one user folder for a Store app and the terminal
#
# Windows gives a packaged (Microsoft Store) app, and the programs it
# starts, a private copy of AppData for new files (Microsoft's MSIX docs,
# "Understanding how packaged desktop apps run on Windows", read
# 2026-12-14: new files under AppData go to a per-user, per-app location;
# apart from AppData, the app writes wherever the user can). The server
# the Store version starts so kept its records where no terminal looks.
# The fix is a folder outside AppData that both are pointed at.

def _files(folder: Path) -> list[Path]:
    try:
        return sorted(p for p in folder.rglob("*") if p.is_file())
    except OSError:
        return []


def _inside(path: Path, roots: list[Path]) -> bool:
    here = os.path.normcase(os.path.abspath(path))
    return any(here == r or here.startswith(r + os.sep)
               for r in (os.path.normcase(os.path.abspath(root)) for root in roots))


def _count(n: int) -> str:
    return f"{n} file" + ("" if n == 1 else "s")


def store_folder(place: dict, old: dict | None) -> dict:
    """Where the Store app's server and this terminal can both keep
    rapid-mmm's records, and what that changes. Makes nothing."""
    base = home()
    appdata = [Path(os.environ.get("LOCALAPPDATA") or base / "AppData" / "Local"),
               Path(os.environ.get("APPDATA") or base / "AppData" / "Roaming")]
    kept = ((old or {}).get("env") or {}).get("RAPID_MMM_HOME") if isinstance(old, dict) else None
    mine = os.environ.get("RAPID_MMM_HOME")
    default = errors.shared_home()
    if kept and not _inside(Path(kept), appdata):
        folder, source = Path(kept), "entry"
    elif mine and not _inside(Path(mine), appdata):
        folder, source = Path(mine), "terminal"
    else:
        folder, source = default, "default"
    # What this terminal uses now, worked out without making a folder.
    # An empty shared folder counts as not used yet, so records still in
    # AppData are brought along.
    if mine:
        current = Path(mine)
    else:
        current = default if _files(default) else appdata[0] / "rapid-mmm"
    same = os.path.normcase(os.path.abspath(current)) == os.path.normcase(os.path.abspath(folder))
    follows = same or (source == "default" and not mine)
    private = place["logs"].parents[1] / "rapid-mmm"       # ...\LocalCache\Local\rapid-mmm
    # Records are copied only into the folder this terminal will read from
    # now on, and only when that folder holds nothing: never a merge.
    return {"folder": folder, "source": source, "current": current, "same": same,
            "terminal_follows": follows,
            "to_copy": _files(current) if follows and not same and not _files(folder) else [],
            "private": private, "private_files": len(_files(private))}


def terminal_note(plan: dict) -> list[str]:
    """Said whenever this terminal and the app's server would still keep
    their records in different folders."""
    if plan["terminal_follows"]:
        return []
    return [f"Note: this terminal keeps its records in {plan['current']}, and the app's server in "
            f"{plan['folder']}. To share one folder, set RAPID_MMM_HOME to {plan['folder']} in this "
            "terminal too."]


def store_folder_lines(plan: dict) -> list[str]:
    folder = plan["folder"]
    out = ["Windows gives a Microsoft Store app, and the server it starts, a private copy of AppData "
           "for new files, so records kept there are never seen by rapid-mmm in a terminal. The entry "
           f"below sets RAPID_MMM_HOME to a folder outside AppData that both can use: {folder}"]
    if plan["source"] == "entry":
        out.append("That folder is the one this entry already names, kept as it is.")
    if plan["to_copy"]:
        out.append(f"This terminal's records ({_count(len(plan['to_copy']))} in {plan['current']}) are "
                   "copied into it, each copy checked against its original; the originals are left as "
                   "they are and no longer read.")
    out += terminal_note(plan)
    if plan["private_files"]:
        out.append(f"The app's server has already written {_count(plan['private_files'])} to its "
                   f"private copy, {plan['private']}. They are left there and not merged; copy across "
                   "by hand any you still need (Windows removes that folder when the app is "
                   "uninstalled).")
    return out


def share_records(plan: dict) -> Path:
    """Make the shared folder, with this terminal's records copied in and
    every copy checked. The folder appears complete or not at all."""
    folder = plan["folder"]
    if not plan["to_copy"]:
        folder.mkdir(parents=True, exist_ok=True)
        return folder
    staging = folder.parent / f"{folder.name}.partial"
    problem = None
    try:
        if staging.exists():
            shutil.rmtree(staging)             # this command's own leftover
        for src in plan["to_copy"]:
            dst = staging / src.relative_to(plan["current"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            if dst.read_bytes() != src.read_bytes():
                problem = f"the copy of {src} doesn't match the original"
                break
        if problem is None:
            if folder.exists():
                folder.rmdir()                 # empty, or to_copy would be empty
            os.replace(staging, folder)
    except OSError as exc:
        problem = f"{type(exc).__name__}: {exc.strerror or exc}"
    if problem is None:
        return folder
    shutil.rmtree(staging, ignore_errors=True)
    raise UserRuntimeError(
        what=f"the folder {folder} couldn't be made with this terminal's records in it ({problem}).",
        why="connect copies the records first and changes the app's config only once every copy matches.",
        next_step=(f"nothing was changed and the records are still in {plan['current']}. Check the disk "
                   "has room and the folder can be written, then run this again."))


def connect_json(app: str, path: Path, asked: str | None, new: dict, *, print_only: bool, yes: bool,
                 place: dict | None = None) -> int:
    label = place["label"] if place else APPS[app]
    if place and place["kind"] == "store":
        print("This is the Microsoft Store version of Claude Desktop, which keeps its config and logs "
              f"in its own folders. Its logs (mcp.log says why a server didn't start): {place['logs']}")
    data = read_config(path)
    servers = data.get("mcpServers", {})
    name, existing = choose_name(servers, asked, f"the app's config {path}")
    old = servers.get(name)
    others = [k for k in servers if k != name]
    plan = store_folder(place, old) if place and place["kind"] == "store" else None
    new, kept = keep_settings(old, new)
    if plan:
        new = {**new, "env": {**(new.get("env") or {}), "RAPID_MMM_HOME": str(plan["folder"])}}
    restart = (f"quit {label} completely and start it again, then ask it: {FIRST_QUESTION}"
               if app != "claude-code" else f"start Claude Code in this folder and ask it: {FIRST_QUESTION}")

    print(f"{label} reads its servers from: {path}" + ("" if path.exists() else "  (not there yet)"))
    if old == new:
        print(f"The server \"{name}\" is already there, exactly as it would be written.")
        for line in terminal_note(plan) if plan else []:
            print(line)
        print()
        print(end_block([], restart, nothing="nothing: it was already connected"))
        return 0
    for line in store_folder_lines(plan) if plan else []:
        print(line)
    if existing:
        print(f"This file already runs the rapid-mmm server as \"{name}\". That entry is updated, "
              "rather than a second one added, which would show the app every tool twice. "
              f"To add a separate entry instead, give it a name with --name (e.g. --name {DEFAULT_NAME}).")
    print(f"Server \"{name}\", now:")
    print(_indent(_json(old) if old is not None else "(not there)"))
    print(f"Server \"{name}\", after:")
    print(_indent(_json(new)))
    for line in kept:
        print(line)
    print("Other servers, kept as they are: " + (", ".join(others) if others else "none"))
    print("Everything else in the file is kept as it is.")
    twins = same_server(servers, name)
    if twins:
        quoted = ", ".join(f'"{t}"' for t in twins)
        print(f"Note: this file also runs the rapid-mmm server as {quoted}. That entry is kept, so "
              "the app would show every tool twice. To update it instead, answer no and run this "
              f"with --name {twins[0]}; or remove it from the file by hand afterwards.")
    print()
    if print_only:
        print(f"To do it by hand, put this under \"mcpServers\" in that file:")
        print(_indent(_json({name: new})))
        print()
        print(end_block([], f"run it without --print-only to make the change, then {restart}",
                        nothing="nothing: --print-only"))
        return 0
    question = (f"Update the entry \"{name}\" in {path}?" if old is not None
                else f"Add the entry \"{name}\" to {path}?")
    if not confirm(question, yes, "see the entry and add it by hand"):
        print(end_block([], "run it again and answer y, or use --print-only to add the entry by hand",
                        nothing="nothing: you answered no"))
        return 0

    made = []
    if plan:                               # first: a failed copy leaves the config untouched
        made.append(("Folder for rapid-mmm's records, shared with the app", share_records(plan)))
    if path.exists():
        backup = backup_path(path)
        shutil.copy2(path, backup)
        if backup.read_bytes() != path.read_bytes():
            raise UserRuntimeError(
                what=f"the backup of {path} doesn't match the file, so nothing was changed.",
                why=f"the copy at {backup} differs from the original, which a full disk or another program writing the file can cause.",
                next_step="close the app, check the disk has room, and run this again.")
        made.append(("Backup of the config as it was", backup))
    updated = {**data, "mcpServers": {**{k: v for k, v in servers.items() if k != name}, name: new}}
    if old is not None:                    # an entry of ours keeps its place in the file
        updated["mcpServers"] = {k: (new if k == name else v) for k, v in servers.items()}
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, _json(updated) + "\n")
    made.insert(0, (f"{label} config, with the server \"{name}\"", path))
    print(end_block(made, restart))
    return 0


# ---------------------------------------------------------------- Claude Code, through its own command

def claude_command(program: str, name: str, new: dict) -> list[str]:
    """`claude mcp add [options] <name> -- <command>`. An option stands
    between --env and the name, or the name is read as one more KEY=value."""
    cmd = [program, "mcp", "add", "--scope", "user"]
    for key, value in (new.get("env") or {}).items():
        cmd += ["--env", f"{key}={value}"]
    return [*cmd, "--transport", "stdio", name, "--", new["command"]]


def user_servers(state: Path) -> dict:
    """The user-scope servers in Claude Code's own file, read only, to see
    whether the server is already there. {} when the file can't be read:
    the claude command then says what it finds."""
    try:
        servers = json.loads(state.read_text(encoding="utf-8")).get("mcpServers")
    except (OSError, ValueError, AttributeError):
        return {}
    return servers if isinstance(servers, dict) else {}


def connect_claude_code(asked: str | None, new: dict, *, print_only: bool, yes: bool) -> int:
    program = claude_program()
    state = config_path("claude-code")
    servers = user_servers(state)
    name, existing = choose_name(servers, asked, f"Claude Code's file {state}")
    there = name in servers
    new, kept = keep_settings(servers.get(name), new)

    def steps(prog: str) -> list[list[str]]:
        remove = [[prog, "mcp", "remove", "--scope", "user", name]] if there else []
        return [*remove, claude_command(prog, name, new)]

    print("Claude Code registers a server with its own command, which keeps it in "
          f"{state} for every project. rapid-mmm runs that command and doesn't edit the file.")
    if existing:
        print(f"That file already runs the rapid-mmm server as \"{name}\". That entry is updated, "
              "rather than a second one added, which would show Claude Code every tool twice. "
              f"To add a separate entry instead, give it a name with --name (e.g. --name {DEFAULT_NAME}).")
    if there:
        print(f"Server \"{name}\", now:")
        print(_indent(_json(servers[name])))
        print("Claude Code has no command to change an entry, so it is removed and added again. "
              "No other server is touched.")
        for line in kept:
            print(line)
        lost = [k for k in new if k not in ("type", "command", "args", "env")]
        if lost:
            print(f"The command can't carry {', '.join(lost)}, so set that again afterwards: the entry "
                  "above shows it as it is now.")
    twins = same_server(servers, name)
    if twins:
        quoted = ", ".join(f'"{t}"' for t in twins)
        print(f"Note: that file also runs the rapid-mmm server as {quoted}; that entry is kept.")
    print("The command:" if not there else "The commands:")
    for cmd in steps("claude"):
        print(f"    {' '.join(shell_word(c) for c in cmd)}")
    print()
    if print_only:
        print(end_block([], "run that yourself, then check with: claude mcp list",
                        nothing="nothing: --print-only"))
        return 0
    if program is None:
        raise UserFileNotFoundError(
            what="rapid-mmm connect couldn't find Claude Code's command, claude, on PATH.",
            why="it registers the server by running claude mcp add, the way Claude Code documents.",
            next_step=("install Claude Code or open a terminal where claude works and run this again; "
                       "or use --print-only for the command to run yourself; or --project to write "
                       ".mcp.json in this folder instead."))
    if not confirm("Run it?", yes, "get the command to run yourself"):
        print(end_block([], "run it again and answer y, or use --print-only for the command",
                        nothing="nothing: you answered no"))
        return 0
    made = []
    if state.is_file():
        backup = backup_path(state)
        shutil.copy2(state, backup)
        made.append(("Backup of Claude Code's file as it was", backup))
    for cmd in steps(program):
        code, said = run(cmd)
        if code != 0:
            break
    if code != 0:
        raise UserRuntimeError(
            what=(f"Claude Code's command didn't register the server (claude {' '.join(cmd[1:4])}, "
                  f"exit status {code})."),
            why=f"it said: {said or 'nothing'}.",
            next_step=(f"if a server called {name} is already there, see it with claude mcp get {name}, "
                       f"remove it with claude mcp remove {name}, and run this again; or choose another "
                       "name with --name."
                       + (f" The file as it was is at {made[0][1]}." if made else "")))
    made.insert(0, (f"Claude Code's file, with the server \"{name}\" (written by claude)", state))
    print(end_block(made, f"check it with: claude mcp list, then ask Claude Code: {FIRST_QUESTION}"))
    return 0


# ---------------------------------------------------------------- the command

def main(argv: list[str] | None = None) -> int:
    p = parser("connect", "Register the rapid-mmm server in an AI app: Claude Desktop, Claude Code, "
                          "Cursor or Antigravity. Shows the change and asks before making it; backs the "
                          "config up first.",
               "rapid-mmm connect claude-desktop --print-only")
    p.add_argument("app", help="claude-desktop, claude-code, cursor or antigravity")
    p.add_argument("--print-only", action="store_true", help="show what would change and change nothing")
    p.add_argument("--yes", action="store_true", help="make the change without asking")
    p.add_argument("--models", metavar="PATH",
                   help="your models: the folder of exports, or a models.json (default: the bundled sample)")
    p.add_argument("--name", help=f"the server's name in the app (default: {DEFAULT_NAME}, or the name of "
                                  "an entry that already runs the server, which is then updated)")
    p.add_argument("--project", action="store_true",
                   help="for claude-code, cursor and antigravity: this folder's config (.mcp.json, "
                        ".cursor/mcp.json, .agents/mcp_config.json), not the user's")
    p.add_argument("--config", metavar="PATH", help="the app's config file, when it isn't in the documented place")
    a = p.parse_args(argv)

    if a.app not in APPS:
        raise UserValueError(
            what=f"rapid-mmm connect doesn't know the app {a.app!r}.",
            why="it knows where four apps keep their servers, each checked against the app's own documentation.",
            next_step=(f"use one of: {', '.join(APPS)}. For another app, rapid-mmm connect claude-desktop "
                       "--print-only shows the entry most apps take under mcpServers."))
    if a.project and a.app not in PROJECT_CONFIGS:
        raise UserValueError(
            what="--project doesn't apply to Claude Desktop.",
            why=("Claude Desktop has one config for the whole computer; only Claude Code, Cursor and "
                 "Antigravity read one from a project folder."),
            next_step="leave --project out.")
    new = entry(a.app, Path(a.models) if a.models else None)
    if a.app == "claude-code" and not (a.project or a.config):
        return connect_claude_code(a.name, new, print_only=a.print_only, yes=a.yes)
    place = None
    if a.config:
        path = Path(a.config)
        if a.app == "claude-desktop":      # a Store app's config, named: still a Store app
            named = os.path.normcase(os.path.abspath(path))
            place = next((c for c in desktop_configs() if c["kind"] == "store"
                          and os.path.normcase(os.path.abspath(c["path"])) == named), None)
    elif a.app == "claude-desktop":
        place = choose_desktop(desktop_configs())
        path = place["path"]
    else:
        path = config_path(a.app, project=a.project)
    return connect_json(a.app, path.resolve() if path.exists() else path.absolute(), a.name, new,
                        print_only=a.print_only, yes=a.yes, place=place)
