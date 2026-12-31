"""`rapid-mmm connect`: register the rapid-mmm server in an AI app.

For Claude Desktop and Cursor it edits the app's JSON config: it backs the
file up under a dated name, shows exactly what will change, asks, and
never removes or alters another server. For Claude Code it runs the
documented `claude mcp add` (or writes `.mcp.json` with `--project`).
`--print-only` changes nothing.

Every test names its config with `--config` or a made-up home folder:
none touches this computer's real app configs.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path, PureWindowsPath

import pytest

from rapid_mmm import cli, errors
from rapid_mmm.cli import connect

OTHERS = {"mcpServers": {"filesystem": {"command": "npx", "args": ["-y", "fs-server", "C:/x"]},
                         "linear": {"url": "https://example.com/mcp", "headers": {"K": "${env:K}"}}},
          "globalShortcut": "Ctrl+Space"}
SERVER = "C:/tools/rapid-mmm-server.exe"


def call(*argv) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([str(a) for a in argv]) or 0
    return code, out.getvalue()


def refusal(*argv) -> errors.UserFacingError:
    with pytest.raises(errors.UserFacingError) as e:
        call(*argv)
    return e.value


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    """A known server command, nobody to ask unless a test says so, and no
    program started."""
    monkeypatch.setattr(connect, "server_command", lambda: SERVER)
    monkeypatch.setattr(connect, "interactive", lambda: False)
    monkeypatch.setattr(connect, "run", lambda cmd: pytest.fail(f"started a program: {cmd}"))


@pytest.fixture
def config(tmp_path):
    path = tmp_path / "app" / "claude_desktop_config.json"
    path.parent.mkdir()
    path.write_text(json.dumps(OTHERS, indent=4), encoding="utf-8")
    return path


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- where each app keeps its config

# Each location as parts below a made-up home folder, or below APPDATA where
# the app reads that (kept apart from the home folder, so the two can't be confused).
@pytest.mark.parametrize("app, platform, below, parts", [
    ("claude-desktop", "darwin", "home", ("Library", "Application Support", "Claude", "claude_desktop_config.json")),
    ("claude-desktop", "linux", "home", (".config", "Claude", "claude_desktop_config.json")),
    ("claude-desktop", "win32", "appdata", ("Claude", "claude_desktop_config.json")),
    ("cursor", "darwin", "home", (".cursor", "mcp.json")),
    ("cursor", "linux", "home", (".cursor", "mcp.json")),
    ("cursor", "win32", "home", (".cursor", "mcp.json")),
    ("antigravity", "darwin", "home", (".gemini", "config", "mcp_config.json")),
    ("antigravity", "linux", "home", (".gemini", "config", "mcp_config.json")),
    ("antigravity", "win32", "home", (".gemini", "config", "mcp_config.json")),
])
def test_each_apps_documented_config_location(tmp_path, app, platform, below, parts):
    roots = {"home": tmp_path / "someone", "appdata": tmp_path / "elsewhere" / "Roaming"}
    env = {"APPDATA": str(roots["appdata"])} if below == "appdata" else {}
    found = connect.config_path(app, platform=platform, env=env, home=roots["home"])
    assert found == roots[below].joinpath(*parts)


def test_project_configs_are_in_the_working_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert connect.config_path("cursor", project=True) == tmp_path / ".cursor" / "mcp.json"
    assert connect.config_path("claude-code", project=True) == tmp_path / ".mcp.json"
    assert connect.config_path("antigravity", project=True) == tmp_path / ".agents" / "mcp_config.json"


def test_an_app_it_doesnt_know_is_refused_with_the_ones_it_does():
    e = refusal("connect", "windsurf")
    assert "windsurf" in e.what
    assert all(app in e.next_step for app in ("claude-desktop", "claude-code", "cursor", "antigravity"))


# ---------------------------------------------------------------- Antigravity

def test_antigravity_gets_an_entry_in_the_config_its_app_ide_and_command_share(tmp_path, monkeypatch):
    monkeypatch.setattr(connect, "home", lambda: tmp_path)
    path = tmp_path / ".gemini" / "config" / "mcp_config.json"
    path.parent.mkdir(parents=True)
    before = {"mcpServers": {"db": {"serverUrl": "https://example.com/mcp"}}, "other": 1}
    path.write_text(json.dumps(before), encoding="utf-8")
    models = tmp_path / "results"
    models.mkdir()
    code, out = call("connect", "antigravity", "--models", models, "--yes")
    # No "type": Antigravity's docs list none, and read the transport from "command".
    ours = {"command": SERVER, "env": {"MMM_DATA_DIR": str(models.resolve())}}
    assert code == 0 and "quit Antigravity completely" in out
    assert read(path) == {"mcpServers": {**before["mcpServers"], "rapid-mmm": ours}, "other": 1}
    backups = [p for p in path.parent.iterdir() if p != path]
    assert len(backups) == 1 and read(backups[0]) == before


def test_antigravity_project_writes_the_folders_own_config(tmp_path, monkeypatch):
    monkeypatch.setattr(connect, "home", lambda: tmp_path / "home")
    monkeypatch.chdir(tmp_path)
    assert call("connect", "antigravity", "--project", "--yes")[0] == 0
    assert read(tmp_path / ".agents" / "mcp_config.json") == {"mcpServers": {"rapid-mmm": {"command": SERVER}}}
    assert not (tmp_path / "home").exists()


def test_an_update_drops_the_old_address_and_says_when_the_entry_is_switched_off(tmp_path):
    path = tmp_path / "mcp_config.json"
    path.write_text(json.dumps({"mcpServers": {"rapid-mmm": {
        "serverUrl": "http://localhost:8000/mcp", "env": {"MMM_DATA_DIR": str(tmp_path)},
        "disabled": True, "timeoutSeconds": 600}}}), encoding="utf-8")
    out = call("connect", "antigravity", "--config", path, "--yes")[1]
    # An entry names one transport: a serverUrl left beside a command would be two.
    assert read(path)["mcpServers"]["rapid-mmm"] == {
        "command": SERVER, "env": {"MMM_DATA_DIR": str(tmp_path)}, "disabled": True, "timeoutSeconds": 600}
    assert "switched off" in out


# ---------------------------------------------------------------- the entry

def test_the_entry_is_the_full_path_to_the_server_and_only_what_was_asked(tmp_path):
    assert connect.entry("claude-desktop", None) == {"command": SERVER}
    assert connect.entry("cursor", None) == {"type": "stdio", "command": SERVER}   # Cursor's docs require type
    models = tmp_path / "results"
    models.mkdir()
    assert connect.entry("claude-desktop", models) == {
        "command": SERVER, "env": {"MMM_DATA_DIR": str(models.resolve())}}
    listed = models / "models.json"
    listed.write_text("{}", encoding="utf-8")
    assert connect.entry("claude-desktop", listed)["env"] == {"MMM_MODELS": str(listed.resolve())}


def test_models_that_arent_there_are_refused(config, tmp_path):
    e = refusal("connect", "claude-desktop", "--config", config, "--yes", "--models", tmp_path / "nope")
    assert str(tmp_path / "nope") in e.what and read(config) == OTHERS


def test_the_server_command_is_found_in_the_scripts_folder(monkeypatch, tmp_path):
    monkeypatch.undo()
    exe = tmp_path / ("rapid-mmm-server.exe" if PureWindowsPath(connect.sys.executable).suffix else "rapid-mmm-server")
    exe.write_bytes(b"")
    monkeypatch.setattr(connect.sysconfig, "get_path", lambda name: str(tmp_path))
    assert Path(connect.server_command()) == exe
    exe.unlink()
    monkeypatch.setattr(connect.shutil, "which", lambda name: None)
    with pytest.raises(errors.UserFacingError) as e:
        connect.server_command()
    assert "rapid-mmm-server" in e.value.what


# ---------------------------------------------------------------- editing a JSON config

def test_print_only_shows_the_change_and_touches_nothing(config):
    before = config.read_bytes()
    code, out = call("connect", "claude-desktop", "--config", config, "--print-only")
    assert code == 0
    assert config.read_bytes() == before and list(config.parent.iterdir()) == [config]
    assert str(config) in out and '"rapid-mmm"' in out and SERVER in out
    assert "filesystem" in out and "linear" in out                    # the servers it keeps
    assert "Made: nothing" in out


def test_it_adds_the_server_keeps_every_other_key_and_backs_up_first(config):
    original = config.read_bytes()
    code, out = call("connect", "claude-desktop", "--config", config, "--yes")
    assert code == 0
    now = read(config)
    assert now["mcpServers"]["rapid-mmm"] == {"command": SERVER}
    assert {k: v for k, v in now["mcpServers"].items() if k != "rapid-mmm"} == OTHERS["mcpServers"]
    assert list(now["mcpServers"]) == ["filesystem", "linear", "rapid-mmm"]  # order kept, ours last
    assert now["globalShortcut"] == "Ctrl+Space"
    backups = [p for p in config.parent.iterdir() if p != config]
    assert len(backups) == 1 and date.today().isoformat() in backups[0].name
    assert backups[0].read_bytes() == original                         # byte for byte
    assert str(backups[0]) in out and str(config) in out
    assert "quit Claude Desktop completely and start it again" in out


def test_a_second_backup_on_the_same_day_never_replaces_the_first(config):
    call("connect", "claude-desktop", "--config", config, "--yes")
    first = [p for p in config.parent.iterdir() if p != config][0]
    kept = first.read_bytes()
    call("connect", "claude-desktop", "--config", config, "--yes", "--name", "mmm2")
    backups = sorted(p for p in config.parent.iterdir() if p != config)
    assert len(backups) == 2 and first.read_bytes() == kept
    assert "rapid-mmm" in read([b for b in backups if b != first][0])["mcpServers"]


def test_already_connected_changes_nothing_and_makes_no_backup(config):
    call("connect", "claude-desktop", "--config", config, "--yes")
    files = sorted(config.parent.iterdir())
    stamp = config.stat().st_mtime_ns
    code, out = call("connect", "claude-desktop", "--config", config, "--yes")
    assert code == 0 and "already" in out and "Made: nothing" in out
    assert sorted(config.parent.iterdir()) == files and config.stat().st_mtime_ns == stamp


def test_an_entry_of_the_same_name_is_shown_before_and_after(config):
    data = {**OTHERS, "mcpServers": {**OTHERS["mcpServers"], "rapid-mmm": {"command": "old-server"}}}
    config.write_text(json.dumps(data), encoding="utf-8")
    out = call("connect", "claude-desktop", "--config", config, "--print-only")[1]
    assert "old-server" in out and SERVER in out
    assert out.index("old-server") < out.index(SERVER)
    call("connect", "claude-desktop", "--config", config, "--yes")
    assert read(config)["mcpServers"]["rapid-mmm"] == {"command": SERVER}
    assert read(config)["mcpServers"]["filesystem"] == OTHERS["mcpServers"]["filesystem"]


@pytest.mark.parametrize("old_entry", [
    {"command": "C:\\old\\.venv\\Scripts\\rapid-mmm-server.exe"},      # the README's "mmm"
    {"command": "/opt/venv/bin/meridian-mcp", "env": {"MMM_DATA_DIR": "/data"}},   # the old command name
    {"command": "uvx", "args": ["--from", "rapid-mmm", "rapid-mmm-server"]},
])
def test_an_entry_under_any_name_that_runs_the_server_is_updated_not_duplicated(config, old_entry):
    """A second entry would give the app two copies of every tool."""
    data = {"mcpServers": {"filesystem": OTHERS["mcpServers"]["filesystem"], "mmm": old_entry,
                           "linear": OTHERS["mcpServers"]["linear"]}}
    config.write_text(json.dumps(data), encoding="utf-8")
    shown = call("connect", "claude-desktop", "--config", config, "--print-only")[1]
    assert 'already runs the rapid-mmm server as "mmm"' in shown and "--name" in shown
    assert json.dumps(old_entry, indent=2).splitlines()[1].strip() in shown        # the entry as it is
    out = call("connect", "claude-desktop", "--config", config, "--yes")[1]
    now = read(config)["mcpServers"]
    assert list(now) == ["filesystem", "mmm", "linear"]                # no second entry; its place kept
    # The command is the new one; the settings it had stay (v0.12 audit, 3: they were dropped).
    assert now["mmm"] == {"command": SERVER, **({"env": old_entry["env"]} if "env" in old_entry else {})}
    assert now["filesystem"] == data["mcpServers"]["filesystem"] and now["linear"] == data["mcpServers"]["linear"]
    assert 'the server "mmm"' in out


def test_it_asks_before_updating_the_existing_entry(config, monkeypatch):
    data = {"mcpServers": {"mmm": {"command": "meridian-mcp"}}}
    config.write_text(json.dumps(data), encoding="utf-8")
    asked = []
    monkeypatch.setattr(connect, "interactive", lambda: True)
    monkeypatch.setattr(connect, "ask", lambda q: (asked.append(q), "n")[1])
    call("connect", "claude-desktop", "--config", config)
    assert len(asked) == 1 and '"mmm"' in asked[0] and read(config) == data


def test_a_name_given_on_purpose_is_used_and_the_duplicate_is_pointed_out(config):
    data = {"mcpServers": {"mmm": {"command": "rapid-mmm-server"}}}
    config.write_text(json.dumps(data), encoding="utf-8")
    out = call("connect", "claude-desktop", "--config", config, "--yes", "--name", "rapid-mmm")[1]
    assert list(read(config)["mcpServers"]) == ["mmm", "rapid-mmm"]
    assert read(config)["mcpServers"]["mmm"] == {"command": "rapid-mmm-server"}    # never removed
    assert "every tool twice" in out and '"mmm"' in out


def test_two_existing_entries_are_not_guessed_between(config):
    data = {"mcpServers": {"mmm": {"command": "rapid-mmm-server"}, "old": {"command": "meridian-mcp"}}}
    config.write_text(json.dumps(data), encoding="utf-8")
    e = refusal("connect", "claude-desktop", "--config", config, "--yes")
    assert '"mmm"' in e.what and '"old"' in e.what and "--name mmm" in e.next_step
    assert read(config) == data


def test_a_server_that_only_looks_similar_is_not_taken_for_ours(config):
    data = {"mcpServers": {"mmm": {"command": "C:/x/not-rapid-mmm-server.exe"},
                           "notes": {"command": "node", "args": ["rapid-mmm-server-notes.js"]}}}
    config.write_text(json.dumps(data), encoding="utf-8")
    call("connect", "claude-desktop", "--config", config, "--yes")
    assert list(read(config)["mcpServers"]) == ["mmm", "notes", "rapid-mmm"]


def test_no_config_yet_makes_one_and_no_backup(tmp_path):
    path = tmp_path / "new app" / "mcp.json"
    code, out = call("connect", "cursor", "--config", path, "--yes")
    assert code == 0 and read(path) == {"mcpServers": {"rapid-mmm": {"type": "stdio", "command": SERVER}}}
    assert list(path.parent.iterdir()) == [path]
    assert b"\r\n" not in path.read_bytes()


@pytest.mark.parametrize("text, said", [
    ("{not json", "isn't JSON"),
    ("[1, 2]", "isn't a JSON object"),
    ('{"mcpServers": ["a"]}', "mcpServers"),
])
def test_a_config_it_cant_read_is_refused_and_left_alone(config, text, said):
    config.write_text(text, encoding="utf-8")
    e = refusal("connect", "claude-desktop", "--config", config, "--yes")
    assert said in e.what and str(config) in e.what
    assert config.read_text(encoding="utf-8") == text and list(config.parent.iterdir()) == [config]


def test_it_asks_and_no_means_nothing_changes(config, monkeypatch):
    asked = []
    monkeypatch.setattr(connect, "interactive", lambda: True)
    monkeypatch.setattr(connect, "ask", lambda q: (asked.append(q), "n")[1])
    before = config.read_bytes()
    code, out = call("connect", "claude-desktop", "--config", config)
    assert code == 0 and len(asked) == 1 and "Made: nothing" in out
    assert config.read_bytes() == before and list(config.parent.iterdir()) == [config]
    monkeypatch.setattr(connect, "ask", lambda q: "y")
    call("connect", "claude-desktop", "--config", config)
    assert "rapid-mmm" in read(config)["mcpServers"]


def ended(question):
    raise EOFError("EOF when reading a line")


def test_a_script_with_no_input_is_told_to_add_yes(config, tmp_path):
    """The real command with the null device as its input. Windows calls
    that device a terminal, so connect gets as far as its question there."""
    home = str(tmp_path / "home")
    env = {**os.environ, "HOME": home, "USERPROFILE": home, "APPDATA": home, "LOCALAPPDATA": home,
           "PYTHONPATH": str(Path(connect.__file__).resolve().parents[2])}
    code = ("import sys; from rapid_mmm import commands; from rapid_mmm.cli import connect; "
            f"connect.server_command = lambda: {SERVER!r}; "
            f"sys.argv = ['rapid-mmm', 'connect', 'claude-desktop', '--config', {str(config)!r}]; "
            "sys.exit(commands.rapid_mmm())")
    before = config.read_bytes()
    got = subprocess.run([sys.executable, "-c", code], stdin=subprocess.DEVNULL, capture_output=True,
                         text=True, encoding="utf-8", errors="replace", env=env, timeout=60)
    said = got.stdout + got.stderr
    assert got.returncode == 1
    assert "This is a bug" not in said and "What happened:" in said and "add --yes" in said, said
    assert config.read_bytes() == before and list(config.parent.iterdir()) == [config]


def test_an_input_that_ends_at_the_question_is_nobody_to_ask(config, monkeypatch):
    monkeypatch.setattr(connect, "interactive", lambda: True)
    monkeypatch.setattr(connect, "ask", ended)
    before = config.read_bytes()
    e = refusal("connect", "claude-desktop", "--config", config)
    assert "nobody to ask" in e.what and "--yes" in e.next_step and "--print-only" in e.next_step
    assert config.read_bytes() == before and list(config.parent.iterdir()) == [config]


def test_with_nobody_to_ask_it_changes_nothing_and_says_how(config):
    e = refusal("connect", "claude-desktop", "--config", config)
    assert "--yes" in e.next_step and "--print-only" in e.next_step
    assert read(config) == OTHERS and list(config.parent.iterdir()) == [config]


# ---------------------------------------------------------------- Claude Code

def test_claude_code_runs_the_documented_command_after_backing_up(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    state = home / ".claude.json"
    state.write_text('{"mcpServers": {"other": {"command": "x"}}, "numStartups": 3}', encoding="utf-8")
    ran = []
    monkeypatch.setattr(connect, "home", lambda: home)
    monkeypatch.setattr(connect, "claude_program", lambda: "C:/bin/claude.cmd")
    monkeypatch.setattr(connect, "run", lambda cmd: (ran.append(cmd), (0, "Added"))[1])
    models = tmp_path / "results"
    models.mkdir()
    code, out = call("connect", "claude-code", "--yes", "--models", models)
    assert code == 0
    # `claude mcp add [options] <name> -- <command>`; an option between --env and the name,
    # or the name is read as another KEY=value pair (Claude Code's MCP docs).
    assert ran == [["C:/bin/claude.cmd", "mcp", "add", "--scope", "user",
                    "--env", f"MMM_DATA_DIR={models.resolve()}", "--transport", "stdio",
                    "rapid-mmm", "--", SERVER]]
    backups = [p for p in home.iterdir() if p != state]
    assert len(backups) == 1 and backups[0].read_bytes() == state.read_bytes()
    assert "claude mcp list" in out


def test_claude_code_updates_an_existing_entry_by_removing_then_adding_it(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    (home / ".claude.json").write_text(json.dumps(
        {"mcpServers": {"mmm": {"type": "stdio", "command": "C:/old/meridian-mcp.exe"}, "other": {"command": "x"}}}),
        encoding="utf-8")
    ran = []
    monkeypatch.setattr(connect, "home", lambda: home)
    monkeypatch.setattr(connect, "claude_program", lambda: "claude")
    monkeypatch.setattr(connect, "run", lambda cmd: (ran.append(cmd), (0, "ok"))[1])
    code, out = call("connect", "claude-code", "--yes")
    assert code == 0
    assert ran == [["claude", "mcp", "remove", "--scope", "user", "mmm"],
                   ["claude", "mcp", "add", "--scope", "user", "--transport", "stdio", "mmm", "--", SERVER]]
    assert 'already runs the rapid-mmm server as "mmm"' in out
    assert not any("other" in part for cmd in ran for part in cmd)


def test_claude_code_print_only_gives_the_command_and_starts_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(connect, "home", lambda: tmp_path)
    monkeypatch.setattr(connect, "claude_program", lambda: None)
    code, out = call("connect", "claude-code", "--print-only")
    assert code == 0 and f"claude mcp add --scope user --transport stdio rapid-mmm -- {SERVER}" in out
    assert list(tmp_path.iterdir()) == []


def printed(out: str) -> list[str]:
    return [line.strip() for line in out.splitlines() if line.strip().startswith("claude mcp ")]


@pytest.mark.parametrize("platform", ["win32", "linux", "darwin"])
def test_the_printed_claude_command_quotes_a_path_with_a_space(tmp_path, monkeypatch, platform):
    """v0.12 audit, 48: printed without quotes, a home folder with a space
    in its name split the server's path and the models' in two. PowerShell
    gets double quotes, a POSIX shell single ones; each system's quoting is
    checked on every system, and read back as its shell reads it."""
    import shlex
    server = "C:/Program Files/py/rapid-mmm-server.exe"
    monkeypatch.setattr(connect, "this_platform", lambda: platform)
    monkeypatch.setattr(connect, "server_command", lambda: server)
    monkeypatch.setattr(connect, "home", lambda: tmp_path)
    monkeypatch.setattr(connect, "claude_program", lambda: None)
    models = tmp_path / "my results"
    models.mkdir()
    (line,) = printed(call("connect", "claude-code", "--print-only", "--models", models)[1])
    setting = f"MMM_DATA_DIR={models.resolve()}"
    if platform == "win32":
        # The tests below have the real PowerShell read it.
        assert f'"{setting}"' in line and line.endswith(f'-- "{server}"')
    else:
        assert f"'{setting}'" in line and line.endswith(f"-- '{server}'")
        assert shlex.split(line) == ["claude", "mcp", "add", "--scope", "user", "--env", setting,
                                     "--transport", "stdio", "rapid-mmm", "--", server]


def test_the_wizards_command_names_the_models_only_when_there_are_some(tmp_path):
    assert connect.command("cursor") == "rapid-mmm connect cursor"
    models = tmp_path / "my models"
    assert connect.command("cursor", models) == f"rapid-mmm connect cursor --models {connect.shell_word(str(models))}"
    assert connect.shell_word(str(models)) != str(models)              # a space needs quotes


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell only")
@pytest.mark.parametrize("folder", ["my results", "R$D results", "it's `here`", "plain"])
def test_powershell_passes_the_printed_command_on_whole(tmp_path, monkeypatch, folder):
    """The real shell reads the printed line; a stand-in for claude prints
    the arguments it was given."""
    import subprocess
    import sys
    server = str(tmp_path / "Program Files" / "rapid-mmm-server.exe")
    monkeypatch.setattr(connect, "server_command", lambda: server)
    monkeypatch.setattr(connect, "home", lambda: tmp_path)
    monkeypatch.setattr(connect, "claude_program", lambda: None)
    models = tmp_path / folder
    models.mkdir()
    (line,) = printed(call("connect", "claude-code", "--print-only", "--models", models)[1])
    show = tmp_path / "show.py"
    show.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
    done = subprocess.run(["powershell", "-NoProfile", "-Command",
                           f"& '{sys.executable}' '{show}' " + line.removeprefix("claude ")],
                          capture_output=True, text=True, timeout=120)
    assert json.loads(done.stdout) == [
        "mcp", "add", "--scope", "user", "--env", f"MMM_DATA_DIR={models.resolve()}",
        "--transport", "stdio", "rapid-mmm", "--", server], done.stderr


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell only")
def test_powershell_passes_every_kept_setting_on_whole(tmp_path):
    """A kept setting can hold anything, not only a path."""
    import subprocess
    import sys
    words = ["K=C:\\my results\\", "K=C:\\R$D x\\", "K=C:\\a;b\\", 'K={"a": 1}', 'K={"a":1}', 'K=a"b',
             "K=" + chr(0x201C) + "x" + chr(0x201D) + " y", "K=it" + chr(0x2019) + "s", "K=plain"]
    show = tmp_path / "show.py"
    show.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
    script = tmp_path / "line.ps1"
    script.write_text(f"& '{sys.executable}' '{show}' " + " ".join(map(connect.shell_word, words)),
                      encoding="utf-8-sig")
    done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                          capture_output=True, text=True, timeout=120)
    assert json.loads(done.stdout) == words, done.stderr


# ---------------------------------------------------------------- updating keeps the user's settings

def with_entry(path: Path, entry: dict) -> Path:
    path.write_text(json.dumps({"mcpServers": {"rapid-mmm": entry}}), encoding="utf-8")
    return path


def test_updating_without_models_keeps_the_models_and_every_other_setting(config, tmp_path):
    """v0.12 audit, 3: an update after an upgrade dropped MMM_DATA_DIR, and the app
    went back to the bundled sample without a word."""
    mine = tmp_path / "mine"
    mine.mkdir()
    env = {"MMM_DATA_DIR": str(mine), "MMM_EXPERIMENTS": "C:/tests", "OMP_NUM_THREADS": "1"}
    with_entry(config, {"command": "C:/old/rapid-mmm-server.exe", "args": ["--old"], "env": env, "disabled": False})
    code, out = call("connect", "claude-desktop", "--config", config, "--yes")
    assert code == 0
    assert read(config)["mcpServers"]["rapid-mmm"] == {"command": SERVER, "env": env, "disabled": False}
    assert "MMM_DATA_DIR" in out and "kept" in out and "--models" in out
    # A second run finds nothing to change.
    assert "already there, exactly" in call("connect", "claude-desktop", "--config", config, "--yes")[1]


def test_new_models_replace_the_old_ones_whichever_way_they_were_named(config, tmp_path):
    """The server reads MMM_MODELS before MMM_DATA_DIR, so the old one can't stay beside the new."""
    new = tmp_path / "new"
    new.mkdir()
    with_entry(config, {"command": SERVER, "env": {"MMM_MODELS": "C:/old/models.json", "MMM_EXPERIMENTS": "C:/tests"}})
    out = call("connect", "claude-desktop", "--config", config, "--yes", "--models", new)[1]
    assert read(config)["mcpServers"]["rapid-mmm"]["env"] == {
        "MMM_DATA_DIR": str(new.resolve()), "MMM_EXPERIMENTS": "C:/tests"}
    assert "Check MMM_EXPERIMENTS" in out            # the old models' tests, read with the new ones


