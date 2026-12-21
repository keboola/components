"""Tests of the `tests:` line of `tools/component info` (tools/test_access.py).
Run: uvx pytest tools/tests

No test calls the real `gh`: a fake runner answers. Names are synthetic.
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import secret_sources  # noqa: E402
import test_access as ta  # noqa: E402

REF = f"op://{secret_sources.VAULT_ID}/item5678/password"


def answer(returncode=0, stdout=b"", stderr=b""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


FOUND = answer()


def gh(repo="acme/private-widgets", environment=FOUND, secrets=b"DB_PASSWORD 2026-11-01\nAPI_KEY 2026-11-02\n"):
    calls = []

    def runner(cmd, cwd, stdin=None):
        calls.append(cmd)
        if cmd[:3] == ["gh", "repo", "view"]:
            return answer(stdout=json.dumps({"nameWithOwner": repo}).encode()) if repo else answer(1, stderr=b"offline")
        if cmd[:2] == ["gh", "api"] and cmd[2].endswith("/secrets"):
            return answer(stdout=secrets)
        return environment

    runner.calls = calls
    return runner


def folder(tmp_path, cassettes=()):
    path = tmp_path / "ex-thing"
    for case in cassettes:
        (path / "tests" / case / "cassettes").mkdir(parents=True)
        (path / "tests" / case / "cassettes" / "requests.json").write_text("{}")
    path.mkdir(exist_ok=True)
    return path


def line(tmp_path, runner, sources=None, cassettes=()):
    sources = {"DB_PASSWORD": REF} if sources is None else sources
    return ta.describe("ex-thing", ta.access_facts(tmp_path, "ex-thing", folder(tmp_path, cassettes), sources, runner))


def test_environment_with_secrets_and_their_sources(tmp_path):
    runner = gh()
    assert line(tmp_path, runner) == ("tests: ci-ex-thing has 2 secret(s), 1 with a source in 1Password; "
                                      "VCR cassettes in 0 test case(s) or folder(s)")
    assert ["gh", "api", "repos/acme/private-widgets/environments/ci-ex-thing", "--silent"] in runner.calls  # the
    # repository of the checkout, so it works in the private repository too


def test_no_environment_and_cassettes(tmp_path):
    runner = gh(environment=answer(1, stderr=b"gh: Not Found (HTTP 404)"))
    cases = ("functional/01_run/source/data", "functional/02_fail/source/data", "unit")
    assert line(tmp_path, runner, cassettes=cases) == "tests: no ci-ex-thing; VCR cassettes in 3 test case(s) or folder(s)"


def test_github_unavailable_is_unknown_never_missing(tmp_path):
    assert "ci-ex-thing unknown" in line(tmp_path, gh(repo=None))
    assert "ci-ex-thing unknown" in line(tmp_path, gh(environment=answer(1, stderr=b"HTTP 403: Forbidden")))


def test_a_malformed_source_is_not_counted(tmp_path):
    assert "0 with a source" in line(tmp_path, gh(), sources={"DB_PASSWORD": "op://another-vault/i/password"})


def test_secrets_that_cannot_be_listed(tmp_path):
    def runner(cmd, cwd, stdin=None):
        if cmd[:3] == ["gh", "repo", "view"]:
            return answer(stdout=b'{"nameWithOwner": "acme/widgets"}')
        if cmd[2].endswith("/secrets"):
            return answer(1, stderr=b"HTTP 403: Resource not accessible")
        return answer()

    assert "ci-ex-thing exists (cannot list its secrets)" in line(tmp_path, runner)


def test_a_404_after_a_warning_line_is_still_none(tmp_path):
    assert "no ci-ex-thing" in line(tmp_path, gh(environment=answer(1, stderr=b"warning: old gh\nHTTP 404: Not Found")))


def test_gh_not_installed_keeps_info_working(tmp_path):
    def runner(cmd, cwd, stdin=None):
        raise FileNotFoundError("gh")

    assert "ci-ex-thing unknown (gh)" in line(tmp_path, runner)
