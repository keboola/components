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
RUFF_LOCKED = '[[package]]\nname = "ruff"\nversion = "0.13.3"\n'
KIT_RUFF = "docker run --rm -v \"$PWD:/lint:ro\" \"$img\" sh -c 'uv run --frozen --no-sync ruff check --no-cache /lint' && "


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


def test_build_script_folder_with_ruff_also_runs_kit_ruff(component, tmp_path):
    """The script may lint with flake8 or ruff on src/ only; the runner ran ruff on the whole folder before, so the
    kit runs ruff in the image too and verify does not check less (ex-xero-accounting-reports, ex-ceps)."""
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "scripts/build_n_test.sh": "set -e\nflake8\n",
                           "pyproject.toml": "[project]\nname = 'comp'\n[dependency-groups]\ndev = ['ruff']\n",
                           "uv.lock": RUFF_LOCKED})
    assert component.detect(name)[1]["verify"] == (
        "img=$(docker build -q .) && " + KIT_RUFF + 'docker run --rm -i "$img" sh -s < scripts/build_n_test.sh')


def test_unittest_imports_tests_as_package(component, tmp_path):
    """CFTL-978: tests/__init__.py puts src/ on sys.path; `-t .` makes unittest import it."""
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "tests/__init__.py": ""})
    assert component.detect(name)[1]["verify"] == (
        "img=$(docker build -q .) && docker run --rm \"$img\" sh -c 'uv run --frozen --no-sync python -m unittest discover -s tests -t .'")


def test_ruff_and_pytest_steps_in_image(component, tmp_path):
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "pyproject.toml": "[tool.ruff]\n[dependency-groups]\ndev = ['pytest']\n"})
    assert component.detect(name)[1]["verify"].endswith(
        "sh -c 'uv run --frozen --no-sync ruff check && uv run --frozen --no-sync python -m pytest -q'")


def test_locked_ruff_checks_the_whole_folder(component, tmp_path):
    """The image may not hold every Python file of the folder (ex-google-cm-360: component_config/ scripts); the
    runner ran ruff on the whole folder, so the kit's ruff checks the checkout, mounted read-only."""
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "uv.lock": RUFF_LOCKED,
                           "pyproject.toml": "[tool.ruff]\n[dependency-groups]\ndev = ['pytest']\n"})
    assert component.detect(name)[1]["verify"] == (
        "img=$(docker build -q .) && " + KIT_RUFF + "docker run --rm \"$img\" sh -c 'uv run --frozen --no-sync python -m pytest -q'")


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
        "docker compose -p comp-verify build --quiet && docker compose -p comp-verify run --rm test; rc=$?; "
        "docker compose -p comp-verify down --volumes --remove-orphans >/dev/null 2>&1; exit $rc")


def test_compose_without_services_still_uses_the_image(component, tmp_path):
    compose = "services:\n  test:\n    build: .\n  db:\n    depends_on:\n      - test\n"
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "docker-compose.yml": compose})
    assert component.detect(name)[1]["verify"].startswith("img=$(docker build -q .)")


def test_links_count_as_needed_services(component, tmp_path):
    compose = "services:\n  test:\n    build: .\n    links:\n      - ftp\n  ftp:\n    image: ftp\n"
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "docker-compose.yml": compose})
    assert component.detect(name)[1]["verify"].startswith("docker compose -p comp-verify build")


def test_unreadable_compose_goes_the_compose_way(component, tmp_path):
    """A compose file Docker cannot read goes the compose way, where `docker compose build` fails with Compose's
    own error (the exit code is checked in test_compose_keeps_the_test_result_and_stops_services)."""
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "docker-compose.yml": "services: [not, a, map\n"})
    assert component.detect(name)[1]["verify"].startswith("docker compose -p comp-verify build")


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
        f'[ "$4" = "{fail}" ] && exit 1; exit 0\n')
    (bin_dir / "docker").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    res = subprocess.run(cmd, shell=True, cwd=tmp_path / name, env=env)
    assert (res.returncode != 0) == bool(fail)
    assert "compose -p comp-verify down" in log.read_text()


def test_test_stage_runs_ruff_from_the_kit(component, tmp_path):
    """Deleting the lint RUN line of a test stage must not switch the lint off: the kit runs ruff itself."""
    name = make(tmp_path, {"Dockerfile": MULTI_STAGE, "pyproject.toml": "[tool.ruff]\n", "uv.lock": RUFF_LOCKED})
    assert component.detect(name)[1]["verify"] == (
        "img=$(docker build -q --target test .) && " + KIT_RUFF + "docker run --rm \"$img\"")


def test_ruff_settings_without_locked_ruff_skip_kit_ruff(component, tmp_path):
    """processor-decompress-v2: ruff settings, but only flake8 installed; the image has no ruff, so the kit's ruff
    would fail before the folder's own lint and tests run."""
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "scripts/build_n_test.sh": "set -e\nflake8\n",
                           "pyproject.toml": "[tool.ruff]\n"})
    assert component.detect(name)[1]["verify"] == (
        'img=$(docker build -q .) && docker run --rm -i "$img" sh -s < scripts/build_n_test.sh')


