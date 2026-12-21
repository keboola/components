"""Test-only entry point for the functional tests with recorded HTTP calls.

The sanitizers must not load in a normal run of the component, so they live in tests/ and not in src/component.py.
The scaffolder (tests/record.py) and the test runner (tests/test_functional.py) both use this file as the component
script: they read VCR_SANITIZERS from it, then run it as __main__, which runs src/component.py unchanged.
"""

import runpy
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
COMPONENT_SCRIPT = TESTS_DIR.parent / "src" / "component.py"

for path in (str(COMPONENT_SCRIPT.parent), str(TESTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from vcr_sanitizers import VCR_SANITIZERS  # noqa: E402, F401  (read by keboola.datadirtest)

if __name__ == "__main__":
    runpy.run_path(str(COMPONENT_SCRIPT), run_name="__main__")
