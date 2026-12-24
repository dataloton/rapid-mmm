"""What the published package needs, checked without building an archive
(the .before test asks hatchling for the file lists only).

A wheel installed from PyPI has no checkout around it: the server's
default models must come from inside the package, nothing may write
there, and the PyPI description (docs/pypi_description.md) must read on
PyPI, which resolves no relative link, adds no heading ids and draws no
Mermaid. The publish workflow builds the wheel and smoke-tests it in a
fresh environment; these tests keep the configuration that build reads
in step with the repository.
"""
import json
import re
import tomllib
from pathlib import Path

import pytest

from rapid_mmm import models, registry

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
HATCH = PYPROJECT["tool"]["hatch"]


def sample_sources() -> set[str]:
    """data/models.json, every folder it lists, sample A's run file (whose
    exports must be among them), and data/workspace.json with the geo CSV
    it names, as repository paths."""
    listed = json.loads((ROOT / "data" / "models.json").read_text(encoding="utf-8"))
    run = json.loads((ROOT / "data" / "report.json").read_text(encoding="utf-8"))
    assert {m["export"] for m in run["models"].values()} <= set(listed.values())
    geo = json.loads((ROOT / "data" / "workspace.json").read_text(encoding="utf-8"))["geo_data"]["csv"]
    return ({"data/models.json", "data/report.json", "data/workspace.json", f"data/{geo}"}
            | {f"data/{folder}/{f.name}" for folder in listed.values() for f in shipped(ROOT / "data" / folder)}
            | business_sources("business_f") | business_sources("business_c"))


def shipped(folder: Path) -> list[Path]:
    """An export folder's own files, without an export's <name>.before
    copies of files it couldn't replace (git-ignored, never packaged), or a
    saved Meridian model, which sits in the folder itself (model.binpb,
    git-ignored, and the fit record beside it, no use without it)."""
    return [f for f in folder.iterdir() if f.is_file() and not f.name.endswith(".before")
            and not f.name.startswith("model.binpb")]


def business_sources(name: str) -> set[str]:
    """A packaged business (F, the default sample from v0.12, and C, the
    named example): its models.json, workspace (with its weekly CSV and the
    report run it points to), grading.json with the diagnosis config and fit
    configs it names, and each listed export's own files, not the saved
    models in their subfolders."""
    c = ROOT / "data" / name
    rel = lambda p: p.resolve().relative_to(ROOT).as_posix()      # noqa: E731
    listed = json.loads((c / "models.json").read_text(encoding="utf-8"))
    grading = json.loads((c / "grading.json").read_text(encoding="utf-8"))
    ws = json.loads((c / "workspace.json").read_text(encoding="utf-8"))
    geo = ws["geo_data"]["csv"]
    out = {rel(c / n) for n in ("models.json", "workspace.json", "grading.json", geo,
                                grading["diagnosis_config"], ws["report_run"])}
    run = json.loads((c / ws["report_run"]).read_text(encoding="utf-8"))
    if run.get("grades"):                 # v0.12: the run's grades ship with it
        out.add(rel(c / run["grades"]))
    out |= {rel(c / m["config"]) for m in grading["models"].values()}
    assert {m["export"] for m in grading["models"].values()} == set(listed.values())
    for folder in listed.values():
        out |= {rel(f) for f in shipped(c / folder)}
    return out


def test_the_wheel_ships_every_sample_the_default_models_list():
    force = HATCH["build"]["targets"]["wheel"]["force-include"]
    assert set(force) == sample_sources()
    for src, dest in force.items():
        assert dest == "rapid_mmm/sample_data/" + src.removeprefix("data/"), (src, dest)
        assert (ROOT / src).exists(), src


def test_the_sdist_holds_only_what_the_wheel_is_built_from():
    """Exactly the source, the samples the wheel copies in, and the top
    files: no .claude/, .github/, tests, docs or synthetic businesses."""
    include = set(HATCH["build"]["targets"]["sdist"]["only-include"])
    top = {"/src", "/README.md", "/docs/pypi_description.md", "/LICENSE", "/THIRD_PARTY_NOTICES.md",
           "/CHANGELOG.md", "/CITATION.cff"}
    assert include == top | {"/" + s for s in sample_sources()}
    for f in PYPROJECT["project"]["license-files"]:
        assert "/" + f in include or any(f.startswith(i.lstrip("/") + "/") for i in include), f


