"""Tests of `tools/release description-check`: which PRs need the `After release` section (ADR-0010) and what the
two levels do. The text rules of the section itself: test_pr_description.py. Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
import subprocess
import types
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
YML = ('version: "1.0.0"\nrelease: image\napps:\n  - id: keboola.ex-demo\n    vendor: keboola\n    publish: true\n'
       "    dockerfile: Dockerfile\n")
WITH = "Fixes the paging.\n\n## After release\n\nJobs read every page. Rollback to the previous tag works.\n"
WITHOUT = "Fixes the paging.\n\nNothing changes for users: no release.\n"


def git(root, *args):
    subprocess.run(["git", "-c", "commit.gpgsign=false", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    base = tmp_path / "components" / "ex-demo"
    (base / "src").mkdir(parents=True)
    (base / "component_config").mkdir()
    (base / "component.yml").write_text(YML)
    (base / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0\n\n- First release.\n")
    (base / "src" / "main.py").write_text("print('a')\n")
    (base / "component_config" / "documentationUrl.md").write_text("https://example.com/a\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "init")
    git(tmp_path, "checkout", "-q", "-b", "change")
    return tmp_path


def tool(root):
    loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOLS / "release"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
    loader.exec_module(module)
    module.ROOT = root
    module.COMPONENTS = root / "components"
    return module


def change(root, rel, text):
    path = root / "components" / "ex-demo" / rel
    path.write_text(text)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", f"change {rel}")


def run(root, body, level="error", capsys=None):
    path = root / "description.md"
    path.write_text(body)
    args = types.SimpleNamespace(base="main", head="HEAD", body_file=str(path), level=level)
    code = tool(root).cmd_description_check(args)
    return code, (capsys.readouterr().out if capsys else "")


def test_code_change_without_the_section_fails(repo, capsys):
    change(repo, "src/main.py", "print('b')\n")
    code, out = run(repo, WITHOUT, capsys=capsys)
    assert code == 1
    assert out.startswith("::error::This PR changes ex-demo.") and "## After release" in out


def test_code_change_with_the_section_passes(repo, capsys):
    change(repo, "src/main.py", "print('b')\n")
    code, out = run(repo, WITH, capsys=capsys)
    assert code == 0 and "section found" in out


def test_warn_level_shows_but_does_not_fail(repo, capsys):
    change(repo, "src/main.py", "print('b')\n")
    code, out = run(repo, WITHOUT, level="warn", capsys=capsys)
    assert code == 0 and out.startswith("::warning::This PR changes ex-demo.")


def test_test_files_need_it_too(repo):
    # no rule computes "this does not ship": a change with no effect says so with its reason
    (repo / "components" / "ex-demo" / "tests").mkdir()
    change(repo, "tests/test_main.py", "def test_a():\n    pass\n")
    assert run(repo, WITHOUT)[0] == 1


@pytest.mark.parametrize("setting", [
    "    dockerfile: Dockerfile.new\n", "    publish: false\n", "    config: component_config\n",
    "    imageFrom: keboola.ex-other\n", "    build:\n      target: prod\n",
])
def test_build_and_publish_settings_need_it(repo, setting):
    lines = [line for line in YML.splitlines(keepends=True) if line.split(":")[0].strip() != setting.split(":")[0].strip()]
    change(repo, "component.yml", "".join(lines) + setting)
    assert run(repo, WITHOUT)[0] == 1


def test_folder_build_block_needs_it(repo):
    change(repo, "component.yml", YML + "build:\n  args:\n    A: b\n")
    assert run(repo, WITHOUT)[0] == 1


def test_release_pr_does_not_need_the_section_but_its_summary(repo, capsys):
    # a release raises the version and moves the Unreleased lines under it (docs/release.md); its rule is the
    # release summary (test_release_summary.py), not this section
    change(repo, "component.yml", YML.replace("1.0.0", "1.0.1"))
    change(repo, "CHANGELOG.md", "# Changelog\n\n## 1.0.1\n\n- Fix.\n\n## 1.0.0\n\n- First release.\n")
    code, out = run(repo, WITHOUT, capsys=capsys)
    assert code == 1
    assert "no component change that needs the section" in out
    assert "::error::This PR releases a version" in out and "no section `## Release summary`" in out


def test_changelog_with_a_code_change_needs_it(repo):
    change(repo, "src/main.py", "print('b')\n")
    change(repo, "CHANGELOG.md", "# Changelog\n\n## Unreleased\n\n- Fix.\n\n## 1.0.0\n\n- First release.\n")
    assert run(repo, WITHOUT)[0] == 1


def test_portal_link_only_does_not_need_it(repo):
    change(repo, "component_config/documentationUrl.md", "https://example.com/b\n")
    assert run(repo, WITHOUT)[0] == 0


def test_change_outside_components_does_not_need_it(repo):
    (repo / "docs").mkdir()
    (repo / "docs" / "a.md").write_text("a\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "docs")
    assert run(repo, "")[0] == 0


def test_same_rule_as_the_changelog_line(repo):
    # one definition: whatever needs a CHANGELOG line needs the section
    change(repo, "component_config/configSchema.json", "{\"type\": \"object\"}\n")
    release = tool(repo)
    assert release.needs_changelog(release.changed_by_folder("main", "HEAD")["ex-demo"])
    assert release.statement_needed("main", "HEAD") == ["ex-demo"]