def test_models_kept_that_are_no_longer_there_are_named(config, tmp_path):
    gone = tmp_path / "gone"
    with_entry(config, {"command": "C:/old/rapid-mmm-server.exe", "env": {"MMM_DATA_DIR": str(gone)}})
    out = call("connect", "claude-desktop", "--config", config, "--yes")[1]
    assert str(gone) in out and "nothing is at that path" in out


@pytest.mark.parametrize("old", [
    {"type": "http", "url": "http://127.0.0.1:8000/mcp", "headers": {"Authorization": "x"}},
    {"command": "npx", "args": ["other"], "env": {"API_KEY": "k"}},
], ids=["by address", "another program"])
def test_an_entry_that_isnt_this_server_is_replaced_whole(old):
    new = {"type": "stdio", "command": SERVER}
    assert connect.keep_settings(old, new) == (new, [])


def test_an_address_never_stays_beside_the_command():
    out, _ = connect.keep_settings({"url": "http://127.0.0.1:8000/mcp", "headers": {}, "command": SERVER,
                                    "env": {"MMM_DATA_DIR": "m"}}, {"command": SERVER})
    assert "url" not in out and "headers" not in out and out["env"] == {"MMM_DATA_DIR": "m"}


def test_claude_code_keeps_the_models_when_it_removes_and_adds_the_entry(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    mine = tmp_path / "mine"
    mine.mkdir()
    with_entry(home / ".claude.json", {"type": "stdio", "command": "C:/old/rapid-mmm-server.exe",
                                       "env": {"MMM_DATA_DIR": str(mine)}, "timeout": 60})
    ran = []
    monkeypatch.setattr(connect, "home", lambda: home)
    monkeypatch.setattr(connect, "claude_program", lambda: "claude")
    monkeypatch.setattr(connect, "run", lambda cmd: (ran.append(cmd), (0, "ok"))[1])
    out = call("connect", "claude-code", "--yes")[1]
    assert f"MMM_DATA_DIR={mine}" in ran[1] and "kept" in out
    assert "can't carry timeout" in out              # claude mcp add has no flag for it


def test_claude_code_without_the_claude_command_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(connect, "home", lambda: tmp_path)
    monkeypatch.setattr(connect, "claude_program", lambda: None)
    e = refusal("connect", "claude-code", "--yes")
    assert "claude" in e.what and "--print-only" in e.next_step and "--project" in e.next_step


def test_claude_code_reports_the_commands_own_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(connect, "home", lambda: tmp_path)
    monkeypatch.setattr(connect, "claude_program", lambda: "claude")
    monkeypatch.setattr(connect, "run", lambda cmd: (1, "MCP server mmm already exists in user config"))
    e = refusal("connect", "claude-code", "--yes")
    assert "already exists" in e.why and "claude mcp remove" in e.next_step


def test_claude_code_project_writes_mcp_json_here(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert call("connect", "claude-code", "--project", "--yes")[0] == 0
    assert read(tmp_path / ".mcp.json") == {"mcpServers": {"rapid-mmm": {"command": SERVER}}}


# ---------------------------------------------------------------- doctor

def test_doctor_says_which_apps_are_connected_and_how_to_connect_the_rest(tmp_path, monkeypatch):
    from rapid_mmm.cli import doctor
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: {"rscript": None, "fix": "install R"})
    home = tmp_path / "home"
    (home / ".cursor").mkdir(parents=True)
    (home / ".cursor" / "mcp.json").write_text(json.dumps(
        {"mcpServers": {"mmm": {"type": "stdio", "command": "C:/x/meridian-mcp.exe"}, "fs": {"command": "npx"}}}),
        encoding="utf-8")
    (home / ".claude.json").write_text("{not json", encoding="utf-8")        # unreadable: not an error
    monkeypatch.setattr(connect, "home", lambda: home)
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))   # or this computer's Store app is found
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    before = sorted(p.as_posix() for p in home.rglob("*"))
    out = call("doctor")[1]
    section = out[out.index("AI apps"):out.index("Folders")]
    assert 'Cursor: connected as "mmm"' in section and '"fs"' not in section
    assert "Claude Desktop: not connected" in section and "rapid-mmm connect claude-desktop" in section
    assert "Claude Code: not connected" in section and "rapid-mmm connect claude-code" in section
    assert "To fix" not in out or "connect" not in out[out.index("To fix"):]   # a note, never a fix
    assert sorted(p.as_posix() for p in home.rglob("*")) == before            # doctor only reads


