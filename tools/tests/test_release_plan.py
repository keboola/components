"""Tests of what a change plans in the root CI: `tools/release ci-plan` (folders to verify), `image-plan` (test
images), `publish-plan` (apps a merge publishes) and the CHANGELOG section a release needs in `ci-check`.
A release PR is verified like a code change (ADR-0010). Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
import json
import subprocess
import types
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
ONE = ('version: "1.0.0"\nrelease: image\napps:\n  - id: keboola.ex-demo\n    vendor: keboola\n    publish: true\n'
       "    dockerfile: Dockerfile\n")
PAIR = ('version: "2.0.0"\nrelease: image\napps:\n  - id: keboola.ex-pair\n    vendor: keboola\n'
        "  - id: keboola.ex-pair-variant\n    vendor: keboola\n    imageFrom: keboola.ex-pair\n")
MULTI = ("release: image\napps:\n  - id: keboola.ex-multi-a\n    vendor: keboola\n    dockerfile: apps/a/Dockerfile\n"
         '    version: "1.2.0"\n  - id: keboola.ex-multi-b\n    vendor: keboola\n    dockerfile: apps/b/Dockerfile\n'
         '    version: "0.9.3"\n')
HELD = ('version: "0.3.0"\nrelease: image\napps:\n  - id: keboola.ex-held\n    vendor: keboola\n    publish: false\n')
TEMPLATE = 'version: "0.1.0"\nrelease: template\napps:\n  - id: keboola.ex-tpl\n    vendor: keboola\n'
LOG = "# Changelog\n\n## Unreleased\n\n- Reads every page.\n\n## 1.0.0\n\n- First release.\n"
RELEASED = "# Changelog\n\n## Unreleased\n\n## 1.0.1\n\n- Reads every page.\n\n## 1.0.0\n\n- First release.\n"


def git(root, *args):
    subprocess.run(["git", "-c", "commit.gpgsign=false", "-C", str(root), *args], check=True, capture_output=True)


def write(root, folder, rel, text):
    path = root / "components" / folder / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def commit(root, message):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    for folder, yml in (("ex-demo", ONE), ("ex-pair", PAIR), ("ex-multi", MULTI), ("ex-held", HELD),
                        ("ex-tpl", TEMPLATE), ("ex-own", ONE.replace("ex-demo", "ex-own"))):
        write(tmp_path, folder, "component.yml", yml)
        write(tmp_path, folder, "CHANGELOG.md", LOG)
        write(tmp_path, folder, "src/main.py", "print('a')\n")
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "ex-own.yml").write_text("name: ex-own\n")
    commit(tmp_path, "init")
    git(tmp_path, "checkout", "-q", "-b", "change")
    return tmp_path


def tool(root):
    loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOLS / "release"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
    loader.exec_module(module)
    module.ROOT = root
    module.COMPONENTS = root / "components"
    return module


def plan(root, command, capsys, **more):
    args = types.SimpleNamespace(base="main", head="HEAD", **more)
    assert getattr(tool(root), command)(args) == 0
    return json.loads(capsys.readouterr().out)


def raise_version(root, folder="ex-demo", old="1.0.0", new="1.0.1", log=RELEASED):
    yml = root / "components" / folder / "component.yml"
    yml.write_text(yml.read_text().replace(f'"{old}"', f'"{new}"'))
    if log is not None:
        write(root, folder, "CHANGELOG.md", log)
    commit(root, f"{folder}: release {new}")


# ------------------------------------------------------------------ ci-plan


def test_code_change_is_verified(repo, capsys):
    write(repo, "ex-demo", "src/main.py", "print('b')\n")
    commit(repo, "code")
    assert plan(repo, "cmd_ci_plan", capsys) == ["ex-demo"]


def test_metadata_change_is_not_verified(repo, capsys):
    write(repo, "ex-demo", "README.md", "text\n")
    write(repo, "ex-demo", "component_config/documentationUrl.md", "https://example.com\n")
    commit(repo, "docs")
    assert plan(repo, "cmd_ci_plan", capsys) == []


def test_changed_test_settings_are_verified(repo, capsys):
    yml = repo / "components" / "ex-demo" / "component.yml"
    yml.write_text(yml.read_text() + "commands:\n  verify: make test\n")
    commit(repo, "verify command")
    assert plan(repo, "cmd_ci_plan", capsys) == ["ex-demo"]


def test_release_is_verified(repo, capsys):
    raise_version(repo)
    assert plan(repo, "cmd_ci_plan", capsys) == ["ex-demo"]


def test_release_of_one_app_with_its_own_version_is_verified(repo, capsys):
    raise_version(repo, "ex-multi", "0.9.3", "0.9.4")
    assert plan(repo, "cmd_ci_plan", capsys) == ["ex-multi"]


def test_folder_with_its_own_workflow_is_not_verified_twice(repo, capsys):
    raise_version(repo, "ex-own")
    write(repo, "ex-own", "src/main.py", "print('b')\n")
    commit(repo, "code")
    assert plan(repo, "cmd_ci_plan", capsys) == []


def test_lowered_version_held_app_and_template_are_not_releases(repo, capsys):
    raise_version(repo, "ex-demo", "1.0.0", "0.9.0", log=None)
    raise_version(repo, "ex-held", "0.3.0", "0.3.1", log=None)
    raise_version(repo, "ex-tpl", "0.1.0", "0.2.0", log=None)
    assert plan(repo, "cmd_ci_plan", capsys) == []


def test_release_merged_on_the_base_later_is_not_this_branch(repo, capsys):
    """A branch behind main: the version main raised since must not count as one this branch lowers or releases."""
    write(repo, "ex-pair", "README.md", "text\n")
    commit(repo, "docs on the branch")
    git(repo, "checkout", "-q", "main")
    raise_version(repo)
    git(repo, "checkout", "-q", "change")
    assert plan(repo, "cmd_ci_plan", capsys) == []
    assert plan(repo, "cmd_image_plan", capsys) == {"include": []}


# ------------------------------------------------------------------ image-plan


def test_code_change_gets_a_test_image(repo, capsys):
    write(repo, "ex-demo", "src/main.py", "print('b')\n")
    commit(repo, "code")
    assert plan(repo, "cmd_image_plan", capsys) == {"include": [
        {"folder": "ex-demo", "app": "keboola.ex-demo", "vendor": "keboola", "dockerfile": "Dockerfile"}]}


def test_release_gets_a_test_image(repo, capsys):
    raise_version(repo)
    assert plan(repo, "cmd_image_plan", capsys) == {"include": [
        {"folder": "ex-demo", "app": "keboola.ex-demo", "vendor": "keboola", "dockerfile": "Dockerfile"}]}


def test_release_of_one_app_builds_every_app_of_the_folder(repo, capsys):
    """The test-image workflow tells the apps' platform test configurations apart by the apps it builds."""
    raise_version(repo, "ex-multi", "0.9.3", "0.9.4")
    assert [row["app"] for row in plan(repo, "cmd_image_plan", capsys)["include"]] == [
        "keboola.ex-multi-a", "keboola.ex-multi-b"]