def built_paths(project: Path) -> dict[str, set[str]]:
    """The files hatchling puts in each distribution, listed without
    building an archive."""
    from hatchling.builders.sdist import SdistBuilder
    from hatchling.builders.wheel import WheelBuilder
    return {name: {Path(f.distribution_path).as_posix() for f in B(str(project)).recurse_included_files()}
            for name, B in (("wheel", WheelBuilder), ("sdist", SdistBuilder))}


def copy_for_build(pyproject: str, to: Path) -> Path:
    """What the build reads, copied: pyproject, .gitignore, the packages and
    every file the targets name."""
    import shutil
    to.mkdir()
    (to / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    shutil.copy(ROOT / ".gitignore", to / ".gitignore")
    for pkg in HATCH["build"]["targets"]["wheel"]["packages"]:
        shutil.copytree(ROOT / pkg, to / pkg, ignore=shutil.ignore_patterns("__pycache__", "*.before"))
    for src in HATCH["build"]["targets"]["sdist"]["only-include"]:
        src = src.lstrip("/")
        if not src.startswith("src"):
            (to / src).parent.mkdir(parents=True, exist_ok=True)
            (shutil.copytree if (ROOT / src).is_dir() else shutil.copy)(ROOT / src, to / src)
    return to


def test_every_sample_is_named_file_by_file():
    """force-include copies a listed folder whole, .before copies and
    git-ignored files included, and the wheel's exclude doesn't reach it."""
    for src in HATCH["build"]["targets"]["wheel"]["force-include"]:
        assert (ROOT / src).is_file(), f"{src} is a folder: name its files"
    for target in ("wheel", "sdist"):
        assert "*.before" in HATCH["build"]["targets"][target]["exclude"], target


def test_a_before_copy_in_a_sample_folder_isnt_packaged(tmp_path):
    """An export that couldn't replace a file (open in Excel, say) leaves a
    <name>.before copy beside it. In a sample folder it must not ship."""
    pytest.importorskip("hatchling")
    project = copy_for_build((ROOT / "pyproject.toml").read_text(encoding="utf-8"), tmp_path / "p")
    for sample in ("pymc_sample", "business_f/hb_fit", "business_c/configs"):
        (project / "data" / sample / "model_info.json.before").write_text("{}", encoding="utf-8")
    (project / "src" / "rapid_mmm" / "models.py.before").write_text("", encoding="utf-8")
    paths = built_paths(project)
    assert "rapid_mmm/sample_data/pymc_sample/model_info.json" in paths["wheel"]
    assert "data/pymc_sample/model_info.json" in paths["sdist"]
    for name, files in paths.items():
        assert not [f for f in files if f.endswith(".before")], name


def test_default_data_dir_prefers_the_packaged_samples(tmp_path):
    pkg = tmp_path / "site-packages" / "rapid_mmm"
    pkg.mkdir(parents=True)
    # No sample_data: a checkout, whose data/ is two levels up.
    assert models.default_data_dir(pkg) == tmp_path / "data"
    (pkg / "sample_data").mkdir()
    assert models.default_data_dir(pkg) == pkg / "sample_data"


def test_a_checkout_still_loads_data():
    # v0.12: sample A stays at data/; the default is business F inside it,
    # business C beside it.
    assert models.SAMPLE_A_DIR == ROOT / "data"
    assert models.DEFAULT_DATA_DIR == ROOT / "data" / "business_f"
    assert models.BUSINESS_C_DIR == ROOT / "data" / "business_c"
    assert not models.PACKAGED_SAMPLES.exists(), "src/rapid_mmm/sample_data is made by the build only"


def test_nothing_is_registered_inside_the_packaged_samples(tmp_path, monkeypatch):
    samples = tmp_path / "rapid_mmm" / "sample_data"
    samples.mkdir(parents=True)
    monkeypatch.setattr(models, "PACKAGED_SAMPLES", samples.resolve())
    with pytest.raises(ValueError, match="read-only.*MMM_EXPERIMENTS"):
        registry.register(samples / "experiments", {"id": "tv-test"})
    assert not (samples / "experiments").exists()


def test_the_samples_registry_lives_in_the_user_folder_and_old_tests_move_there(tmp_path, monkeypatch):
    """Launch gate 11: nothing is written inside the installed package. With
    the bundled samples the registry is rapid-mmm's user folder, and tests an
    earlier version wrote inside the package move there once, with a message."""
    samples = tmp_path / "rapid_mmm" / "sample_data"
    (samples / "experiments").mkdir(parents=True)
    (samples / "experiments" / "old-test.json").write_text('{"id": "old-test"}', encoding="utf-8")
    home = tmp_path / "home"
    monkeypatch.setattr(models, "PACKAGED_SAMPLES", samples.resolve())
    monkeypatch.setenv("RAPID_MMM_HOME", str(home))
    folder = registry.registry_dir(env={}, workspace=samples)
    assert folder == home / "experiments"
    [text] = registry.take_move_notes()
    assert "moved 1 registry file" in text and str(folder) in text
    assert (folder / "old-test.json").read_text(encoding="utf-8") == '{"id": "old-test"}'
    assert not (samples / "experiments").exists()
    assert not list((samples).glob("experiments*")), "nothing left inside the package"
    assert registry.registry_dir(env={}, workspace=samples) == folder     # once: no second move
    assert registry.take_move_notes() == []
    assert registry.registry_dir(env={"MMM_EXPERIMENTS": str(tmp_path / "x")}, workspace=samples) \
        == tmp_path / "x"


def test_messages_name_the_real_folder_not_the_store_pythons_alias(tmp_path, monkeypatch):
    """Python from the Microsoft Store writes %LOCALAPPDATA% to a private
    copy (...\\Packages\\PythonSoftwareFoundation...\\LocalCache\\Local), so
    every folder a message names is os.path.realpath of an existing folder.
    Here realpath is made to redirect the way the Store's Python does."""
    from rapid_mmm import errors
    samples = tmp_path / "rapid_mmm" / "sample_data"
    (samples / "experiments").mkdir(parents=True)
    (samples / "experiments" / "old-test.json").write_text('{"id": "old-test"}', encoding="utf-8")
    alias = tmp_path / "AppData" / "Local" / "rapid-mmm"
    cache = tmp_path / "AppData" / "Local" / "Packages" / "PythonSoftwareFoundation.Python.3.12_x" / \
        "LocalCache" / "Local" / "rapid-mmm"
    real = errors.os.path.realpath
    seen = []

    def store_realpath(p, *args, **kwargs):
        if Path(p) == alias:
            seen.append(Path(p).exists())
            return str(cache)
        return real(p, *args, **kwargs)

    monkeypatch.setattr(errors.os.path, "realpath", store_realpath)
    monkeypatch.setattr(models, "PACKAGED_SAMPLES", samples.resolve())
    monkeypatch.setenv("RAPID_MMM_HOME", str(alias))
    folder = registry.registry_dir(env={}, workspace=samples)
    assert folder == cache / "experiments"
    assert seen and all(seen), "realpath is only asked about a folder that exists"
    [text] = registry.take_move_notes()
    assert str(cache / "experiments") in text and str(alias) not in text
    assert (folder / "old-test.json").exists()


def _old_registry(root):
    old = root / "pkg" / "experiments"
    (old / "nested").mkdir(parents=True)
    files = {"a.json": b'{"id": "a"}\r\n', "b.json": "{\"id\": \"b\", \"note\": \"café\"}".encode(),
             "nested/c.json": bytes(range(256))}
    for rel, data in files.items():
        (old / rel).write_bytes(data)
    return old, files


def _hashes(folder, notes=False):
    """sha256 of every file; the dated move notes left out unless `notes`."""
    import hashlib
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*")
            if p.is_file() and (notes or not p.name.startswith("moved-from-package-"))}


