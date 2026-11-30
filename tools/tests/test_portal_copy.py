"""Tests of `tools/release portal-copy`: description files that differ from the live Developer Portal, copied back
into `component_config/` without touching repo edits that are not released yet. Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
import io
import subprocess
import urllib.error
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
ONE_APP = 'version: "1.0.0"\nrelease: image\napps:\n  - id: keboola.ex-demo\n    vendor: keboola\n    publish: true\n'
TWO_APPS = ONE_APP + "  - id: keboola.ex-demo-2\n    vendor: keboola\n    publish: true\n"


class FakePortal:
    def __init__(self, apps):
        self.apps = apps

    def lookup(self, vendor, app_id):
        return self.apps.get(app_id)


def git(root, *args):
    subprocess.run(["git", "-c", "commit.gpgsign=false", "-C", str(root), *args], check=True, capture_output=True)


def repo(tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "components").mkdir()
    return tmp_path


def commit(root, message):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


def folder(root, name, yml=ONE_APP, files=None):
    base = root / "components" / name
    base.mkdir(parents=True)
    (base / "component.yml").write_text(yml)
    (base / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0\n\n- First release.\n")
    for rel, text in (files or {}).items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text)
    return base


def release_tool(root):
    loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOLS / "release"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
    loader.exec_module(module)
    module.ROOT = root
    module.COMPONENTS = root / "components"
    return module


def plan(tool, name, live):
    return [(prop, how, text) for prop, _, how, text in tool.portal_copy_plan(name, FakePortal(live))]


def test_adds_missing_files_even_without_a_component_config_folder(tmp_path):
    root = repo(tmp_path)
    folder(root, "ex-demo")
    commit(root, "init")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {"shortDescription": "Reads demo data. ", "longDescription": "Long text."}}
    assert plan(tool, "ex-demo", live) == [
        ("shortDescription", "added", "Reads demo data."),
        ("longDescription", "added", "Long text."),
    ]


def test_skips_placeholders_empty_values_and_whitespace_only_differences(tmp_path):
    root = repo(tmp_path)
    folder(root, "ex-demo", files={"component_config/component_long_description.md": "Line one. \r\nLine two.\n"})
    commit(root, "init")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {
        "shortDescription": "",
        "longDescription": "Line one.\nLine two.",
        "configurationDescription": "Configuration description.",
    }}
    assert plan(tool, "ex-demo", live) == []


def test_skips_folders_with_several_apps_and_apps_it_cannot_read(tmp_path):
    root = repo(tmp_path)
    folder(root, "ex-demo", yml=TWO_APPS)
    folder(root, "ex-private")
    commit(root, "init")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {"shortDescription": "Text."}}
    assert plan(tool, "ex-demo", live) == []
    assert plan(release_tool(root), "ex-private", {}) == []


def test_keeps_a_repo_edit_that_is_not_released_yet(tmp_path):
    root = repo(tmp_path)
    base = folder(root, "ex-demo", files={"component_config/component_short_description.md": "Old text.\n"})
    commit(root, "release 1.0.0")
    (base / "component_config/component_short_description.md").write_text("New text from the repo.\n")
    commit(root, "clearer short description")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {"shortDescription": "Old text, edited on the portal."}}
    assert plan(tool, "ex-demo", live) == [("shortDescription", "kept", "Old text, edited on the portal.")]

    (base / "component.yml").write_text(ONE_APP.replace("1.0.0", "1.1.0"))
    commit(root, "release 1.1.0")
    assert plan(tool, "ex-demo", live) == [("shortDescription", "updated", "Old text, edited on the portal.")]


def test_write_copies_the_text_and_adds_one_changelog_line(tmp_path, monkeypatch, capsys):
    root = repo(tmp_path)
    base = folder(root, "ex-demo", files={"component_config/component_short_description.md": "Old.\n"})
    commit(root, "init")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {"shortDescription": "New. ", "longDescription": "Long."}}
    monkeypatch.setattr(tool, "Portal", lambda: FakePortal(live))

    class Args:
        folders = ["ex-demo"]
        write = False

    assert tool.cmd_portal_copy(Args) == 1  # without --write, drift fails
    Args.write = True
    assert tool.cmd_portal_copy(Args) == 0
    assert (base / "component_config/component_short_description.md").read_text() == "New.\n"
    assert (base / "component_config/component_long_description.md").read_text() == "Long.\n"
    changelog = (base / "CHANGELOG.md").read_text()
    assert changelog.startswith("# Changelog\n\n## Unreleased\n\n- Copy only: shortDescription updated, "
                                "longDescription added from the live Developer Portal value")
    assert changelog.endswith("\n\n## 1.0.0\n\n- First release.\n")
    Args.write = False
    assert tool.cmd_portal_copy(Args) == 0  # nothing left to copy
    capsys.readouterr()


def test_changelog_line_goes_first_under_an_existing_unreleased_section(tmp_path):
    tool = release_tool(repo(tmp_path))
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text("# Changelog\n\n## Unreleased\n\n- Earlier change.\n\n## 1.0.0\n\n- First.\n")
    tool.add_unreleased_line(changelog, "- Copy only.")
    assert changelog.read_text() == (
        "# Changelog\n\n## Unreleased\n\n- Copy only.\n- Earlier change.\n\n## 1.0.0\n\n- First.\n"
    )

    missing = tmp_path / "NEW.md"
    tool.add_unreleased_line(missing, "- Copy only.")
    assert missing.read_text() == "# Changelog\n\n## Unreleased\n\n- Copy only.\n"


def test_keeps_a_draft_that_is_not_committed_yet(tmp_path):
    root = repo(tmp_path)
    base = folder(root, "ex-demo", files={"component_config/component_short_description.md": "Old text.\n"})
    commit(root, "release 1.0.0")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {"shortDescription": "Portal text.", "longDescription": "Portal long text."}}
    # an unstaged edit of a released file, and a new description file that git does not track yet
    (base / "component_config/component_short_description.md").write_text("Draft in the working tree.\n")
    (base / "component_config/component_long_description.md").write_text("Untracked draft.\n")
    assert plan(tool, "ex-demo", live) == [
        ("shortDescription", "kept", "Portal text."),
        ("longDescription", "kept", "Portal long text."),
    ]
    git(root, "add", "-A")  # staged, not committed: still a draft
    assert [how for _, how, _ in plan(tool, "ex-demo", live)] == ["kept", "kept"]


def test_a_failed_portal_request_names_the_app_and_fails(tmp_path, monkeypatch, capsys):
    root = repo(tmp_path)
    base = folder(root, "ex-demo", files={"component_config/component_short_description.md": "Old.\n"})
    commit(root, "init")
    tool = release_tool(root)
    monkeypatch.delenv("KBC_DEVELOPERPORTAL_USERNAME", raising=False)

    def answer(error):
        def urlopen(req, timeout=None):
            raise error
        monkeypatch.setattr(tool.urllib.request, "urlopen", urlopen)

    class Args:
        folders = ["ex-demo"]
        write = True

    for error in (urllib.error.HTTPError("u", 503, "Service Unavailable", {}, io.BytesIO(b"")),
                  urllib.error.URLError("timed out"), TimeoutError("timed out")):
        answer(error)
        assert tool.cmd_portal_copy(Args) == 2
        err = capsys.readouterr().err
        assert "ex-demo: cannot read keboola.ex-demo in the Developer Portal" in err
        assert "not checked, the portal request failed: ex-demo" in err
    assert (base / "component_config/component_short_description.md").read_text() == "Old.\n"

    # an app this reader cannot see (not public) is skipped, not a failure
    for status in (403, 404):
        answer(urllib.error.HTTPError("u", status, "Not Found", {}, io.BytesIO(b"")))
        assert tool.cmd_portal_copy(Args) == 0
        assert "not checked" not in capsys.readouterr().err


def test_a_markdown_change_in_line_breaks_or_indentation_is_a_difference(tmp_path):
    root = repo(tmp_path)
    folder(root, "ex-demo", files={
        "component_config/component_long_description.md": "## Setup\n\nCreate a token.\n",
        "component_config/configuration_description.md": "- Item\n  - Nested item\n",
    })
    commit(root, "init")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {
        "longDescription": "## Setup Create a token.",  # one heading instead of a heading and a paragraph
        "configurationDescription": "- Item\n- Nested item",  # the nested item lost its indentation
    }}
    assert [(prop, how) for prop, how, _ in plan(tool, "ex-demo", live)] == [
        ("longDescription", "updated"),
        ("configurationDescription", "updated"),
    ]
    same = {"keboola.ex-demo": {
        "longDescription": "\r\n## Setup  \r\n\r\nCreate a token.\r\n\r\n",
        "configurationDescription": "- Item\n  - Nested item   ",
    }}
    assert plan(tool, "ex-demo", same) == []


def test_two_trailing_spaces_before_a_line_are_a_hard_line_break(tmp_path):
    root = repo(tmp_path)
    folder(root, "ex-demo", files={"component_config/component_long_description.md": "First line\nSecond line\n"})
    commit(root, "init")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {"longDescription": "First line  \nSecond line"}}
    assert plan(tool, "ex-demo", live) == [("longDescription", "updated", "First line  \nSecond line")]
    # three spaces or a CRLF ending are the same break; spaces before a blank line or at the end are not a break
    (root / "components/ex-demo/component_config/component_long_description.md").write_text(
        "First line   \r\nSecond line  \n\nEnd.  \n")
    commit(root, "hard break")
    same = {"keboola.ex-demo": {"longDescription": "First line  \nSecond line\n\nEnd."}}
    assert plan(tool, "ex-demo", same) == []


def test_keeps_files_of_an_earlier_copy_even_when_the_commit_mixes_in_a_hand_edit(tmp_path):
    root = repo(tmp_path)
    base = folder(root, "ex-demo", files={
        "component_config/component_short_description.md": "Old short.\n",
        "component_config/component_long_description.md": "Old long.\n",
    })
    commit(root, "release 1.0.0")
    tool = release_tool(root)
    # one commit: the copied long description with its copy line, and a hand-edited short description
    tool.add_unreleased_line(base / "CHANGELOG.md", tool.COPY_LINE.format(changes="longDescription updated"))
    (base / "component_config/component_long_description.md").write_text("Portal long.\n")
    (base / "component_config/component_short_description.md").write_text("Short, with the prerequisite.\n")
    commit(root, "copy from the portal, clearer short description")
    newer = {"keboola.ex-demo": {"shortDescription": "Old short.", "longDescription": "Newer portal long."}}
    # git can't tell which file is portal text, so neither is overwritten until the release
    assert [(prop, how) for prop, how, _ in plan(tool, "ex-demo", newer)] == [
        ("shortDescription", "kept"),
        ("longDescription", "kept"),
    ]

    (base / "component.yml").write_text(ONE_APP.replace("1.0.0", "1.1.0"))
    commit(root, "release 1.1.0")
    assert [(prop, how) for prop, how, _ in plan(tool, "ex-demo", newer)] == [
        ("shortDescription", "updated"),
        ("longDescription", "updated"),
    ]


def test_keeps_a_description_deleted_or_emptied_after_the_last_release(tmp_path):
    root = repo(tmp_path)
    base = folder(root, "ex-demo", files={
        "component_config/component_short_description.md": "Short.\n",
        "component_config/component_long_description.md": "Long.\n",
    })
    commit(root, "release 1.0.0")
    (base / "component_config/component_short_description.md").unlink()
    (base / "component_config/component_long_description.md").write_text("")
    commit(root, "drop the descriptions")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {"shortDescription": "Portal short.", "longDescription": "Portal long.",
                                "configurationDescription": "Portal configuration."}}
    # the never-committed configuration description is still added
    assert [(prop, how) for prop, how, _ in plan(tool, "ex-demo", live)] == [
        ("shortDescription", "kept"),
        ("longDescription", "kept"),
        ("configurationDescription", "added"),
    ]

    (base / "component.yml").write_text(ONE_APP.replace("1.0.0", "1.1.0"))
    commit(root, "release 1.1.0")  # a removal released before: the portal text comes back
    assert [how for _, how, _ in plan(tool, "ex-demo", live)] == ["added", "added", "added"]


def test_copies_the_portal_text_as_it_is_without_blank_lines_around_it(tmp_path):
    root = repo(tmp_path)
    folder(root, "ex-demo")
    commit(root, "init")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {"longDescription": "\n\n    indented code\nLine one.  \nLine two.\n\n"}}
    assert plan(tool, "ex-demo", live) == [("longDescription", "added", "    indented code\nLine one.  \nLine two.")]


def test_refuses_a_shallow_clone(tmp_path, monkeypatch, capsys):
    # a shallow clone resolves every older commit to its boundary commit, so an unreleased edit would look released
    origin = repo(tmp_path / "origin")
    base = folder(origin, "ex-demo", files={"component_config/component_short_description.md": "Old.\n"})
    commit(origin, "release 1.0.0")
    (base / "component_config/component_short_description.md").write_text("Hand edit.\n")
    commit(origin, "hand edit")
    for i in range(3):
        (origin / f"other-{i}.txt").write_text(f"{i}\n")
        commit(origin, f"unrelated {i}")
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", "--depth", "3", f"file://{origin}", str(clone)], check=True,
                   capture_output=True)
    tool = release_tool(clone)
    monkeypatch.setattr(tool, "Portal", lambda: FakePortal({"keboola.ex-demo": {"shortDescription": "Portal."}}))

    class Args:
        folders = ["ex-demo"]
        write = True

    with pytest.raises(SystemExit) as exit_info:
        tool.cmd_portal_copy(Args)
    assert exit_info.value.code == 2
    assert "shallow clone" in capsys.readouterr().err
    assert (clone / "components/ex-demo/component_config/component_short_description.md").read_text() == (
        "Hand edit.\n")


def test_keeps_a_committed_edit_when_no_release_commit_is_found(tmp_path):
    root = repo(tmp_path)
    folder(root, "ex-demo", yml=ONE_APP.replace('version: "1.0.0"\n', ""),
           files={"component_config/component_short_description.md": "Repo text.\n"})
    commit(root, "init without a version line")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {"shortDescription": "Portal text.", "longDescription": "Portal long."}}
    # the committed short description is kept; the never-committed long description is still added
    assert [(prop, how) for prop, how, _ in plan(tool, "ex-demo", live)] == [
        ("shortDescription", "kept"),
        ("longDescription", "added"),
    ]


def test_an_indented_app_version_counts_as_a_release(tmp_path):
    root = repo(tmp_path)
    per_app = 'release: image\napps:\n  - id: keboola.ex-demo\n    vendor: keboola\n    version: "1.0.0"\n'
    base = folder(root, "ex-demo", yml=per_app,
                  files={"component_config/component_short_description.md": "Old text.\n"})
    commit(root, "release 1.0.0")
    (base / "component_config/component_short_description.md").write_text("Hand edit.\n")
    commit(root, "hand edit")
    tool = release_tool(root)
    live = {"keboola.ex-demo": {"shortDescription": "Portal text."}}
    assert [how for _, how, _ in plan(tool, "ex-demo", live)] == ["kept"]
    (base / "component.yml").write_text(per_app.replace("1.0.0", "1.1.0"))
    commit(root, "release 1.1.0")
    assert [how for _, how, _ in plan(tool, "ex-demo", live)] == ["updated"]


def test_skips_template_folders_and_apps_that_are_not_published(tmp_path, monkeypatch, capsys):
    root = repo(tmp_path)
    template = 'version: "0.0.0"\nrelease: template\napps:\n  - id: keboola.ex-tpl\n    vendor: keboola\n' \
               '    publish: false\n'
    folder(root, "ex-tpl", yml=template)
    folder(root, "ex-held", yml=ONE_APP.replace("ex-demo", "ex-held").replace("publish: true", "publish: false"))
    folder(root, "ex-demo", yml=TWO_APPS)
    commit(root, "init")
    tool = release_tool(root)
    live = {app: {"shortDescription": "Portal text."} for app in ("keboola.ex-tpl", "keboola.ex-held",
                                                                     "keboola.ex-demo")}
    monkeypatch.setattr(tool, "Portal", lambda: FakePortal(live))
    skipped = []
    assert tool.portal_copy_plan("ex-tpl", FakePortal(live), skipped) == []
    assert tool.portal_copy_plan("ex-held", FakePortal(live), skipped) == []
    assert [name for name, _ in skipped] == ["ex-tpl", "ex-held"]

    class Args:
        folders = ["ex-tpl", "ex-held", "ex-demo", "ex-missing-app"]
        write = True

    folder(root, "ex-missing-app", yml=ONE_APP.replace("ex-demo", "ex-missing-app"))
    commit(root, "one more")
    assert tool.cmd_portal_copy(Args) == 0
    err = capsys.readouterr().err
    assert "ex-tpl: skipped, release template" in err
    assert "ex-held: skipped, keboola.ex-held has publish: false" in err
    assert "ex-demo: skipped, 2 apps" in err
    assert "ex-missing-app: skipped, keboola.ex-missing-app not readable" in err
    assert "4 folder(s) skipped" in err
    for name in ("ex-tpl", "ex-held"):
        assert not (root / "components" / name / "component_config").exists()
        assert "Unreleased" not in (root / "components" / name / "CHANGELOG.md").read_text()


def test_write_normalises_crlf_line_endings(tmp_path, monkeypatch, capsys):
    root = repo(tmp_path)
    base = folder(root, "ex-demo")
    commit(root, "init")
    tool = release_tool(root)
    monkeypatch.setattr(tool, "Portal", lambda: FakePortal({"keboola.ex-demo": {"longDescription": "A\r\nB é"}}))

    class Args:
        folders = ["ex-demo"]
        write = True

    assert tool.cmd_portal_copy(Args) == 0
    assert (base / "component_config/component_long_description.md").read_bytes() == "A\nB é\n".encode()
    capsys.readouterr()