# ------------------------------------------------- Claude Desktop from the Microsoft Store
#
# The Store version keeps its config in %LOCALAPPDATA%\Claude-Data\claude_<id>
# and its logs in %LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Local\Claude\logs
# (the layout on a real Windows 10 laptop, 2026-12-14); %APPDATA%\Claude is
# the regular installer's. connect and doctor looked only in the second.

STORE_ID = "claude_abc123xyz"


@pytest.fixture
def windows(tmp_path, monkeypatch):
    """A made-up Windows profile: nothing of Claude's in it yet."""
    profile = tmp_path / "profile"
    roaming, local = profile / "AppData" / "Roaming", profile / "AppData" / "Local"
    roaming.mkdir(parents=True)
    local.mkdir(parents=True)
    monkeypatch.setattr(connect, "this_platform", lambda: "win32")
    monkeypatch.setattr(connect, "home", lambda: profile)
    monkeypatch.setattr(errors, "this_platform", lambda: "win32")
    monkeypatch.setattr(errors, "shared_home", lambda: profile / ".rapid-mmm")
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    return {"regular": roaming / "Claude" / "claude_desktop_config.json",
            "store": local / "Claude-Data" / STORE_ID / "claude_desktop_config.json",
            "logs": local / "Packages" / "Claude_abc123xyz" / "LocalCache" / "Local" / "Claude" / "logs",
            "local": local}


