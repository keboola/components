"""Tests of the portal link rule (tools/portal_links.py) and of `tools/release links-check` / `ci-check` around it:
a link in a synced file must not lead to an archived old repo or to a path that does not exist.
Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import audit_checks  # noqa: E402
import portal_links  # noqa: E402

MONO = "https://github.com/keboola/components"
ONE_APP = 'version: "1.0.0"\nrelease: image\napps:\n  - id: keboola.ex-demo\n    vendor: keboola\n    publish: true\n'


def bad(text, prop="longDescription", own="components", public=("components/ex-demo",), private=()):
    return portal_links.bad_links(prop, text, own, lambda p: p in ("",) + tuple(public),
                                  lambda p: p in ("",) + tuple(private))


@pytest.mark.parametrize("text", [
    f"{MONO}/tree/main/components/ex-demo",
    f"See [docs]({MONO}/blob/main/components/ex-demo#setup).",
    "https://raw.githubusercontent.com/keboola/components/main/components/ex-demo",
    f"{MONO}",
    f"See {MONO}.",
    f"See {MONO}/issues/12, {MONO}/pull/3 and {MONO}/releases.",
    f"**{MONO}/blob/main/components/ex-demo**",
    f"_{MONO}/tree/main/components/ex-demo_",
    "https://github.com/keboola/kbc-ui-templates/tree/main/resources/x",
    "https://github.com/keboola/php-csvmap",
    "https://github.com/scrapinghub/dateparser",
    "https://help.keboola.com/components/extractors/demo/",
])
def test_allowed_links(text):
    assert bad(text) == []


@pytest.mark.parametrize("text, part", [
    ("https://bitbucket.org/kds_consulting_team/kds-team.ex-demo/src/master/README.md", "archived Bitbucket repo"),
    ("https://github.com/keboola/component-demo/blob/main/README.md", "old repo, archived"),
    ("https://github.com/Keboola/Component-Demo", "old repo, archived"),
    (f"{MONO}/tree/main/components/ex-gone", "does not exist"),
    (f"{MONO}/blob/master/components/ex-demo", "branch main"),
    (f"{MONO}/blob/main/components/ex-demo/../../x", "without `..`"),
    (f"{MONO}/blob/main/components/%2e%2e/x", "without `..`"),
    ("See https://github.com/keboola/component-demo.", "old repo, archived"),
])
def test_bad_links(text, part):
    found = bad(text)
    assert len(found) == 1 and part in found[0], found


def test_every_link_of_a_text_counts():
    text = f"{MONO}/tree/main/components/ex-demo and https://github.com/keboola/old-a and https://github.com/keboola/old-b."
    assert len(bad(text)) == 2


def test_private_repo_only_as_source_code():
    link = "https://github.com/keboola/private-repo/tree/main/components/ex-secret"
    kw = {"own": "private-repo", "private": ("components/ex-secret",)}
    assert bad(link, prop="sourceCodeUrl", **kw) == []
    assert "customers cannot open" in bad(link, prop="documentationUrl", **kw)[0]
    assert "does not exist" in bad(link.replace("ex-secret", "ex-other"), prop="sourceCodeUrl", **kw)[0]
    # from the public repo, the private repo is just another repo that is not maintained publicly
    assert "old repo" in bad(link, prop="sourceCodeUrl")[0]


def test_url_escapes_and_trailing_punctuation():
    assert bad(f"{MONO}/tree/main/components/ex%2Ddemo.") == []


@pytest.mark.parametrize("value, ok", [
    ("CFTL-123 the old repo stays until the move", True),
    ("old repo", False),
    ("CFTL-123", False),
    ("CFTL-123 #", False),
    ("", False),
])
def test_exception_error(value, ok):
    assert (portal_links.exception_error(value) is None) == ok


@pytest.mark.parametrize("line, value", [
    ('portal_links_exception: "CFTL-1 why" # note', "CFTL-1 why"),
    ("portal_links_exception: 'CFTL-1 why'", "CFTL-1 why"),
    ("portal_links_exception: CFTL-1 # why", "CFTL-1"),
    ("portal_links_exception: CFTL-1 why", "CFTL-1 why"),
    ("portal_links_exception:", ""),
    ("  portal_links_exception: CFTL-1 nested", None),
])
def test_exception_value_is_read_once_for_both_checks(line, value):
    assert portal_links.exception_value(ONE_APP + line + "\n") == value


# ---------------------------------------------------------------- the files of a folder (tools/release)


def git(root, *args):
    subprocess.run(["git", "-c", "commit.gpgsign=false", "-C", str(root), *args], check=True, capture_output=True)


def release_tool(root):
    loader = importlib.machinery.SourceFileLoader("release_tool_links", str(TOOLS / "release"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool_links", loader))
    loader.exec_module(module)
    module.ROOT = root
    module.COMPONENTS = root / "components"
    module.KIT = root
    return module


def folder(root, name, yml=ONE_APP, files=None):
    base = root / "components" / name
    base.mkdir(parents=True)
    (base / "component.yml").write_text(yml)
    for rel, text in (files or {}).items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text)
    return base


def test_folder_files_and_multi_app_configs(tmp_path):
    rel = release_tool(tmp_path)
    folder(tmp_path, "ex-demo", files={"component_config/sourceCodeUrl.md": f"{MONO}/tree/main/components/ex-demo\n"})
    two = ONE_APP + "    config: apps/a\n  - id: keboola.ex-two\n    vendor: keboola\n    config: apps/b\n"
    folder(tmp_path, "ex-two", yml=two, files={
        "apps/a/component_long_description.md": "https://github.com/keboola/old-a",
        "apps/b/configSchema.json": '{"description": "https://bitbucket.org/kds_consulting_team/old-b"}',
        "component_config/documentationUrl.md": f"{MONO}/blob/main/components/ex-two/README.md",
    })
    assert rel.link_problems("ex-demo", own="components") == ([], [])
    errors, _ = rel.link_problems("ex-two", own="components")
    assert [e.split(":")[0] for e in errors] == ["components/ex-two/apps/a/component_long_description.md",
                                                "components/ex-two/apps/b/configSchema.json",
                                                "components/ex-two/component_config/documentationUrl.md"]


def test_folder_exception(tmp_path):
    rel = release_tool(tmp_path)
    files = {"component_config/sourceCodeUrl.md": "https://github.com/keboola/component-demo"}
    folder(tmp_path, "ex-ok", yml=ONE_APP + 'portal_links_exception: "CFTL-1 old repo until the move"\n', files=files)
    folder(tmp_path, "ex-bad", yml=ONE_APP + "portal_links_exception: later\n", files=files)
    errors, warnings = rel.link_problems("ex-ok", own="components")
    assert errors == [] and "not checked" in warnings[0]
    errors, warnings = rel.link_problems("ex-bad", own="components")
    assert "issue ID" in errors[0] and warnings == []


def test_ci_check_fails_on_an_old_link(tmp_path, monkeypatch, capsys):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    base = folder(tmp_path, "ex-demo", files={
        "CHANGELOG.md": "# Changelog\n\n## Unreleased\n\n## 1.0.0\n\n- First.\n",
        "component_config/sourceCodeUrl.md": f"{MONO}/tree/main/components/ex-demo\n"})
    git(tmp_path, "add", "-A")
    git(tmp_path, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base")
    (base / "component_config/sourceCodeUrl.md").write_text("https://github.com/keboola/component-demo\n")
    git(tmp_path, "-c", "commit.gpgsign=false", "commit", "-qam", "old link")
    rel = release_tool(tmp_path)
    monkeypatch.setenv("GITHUB_REPOSITORY", "keboola/components")
    monkeypatch.setattr(rel, "publish_plan", lambda base, head: ([], [], []))
    monkeypatch.setattr(rel, "audit_scores", lambda cwd, folders: {})
    args = type("Args", (), {"base": "HEAD~1", "head": "HEAD"})()
    assert rel.cmd_ci_check(args) == 1
    assert "component-demo is an old repo" in capsys.readouterr().out


# ---------------------------------------------------------------- audit config-urls


def test_audit_accepts_missing_documentation_only_with_an_exception(tmp_path):
    cfg = tmp_path / "component_config"
    cfg.mkdir()
    (cfg / "licenseUrl.md").write_text(f"{MONO}/blob/main/LICENSE")
    (tmp_path / "component.yml").write_text(ONE_APP)
    assert audit_checks.config_urls(tmp_path, {}) is False
    (tmp_path / "component.yml").write_text(ONE_APP + "portal_links_exception: CFTL-1 docs only in a private repo\n")
    assert audit_checks.config_urls(tmp_path, {}) is True
    (tmp_path / "component.yml").write_text(ONE_APP + "portal_links_exception: someday\n")
    assert audit_checks.config_urls(tmp_path, {}) is False
    (cfg / "licenseUrl.md").unlink()  # a missing license is never excepted
    (tmp_path / "component.yml").write_text(ONE_APP + "portal_links_exception: CFTL-1 docs only in a private repo\n")
    assert audit_checks.config_urls(tmp_path, {}) is False