@pytest.mark.parametrize("output, ran", [
    ("35 passed in 1.73s", 35),
    ("==== 38 passed, 16 subtests passed in 16.67s ====", 38),
    ("==== 268 passed, 142 warnings in 10.30s ====", 268),
    ("5 skipped in 0.10s", 0),
    ("no tests ran in 0.01s", 0),
    ("....\n" + "-" * 70 + "\nRan 24 tests in 0.101s\n\nOK\n", 24),
    ("Ran 2 tests in 0.000s\n\nOK (skipped=2)\n", 0),
    ("Ran 3 tests in 0.1s\n\nOK (skipped=1, expected failures=1)\n", 1),
    ("Ran 25 tests in 0.090s\n[{\"value\": \"x\"}]\n\nOK\n", 25),  # a test printed between summary and result
    ("Ran 2 tests in 0.1s\nOKAY, printed by a test\nFAILED (failures=1)\n", 2),
    ("3 passed in 1.0s\nRan 4 tests in 0.1s\n\nOK\n", 7),
    ("Ran 0 tests in 0.000s\n\nNO TESTS RAN\n", None),
    ("Installed 5 packages in 20ms\nAll checks passed!\n", None),
    ("", None),
])
def test_tests_that_ran(component, output, ran):
    assert component.tests_that_ran(output) == ran


@pytest.mark.parametrize("printed, code, ok", [
    ("Ran 24 tests in 0.1s\\n\\nOK", 0, True),
    ("12 passed in 1.0s", 0, True),
    ("", 0, False),                                  # a test stage without CMD: python3 reads EOF, exits 0
    ("All checks passed!", 0, False),                # a script that only lints
    ("Ran 2 tests in 0.0s\\n\\nOK (skipped=2)", 0, False),  # every test skipped
    ("5 skipped in 0.1s", 0, False),
    ("Ran 24 tests in 0.1s\\n\\nFAILED (failures=1)", 1, False),
])
def test_verify_needs_a_test_that_ran(component, tmp_path, capsys, monkeypatch, printed, code, ok):
    name = make(tmp_path, {"Dockerfile": MULTI_STAGE})
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = build ]; then echo sha256:abc; exit 0; fi\n'
        f'printf "{printed}\\n"; exit {code}\n')
    (bin_dir / "docker").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    assert (component.run_verb("verify", [name]) == 0) == ok
    if not ok and code == 0:
        assert "no test ran" in capsys.readouterr().out


def test_compose_project_name_ignores_a_trailing_slash(component, tmp_path):
    compose = "services:\n  test:\n    build: .\n    depends_on:\n      - db\n  db:\n    image: db\n"
    make(tmp_path, {"Dockerfile": SINGLE_STAGE, "docker-compose.yml": compose})
    assert component.detect("comp/")[1]["verify"].startswith("docker compose -p comp-verify build")


def test_component_config_is_mounted_read_only(component, tmp_path):
    """Tests that check the configuration form against the code read component_config/, which the image does not hold:
    without the mount they skip and verify runs fewer tests than on the runner."""
    name = make(tmp_path, {"Dockerfile": SINGLE_STAGE, "scripts/build_n_test.sh": "set -e\npytest\n",
                           "component_config/configSchema.json": "{}"})
    assert component.detect(name)[1]["verify"] == (
        "img=$(docker build -q .) && wd=$(docker image inspect -f '{{.Config.WorkingDir}}' \"$img\") && "
        'docker run --rm -i -v "$PWD/component_config:${wd%/}/component_config:ro" "$img" sh -s < scripts/build_n_test.sh')


def test_component_config_mount_in_test_stage(component, tmp_path):
    name = make(tmp_path, {"Dockerfile": MULTI_STAGE, "component_config/configSchema.json": "{}"})
    assert component.detect(name)[1]["verify"] == (
        "img=$(docker build -q --target test .) && wd=$(docker image inspect -f '{{.Config.WorkingDir}}' \"$img\") && "
        'docker run --rm -v "$PWD/component_config:${wd%/}/component_config:ro" "$img"')


def test_readme_is_mounted_read_only(component, tmp_path):
    """A test may check the README against the form (wr-onedrive-v2); the image does not hold README.md."""
    name = make(tmp_path, {"Dockerfile": MULTI_STAGE, "component_config/configSchema.json": "{}", "README.md": "x"})
    assert component.detect(name)[1]["verify"] == (
        "img=$(docker build -q --target test .) && wd=$(docker image inspect -f '{{.Config.WorkingDir}}' \"$img\") && "
        'docker run --rm -v "$PWD/component_config:${wd%/}/component_config:ro" -v "$PWD/README.md:${wd%/}/README.md:ro" '
        '"$img"')