def install(windows, *kinds, config: dict | None = None):
    for kind in kinds:
        windows[kind].parent.mkdir(parents=True, exist_ok=True)
        if config is not None:
            windows[kind].write_text(json.dumps(config), encoding="utf-8")
    if "store" in kinds:
        windows["logs"].mkdir(parents=True, exist_ok=True)


def test_the_regular_app_alone_is_found_as_before(windows):
    install(windows, "regular", config=OTHERS)
    code, out = call("connect", "claude-desktop", "--yes")
    assert code == 0 and str(windows["regular"]) in out and "Microsoft Store" not in out
    assert read(windows["regular"])["mcpServers"]["rapid-mmm"] == {"command": SERVER}
    assert not windows["store"].parent.exists()


def test_the_store_app_alone_is_found_without_being_named(windows):
    install(windows, "store")                              # installed, no config file yet
    code, out = call("connect", "claude-desktop", "--yes")
    assert code == 0
    assert read(windows["store"])["mcpServers"]["rapid-mmm"]["command"] == SERVER
    assert "Microsoft Store" in out and str(windows["store"]) in out
    assert str(windows["logs"]) in out                     # where the app says why a server didn't start
    assert not windows["regular"].parent.exists()          # nothing made for an app that isn't installed


def test_with_both_and_nobody_to_ask_it_lists_them_and_changes_nothing(windows):
    install(windows, "regular", "store", config=OTHERS)
    e = refusal("connect", "claude-desktop", "--yes")
    for part in ("What happened:", "Why:", "What to do:"):
        assert part in e.message
    assert f'--config "{windows["regular"]}"' in e.message and f'--config "{windows["store"]}"' in e.message
    assert read(windows["regular"]) == OTHERS and read(windows["store"]) == OTHERS