def _the_note(folder):
    [p] = folder.glob("moved-from-package-*.txt")
    return p.read_text(encoding="utf-8")


def test_the_move_is_byte_identical_or_doesnt_happen(tmp_path, monkeypatch):
    """1. Every file's sha256 matches after the move; if a copy differs,
    the move stops and the original stays."""
    old, files = _old_registry(tmp_path)
    before = _hashes(old)
    new = tmp_path / "home" / "experiments"
    assert registry.move_out_of_package(old, new, today="2026-12-13") == new
    [text] = registry.take_move_notes()
    assert "checksum matches" in text
    assert _hashes(new) == before and not old.exists()
    # 3 (record): a dated note in the registry folder holds the same message
    assert (new / "moved-from-package-2026-12-13.txt").read_text(encoding="utf-8") == text + "\n"
    assert not list(new.glob("moved-from-package-*.json")), "the registry reads *.json: a note must not be one"

    old, _ = _old_registry(tmp_path / "second")
    before = _hashes(old)
    real_copy = registry.shutil.copy2

    def corrupting_copy(src, dst):
        real_copy(src, dst)
        if str(src).endswith("b.json"):
            with open(dst, "ab") as fh:
                fh.write(b" ")

    monkeypatch.setattr(registry.shutil, "copy2", corrupting_copy)
    new2 = tmp_path / "home2" / "experiments"
    assert registry.move_out_of_package(old, new2) is None
    [text] = registry.take_move_notes()
    assert "didn't match the original" in text
    assert _hashes(old) == before, "the original must stay as it was"
    assert not new2.exists() and not list(tmp_path.rglob("*.partial"))
    assert str(old) in text and "tries again next time" in text


