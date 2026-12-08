"""Tests of how `tools/component` reads quoted values of component.yml (CFTL-1016).
Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]

SH_C = "docker compose run --rm dev sh -c 'composer install && composer ci'"


@pytest.fixture
def component(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("component_yml_quotes", str(TOOLS / "component"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("component_yml_quotes", loader))
    loader.exec_module(module)
    monkeypatch.setattr(module, "COMPONENTS", tmp_path)
    return module


def read(component, root, yml):
    (root / "comp").mkdir()
    (root / "comp" / "component.yml").write_text(yml)
    return component.read_component_yml("comp")


@pytest.mark.parametrize(
    "written, expected",
    [
        (SH_C, SH_C),
        (f'"{SH_C}"', SH_C),
        ("'docker compose run --rm dev composer ci'", "docker compose run --rm dev composer ci"),
        ('sh -c "composer ci"', 'sh -c "composer ci"'),
        ("\"docker run --rm img sh -c 'composer ci'\"", "docker run --rm img sh -c 'composer ci'"),
        ("composer ci", "composer ci"),
        ('"docker compose build --quiet app"   # a note for the reader', "docker compose build --quiet app"),
        ('""', ""),
        (
            "'docker compose run --rm test pytest -k ''smoke'' tests'",
            "docker compose run --rm test pytest -k 'smoke' tests",
        ),
        ('"docker compose run --rm test sh -c \\"composer ci\\""', 'docker compose run --rm test sh -c "composer ci"'),
        ('"grep -c \\"a\\\\\\\\b\\" file"', 'grep -c "a\\\\b" file'),
        ("\"echo 'a''b' \\$HOME\"", "echo 'a''b' \\$HOME"),
        ("''", ""),
    ],
)
def test_verify_command_keeps_its_own_quotes(component, tmp_path, written, expected):
    data = read(component, tmp_path, f"type: php\ncommands:\n  verify: {written}\n")

    assert data["commands"]["verify"] == expected


@pytest.mark.parametrize(
    "written",
    ['"$COMPOSE" run --rm tests sh -c "composer ci"', "'a' && echo 'b'", '"', "'", "'''", '"unclosed', '"a\\"'],
)
def test_quotes_that_are_not_one_outer_pair_stay(component, tmp_path, written):
    data = read(component, tmp_path, f"type: php\ncommands:\n  verify: {written}\n")

    assert data["commands"]["verify"] == written


def test_top_level_value_loses_only_the_outer_pair(component, tmp_path):
    data = read(component, tmp_path, 'type: "php"\nname: say "hi"\ncommands:\n  verify: composer ci\n')

    assert data["type"] == "php"
    assert data["name"] == 'say "hi"'