@pytest.mark.parametrize("answer, chosen", [("1", "regular"), ("2", "store")])
def test_with_both_it_lists_them_and_asks_which(windows, monkeypatch, answer, chosen):
    install(windows, "regular", "store", config=OTHERS)
    asked = []
    monkeypatch.setattr(connect, "interactive", lambda: True)
    monkeypatch.setattr(connect, "ask", lambda q: (asked.append(q), answer if len(asked) == 1 else "y")[1])
    code, out = call("connect", "claude-desktop")
    assert code == 0 and len(asked) == 2                   # which one, then the usual yes
    assert out.index(str(windows["regular"])) < out.index(str(windows["store"])) < out.index("Server \"rapid-mmm\", now:")
    other = "store" if chosen == "regular" else "regular"
    assert "rapid-mmm" in read(windows[chosen])["mcpServers"] and read(windows[other]) == OTHERS


def test_an_answer_that_names_neither_changes_nothing(windows, monkeypatch):
    install(windows, "regular", "store", config=OTHERS)
    monkeypatch.setattr(connect, "interactive", lambda: True)
    monkeypatch.setattr(connect, "ask", lambda q: "both")
    e = refusal("connect", "claude-desktop")
    assert "--config" in e.message
    assert read(windows["regular"]) == OTHERS and read(windows["store"]) == OTHERS


