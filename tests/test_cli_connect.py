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


def test_an_app_it_doesnt_know_is_refused_with_the_ones_it_does():
    e = refusal("connect", "windsurf")
    assert "windsurf" in e.what
    assert all(app in e.next_step for app in ("claude-desktop", "claude-code", "cursor"))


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
    assert now["mmm"] == {"command": SERVER}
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
