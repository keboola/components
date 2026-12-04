"""Tests of the start check of a built image (tools/release, `start_problem`): a missing library stops a release, a
missing configuration does not. Run: uvx pytest tools/tests
"""

import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOLS / "release"))
release = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
loader.exec_module(release)


@pytest.mark.parametrize("output", [
    "Traceback (most recent call last):\n  import pytz\nModuleNotFoundError: No module named 'pytz'",
    "PHP Fatal error:  Uncaught Error: Class \"Keboola\\Component\\Logger\" not found in /code/src/run.php:9",
    "python: error while loading shared libraries: libodbc.so.2: cannot open shared object file",
    "Error: Could not find or load main class com.keboola.Main",
    'exec: "php": unable to start container process: executable file not found in $PATH',
])
def test_a_missing_part_of_the_image_is_a_problem(output):
    assert release.start_problem(1, output)


@pytest.mark.parametrize("code, output", [
    (1, "Missing mandatory configuration fields: [#token]"),
    (2, "KeyError: 'image_parameters'"),
    (1, "The child config \"db\" under \"root.parameters\" must be configured."),
    (0, ""),
])
def test_a_missing_configuration_is_not(code, output):
    assert release.start_problem(code, output) is None


@pytest.mark.parametrize("code, output", [
    (127, "sh: 1: pyhton: not found"),
    (2, "sh: 0: cannot open code/script.sh: No such file"),
    (139, ""),
])
def test_a_command_that_cannot_run_is_a_problem(code, output):
    assert release.start_problem(code, output)


def test_only_words_skip_the_check():
    assert all(release.NO_REASON.fullmatch(v) for v in ("", "false", "True", "# later"))
    assert not release.NO_REASON.fullmatch("needs a license server")
