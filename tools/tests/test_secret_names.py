"""Tests of `tools/release secret-names`: the names of the secrets the workflows look up for a folder's tests and
builds. Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]


def release_tool(components):
    loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOLS / "release"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
    loader.exec_module(module)
    module.COMPONENTS = components
    return module


def folder(root, name, text):
    (root / name).mkdir()
    (root / name / "component.yml").write_text('version: "1.0.0"\nrelease: image\n' + text)


def test_tests_get_the_secrets_of_ci_secrets_and_secret_sources(tmp_path):
    folder(tmp_path, "ex-a", "ci:\n"
                             "  env:\n    HOST: \"example.com\"\n"
                             "  secrets:\n    DB_PASSWORD: SNOWFLAKE_DB_PASSWORD  # the name the test reads\n"
                             "    TOKEN: TOKEN\n"
                             "  secret_sources:\n    TOKEN: op://vault/item/token  # test token\n"
                             "    PRIVATE_KEY: op://vault/item/private key\n")
    assert release_tool(tmp_path).secret_names("ex-a") == ["PRIVATE_KEY", "SNOWFLAKE_DB_PASSWORD", "TOKEN"]


def test_a_folder_without_ci_gets_no_secrets(tmp_path):
    folder(tmp_path, "ex-plain", "apps:\n  - id: keboola.ex-plain\n    vendor: keboola\n")
    assert release_tool(tmp_path).secret_names("ex-plain") == []


def test_a_build_gets_the_sources_of_its_build_secrets(tmp_path):
    folder(tmp_path, "ex-b", "apps:\n  - id: keboola.ex-b\n    vendor: keboola\n    build:\n      secrets:\n"
                             "        APP_KEY: APP_KEY_SOURCE\n"
                             "build:\n  secrets:\n    AWS_SECRET_ACCESS_KEY: DRIVERS_AWS_SECRET_ACCESS_KEY\n"
                             "ci:\n  secrets:\n    TOKEN: TOKEN\n")
    tool = release_tool(tmp_path)
    assert tool.secret_names("ex-b", "keboola.ex-b") == ["APP_KEY_SOURCE", "DRIVERS_AWS_SECRET_ACCESS_KEY"]
    assert tool.secret_names("ex-b") == ["TOKEN"]


@pytest.mark.parametrize("name", ["GITHUB_TOKEN", "AI_CR_OPENAI_API_KEY", "GITOPS_KEY", "KBC_DEVELOPERPORTAL_PASSWORD",
                                  "PUBLIC_KIT_DEPLOY_KEY", "KIT", "gitops_key", "Kbc_DeveloperPortal_Password",
                                  "TOKEN]", "A B", "1TOKEN", "$(id)"])
def test_a_denied_or_malformed_name_fails(tmp_path, name):
    folder(tmp_path, "ex-c", f"ci:\n  secrets:\n    X: {name}\n")
    with pytest.raises(SystemExit):
        release_tool(tmp_path).secret_names("ex-c")


def test_more_names_than_slots_fail(tmp_path):
    tool = release_tool(tmp_path)
    names = "".join(f"    S{i}: S{i}\n" for i in range(tool.SECRET_SLOTS + 1))
    folder(tmp_path, "ex-d", "ci:\n  secrets:\n" + names)
    with pytest.raises(SystemExit):
        tool.secret_names("ex-d")
    (tmp_path / "ex-d" / "component.yml").write_text("ci:\n  secrets:\n" + names.split("\n", 1)[1])
    assert len(tool.secret_names("ex-d")) == tool.SECRET_SLOTS
