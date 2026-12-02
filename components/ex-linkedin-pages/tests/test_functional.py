"""Datadir functional tests: every folder in tests/functional is one test case of the component.

A case holds `source/data` (config.json, input state) and `expected/data/out` (what the run must produce).
A case with `source/data/cassettes/` replays its recorded HTTP calls and never records; a case without runs plain.
Recording is done only by the scaffolder, see `agents/playbooks/vcr-tests.md` in the repository root.
"""
import unittest
from pathlib import Path

from keboola.datadirtest import DataDirTester
from keboola.datadirtest.vcr import VCRDataDirTester

from . import vcr_compat  # noqa: F401  (patches the old keboola.component for the replay)

TESTS_DIR = Path(__file__).parent
FUNCTIONAL_DIR = TESTS_DIR / "functional"
# Not src/component.py: vcr_entry.py holds the sanitizers and runs the component unchanged.
COMPONENT_SCRIPT = TESTS_DIR / "vcr_entry.py"


def functional_cases():
    if not FUNCTIONAL_DIR.is_dir():
        return []
    return sorted(p.name for p in FUNCTIONAL_DIR.iterdir() if p.is_dir() and not p.name.startswith("_"))


class TestFunctional(unittest.TestCase):

    def test_functional(self):
        cases = functional_cases()
        if not cases:
            self.fail(f"No test cases in {FUNCTIONAL_DIR}: record at least one, or the suite proves nothing")
        for case in cases:
            with self.subTest(case=case):
                kwargs = dict(data_dir=str(FUNCTIONAL_DIR), component_script=str(COMPONENT_SCRIPT),
                              selected_tests=[case])
                cassettes = FUNCTIONAL_DIR / case / "source" / "data" / "cassettes"
                if cassettes.is_dir():
                    # Without requests.json the tester would run the component against the real API.
                    if not (cassettes / "requests.json").is_file():
                        self.fail(f"{cassettes} has no requests.json: record the case again")
                    VCRDataDirTester(vcr_mode="replay", **kwargs).run()
                else:
                    DataDirTester(**kwargs).run()