def test_an_existing_user_registry_is_never_overwritten_or_merged(tmp_path):
    """2. The package's copy goes beside the user's registry under a dated
    name; the message names both."""
    old, _ = _old_registry(tmp_path)
    before_old = _hashes(old)
    new = tmp_path / "home" / "experiments"
    new.mkdir(parents=True)
    (new / "a.json").write_bytes(b'{"id": "a", "mine": true}')    # same name, different record
    before_new = _hashes(new)
    dest = registry.move_out_of_package(old, new, today="2026-12-13")
    [text] = registry.take_move_notes()
    assert "not merged" in text
    assert dest == tmp_path / "home" / "experiments-from-package-2026-12-13"
    assert _hashes(new) == before_new, "the user's records are untouched (only the note is added)"
    assert _hashes(dest) == before_old
    assert str(new) in text and str(dest) in text
    assert _the_note(new) == text + "\n"


def test_a_failed_move_leaves_the_original_says_where_and_tries_again(tmp_path, monkeypatch):
    """3. A permission error or a locked file (Windows) leaves the original in
    place, gives a plain message with the folder, raises nothing, and the
    next run moves it."""
    old, _ = _old_registry(tmp_path)
    before = _hashes(old)
    new = tmp_path / "home" / "experiments"
    real_replace = registry.os.replace

    def locked(src, dst):
        raise PermissionError(13, "The process cannot access the file because it is being used by another process")

    for where in ("first", "second"):          # out of the package, then into the user folder
        calls = []

        def failing(src, dst, where=where, calls=calls):
            calls.append(src)
            if (where == "first" and len(calls) == 1) or (where == "second" and len(calls) == 2):
                return locked(src, dst)
            return real_replace(src, dst)

        monkeypatch.setattr(registry.os, "replace", failing)
        assert registry.move_out_of_package(old, new) is None              # no exception
        [text] = registry.take_move_notes()
        assert "couldn't be moved" in text
        assert str(old) in text and "tries again next time" in text and "Traceback" not in text
        assert _hashes(old) == before, where
        assert not new.exists() and not (old.parent / "experiments.moving-out").exists(), where
    monkeypatch.setattr(registry.os, "replace", real_replace)
    assert registry.move_out_of_package(old, new) == new                   # the next run
    assert "moved 3 registry file" in registry.take_move_notes()[0]
    assert _hashes(new) == before


def test_the_move_message_reaches_the_cli_and_the_mcp_result(tmp_path, monkeypatch, capsys):
    """The message isn't a warning: the command line prints it once, and the
    tool call that triggered the move carries it in its result (stderr never
    reaches an MCP client)."""
    from rapid_mmm import errors, server

    def packaged_registry(root):
        samples = root / "rapid_mmm" / "sample_data"
        (samples / "experiments").mkdir(parents=True)
        (samples / "experiments" / "old-test.json").write_text('{"id": "old-test"}', encoding="utf-8")
        monkeypatch.setattr(models, "PACKAGED_SAMPLES", samples.resolve())
        monkeypatch.setattr(server, "_workspace", lambda: samples)
        monkeypatch.setenv("RAPID_MMM_HOME", str(root / "home"))
        return samples

    monkeypatch.delenv("MMM_EXPERIMENTS", raising=False)
    packaged_registry(tmp_path / "mcp")
    monkeypatch.setattr(registry, "list_experiments", lambda folder, channel=None: [])
    out = errors.mcp_guard(server.list_experiments)()
    [note] = out["notices"]
    assert "moved 1 registry file" in note and str(tmp_path / "mcp" / "home" / "experiments") in note
    assert "notices" not in errors.mcp_guard(server.list_experiments)(), "shown once"

    samples = packaged_registry(tmp_path / "cli")
    capsys.readouterr()
    command = errors.cli_guard(lambda: registry.registry_dir(env={}, workspace=samples),
                               "rapid-mmm-analyze-experiment")
    command()
    first = capsys.readouterr()
    assert "moved 1 registry file" in first.err and "Traceback" not in first.err
    command()
    assert "moved" not in capsys.readouterr().err, "printed once"


