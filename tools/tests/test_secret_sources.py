"""Tests of `tools/component secret-sources` (tools/secret_sources.py) and of the `ci.secret_sources` key.
Run: uvx pytest tools/tests

No test calls the real `op` or `gh`: a fake runner answers. Values are synthetic.
"""

import importlib.machinery
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import secret_sources as ss  # noqa: E402

REF = f"op://{ss.VAULT_ID}/item5678/password"
VALUE = b"line one\nline two\n  indented\n"


def answer(returncode=0, stdout=b"", stderr=b""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


class Runner:
    """Stands in for `op` and `gh`; records every call with what it got on stdin."""

    def __init__(self, read=None, write=None, environment=0):
        self.read = read or answer(stdout=VALUE)
        self.write = write or answer()
        self.environment = environment
        self.calls = []

    def __call__(self, cmd, cwd, stdin=None):
        self.calls.append((cmd, stdin))
        if cmd[:3] == ["gh", "repo", "view"]:
            return answer(stdout=json.dumps({"nameWithOwner": "acme/widgets"}).encode())
        if cmd[:2] == ["gh", "api"]:
            return answer(returncode=self.environment, stderr=b"HTTP 404: Not Found")
        if cmd[:2] == ["op", "read"]:
            return self.read
        return self.write

    def writes(self):
        return [(cmd, stdin) for cmd, stdin in self.calls if cmd[:3] == ["gh", "secret", "set"]]


def run(runner, sources=None, names=()):
    lines = []
    sources = {"DB_PASSWORD": REF} if sources is None else sources
    code = ss.set_secrets(Path("."), "ex-thing", sources, list(names), runner=runner, out=lines.append)
    return code, "\n".join(lines)


def test_value_goes_byte_exact_into_the_folders_environment():
    runner = Runner()
    code, output = run(runner)
    assert code == 0
    assert runner.writes() == [
        (["gh", "secret", "set", "--env", "ci-ex-thing", "--repo", "acme/widgets", "--", "DB_PASSWORD"], VALUE)
    ]
    assert "DB_PASSWORD set in ci-ex-thing of acme/widgets" in output


def test_value_never_appears_in_the_output():
    for runner in (Runner(), Runner(write=answer(1, stderr=b"HTTP 403"))):
        _, output = run(runner)
        assert "line one" not in output and "indented" not in output


def test_failed_read_writes_nothing():
    runner = Runner(read=answer(1, stdout=b"partial", stderr=b"[ERROR] item not found\nmore"))
    code, output = run(runner)
    assert code == 1 and runner.writes() == []
    assert "item not found" in output and "partial" not in output


def test_empty_value_writes_nothing():
    runner = Runner(read=answer(stdout=b"\n"))
    code, output = run(runner)
    assert code == 1 and runner.writes() == []
    assert "empty" in output


def test_failed_write_fails_the_run():
    code, output = run(Runner(write=answer(1, stderr=b"HTTP 403: forbidden")))
    assert code == 1 and "HTTP 403" in output


def test_missing_environment_writes_nothing():
    runner = Runner(environment=1)
    code, output = run(runner)
    assert code == 1 and runner.writes() == []
    assert "environment ci-ex-thing of acme/widgets: HTTP 404" in output


def test_only_named_secrets_are_set_and_unknown_names_fail():
    sources = {"A": REF, "B": f"op://{ss.VAULT_ID}/item5678/section/field two"}
    runner = Runner()
    assert run(runner, sources, ["B"])[0] == 0
    assert [cmd[-1] for cmd, _ in runner.writes()] == ["B"]
    runner = Runner()
    code, output = run(runner, sources, ["C"])
    assert code == 1 and runner.calls == [] and "C" in output


def test_no_sources_or_a_malformed_reference_calls_nothing():
    other_vault = {"DB_PASSWORD": "op://othervault/item5678/password"}
    for sources in ({}, {"DB_PASSWORD": "vault/item/field"}, {"DB_PASSWORD": "op://vault/item"}, {"--body": REF}, other_vault):
        runner = Runner()
        assert run(runner, sources)[0] == 1 and runner.calls == []


def test_component_yml_secret_sources_are_read(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("component_tool", str(TOOLS / "component"))
    component = importlib.util.module_from_spec(importlib.util.spec_from_loader("component_tool", loader))
    loader.exec_module(component)
    folder = tmp_path / "ex-thing"
    folder.mkdir()
    (folder / "component.yml").write_text(
        'version: "1.0.0"\n'
        "ci:\n"
        "  secrets:\n"
        "    PASSWORD: DB_PASSWORD\n"
        "  secret_sources:\n"
        f"    DB_PASSWORD: {REF}   # test login\n"
        f'    DB_KEY: "op://{ss.VAULT_ID}/item5678/private key"\n'
    )
    monkeypatch.setattr(component, "COMPONENTS", tmp_path)
    ci = component.read_ci_settings("ex-thing")
    assert ci["secret_sources"] == {"DB_PASSWORD": REF, "DB_KEY": f"op://{ss.VAULT_ID}/item5678/private key"}
    assert ci["secrets"] == {"PASSWORD": "DB_PASSWORD"}