def test_app_that_runs_another_apps_image_gets_none(repo, capsys):
    raise_version(repo, "ex-pair", "2.0.0", "2.0.1")
    assert [row["app"] for row in plan(repo, "cmd_image_plan", capsys)["include"]] == ["keboola.ex-pair"]


def test_release_of_a_folder_with_its_own_workflow_still_gets_a_test_image(repo, capsys):
    raise_version(repo, "ex-own")
    assert [row["folder"] for row in plan(repo, "cmd_image_plan", capsys)["include"]] == ["ex-own"]


# ------------------------------------------------------------------ publish-plan (the publish job reads this JSON)


def publish(root, capsys, **more):
    args = types.SimpleNamespace(**{"before": "main", "after": "HEAD", "folder": None, "follow": False, **more})
    assert tool(root).cmd_publish_plan(args) == 0
    out = capsys.readouterr()
    return json.loads(out.out)["include"], out.err


def test_publish_plan_of_a_release(repo, capsys):
    raise_version(repo)
    rows, notes = publish(repo, capsys)
    assert rows == [{"folder": "ex-demo", "app": "keboola.ex-demo", "vendor": "keboola", "version": "1.0.1",
                     "dockerfile": "Dockerfile", "config": ""}]
    assert notes == ""


def test_publish_plan_of_apps_that_share_an_image(repo, capsys):
    raise_version(repo, "ex-pair", "2.0.0", "2.0.1")
    rows, _ = publish(repo, capsys)
    assert [(row["app"], row["version"]) for row in rows] == [("keboola.ex-pair", "2.0.1")]
    rows, _ = publish(repo, capsys, follow=True)
    assert rows == [{"folder": "ex-pair", "app": "keboola.ex-pair-variant", "vendor": "keboola", "version": "2.0.1",
                     "config": "", "imageApp": "keboola.ex-pair", "imageVendor": "keboola", "imageVersion": "2.0.1"}]