def test_an_input_that_ends_at_which_one_changes_nothing(windows, monkeypatch):
    install(windows, "regular", "store", config=OTHERS)
    monkeypatch.setattr(connect, "interactive", lambda: True)
    monkeypatch.setattr(connect, "ask", ended)
    e = refusal("connect", "claude-desktop")
    assert "wasn't told which" in e.what and f'--config "{windows["store"]}"' in e.next_step
    assert read(windows["regular"]) == OTHERS and read(windows["store"]) == OTHERS


def test_two_store_installs_are_listed_too(windows):
    install(windows, "store")
    second = windows["local"] / "Claude-Data" / "claude_other999" / "claude_desktop_config.json"
    second.parent.mkdir()
    e = refusal("connect", "claude-desktop", "--print-only")
    assert str(windows["store"]) in e.message and str(second) in e.message


def test_config_names_the_file_and_nothing_is_asked(windows):
    install(windows, "regular", "store", config=OTHERS)
    code, _ = call("connect", "claude-desktop", "--yes", "--config", windows["store"])
    assert code == 0 and "rapid-mmm" in read(windows["store"])["mcpServers"]
    assert read(windows["regular"]) == OTHERS


def test_the_store_folders_mean_nothing_on_another_system(windows, monkeypatch):
    install(windows, "store")
    monkeypatch.setattr(connect, "this_platform", lambda: "darwin")
    found = connect.desktop_configs()
    assert [c["kind"] for c in found] == ["regular"] and "Library" in str(found[0]["path"])


