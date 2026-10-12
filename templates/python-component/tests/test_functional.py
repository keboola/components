"""Datadir functional tests: every folder in tests/functional is one run of the component.

A case holds `source/data` (config.json, input tables) and `expected/data/out` (what the run must produce).
For an HTTP API, record the calls with VCR instead of mocking them (`keboola.datadirtest.vcr`).
"""

from pathlib import Path

from keboola.datadirtest import DataDirTester

TESTS_DIR = Path(__file__).parent


def test_functional():
    DataDirTester(
        data_dir=str(TESTS_DIR / "functional"),
        component_script=str(TESTS_DIR.parent / "src" / "component.py"),
    ).run()
