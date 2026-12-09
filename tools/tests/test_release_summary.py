"""Tests of the release summary (ADR-0010, rule 3): which items a release has (`tools/release`, from git), whether
a description answers them (`tools/release_summary.py`), and what `description-check` does with the result.
Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
import subprocess
import sys
import types
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import release_summary  # noqa: E402

ONE = ('version: "1.0.0"\nrelease: image\napps:\n  - id: keboola.ex-demo\n    vendor: keboola\n    publish: true\n'
       "    dockerfile: Dockerfile\n")
PAIR = ('version: "2.0.0"\nrelease: image\napps:\n  - id: keboola.ex-pair\n    vendor: keboola\n'
        "  - id: keboola.ex-pair-variant\n    vendor: keboola\n    imageFrom: keboola.ex-pair\n")
MULTI = ("release: image\napps:\n  - id: keboola.ex-multi-a\n    vendor: keboola\n    dockerfile: apps/a/Dockerfile\n"
         '    version: "1.2.0"\n  - id: keboola.ex-multi-b\n    vendor: keboola\n    dockerfile: apps/b/Dockerfile\n'
         '    version: "0.9.3"\n')
FIXED = list(release_summary.FIXED)
ANSWERS = ("- **Rebuild**: Not verified: the base image is not pinned.\n"
           "- **Portal properties**: None differ from the live ones.\n"
           "- **Tests**: Run by ci-ok on this PR.\n"
           "- **Platform run**: Not run, because the folder has no test configuration.\n"
           "- **Way back**: Set the tag back; the component keeps no state.\n")


def git(root, *args):
    subprocess.run(["git", "-c", "commit.gpgsign=false", "-C", str(root), *args], check=True, capture_output=True)


def write(root, folder, rel, text):
    path = root / "components" / folder / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def commit(root, message):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


def bump(root, folder, old, new, message=None):
    yml = root / "components" / folder / "component.yml"
    yml.write_text(yml.read_text().replace(f'"{old}"', f'"{new}"'))
    commit(root, message or f"{folder}: release {new}")


def code(root, folder, text, message):
    write(root, folder, "src/main.py", text)
    commit(root, message)


@pytest.fixture(autouse=True)
def not_in_the_merge_queue(monkeypatch):
    """These tests also run in the merge queue of the kit, where Actions sets GITHUB_EVENT_NAME=merge_group."""
    monkeypatch.delenv("GITHUB_EVENT_NAME", raising=False)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    for folder, yml in (("ex-demo", ONE), ("ex-pair", PAIR), ("ex-multi", MULTI)):
        write(tmp_path, folder, "component.yml", yml)
        write(tmp_path, folder, "src/main.py", "print('a')\n")
    commit(tmp_path, "import")
    return tmp_path


def tool(root):
    loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOLS / "release"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
    loader.exec_module(module)
    module.ROOT = root
    module.COMPONENTS = root / "components"
    return module


def release_branch(root, folder="ex-demo", old="1.0.0", new="1.0.1"):
    git(root, "checkout", "-q", "-b", "release")
    bump(root, folder, old, new)


def keys(root):
    return tool(root).summary_keys("main", "HEAD")


# ------------------------------------------------------------------ which items a release has


def test_release_lists_every_change_since_the_folder_came_in(repo):
    code(repo, "ex-demo", "print('b')\n", "CFTL-1 ex-demo: reads every page (#11)")
    code(repo, "ex-pair", "print('b')\n", "another folder (#12)")
    code(repo, "ex-demo", "print('c')\n", "CFTL-2 ex-demo: a commit without a number")
    short = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short=8", "HEAD"], capture_output=True,
                           text=True).stdout.strip()
    release_branch(repo)
    assert keys(repo) == [{"app": "keboola.ex-demo", "version": "1.0.1", "keys": ["#11", short] + FIXED}]


def test_release_lists_only_what_came_after_the_last_release(repo):
    code(repo, "ex-demo", "print('b')\n", "old change (#11)")
    bump(repo, "ex-demo", "1.0.0", "1.0.1", "ex-demo: release 1.0.1 (#12)")
    code(repo, "ex-demo", "print('c')\n", "new change (#13)")
    release_branch(repo, old="1.0.1", new="1.0.2")
    assert keys(repo)[0]["keys"] == ["#13"] + FIXED


def test_version_raised_and_set_back_does_not_hide_older_changes(repo):
    """A publish that failed: the version went up and was lowered to the live tag again."""
    code(repo, "ex-demo", "print('b')\n", "never published (#11)")
    bump(repo, "ex-demo", "1.0.0", "1.0.1", "ex-demo: release 1.0.1 (#12)")
    bump(repo, "ex-demo", "1.0.1", "1.0.0", "ex-demo: version back to the live tag (#13)")
    release_branch(repo, old="1.0.0", new="1.0.2")
    assert keys(repo)[0]["keys"] == ["#11", "#12", "#13"] + FIXED


def test_version_only_lowered_to_the_live_tag_hides_nothing(repo):
    """The folder came in ahead of the live tag and its version was corrected down: that commit is no release."""
    code(repo, "ex-demo", "print('b')\n", "merged while the version was too high (#11)")
    bump(repo, "ex-demo", "1.0.0", "0.9.0", "ex-demo: version down to the live tag (#12)")
    code(repo, "ex-demo", "print('c')\n", "merged after the correction (#13)")
    release_branch(repo, old="0.9.0", new="0.9.1")
    found = keys(repo)[0]["keys"]
    assert found[-len(FIXED) - 3:] == ["#11", "#12", "#13"] + FIXED and len(found) == len(FIXED) + 4


def test_change_merged_after_the_release_branch_left_is_a_new_item(repo):
    """Before a rebase too: the tool prints on the branch what CI asks for on the merge with the newest base."""
    release_branch(repo)
    assert keys(repo)[0]["keys"] == FIXED
    git(repo, "checkout", "-q", "main")
    code(repo, "ex-demo", "print('b')\n", "landed meanwhile (#14)")
    git(repo, "checkout", "-q", "release")
    assert keys(repo)[0]["keys"] == ["#14"] + FIXED
    assert tool(repo).summary_apps("main", "HEAD")[0]["late"] == ["#14"]  # the printed facts are from the branch
    git(repo, "rebase", "-q", "main")
    assert keys(repo)[0]["keys"] == ["#14"] + FIXED
    assert tool(repo).summary_apps("main", "HEAD")[0]["late"] == []


def test_app_with_its_own_version_lists_the_folders_changes_since_its_own_release(repo):
    code(repo, "ex-multi", "print('b')\n", "shared code (#11)")
    bump(repo, "ex-multi", "1.2.0", "1.2.1", "ex-multi: release app a (#12)")
    code(repo, "ex-multi", "print('c')\n", "shared code again (#13)")
    release_branch(repo, "ex-multi", "0.9.3", "0.9.4")
    assert keys(repo) == [{"app": "keboola.ex-multi-b", "version": "0.9.4", "keys": ["#11", "#12", "#13"] + FIXED}]


def test_app_that_runs_another_apps_image_has_no_summary_of_its_own(repo):
    release_branch(repo, "ex-pair", "2.0.0", "2.0.1")
    module = tool(repo)
    assert [app["app"] for app in module.summary_keys("main", "HEAD")] == ["keboola.ex-pair"]
    assert [f["app"] for f in module.summary_apps("main", "HEAD")[0]["also"]] == ["keboola.ex-pair-variant"]


def test_code_change_new_folder_and_lowered_version_have_no_summary(repo):
    git(repo, "checkout", "-q", "-b", "change")
    code(repo, "ex-demo", "print('b')\n", "code")
    write(repo, "ex-new", "component.yml", ONE.replace("ex-demo", "ex-new"))
    commit(repo, "new folder")
    bump(repo, "ex-pair", "2.0.0", "1.9.0")
    assert keys(repo) == []


# ------------------------------------------------------------------ whether a description answers them

APP = [{"app": "keboola.ex-demo", "version": "1.0.1", "keys": ["#11"] + FIXED}]
FULL = "## Release summary\n\n### keboola.ex-demo 1.0.1\n\n- **#11**: Verified on the test image.\n" + ANSWERS


def test_every_item_answered_passes():
    assert release_summary.check("Releases 1.0.1.\n\n" + FULL + "\n## Other\n\ntext\n", APP) == []


def test_no_release_needs_nothing():
    assert release_summary.check("No summary here.", []) == []


def test_no_section_fails():
    assert release_summary.check("Releases 1.0.1.\n", APP) == ["the description has no section `## Release summary`"]


@pytest.mark.parametrize("line", [
    "- **#11**: ",                                  # the skeleton as printed
    "- **#11**: ok",                                # under three words
    "- **#11**: TODO write this down later",        # not finished
    "- **#11**:\n  > After release: reads every page, rollback works",   # only the quoted fact of the tool
    "- **#11**: ~~Verified on the test image.~~",   # struck through
    "- #11: Verified on the test image.",           # the key is not in bold: not an item
    "- **#11**: \n  > a fact of the tool\n\nPlease review this release, thank you.",   # a paragraph after the item
    "- **#11**: \n- Verified on the test image.",   # another bullet, not this item's answer
    "10. **#11**:\n    > After release: reads every page, rollback works",   # the tool's fact, indented deeper
    "",                                             # the item is not there
])
def test_item_without_an_answer_fails(line):
    body = "## Release summary\n\n### keboola.ex-demo 1.0.1\n\n" + line + "\n" + ANSWERS
    assert release_summary.check(body, APP) == ["keboola.ex-demo 1.0.1: no answer for #11"]


@pytest.mark.parametrize("line", [
    "- **#11**: Not run, because the folder has no test configuration.",
    "- **#11:** Verified on the test image.",
    "- **[#11](https://example.com/pull/11)**: Verified on the test image.",
    "* __#11__ Verified on the test image.",
    "1. **#11**: Verified on the test image.",
    "- **#11**:\n  Verified on the test image,\n  job 123.",
    "- **#11**: \n  > After release: reads every page\n\n  Verified on the test image.",
    "- **#11**: Verified:\n  - **Job**: 123 ran on the test image\n  - **Rows**: the same as before",
])
def test_forms_of_an_answer_pass(line):
    body = "## Release summary\n\n### keboola.ex-demo 1.0.1\n\n" + line + "\n" + ANSWERS
    assert release_summary.check(body, APP) == []


def test_missing_fixed_items_are_named():
    body = "## Release summary\n\n- **#11**: Verified on the test image.\n- **Tests**: Run by ci-ok here.\n"
    assert release_summary.check(body, APP) == [
        "keboola.ex-demo 1.0.1: no answer for Rebuild, Portal properties, Platform run, Way back"]


@pytest.mark.parametrize("heading", ["## :package: Release summary", "## 📦 Release summary ##",
                                     "# **Release summary:**"])
def test_forms_of_the_heading_pass(heading):
    assert release_summary.check(FULL.replace("## Release summary", heading), APP) == []


@pytest.mark.parametrize("heading", ["**Release summary**", "## Release notes", "## Summary of the release"])
def test_other_headings_are_not_the_section(heading):
    assert release_summary.check(FULL.replace("## Release summary", heading), APP) == [
        "the description has no section `## Release summary`"]


def test_one_app_may_leave_its_heading_out():
    assert release_summary.check(FULL.replace("### keboola.ex-demo 1.0.1\n\n", ""), APP) == []


def test_items_grouped_under_sub_headings_of_the_app_count():
    grouped = ("## Release summary\n\n### keboola.ex-demo 1.0.1\n\n#### Changes\n\n"
               "- **#11**: Verified on the test image.\n\n#### Checks\n\n" + ANSWERS)
    assert release_summary.check(grouped, APP) == []
    assert release_summary.check(grouped.replace("### keboola.ex-demo 1.0.1\n\n", ""), APP) == []
    two = [{"app": "keboola.ex-demo", "version": "1.0.1", "keys": FIXED},
           {"app": "keboola.ex-demo-v2", "version": "0.2.0", "keys": FIXED}]
    assert release_summary.check(grouped, two) == ["keboola.ex-demo-v2 0.2.0: no answer for " + ", ".join(FIXED)]
    # a sub-heading that names the other released app is that app's, wherever it stands
    nested = ("## Release summary\n\n### keboola.ex-demo-v2 0.2.0\n\n#### keboola.ex-demo checks\n\n" + ANSWERS)
    assert release_summary.check(nested, two) == ["keboola.ex-demo-v2 0.2.0: no answer for " + ", ".join(FIXED)]


def test_headings_inside_the_summary_belong_to_the_right_app():
    two = [{"app": "keboola.ex-demo", "version": "1.0.1", "keys": FIXED},
           {"app": "keboola.ex-demo-v2", "version": "0.2.0", "keys": FIXED}]
    # the other app's sub-heading ends, and `Checks` after it is again in the part of the app above
    stacked = ("## Release summary\n\n### keboola.ex-demo-v2 0.2.0\n\n#### keboola.ex-demo\n\n" + ANSWERS
               + "\n#### Checks\n\n" + ANSWERS)
    assert release_summary.check(stacked, two) == []
    # an app of the repository that this PR does not release is another app too
    one = [{"app": "keboola.ex-demo", "version": "1.0.1", "keys": FIXED}]
    nested = "## Release summary\n\n### keboola.ex-demo 1.0.1\n\n#### tde-exporter checks\n\n" + ANSWERS
    assert release_summary.check(nested, one) == []
    missing = ["keboola.ex-demo 1.0.1: no answer for " + ", ".join(FIXED)]
    assert release_summary.check(nested, one, known={"tde-exporter", "keboola.ex-demo"}) == missing
    assert release_summary.check(nested.replace("### keboola.ex-demo 1.0.1\n\n", ""), one, known={"tde-exporter"}) == missing
    # a file name in a heading is no app
    files = "## Release summary\n\n### Rebuild and uv.lock\n\n" + ANSWERS
    assert release_summary.check(files, one, known={"tde-exporter"}) == []
    # text under a heading does not answer an empty item above the heading
    borrowed = "## Release summary\n\n" + ANSWERS.replace(
        "- **Tests**: Run by ci-ok on this PR.", "- **Tests**:\n#### Notes\n  - Checked the portal settings.")
    assert "- **Tests**:\n#### Notes" in borrowed
    assert release_summary.check(borrowed, one)[0].startswith("keboola.ex-demo 1.0.1: no answer for Tests")


def test_answers_under_another_apps_heading_do_not_count():
    body = FULL.replace("### keboola.ex-demo 1.0.1", "### keboola.ex-other 0.0.3")
    missing = ["keboola.ex-demo 1.0.1: no answer for #11, " + ", ".join(FIXED)]
    assert release_summary.check(body, APP, known={"keboola.ex-other"}) == missing


def test_answers_in_a_code_block_or_another_section_do_not_count():
    assert release_summary.check("## Release summary\n\n```\n" + FULL + "```\n", APP) != []
    assert release_summary.check("## Release summary\n\nSee below.\n\n## Notes\n\n" + FULL.split("\n", 2)[2], APP) != []


def test_each_app_needs_its_own_answers():
    apps = [{"app": "keboola.ex-multi-a", "version": "1.2.1", "keys": FIXED},
            {"app": "keboola.ex-multi-a-v2", "version": "0.9.4", "keys": FIXED}]
    body = "## Release summary\n\n### keboola.ex-multi-a-v2 0.9.4\n\n" + ANSWERS
    assert release_summary.check(body, apps) == [
        "keboola.ex-multi-a 1.2.1: no answer for " + ", ".join(FIXED)]
    assert release_summary.check(body + "\n### keboola.ex-multi-a 1.2.1\n\n" + ANSWERS, apps) == []


def test_skeleton_alone_fails_and_names_every_item():
    skeleton = release_summary.render([{"app": "keboola.ex-demo", "version": "1.0.1", "also": [],
                                        "items": [("#11", ["title", "After release: reads every page"])]
                                        + [(key, ["a fact of the tool"]) for key in FIXED]}])
    assert release_summary.check(skeleton, APP) == ["keboola.ex-demo 1.0.1: no answer for #11, " + ", ".join(FIXED)]
    answered = skeleton.replace("**: \n", "**: Verified on the test image.\n")
    assert release_summary.check(answered, APP) == []


def test_dockerfile_facts():
    facts = release_summary.dockerfile_facts(
        "FROM --platform=linux/amd64 python:3.11-slim AS build\nRUN apt-get update && apt-get install -y gcc\n"
        "FROM python@sha256:abc\nRUN pip install .\n")
    assert facts == {"images": ["python:3.11-slim (not pinned by digest)", "python@sha256:abc (pinned by digest)"],
                     "os_packages": True}
    assert release_summary.dockerfile_facts("FROM alpine:3\nRUN pip install x\n")["os_packages"] is False


# ------------------------------------------------------------------ the printed summary


def test_printed_summary_has_the_items_the_check_asks_for(repo, capsys, monkeypatch):
    """`summary` and `description-check` must name the same items, or the author follows the tool and still fails."""
    write(repo, "ex-demo", "docs/My Logo.png", "x")
    write(repo, "ex-demo", "Dockerfile", "FROM python:3.13-slim\nRUN apt-get install -y gcc\n")
    commit(repo, "CFTL-1 ex-demo: a file with a space in its name (#11)")
    release_branch(repo)
    module = tool(repo)
    real = module.subprocess.run

    def run(cmd, *args, **kwargs):  # no GitHub and no kit script in tests
        if cmd[0] == "gh":
            return types.SimpleNamespace(returncode=0, stdout="## After release\n\nJobs read every page.\n", stderr="")
        if str(cmd[0]).endswith("component"):
            return types.SimpleNamespace(returncode=0, stdout="  verify: make test\n  tests: none\n", stderr="")
        return real(cmd, *args, **kwargs)

    monkeypatch.setattr(module.subprocess, "run", run)
    monkeypatch.setattr(module, "live_facts", lambda *_: ("v1.0.0", "differ from the live values: none"))
    assert module.cmd_summary(types.SimpleNamespace(base="main", head="HEAD")) == 0
    printed = capsys.readouterr().out
    assert "> After release: Jobs read every page." in printed
    assert "> Changed: Dockerfile, docs/My Logo.png" in printed
    assert "> Base image: python:3.13-slim (not pinned by digest)" in printed
    wanted = module.summary_keys("main", "HEAD")
    assert wanted[0]["keys"] == ["#11"] + FIXED
    # the skeleton as printed answers nothing; with a sentence after each key it answers everything
    assert release_summary.check(printed, wanted) == ["keboola.ex-demo 1.0.1: no answer for #11, " + ", ".join(FIXED)]
    assert release_summary.check(printed.replace("**: \n", "**: Verified on the test image.\n"), wanted) == []


def test_shallow_clone_is_refused(repo, monkeypatch):
    release_branch(repo)
    module = tool(repo)
    monkeypatch.setattr(module, "shallow_repo", lambda: True)
    with pytest.raises(SystemExit):
        module.summary_keys("main", "HEAD")


# ------------------------------------------------------------------ description-check


def run(root, body, level="error", base="main"):
    path = root / "description.md"
    path.write_text(body)
    args = types.SimpleNamespace(base=base, head="HEAD", body_file=str(path), level=level)
    return tool(root).cmd_description_check(args)


def test_release_without_answers_fails_at_error_and_warns_at_warn(repo, capsys):
    release_branch(repo)
    assert run(repo, "Releases 1.0.1.\n") == 1
    assert "::error::This PR releases a version" in capsys.readouterr().out
    assert run(repo, "Releases 1.0.1.\n", level="warn") == 0
    out = capsys.readouterr().out
    assert "::warning::This PR releases a version" in out and "tools/release summary" in out


def test_release_with_answers_passes(repo, capsys):
    release_branch(repo)
    assert run(repo, "## Release summary\n\n" + ANSWERS) == 0
    assert "::" not in capsys.readouterr().out


def test_release_that_also_changes_code_needs_both_sections(repo, capsys):
    release_branch(repo)
    code(repo, "ex-demo", "print('b')\n", "code in the release PR")
    assert run(repo, "## Release summary\n\n" + ANSWERS) == 1
    assert "After release" in capsys.readouterr().out
    assert run(repo, "## After release\n\nJobs read every page now.\n\n## Release summary\n\n" + ANSWERS) == 0


def test_release_into_another_prs_branch_is_not_checked_until_it_targets_main(repo, capsys):
    """A stacked release PR: its base is a branch with unmerged commits. A merge there releases nothing, and the
    items read from that branch would be its single commits; the check runs when the PR points to main."""
    git(repo, "checkout", "-q", "-b", "feature")
    code(repo, "ex-demo", "print('b')\n", "unmerged work")
    release_branch(repo)
    assert run(repo, "Releases 1.0.1.\n", base="feature") == 1  # no default branch known: checked as before
    capsys.readouterr()
    git(repo, "update-ref", "refs/remotes/origin/main", "main")
    assert run(repo, "Releases 1.0.1.\n", base="feature") == 0
    assert "release summary: not checked, the base is not on the history of origin/main" in capsys.readouterr().out
    assert run(repo, "Releases 1.0.1.\n", base="main") == 1
    assert "::error::This PR releases a version" in capsys.readouterr().out


def test_stacked_pr_that_releases_nothing_says_nothing_about_the_summary(repo, capsys):
    git(repo, "checkout", "-q", "-b", "feature")
    code(repo, "ex-demo", "print('b')\n", "unmerged work")
    git(repo, "checkout", "-q", "-b", "more")
    code(repo, "ex-demo", "print('c')\n", "more work")
    git(repo, "update-ref", "refs/remotes/origin/main", "main")
    assert run(repo, "## After release\n\nJobs print c now.\n", base="feature") == 0
    assert "release summary" not in capsys.readouterr().out


def test_merge_queue_entry_behind_another_is_checked(repo, capsys, monkeypatch):
    """In the merge queue a PR queued behind another has that entry's head as its base, which is not on main yet;
    the queue merges only into main, so the summary is checked there."""
    git(repo, "update-ref", "refs/remotes/origin/main", "main")
    git(repo, "checkout", "-q", "-b", "queue-entry")
    code(repo, "ex-pair", "print('b')\n", "the PR ahead in the queue (#700)")
    release_branch(repo)
    assert run(repo, "Releases 1.0.1.\n", base="queue-entry") == 0  # as a pull request: a stacked base
    capsys.readouterr()
    monkeypatch.setenv("GITHUB_EVENT_NAME", "merge_group")
    assert run(repo, "Releases 1.0.1.\n", base="queue-entry") == 1
    assert "::error::This PR releases a version" in capsys.readouterr().out


def test_shallow_clone_is_not_taken_for_a_stacked_base(repo, capsys, monkeypatch):
    """A shallow history cannot tell whether the base is on main; the summary then refuses, as before."""
    git(repo, "checkout", "-q", "-b", "feature")
    code(repo, "ex-demo", "print('b')\n", "unmerged work")
    release_branch(repo)
    git(repo, "update-ref", "refs/remotes/origin/main", "main")
    path = repo / "description.md"
    path.write_text("Releases 1.0.1.\n")
    module = tool(repo)
    monkeypatch.setattr(module, "shallow_repo", lambda: True)
    args = types.SimpleNamespace(base="feature", head="HEAD", body_file=str(path), level="warn")
    assert module.cmd_description_check(args) == 0
    assert "::warning::the release summary check did not finish" in capsys.readouterr().out


def test_fault_of_the_summary_check_warns_at_warn_and_fails_at_error(repo, capsys, monkeypatch):
    """The check runs in the merge queue of every PR: at `warn` its own fault must not stop a merge."""
    release_branch(repo)
    path = repo / "description.md"
    path.write_text("Releases 1.0.1.\n")
    module = tool(repo)

    def broken(*_):
        raise RuntimeError("boom")

    monkeypatch.setattr(module, "summary_keys", broken)
    args = types.SimpleNamespace(base="main", head="HEAD", body_file=str(path), level="warn")
    assert module.cmd_description_check(args) == 0
    assert "::warning::the release summary check did not finish (RuntimeError: boom)" in capsys.readouterr().out
    args.level = "error"
    with pytest.raises(RuntimeError):
        module.cmd_description_check(args)
