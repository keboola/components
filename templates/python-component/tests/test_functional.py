"""Datadir functional tests: every folder in tests/functional is one test case of the component.

A case holds `source/data` (config.json, input tables) and `expected/data/out` (what the run must produce).
A case with `source/data/cassettes/` replays its recorded HTTP calls and never records; a case without runs plain.
Recording is done only by the scaffolder, see `agents/playbooks/vcr-tests.md`.
"""

from pathlib import Path

import pytest
from keboola.datadirtest import DataDirTester
from keboola.datadirtest.vcr import VCRDataDirTester

TESTS_DIR = Path(__file__).parent
FUNCTIONAL_DIR = TESTS_DIR / "functional"
COMPONENT_SCRIPT = TESTS_DIR.parent / "src" / "component.py"

CASES = sorted(p.name for p in FUNCTIONAL_DIR.iterdir() if p.is_dir() and not p.name.startswith("_"))
if not CASES:
    raise RuntimeError(f"No test cases in {FUNCTIONAL_DIR}: add at least one folder, or the suite proves nothing")


@pytest.mark.parametrize("case", CASES)
def test_functional(case):
    data_dir = str(FUNCTIONAL_DIR)
    script = str(COMPONENT_SCRIPT)
    if (FUNCTIONAL_DIR / case / "source" / "data" / "cassettes").is_dir():
        VCRDataDirTester(data_dir=data_dir, component_script=script, selected_tests=[case], vcr_mode="replay").run()
    else:
        DataDirTester(data_dir=data_dir, component_script=script, selected_tests=[case]).run()
