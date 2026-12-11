"""Tests of the release rule that blocks a release of only some apps of a folder (tools/release,
`partial_release`). Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
import subprocess
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
DOCKERFILE = "FROM php:8.2-cli\nCOPY . /code\n"
LINE = '    notReleasedWith: "keboola.app-a 1.1.0"\n'


def git(root, *args):
    res = subprocess.run(["git", "-c", "commit.gpgsign=false", "-C", str(root), *args], check=True,
                         capture_output=True, text=True)
    return res.stdout.strip()


def release_tool(root):
    loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOLS / "release"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
    loader.exec_module(module)
    module.ROOT = root
    module.COMPONENTS = root / "components"
    return module


def yml(a="1.0.0", b="2.0.0", extra_b=""):
    return (f"release: image\napps:\n"
            f'  - id: keboola.app-a\n    vendor: keboola\n    publish: true\n    dockerfile: Dockerfile\n'
            f'    version: "{a}"\n'
            f'  - id: keboola.app-b\n    vendor: keboola\n    publish: true\n    dockerfile: Dockerfile.b\n'
            f'    version: "{b}"\n{extra_b}')


def write(root, files):
    base = root / "components" / "demo"
    for rel, text in files.items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text)


def commit(root, files, message="change"):
    write(root, files)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)
    return git(root, "rev-parse", "HEAD")


def repo(tmp_path, files):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    commit(tmp_path, {"component.yml": yml(), "CHANGELOG.md": "# Changelog\n", **files}, "both apps released")
    return tmp_path


def folder(tmp_path):
    return repo(tmp_path, {"Dockerfile": DOCKERFILE, "Dockerfile.b": DOCKERFILE, "src/run.php": "<?php\n"})


def check(root, raised=("keboola.app-a",), base="HEAD~1"):
    return release_tool(root).partial_release({("demo", app) for app in raised}, "HEAD", base)


def test_one_app_released_alone_fails(tmp_path):
    root = folder(tmp_path)
    commit(root, {"component.yml": yml(a="1.1.0")}, "release app-a only")
    errors, warnings = check(root)
    assert len(errors) == 1 and not warnings
    assert "keboola.app-b of the same folder stays on 2.0.0" in errors[0]
    assert 'notReleasedWith: "keboola.app-a 1.1.0"' in errors[0]
    assert "Only a human can decide" in errors[0] and "ask a human to review the PR" in errors[0]


def test_it_fails_whatever_changed(tmp_path):
    root = folder(tmp_path)
    commit(root, {"tests/RunTest.php": "<?php\n", "component.yml": yml(a="1.1.0")}, "tests and release app-a")
    assert len(check(root)[0]) == 1


def test_both_apps_released_passes(tmp_path):
    root = folder(tmp_path)
    commit(root, {"src/run.php": "<?php // fix\n", "component.yml": yml(a="1.1.0", b="2.1.0")}, "release both")
    assert check(root, ("keboola.app-a", "keboola.app-b")) == ([], [])


def test_no_release_passes(tmp_path):
    root = folder(tmp_path)
    commit(root, {"src/run.php": "<?php // fix\n"})
    assert check(root, ()) == ([], [])


def test_the_opt_out_names_the_released_app_and_version(tmp_path):
    root = folder(tmp_path)
    commit(root, {"component.yml": yml(a="1.1.0", extra_b=LINE)}, "release app-a on purpose")
    errors, warnings = check(root)
    assert not errors and len(warnings) == 1 and "keboola.app-b stays on 2.0.0" in warnings[0]
    # the same line does not cover the next release of app-a
    commit(root, {"component.yml": yml(a="1.2.0", extra_b=LINE)}, "release app-a again")
    assert len(check(root)[0]) == 1


def test_a_line_that_was_there_before_the_release_does_not_count(tmp_path):
    root = folder(tmp_path)
    commit(root, {"component.yml": yml(extra_b=LINE)}, "the line alone, no release")
    assert check(root, ()) == ([], [])
    commit(root, {"component.yml": yml(a="1.1.0", extra_b=LINE)}, "release app-a later")
    errors, warnings = check(root)
    assert len(errors) == 1 and not warnings and "was there before this change" in errors[0]


def test_the_next_release_of_the_app_left_out_fails_until_the_line_is_removed(tmp_path):
    root = folder(tmp_path)
    commit(root, {"component.yml": yml(a="1.1.0", extra_b=LINE)}, "release app-a on purpose")
    commit(root, {"component.yml": yml(a="1.2.0", b="2.1.0", extra_b=LINE)}, "release both, line kept")
    errors, warnings = check(root, ("keboola.app-a", "keboola.app-b"))
    assert len(errors) == 1 and not warnings
    assert "keboola.app-b was left out of an earlier release" in errors[0]
    assert "Only a human can decide" in errors[0] and "do not remove the line on your own" in errors[0]
    # removing the line in the release PR is how the human agrees: a warning is left
    git(root, "reset", "-q", "--hard", "HEAD~1")
    commit(root, {"component.yml": yml(a="1.2.0", b="2.1.0")}, "release both, line removed")
    errors, warnings = check(root, ("keboola.app-a", "keboola.app-b"))
    assert not errors and len(warnings) == 1
    assert "keboola.app-b was left out of the release of keboola.app-a 1.1.0" in warnings[0]
    # the release after that is a normal one
    commit(root, {"component.yml": yml(a="1.3.0", b="2.2.0")}, "release both again")
    assert check(root, ("keboola.app-a", "keboola.app-b")) == ([], [])


def test_a_second_release_without_the_app_keeps_the_mark(tmp_path):
    root = folder(tmp_path)
    commit(root, {"component.yml": yml(a="1.1.0", extra_b=LINE)}, "release app-a on purpose")
    again = LINE.replace("1.1.0", "1.2.0")
    commit(root, {"component.yml": yml(a="1.2.0", extra_b=again)}, "release app-a on purpose again")
    errors, warnings = check(root)
    assert not errors and len(warnings) == 1 and "keboola.app-b stays on 2.0.0" in warnings[0]
    commit(root, {"component.yml": yml(a="1.3.0", b="2.1.0", extra_b=again)}, "release both, line kept")
    errors, _ = check(root, ("keboola.app-a", "keboola.app-b"))
    assert len(errors) == 1 and "keboola.app-b was left out of an earlier release" in errors[0]


def test_removing_the_line_without_a_release_of_its_app_fails(tmp_path):
    root = folder(tmp_path)
    commit(root, {"component.yml": yml(a="1.1.0", extra_b=LINE)}, "release app-a on purpose")
    commit(root, {"component.yml": yml(a="1.1.0")}, "line removed, no release")
    tool = release_tool(root)
    errors = tool.opt_out_removed(set(), {"demo"}, "HEAD", "HEAD~1")
    assert len(errors) == 1 and "removes the `notReleasedWith` line of keboola.app-b" in errors[0]
    assert tool.opt_out_removed({("demo", "keboola.app-b")}, {"demo"}, "HEAD", "HEAD~1") == []
    # releasing only app-a again and dropping the line is the same mistake
    assert len(tool.opt_out_removed({("demo", "keboola.app-a")}, {"demo"}, "HEAD", "HEAD~1")) == 1


def test_apps_without_their_own_published_image_are_not_counted(tmp_path):
    root = folder(tmp_path)
    held = yml(a="1.1.0").replace("publish: true\n    dockerfile: Dockerfile.b",
                                  "publish: false\n    dockerfile: Dockerfile.b")
    commit(root, {"component.yml": held}, "release app-a, app-b is held")
    assert check(root) == ([], [])
    follows = yml(a="1.1.0", b="1.1.0", extra_b="    imageFrom: keboola.app-a\n")
    commit(root, {"component.yml": follows}, "app-b runs the image of app-a")
    assert check(root) == ([], [])


def test_a_folder_with_one_app_passes(tmp_path):
    root = folder(tmp_path)
    one = yml(a="1.1.0").split("  - id: keboola.app-b")[0]
    commit(root, {"component.yml": one}, "release the only app")
    assert check(root) == ([], [])


def test_ci_check_reports_the_rule(tmp_path, monkeypatch, capsys):
    root = folder(tmp_path)
    base = git(root, "rev-parse", "HEAD")
    commit(root, {"component.yml": yml(a="1.1.0"), "CHANGELOG.md": "# Changelog\n\n## 1.1.0\n\n- Fix.\n"}, "release")
    tool = release_tool(root)
    monkeypatch.chdir(root)
    monkeypatch.setattr(tool, "audit_scores", lambda cwd, folders: {})
    monkeypatch.setenv("KBC_DEVELOPERPORTAL_URL", "http://127.0.0.1:9")  # no portal in tests
    args = type("Args", (), {"base": base, "head": "HEAD"})()
    tool.cmd_ci_check(args)
    out = capsys.readouterr().out
    assert "::error::demo: this releases keboola.app-a 1.1.0, but keboola.app-b of the same folder stays" in out


def test_ci_check_reports_a_line_removed_without_a_release(tmp_path, monkeypatch, capsys):
    root = folder(tmp_path)
    base = commit(root, {"component.yml": yml(extra_b=LINE)}, "app-b carries the line")
    commit(root, {"component.yml": yml()}, "line removed, no release")
    tool = release_tool(root)
    monkeypatch.chdir(root)
    monkeypatch.setattr(tool, "audit_scores", lambda cwd, folders: {})
    monkeypatch.setenv("KBC_DEVELOPERPORTAL_URL", "http://127.0.0.1:9")  # no portal in tests
    try:
        tool.cmd_ci_check(type("Args", (), {"base": base, "head": "HEAD"})())
    except SystemExit:
        pass
    assert "::error::demo: this removes the `notReleasedWith` line of keboola.app-b" in capsys.readouterr().out


def test_ci_check_accepts_the_line_removed_when_the_app_starts_to_follow_the_other(tmp_path, monkeypatch, capsys):
    root = folder(tmp_path)
    base = commit(root, {"component.yml": yml(extra_b=LINE)}, "app-b carries the line")
    follows = yml(a="2.1.0", b="2.1.0", extra_b="    imageFrom: keboola.app-a\n")
    commit(root, {"component.yml": follows, "CHANGELOG.md": "# Changelog\n\n## 2.1.0\n\n- Fix.\n"}, "release")
    tool = release_tool(root)
    monkeypatch.chdir(root)
    monkeypatch.setattr(tool, "audit_scores", lambda cwd, folders: {})
    monkeypatch.setenv("KBC_DEVELOPERPORTAL_URL", "http://127.0.0.1:9")  # no portal in tests
    try:
        tool.cmd_ci_check(type("Args", (), {"base": base, "head": "HEAD"})())
    except SystemExit:
        pass
    assert "removes the `notReleasedWith` line" not in capsys.readouterr().out