def test_doctor_lists_each_claude_desktop_it_finds_with_the_store_apps_logs(windows, monkeypatch):
    from rapid_mmm.cli import doctor
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: {"rscript": None, "fix": "install R"})
    install(windows, "store", config={"mcpServers": {"rapid-mmm": {"command": SERVER}}})
    out = call("doctor")[1]
    section = out[out.index("AI apps"):out.index("Folders")]
    assert 'Claude Desktop (Microsoft Store): connected as "rapid-mmm"' in section
    assert str(windows["store"]) in section and str(windows["logs"]) in section
    assert str(windows["regular"]) not in section          # not installed, so not listed
    install(windows, "regular", config=OTHERS)
    section = call("doctor")[1]
    section = section[section.index("AI apps"):section.index("Folders")]
    assert "Claude Desktop: not connected" in section and str(windows["regular"]) in section
    assert 'Claude Desktop (Microsoft Store): connected as "rapid-mmm"' in section
    assert f'rapid-mmm connect claude-desktop --config "{windows["regular"]}"' in section


def test_a_regular_folder_holding_only_the_store_apps_marker_is_not_an_install(windows):
    """The Store version leaves `.user-data-left.<id>` in %APPDATA%\\Claude
    (seen on the laptop this layout was read from): alone, it must not make
    connect ask between two apps when there is one."""
    install(windows, "store")
    windows["regular"].parent.mkdir(parents=True)
    (windows["regular"].parent / f".user-data-left.{STORE_ID}").write_text("moved", encoding="utf-8")
    assert [c["kind"] for c in connect.desktop_configs()] == ["store"]
    code, _ = call("connect", "claude-desktop", "--yes")
    assert code == 0 and "rapid-mmm" in read(windows["store"])["mcpServers"]
    assert not windows["regular"].exists()
    (windows["regular"].parent / "logs").mkdir()           # anything else: the regular app was used here
    assert [c["kind"] for c in connect.desktop_configs()] == ["regular", "store"]


# ------------------------------------------- one user folder for the Store app and the terminal
#
# Windows gives a packaged app, and the programs it starts, a private copy
# of AppData for new files: the server started by the Store version wrote
# its records to Packages\Claude_<id>\LocalCache\Local\rapid-mmm, which no
# rapid-mmm command in a terminal reads. Locations outside AppData are not
# redirected, so connect points the server at one and the terminal uses it.

