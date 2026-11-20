"""Tests of the release warning for folders whose CI secrets have no source in 1Password yet (tools/release,
`untidy_credentials`). Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]


def release_tool(components):
    loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOLS / "release"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
    loader.exec_module(module)
    module.COMPONENTS = components
    return module


def folder(root, name, ci=""):
    (root / name).mkdir()
    (root / name / "component.yml").write_text(f'version: "1.0.0"\n{ci}')


def test_warns_only_for_a_released_folder_with_an_environment_and_no_sources(tmp_path):
    folder(tmp_path, "ex-plain")
    folder(tmp_path, "ex-untidy", 'ci:\n  env:\n    HOST: "example.com"\n')
    folder(tmp_path, "ex-tidy", "ci:\n  secret_sources:\n    TOKEN: op://vault/item/field\n")
    folder(tmp_path, "ex-not-released", "")
    tool = release_tool(tmp_path)
    environments = '["ci-ex-untidy", "ci-ex-tidy", "ci-ex-not-released", "release-keboola"]'
    warnings = tool.untidy_credentials({"ex-plain", "ex-untidy", "ex-tidy"}, environments)
    assert len(warnings) == 1 and warnings[0].startswith("ex-untidy: ") and "move-ci-secrets" in warnings[0]


def test_an_empty_block_has_not_started_either(tmp_path):
    folder(tmp_path, "ex-empty", "ci:\n  secret_sources:\n  env:\n    HOST: x\n")
    folder(tmp_path, "ex-commented", "ci:\n  secret_sources:\n    # TOKEN: later\n")
    folder(tmp_path, "ex-one", "ci:\n  secret_sources:\n    # the token\n    TOKEN: op://vault/item/field\n")
    tool = release_tool(tmp_path)
    environments = '["ci-ex-empty", "ci-ex-commented", "ci-ex-one"]'
    warnings = tool.untidy_credentials({"ex-empty", "ex-commented", "ex-one"}, environments)
    assert [w.split(":")[0] for w in warnings] == ["ex-commented", "ex-empty"]
    assert all("has not started" in w for w in warnings)


def test_says_nothing_when_the_environments_are_unknown(tmp_path):
    folder(tmp_path, "ex-untidy")
    tool = release_tool(tmp_path)
    assert tool.untidy_credentials({"ex-untidy"}, "") == []
    assert tool.untidy_credentials({"ex-untidy"}, "not json") == []