def test_publish_plan_takes_only_the_app_whose_version_rose(repo, capsys):
    raise_version(repo, "ex-multi", "0.9.3", "0.9.4")
    rows, _ = publish(repo, capsys)
    assert [(row["app"], row["version"], row["dockerfile"]) for row in rows] == [
        ("keboola.ex-multi-b", "0.9.4", "apps/b/Dockerfile")]


def test_publish_plan_notes_what_it_does_not_publish(repo, capsys):
    raise_version(repo, "ex-demo", "1.0.0", "0.9.0", log=None)
    raise_version(repo, "ex-held", "0.3.0", "0.3.1", log=None)
    raise_version(repo, "ex-tpl", "0.1.0", "0.2.0", log=None)
    rows, notes = publish(repo, capsys)
    assert rows == []
    assert "ex-demo: keboola.ex-demo version lowered from 1.0.0 to 0.9.0, not published" in notes
    assert "ex-tpl: release template, not published by this job" in notes
    assert "ex-held" not in notes


def test_publish_plan_of_a_new_folder_and_of_one_folder(repo, capsys):
    write(repo, "ex-new", "component.yml", ONE.replace("ex-demo", "ex-new"))
    commit(repo, "new folder")
    rows, _ = publish(repo, capsys)
    assert [(row["folder"], row["version"]) for row in rows] == [("ex-new", "1.0.0")]
    rows, _ = publish(repo, capsys, before=None, folder="ex-multi")
    assert [row["app"] for row in rows] == ["keboola.ex-multi-a", "keboola.ex-multi-b"]


# ------------------------------------------------------------------ the CHANGELOG section of a release (ci-check)


def missing(root):
    module = tool(root)
    include, follow, _ = module.publish_plan("main", "HEAD")
    return module.release_without_section("main", "HEAD", include + follow)


def test_release_with_its_section_passes(repo):
    raise_version(repo)
    assert missing(repo) == []


@pytest.mark.parametrize("heading", ["## 1.0.1 - 2026-12-08", "## [1.0.1]", "## v1.0.1", "## keboola.ex-demo 1.0.1"])
def test_other_forms_of_the_heading_pass(repo, heading):
    raise_version(repo, log=RELEASED.replace("## 1.0.1", heading))
    assert missing(repo) == []


def test_version_raised_and_nothing_else_fails(repo):
    raise_version(repo, log=None)
    assert missing(repo) == [
        "ex-demo: this PR releases keboola.ex-demo as 1.0.1, and components/ex-demo/CHANGELOG.md has no new section "
        "for it: move the lines of `## Unreleased` that this release ships under a new heading `## 1.0.1`"]


@pytest.mark.parametrize("heading", ["## 11.0.1", "## 1.0.10", "## 1.0.1-beta", "## 1.0.1.2", "### 1.0.1"])
def test_heading_of_another_version_or_level_fails(repo, heading):
    raise_version(repo, log=RELEASED.replace("## 1.0.1", heading))
    assert len(missing(repo)) == 1


def test_empty_section_fails(repo):
    raise_version(repo, log="# Changelog\n\n## Unreleased\n\n- Reads every page.\n\n## 1.0.1\n\n## 1.0.0\n\n- First.\n")
    assert "has no lines under its section" in missing(repo)[0]


def test_section_with_only_a_comment_fails(repo):
    raise_version(repo, log=RELEASED.replace("- Reads every page.", "<!-- Add the release notes\nhere. -->", 1)
                  .replace("## Unreleased\n\n", "## Unreleased\n\n- Reads every page.\n\n"))
    assert "has no lines under its section" in missing(repo)[0]


def test_older_section_renamed_to_the_new_version_fails(repo):
    """The lines of 1.0.0 would pass as the record of 1.0.1, and the record of 1.0.0 would be gone."""
    raise_version(repo, log=LOG.replace("## 1.0.0", "## 1.0.1"))
    assert missing(repo) == ["ex-demo: components/ex-demo/CHANGELOG.md lost its section `## 1.0.0`: a release adds "
                             "a section for the new version and keeps the older ones as they are"]


def test_draft_heading_of_the_released_version_may_be_replaced(repo):
    git(repo, "checkout", "-q", "main")
    write(repo, "ex-demo", "CHANGELOG.md", LOG.replace("## Unreleased", "## 1.0.1 - unreleased"))
    commit(repo, "a numbered draft section")
    git(repo, "checkout", "-q", "change")
    git(repo, "rebase", "-q", "main")
    raise_version(repo, log=LOG.replace("## Unreleased", "## 1.0.1 - 2026-12-08"))
    assert missing(repo) == []


