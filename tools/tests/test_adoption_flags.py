"""The adoption flags (`monorepo_migration:` map in component.yml, docs/migration.md#adoption-flags) do not change
what the tools read from a component.yml, and the tools still read a folder without them.
Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]

PLAIN = ('version: "1.2.0"\nrelease: image\napps:\n  - id: keboola.ex-demo\n    vendor: keboola\n'
         "    publish: true\ncommands:\n  verify: make test\nci:\n  env:\n    MODE: test\n")
FLAGS = "monorepo_migration:\n  files: decided\n  old_prs: open\n  tests: decided\n"
PLACES = {
    "after version": PLAIN.replace("release: image\n", FLAGS + "release: image\n"),
    "at the end": PLAIN + FLAGS,
    "before apps": PLAIN.replace("apps:\n", FLAGS + "apps:\n"),
    "right after commands": PLAIN.replace("ci:\n", FLAGS + "ci:\n"),
}


def load(name, file):
    loader = importlib.machinery.SourceFileLoader(name, str(TOOLS / file))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def release():
    return load("release_adoption", "release")


@pytest.fixture
def component(tmp_path, monkeypatch):
    module = load("component_adoption", "component")
    monkeypatch.setattr(module, "COMPONENTS", tmp_path)
    (tmp_path / "comp").mkdir()
    return module


@pytest.mark.parametrize("text", PLACES.values(), ids=PLACES.keys())
def test_release_reads_the_same_with_flags(release, text):
    assert release.parse_component_yml(text) == release.parse_component_yml(PLAIN)
    tree, plain = release.yml_tree(text), release.yml_tree(PLAIN)
    assert tree.pop("monorepo_migration") == {"files": "decided", "old_prs": "open", "tests": "decided"}
    assert tree == plain


@pytest.mark.parametrize("text", PLACES.values(), ids=PLACES.keys())
def test_component_reads_the_same_with_flags(component, tmp_path, text):
    (tmp_path / "comp" / "component.yml").write_text(PLAIN)
    plain = component.read_component_yml("comp")
    (tmp_path / "comp" / "component.yml").write_text(text)
    assert component.read_component_yml("comp") == plain
    assert component.read_component_yml_text(text) == component.read_component_yml_text(PLAIN)
    assert plain["version"] == "1.2.0"
    assert plain["commands"] == {"verify": "make test"}


def test_the_earlier_single_line_reads_the_same(release, component, tmp_path):
    text = PLAIN.replace("release: image\n", "monorepo_migration: checked\nrelease: image\n")
    assert release.parse_component_yml(text) == release.parse_component_yml(PLAIN)
    assert release.yml_tree(text) == {**release.yml_tree(PLAIN), "monorepo_migration": "checked"}
    (tmp_path / "comp" / "component.yml").write_text(text)
    assert component.read_component_yml("comp")["commands"] == {"verify": "make test"}