FANCY = HATCH["metadata"]["hooks"]["fancy-pypi-readme"]
PYPI_DESCRIPTION = "docs/pypi_description.md"


def apply_substitutions(text: str) -> str:
    """The build's substitutions (hatch-fancy-pypi-readme applies them in
    order with re.sub)."""
    for s in FANCY.get("substitutions", []):
        text = re.sub(s["pattern"], s["replacement"], text)
    return text


def pypi_readme() -> str:
    """The PyPI page: the one fragment, after the build's substitutions."""
    return apply_substitutions((ROOT / PYPI_DESCRIPTION).read_text(encoding="utf-8"))


def test_the_pypi_page_is_its_own_short_description():
    """From 0.12.1.post1 the PyPI page is docs/pypi_description.md, not the
    README: TestPyPI's firewall refused the full README (25,551 characters)
    with a bare 406, though every part of it uploaded alone, and the short
    description (about 2,600) uploaded. The limit here is a guard against
    the page growing back towards the README, not the firewall's (which
    isn't published): 8,000 is about three times the description."""
    assert [f["path"] for f in FANCY["fragments"]] == [PYPI_DESCRIPTION]
    text = pypi_readme()
    assert len(text) < 8000, len(text)
    blocks = re.findall(r"(?ms)^```[^\n]*\n(.*?)^```", text)
    assert blocks, "no code block found: the pattern is broken"
    assert [b for b in blocks if re.search(r"docker|[A-Z]{2,}_[A-Z_]+=|\$env:|[A-Za-z]:\\|~/|\./", b)] == [], \
        "a code block with a path, Docker or an environment variable"


def test_the_pypi_readme_has_only_absolute_links_and_no_mermaid():
    text = pypi_readme()
    inline = re.findall(r"\]\(([^)\s]+)", text)
    assert inline, "no links found: the pattern is broken"
    assert [u for u in inline if not u.startswith(("https://", "mailto:"))] == []
    assert re.findall(r"^\[[^\]]+\]:\s*(?!https?://)\S+", text, re.M) == [], "reference-style relative link"
    assert re.findall(r'(?:href|src)="(?!https?://)', text) == [], "relative HTML link"
    assert "```mermaid" not in text


MCP_NAME = "io.github.dataloton/rapid-mmm"


def registry_finds(description: str, name: str) -> bool:
    """The MCP Registry's PyPI check (mcpname.go on its main branch): the
    token "mcp-name: <name>" anywhere in the description, followed by the
    end of the text, a character that can't be part of a name, or "-->"
    / "--!>" (the end of an HTML comment)."""
    token = "mcp-name: " + name
    start = 0
    while (i := description.find(token, start)) >= 0:
        rest = description[i + len(token):]
        if (not rest or not re.match(r"[A-Za-z0-9._/-]", rest[0])
                or rest.startswith(("-->", "--!>"))):
            return True
        start = i + 1
    return False


def test_the_registry_finds_the_mcp_name_in_the_pypi_description():
    """The MCP Registry reads only the PyPI description, so the line lives
    there, on its own, and names server.json's server."""
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    assert server["name"] == MCP_NAME
    text = pypi_readme()
    assert registry_finds(text, MCP_NAME)
    assert f"\nmcp-name: {MCP_NAME}\n" in text, "a line of its own"


def test_the_registry_match_needs_a_boundary_after_the_name():
    assert registry_finds("x\nmcp-name: a/b\n", "a/b")
    assert registry_finds("mcp-name: a/b", "a/b")
    assert registry_finds("<!-- mcp-name: a/b-->", "a/b")
    assert not registry_finds("mcp-name: a/bc\n", "a/b")
    assert not registry_finds("mcp-name: a/b-c\n", "a/b")
    assert not registry_finds("mcp-name a/b\n", "a/b")


REPO_URL = re.compile(r"https://(?:raw\.githubusercontent\.com|github\.com)/dataloton/rapid-mmm\b([^)\s\"']*)")


def repo_refs(text: str) -> list[str]:
    """The ref each link to a file in the repository names: the path segment
    after raw.githubusercontent.com/<repo>/ or github.com/<repo>/blob|tree/,
    or "" for the repository's front page (which always shows main). Links
    to GitHub's pages rather than files (CI, issues, discussions, releases,
    the clone URL) have no ref and are skipped."""
    out = []
    for rest in REPO_URL.findall(text):
        if rest.startswith(("/actions", "/issues", "/discussions", "/releases", ".git")):
            continue
        m = re.match(r"/(?:blob/|tree/)?([^/#]+)/", rest)
        out.append(m.group(1) if m else "")
    return out