def test_heading_of_another_app_with_the_same_version_is_no_draft(repo):
    """Two apps with own versions share the file: the second may not take over the section of the first."""
    git(repo, "checkout", "-q", "main")
    write(repo, "ex-demo", "CHANGELOG.md", LOG.replace("## Unreleased", "## keboola.ex-other 1.0.1"))
    commit(repo, "the other app released 1.0.1")
    git(repo, "checkout", "-q", "change")
    git(repo, "rebase", "-q", "main")
    raise_version(repo, log=LOG.replace("## Unreleased", "## keboola.ex-demo 1.0.1"))
    assert len(missing(repo)) == 1 and "lost its section `## keboola.ex-other 1.0.1`" in missing(repo)[0]


def test_comment_marks_written_as_code_hide_nothing(repo):
    log = RELEASED.replace("- Reads every page.", "- Keeps `<!--` in the text.").replace(
        "- First release.", "- Keeps `-->` in the text.")
    raise_version(repo, log=log.replace("## 1.0.1", "## `1.0.1`"))  # a version written as code is still a version
    assert missing(repo) == []


def test_unreleased_heading_turned_into_the_version_passes(repo):
    raise_version(repo, log=LOG.replace("## Unreleased", "## 1.0.1"))
    assert missing(repo) == []


def test_section_that_was_there_before_fails(repo):
    """Folder back from own app versions to one version: the lower app is released as a version that already has a
    section, written for the other app."""
    raise_version(repo, "ex-multi", "0.9.3", "1.2.0", log=LOG.replace("## 1.0.0", "## 1.2.0"))
    git(repo, "checkout", "-q", "main")
    write(repo, "ex-multi", "CHANGELOG.md", LOG.replace("## 1.0.0", "## 1.2.0"))
    commit(repo, "the section is on the base already")
    git(repo, "checkout", "-q", "change")
    git(repo, "rebase", "-q", "main")
    assert "has no new section" in missing(repo)[0] and "name the app in the new one" in missing(repo)[0]
    write(repo, "ex-multi", "CHANGELOG.md", LOG.replace("## 1.0.0", "## keboola.ex-multi-b 1.2.0\n\n- Same.\n\n## 1.2.0"))
    commit(repo, "a section of its own")
    assert missing(repo) == []


def test_folder_without_a_changelog_fails(repo):
    (repo / "components" / "ex-demo" / "CHANGELOG.md").unlink()
    commit(repo, "no changelog")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "change")
    git(repo, "checkout", "-q", "change")
    raise_version(repo, log=None)
    assert len(missing(repo)) == 1


def test_new_folder_is_not_asked_for_a_section(repo, capsys):
    """A new component starts at 0.0.0 with its lines under Unreleased; it raises no version."""
    write(repo, "ex-new", "component.yml", ONE.replace("ex-demo", "ex-new").replace("1.0.0", "0.0.0"))
    write(repo, "ex-new", "CHANGELOG.md", "# Changelog\n\n## Unreleased\n\n- Created from the template.\n")
    write(repo, "ex-new", "src/main.py", "print('a')\n")
    commit(repo, "new component")
    assert missing(repo) == []
    assert plan(repo, "cmd_ci_plan", capsys) == ["ex-new"]


def test_apps_that_share_an_image_need_one_section(repo):
    raise_version(repo, "ex-pair", "2.0.0", "2.0.1", log=RELEASED.replace("1.0.1", "2.0.1"))
    assert missing(repo) == []
    raise_version(repo, "ex-pair", "2.0.1", "2.0.2", log=None)
    assert "keboola.ex-pair, keboola.ex-pair-variant as 2.0.2" in missing(repo)[0]


def test_ci_check_fails_a_release_without_its_section(repo, capsys, monkeypatch):
    raise_version(repo, log=None)
    module = tool(repo)
    real = module.subprocess.run

    def run(cmd, *args, **kwargs):  # no Developer Portal in tests: the version is higher than the live tag
        if "publish-check" in cmd:
            return types.SimpleNamespace(returncode=0, stdout="1.0.1\n", stderr="")
        return real(cmd, *args, **kwargs)

    monkeypatch.setattr(module.subprocess, "run", run)
    assert module.cmd_ci_check(types.SimpleNamespace(base="main", head="HEAD")) == 1
    out = capsys.readouterr().out
    assert "::error::ex-demo: this PR releases keboola.ex-demo as 1.0.1" in out
    assert "release rules: 1 errors" in out
