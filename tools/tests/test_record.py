"""Tests of `tools/component record`. Run: uvx pytest tools/tests"""

from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

import pytest

PATH = str(Path(__file__).resolve().parents[1] / "component")
spec = spec_from_loader("component_tool", SourceFileLoader("component_tool", PATH))
tool = module_from_spec(spec)
spec.loader.exec_module(tool)


def test_args_run_as_host_user_with_tests_mounted(tmp_path):
    cmd = tool.record_docker_args(tmp_path, "img", 1000, 1001, ["--regenerate"])
    assert cmd[cmd.index("--user") + 1] == "1000:1001"
    assert "HOME=/tmp" in cmd
    assert f"{tmp_path / 'tests'}:/code/tests" in cmd
    assert not any("secrets.json" in a for a in cmd)
    assert cmd[-1] == "--regenerate"


def test_secrets_mounted_read_only_only_when_present(tmp_path):
    (tmp_path / "secrets.json").write_text("{}")
    cmd = tool.record_docker_args(tmp_path, "img", 1, 2, [])
    assert f"{tmp_path / 'secrets.json'}:/code/secrets.json:ro" in cmd


def test_scaffolder_args_pass_through_after_the_image(tmp_path):
    cmd = tool.record_docker_args(tmp_path, "img", 1, 2, ["--secrets", "secrets.json", "--regenerate"])
    assert cmd[cmd.index("img") + 1:] == [
        "python", "-m", "keboola.datadirtest", "scaffold", "--secrets", "secrets.json", "--regenerate"]


def test_refuses_without_test_stage(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "components" / "ex-x"
    folder.mkdir(parents=True)
    (folder / "Dockerfile").write_text("FROM python:3.14-slim AS base\nFROM base AS production\n")
    monkeypatch.setattr(tool, "COMPONENTS", tmp_path / "components")
    assert tool.record("ex-x", []) == 2
    assert "no `AS test` stage" in capsys.readouterr().err


@pytest.mark.parametrize(
    "args, outside",
    [
        ([], None),
        (["--output", "tests/functional"], None),
        (["--output=tests/other"], None),
        (["--output-dir", "/code/tests/x"], None),
        (["--output-subdir", "x"], None),
        (["--output", "/tmp/recordings"], "/tmp/recordings"),
        (["--output-dir=out"], "out"),
        (["--output-d", "../tests"], "../tests"),
        (["--regenerate", "--output", "tests/../x"], "tests/../x"),
    ],
)
def test_output_must_stay_in_tests(args, outside):
    assert tool.record_output_outside_tests(args) == outside