def records(folder: Path, files: dict) -> None:
    for rel, text in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def tree(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


@pytest.fixture
def store(windows, monkeypatch):
    """The Store version alone, and a terminal with records in the default
    user folder (no RAPID_MMM_HOME)."""
    monkeypatch.delenv("RAPID_MMM_HOME", raising=False)
    install(windows, "store")
    windows["mine"] = windows["local"] / "rapid-mmm"
    windows["shared"] = windows["store"].parents[4] / ".rapid-mmm"       # <profile>\.rapid-mmm
    windows["private"] = windows["logs"].parents[1] / "rapid-mmm"        # the app's private copy
    records(windows["mine"], {"experiments/t1.json": '{"id": "t1"}', "logs/error1.txt": "boom"})
    return windows


def test_the_default_user_folder_moves_out_of_appdata_only_once_the_shared_one_exists(store):
    assert errors.user_data_dir() == Path(os.path.realpath(store["mine"]))
    assert not store["shared"].exists()                       # asking where it is makes nothing there
    store["shared"].mkdir()
    assert errors.user_data_dir() == Path(os.path.realpath(store["shared"]))


def test_the_shared_folder_is_a_windows_rule(store, monkeypatch):
    store["shared"].mkdir()
    monkeypatch.setattr(errors, "this_platform", lambda: "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(store["local"] / "xdg"))
    assert errors.user_data_dir() == Path(os.path.realpath(store["local"] / "xdg" / "rapid-mmm"))


def test_the_store_apps_server_and_the_terminal_get_one_folder_outside_appdata(store):
    before = tree(store["mine"])
    code, out = call("connect", "claude-desktop", "--yes")
    assert code == 0
    env = read(store["store"])["mcpServers"]["rapid-mmm"]["env"]
    assert env == {"RAPID_MMM_HOME": str(store["shared"])}
    assert store["local"] not in store["shared"].parents      # outside AppData
    assert tree(store["shared"]) == before                    # the terminal's records came along
    assert tree(store["mine"]) == before                      # and the originals are as they were
    assert errors.user_data_dir() == Path(os.path.realpath(store["shared"]))   # the terminal reads it too
    assert str(store["shared"]) in out and str(store["mine"]) in out and "2 files" in out


def test_print_only_and_a_no_make_no_folder(store, monkeypatch):
    call("connect", "claude-desktop", "--print-only")
    assert not store["shared"].exists()
    monkeypatch.setattr(connect, "interactive", lambda: True)
    monkeypatch.setattr(connect, "ask", lambda q: "n")
    call("connect", "claude-desktop")
    assert not store["shared"].exists() and not store["store"].exists()


def test_the_regular_app_gets_no_folder_change(windows, monkeypatch):
    monkeypatch.delenv("RAPID_MMM_HOME", raising=False)
    install(windows, "regular", config=OTHERS)
    call("connect", "claude-desktop", "--yes")
    assert "env" not in read(windows["regular"])["mcpServers"]["rapid-mmm"]
    assert not (windows["regular"].parents[3] / ".rapid-mmm").exists()


def test_records_already_in_the_shared_folder_are_never_overwritten_or_merged(store):
    records(store["shared"], {"experiments/t1.json": '{"id": "t1", "revised": true}'})
    kept = tree(store["shared"])
    code, out = call("connect", "claude-desktop", "--yes")
    assert code == 0 and tree(store["shared"]) == kept
    assert "copied into it" not in out                        # and nothing claims a copy
    assert read(store["store"])["mcpServers"]["rapid-mmm"]["env"]["RAPID_MMM_HOME"] == str(store["shared"])


def test_what_the_apps_server_already_wrote_is_named_and_left(store):
    records(store["private"], {"experiments/chat.json": '{"id": "chat"}'})
    code, out = call("connect", "claude-desktop", "--yes")
    assert code == 0 and str(store["private"]) in out and "1 file" in out
    assert "experiments/chat.json" not in tree(store["shared"])      # not merged
    assert tree(store["private"]) == {"experiments/chat.json": b'{"id": "chat"}'}


def test_a_folder_the_entry_already_names_outside_appdata_is_kept(store, tmp_path):
    chosen = tmp_path / "my records"
    store["store"].write_text(json.dumps({"mcpServers": {"rapid-mmm": {
        "command": SERVER, "env": {"RAPID_MMM_HOME": str(chosen)}}}}), encoding="utf-8")
    code, out = call("connect", "claude-desktop", "--yes")
    assert code == 0 and read(store["store"])["mcpServers"]["rapid-mmm"]["env"]["RAPID_MMM_HOME"] == str(chosen)
    assert not store["shared"].exists()
    assert "RAPID_MMM_HOME" in out and str(chosen) in out     # how the terminal shares it


def test_a_terminal_folder_under_appdata_isnt_given_to_the_store_app(store, monkeypatch):
    inside = store["local"] / "custom-home"
    monkeypatch.setenv("RAPID_MMM_HOME", str(inside))
    code, out = call("connect", "claude-desktop", "--yes")
    assert code == 0
    assert read(store["store"])["mcpServers"]["rapid-mmm"]["env"]["RAPID_MMM_HOME"] == str(store["shared"])
    assert "RAPID_MMM_HOME" in out and str(inside) in out     # this terminal won't share until it changes


def test_models_and_the_shared_folder_sit_in_one_env_block(store, tmp_path):
    (tmp_path / "models").mkdir()
    call("connect", "claude-desktop", "--yes", "--models", tmp_path / "models")
    env = read(store["store"])["mcpServers"]["rapid-mmm"]["env"]
    assert env["RAPID_MMM_HOME"] == str(store["shared"]) and env["MMM_DATA_DIR"] == str(tmp_path / "models")


def test_naming_the_store_apps_config_with_config_shares_the_folder_too(store):
    install(store, "regular", config=OTHERS)                  # two installs: the file is named
    call("connect", "claude-desktop", "--yes", "--config", store["store"])
    assert read(store["store"])["mcpServers"]["rapid-mmm"]["env"] == {"RAPID_MMM_HOME": str(store["shared"])}


def test_doctor_says_when_the_store_apps_server_keeps_its_records_apart(store, monkeypatch):
    from rapid_mmm.cli import doctor
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: {"rscript": None, "fix": "install R"})
    store["store"].write_text(json.dumps({"mcpServers": {"rapid-mmm": {"command": SERVER}}}), encoding="utf-8")
    out = call("doctor")[1]
    section = out[out.index("AI apps"):out.index("Folders")]
    assert "private copy of AppData" in section and "rapid-mmm connect claude-desktop" in section
    call("connect", "claude-desktop", "--yes")
    out = call("doctor")[1]
    section = out[out.index("AI apps"):out.index("Folders")]
    assert "private copy of AppData" not in section
    folders = out[out.index("Folders"):]
    assert str(store["shared"]) in folders and "shared with Claude Desktop" in folders


def test_an_empty_shared_folder_still_gets_the_terminals_records(store):
    store["shared"].mkdir()                                   # made by hand, or left by a stopped run
    before = tree(store["mine"])
    code, _ = call("connect", "claude-desktop", "--yes")
    assert code == 0 and tree(store["shared"]) == before


def test_a_copy_that_doesnt_match_changes_nothing(store, monkeypatch):
    real = connect.shutil.copy2

    def short(src, dst):
        real(src, dst)
        if Path(dst).name == "t1.json":
            Path(dst).write_bytes(b"{")                       # a full disk
    monkeypatch.setattr(connect.shutil, "copy2", short)
    e = refusal("connect", "claude-desktop", "--yes")
    assert "Nothing was changed" in e.message or "nothing was changed" in e.message
    assert not store["shared"].exists() and not store["store"].exists()
    assert not (store["shared"].parent / ".rapid-mmm.partial").exists()
    assert sorted(tree(store["mine"])) == ["experiments/t1.json", "logs/error1.txt"]


def test_records_arent_copied_into_a_folder_this_terminal_wont_read(store, tmp_path):
    """The entry names its own folder and the terminal keeps the default:
    copying there would make a second set that nothing keeps in step."""
    chosen = tmp_path / "server records"
    store["store"].write_text(json.dumps({"mcpServers": {"rapid-mmm": {
        "command": "C:/old/rapid-mmm-server.exe", "env": {"RAPID_MMM_HOME": str(chosen)}}}}), encoding="utf-8")
    code, out = call("connect", "claude-desktop", "--yes")
    assert code == 0 and tree(chosen) == {} and "copied into it" not in out
    assert "Note: this terminal keeps its records in" in out


def test_doctor_never_makes_the_shared_folder(store, monkeypatch):
    """Looking is not connecting: once the folder exists every rapid-mmm
    program moves to it, so only connect may make it (doctor did, while
    working out what to call the user folder)."""
    from rapid_mmm.cli import doctor
    monkeypatch.setattr(doctor, "_r_for_robyn", lambda: {"rscript": None, "fix": "install R"})
    out = call("doctor")[1]
    assert not store["shared"].exists()
    assert str(store["mine"]) in out[out.index("Folders"):] and "the default for this system" in out