def test_every_pypi_link_into_the_repository_is_pinned_to_the_release_tag():
    """The PyPI page shows its own release's files: every link into the
    repository names the tag v<version>, written in
    docs/pypi_description.md and bumped with the version. No substitution
    may write a link, so none can name another tag."""
    version = PYPROJECT["project"]["version"]
    from rapid_mmm import __version__
    assert __version__ == version
    assert [s["replacement"] for s in FANCY.get("substitutions", []) if "github" in s["replacement"]] == []
    refs = repo_refs(pypi_readme())
    assert refs and set(refs) == {f"v{version}"}, sorted(set(refs))


def test_the_pin_check_sees_main_and_the_front_page():
    text = ("![a](https://raw.githubusercontent.com/dataloton/rapid-mmm/main/docs/a.gif) "
            "[b](https://github.com/dataloton/rapid-mmm/blob/v0.11.3/docs/b.md) "
            "[c](https://github.com/dataloton/rapid-mmm#how-it-works) "
            "[d](https://github.com/dataloton/rapid-mmm/issues)")
    assert repo_refs(text) == ["main", "v0.11.3", ""]


def prose(text: str) -> list[tuple[int, str]]:
    """Numbered lines outside fenced code blocks (indented ones too), with
    inline code spans removed: the text a maths renderer would scan."""
    out, fenced = [], False
    for n, line in enumerate(text.split("\n"), 1):
        if re.match(r"^\s*```", line):
            fenced = not fenced
            continue
        if not fenced:
            out.append((n, re.sub(r"`[^`]*`", "", line)))
    return out


def unescaped_dollars(line: str) -> int:
    """Dollar signs not written as \\$ (a \\\\$ counts as escaped too)."""
    return len(re.findall(r"(?<!\\)\$", line))


def readme_linked_docs() -> list[Path]:
    """The repo's Markdown files the README links to (on PyPI they open
    on GitHub, which renders maths between dollar signs too)."""
    targets = {m.split("#")[0] for m in re.findall(r"\]\(([^)\s:]+\.md)(?:#[^)\s]*)?\)",
                                                   (ROOT / "README.md").read_text(encoding="utf-8"))}
    assert targets, "no linked docs found: the pattern is broken"
    return sorted(ROOT / t for t in targets)


def test_the_readme_has_no_unescaped_pair_of_dollars_on_one_line():
    """PyPI runs MathJax over the page, so "$66,300 to $109,000" became
    maths. Every dollar in the README's prose is written as \\$; this is
    stricter than one line, because MathJax pairs dollars across the lines
    of a paragraph too."""
    lines = prose((ROOT / "README.md").read_text(encoding="utf-8"))
    assert any("\\$" in x for _, x in lines), "no escaped dollars found: the check is vacuous"
    assert [(n, x) for n, x in lines if unescaped_dollars(x) >= 2] == [], "pair on one line"
    assert [(n, x) for n, x in lines if unescaped_dollars(x)] == []


def test_the_docs_the_readme_links_to_escape_their_dollars():
    bad = {}
    for path in readme_linked_docs():
        lines = [(n, x) for n, x in prose(path.read_text(encoding="utf-8")) if unescaped_dollars(x)]
        if lines:
            bad[path.relative_to(ROOT).as_posix()] = lines
    assert bad == {}


def test_every_dollar_on_the_pypi_page_reaches_mathjax_escaped():
    """Markdown turns \\$ into a bare $, which MathJax would still pair; the
    build's substitution writes \\\\$, so the page holds \\$ and MathJax
    shows a plain dollar. The description has no dollar today, so the
    substitution is checked on a sample line as well as on the page."""
    sample = apply_substitutions("Move \\$50k from TV to search, \\$20k to social.")
    assert sample == "Move \\\\$50k from TV to search, \\\\$20k to social."
    source = (ROOT / PYPI_DESCRIPTION).read_text(encoding="utf-8")
    assert [(n, x) for n, x in prose(source) if unescaped_dollars(x)] == [], "write a dollar as \\$"
    dollars = [x for _, x in prose(pypi_readme()) if "$" in x]
    assert [x for x in dollars if "$" in x.replace("\\\\$", "")] == []
