"""Tests of how `tools/component verify` picks the commands of a python-uv folder (CFTL-958, CFTL-978).
Run: uvx pytest tools/tests

The compose tests run the real `docker compose config` (verify needs Docker anyway); the run test uses a fake
`docker` on PATH that answers and records its calls.
"""

import importlib.machinery
import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]

MULTI_STAGE = "FROM python:3.13-slim AS base\nWORKDIR /code/\n\nFROM base AS test\nRUN uv sync\n\nFROM base AS production\n"
SINGLE_STAGE = "FROM python:3.13-slim\nWORKDIR /code/\n"


@pytest.fixture
def component(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("component_verify", str(TOOLS / "component"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("component_verify", loader))
    loader.exec_module(module)
    monkeypatch.setattr(module, "COMPONENTS", tmp_path)
    return module


def make(root, files):
    folder = root / "comp"
    for name, text in {"uv.lock": "", "pyproject.toml": "[project]\nname = 'comp'\n", **files}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    return "comp"


def test_test_stage_runs_its_own_cmd(component, tmp_path):
    """A `test` stage lints in a RUN or its CMD: build it and run it without a command, as the old CI did."""
    name = make(tmp_path, {"Dockerfile": MULTI_STAGE, "scripts/build_n_test.sh": "set -e\nflake8\n"})
    profile, cmds = component.detect(name)
    assert profile == "python-uv"
    assert cmds["verify"] == 'img=$(docker build -q --target test .) && docker run --rm "$img"'


def test_build_script_runs_in_the_image(component, tmp_path):
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "scripts/build_n_test.sh": "set -e\nflake8\n"})
    assert component.detect(name)[1]["verify"] == (
        'img=$(docker build -q .) && docker run --rm -i "$img" sh -s < scripts/build_n_test.sh')


def test_unittest_imports_tests_as_package(component, tmp_path):
    """CFTL-978: tests/__init__.py puts src/ on sys.path; `-t .` makes unittest import it."""
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "tests/__init__.py": ""})
    assert component.detect(name)[1]["verify"] == (
        "img=$(docker build -q .) && docker run --rm \"$img\" sh -c 'uv run --frozen --no-sync python -m unittest discover -s tests -t .'")


def test_ruff_and_pytest_steps_in_image(component, tmp_path):
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "pyproject.toml": "[tool.ruff]\n[dependency-groups]\ndev = ['pytest']\n"})
    assert component.detect(name)[1]["verify"].endswith(
        "sh -c 'uv run --frozen --no-sync ruff check && uv run --frozen --no-sync python -m pytest -q'")


def test_no_dockerfile_stays_on_the_runner(component, tmp_path):
    name = make(tmp_path, {})
    assert component.detect(name)[1]["verify"] == (
        "uv sync --frozen --quiet && uv run --frozen python -m unittest discover -s tests")


def test_ci_settings_pass_names_never_values(component, tmp_path):
    yml = 'ci:\n  env:\n    DB_HOST: "db.example.com"\n  secrets:\n    DB_PASSWORD: SECRET_DB_PASSWORD\n'
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "component.yml": yml})
    cmd = component.detect(name)[1]["verify"]
    assert ' -e DB_HOST -e DB_PASSWORD "$img"' in cmd
    assert "db.example.com" not in cmd and "SECRET_DB_PASSWORD" not in cmd


def test_compose_when_tests_need_a_service(component, tmp_path):
    compose = ("services:\n  test:\n    build: .\n    depends_on:\n      - mock-server\n"
               "  mock-server:\n    image: mock\n")
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "docker-compose.yml": compose})
    assert component.detect(name)[1]["verify"] == (
        "docker compose build --quiet && docker compose run --rm test; rc=$?; "
        "docker compose down --volumes --remove-orphans >/dev/null 2>&1; exit $rc")


def test_compose_without_services_still_uses_the_image(component, tmp_path):
    compose = "services:\n  test:\n    build: .\n  db:\n    depends_on:\n      - test\n"
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "docker-compose.yml": compose})
    assert component.detect(name)[1]["verify"].startswith("img=$(docker build -q .)")


def test_links_count_as_needed_services(component, tmp_path):
    compose = "services:\n  test:\n    build: .\n    links:\n      - ftp\n  ftp:\n    image: ftp\n"
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "docker-compose.yml": compose})
    assert component.detect(name)[1]["verify"].startswith("docker compose build")


def test_unreadable_compose_goes_the_compose_way(component, tmp_path):
    """A compose file Docker cannot read goes the compose way, where `docker compose build` fails with Compose's
    own error (the exit code is checked in test_compose_keeps_the_test_result_and_stops_services)."""
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "docker-compose.yml": "services: [not, a, map\n"})
    assert component.detect(name)[1]["verify"].startswith("docker compose build")


def test_explicit_command_wins(component, tmp_path):
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "component.yml": "commands:\n  verify: make test\n"})
    assert component.detect(name)[1]["verify"] == "make test"


@pytest.mark.parametrize("fail", ["build", "run", ""])
def test_command_fails_closed(component, tmp_path, fail):
    """A failed build or a failed test run must fail verify; the run gets the built image and the script."""
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "scripts/build_n_test.sh": "echo from-script\n"})
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "docker.log"
    (bin_dir / "docker").write_text(
        "#!/bin/sh\n"
        f'echo "$*" >> {log}\n'
        f'if [ "$1" = build ]; then [ "{fail}" = build ] && exit 1; echo sha256:abc; exit 0; fi\n'
        'cat >> ' + str(log) + '\n'
        f'[ "{fail}" = run ] && exit 1; exit 0\n')
    (bin_dir / "docker").chmod(0o755)
    cmd = component.detect(name)[1]["verify"]
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    res = subprocess.run(cmd, shell=True, cwd=tmp_path / name, env=env)
    assert (res.returncode != 0) == bool(fail)
    calls = log.read_text()
    if fail != "build":
        assert "run --rm -i sha256:abc sh -s" in calls
        assert "from-script" in calls
    else:
        assert "run" not in calls.split("build", 1)[1]


@pytest.mark.parametrize("fail", ["build", "run", ""])
def test_compose_keeps_the_test_result_and_stops_services(component, tmp_path, fail):
    compose = "services:\n  test:\n    build: .\n    depends_on:\n      - db\n  db:\n    image: db\n"
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "docker-compose.yml": compose})
    cmd = component.detect(name)[1]["verify"]
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "docker.log"
    (bin_dir / "docker").write_text(
        "#!/bin/sh\n"
        f'echo "$*" >> {log}\n'
        f'[ "$2" = "{fail}" ] && exit 1; exit 0\n')
    (bin_dir / "docker").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    res = subprocess.run(cmd, shell=True, cwd=tmp_path / name, env=env)
    assert (res.returncode != 0) == bool(fail)
    assert "compose down" in log.read_text()
