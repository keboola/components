"""Datadir functional tests: every folder in tests/functional is one test case of the component.

A case holds `source/data` (config.json, input tables) and `expected/data/out` (what the run must produce).
A case with `source/data/cassettes/` replays its recorded HTTP calls and never records; a case without runs plain.
Recording is done only by the scaffolder, see `agents/playbooks/vcr-tests.md`.

Input state: the scaffolder records every case with an empty `in/state.json` and the runner resets it to `{}`.
A case that needs an existing state keeps it in `tests/setup/input_states/<case>.json`; the runner uses it at
replay. Such a state must not change the HTTP requests (the recording was made without it).
"""

import json
from pathlib import Path

import pytest
from keboola.datadirtest import DataDirTester
from keboola.datadirtest.vcr import VCRDataDirTester
from keboola.datadirtest.vcr.tester import VCRTestDataDir

TESTS_DIR = Path(__file__).parent
FUNCTIONAL_DIR = TESTS_DIR / "functional"
INPUT_STATES_DIR = TESTS_DIR / "setup" / "input_states"
COMPONENT_SCRIPT = TESTS_DIR.parent / "src" / "component.py"

# No folder yet (before the first recording): nothing to run. A folder without cases proves nothing.
CASES = (
    sorted(
        p.name
        for p in FUNCTIONAL_DIR.iterdir()
        if p.is_dir() and not p.name.startswith("_")
    )
    if FUNCTIONAL_DIR.is_dir()
    else []
)
if FUNCTIONAL_DIR.is_dir() and not CASES:
    raise RuntimeError(
        f"No test cases in {FUNCTIONAL_DIR}: add at least one folder, or the suite proves nothing"
    )


class InputStateCase(VCRTestDataDir):
    """Replay with the case's input state from tests/setup/input_states/<case>.json, if it has one."""

    states_used = set()

    def _override_input_state(self, input_state):
        fixture = INPUT_STATES_DIR / f"{self.id()}.json"
        if input_state is None and fixture.is_file():
            input_state = json.loads(fixture.read_text())
            self.states_used.add(self.id())
        super()._override_input_state(input_state)


@pytest.mark.parametrize("case", CASES)
def test_functional(case):
    data_dir = str(FUNCTIONAL_DIR)
    script = str(COMPONENT_SCRIPT)
    if (FUNCTIONAL_DIR / case / "source" / "data" / "cassettes").is_dir():
        VCRDataDirTester(
            data_dir=data_dir,
            component_script=script,
            selected_tests=[case],
            vcr_mode="replay",
            test_data_dir_class=InputStateCase,
        ).run()
        # The output equals a run without state, so a state that is silently not used would pass.
        if (INPUT_STATES_DIR / f"{case}.json").is_file():
            assert case in InputStateCase.states_used
    else:
        DataDirTester(
            data_dir=data_dir, component_script=script, selected_tests=[case]
        ).run()
