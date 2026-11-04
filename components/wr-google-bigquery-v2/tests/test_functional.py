"""Datadir functional tests: every folder in tests/functional is one test case of the component.

A case holds `source/data` (config.json, input tables) and `expected/data/out` (what the run must produce).
A case with `source/data/cassettes/` replays its recorded HTTP calls and never records; a case without runs plain.
Recording is done only by the scaffolder: `tests/setup/record.sh`, see `agents/playbooks/vcr-tests.md`.

Differences from the template runner, both test-only:
- The component script is `tests/vcr_entry.py` (it declares the sanitizers and runs `main.py`).
- google-auth parses the service-account key before it sends a request, so a dummy string cannot replay. Cases
  whose key is `DUMMY_PRIVATE_KEY` get a throwaway RSA key generated here; nothing real is committed.
"""

import json
import time
from functools import cache
from pathlib import Path

import pytest
import rsa
from keboola.datadirtest import DataDirTester
from keboola.datadirtest.vcr import VCRDataDirTester
from keboola.datadirtest.vcr.tester import VCRTestDataDir

TESTS_DIR = Path(__file__).parent
FUNCTIONAL_DIR = TESTS_DIR / "functional"
COMPONENT_SCRIPT = TESTS_DIR / "vcr_entry.py"
DUMMY_PRIVATE_KEY = "DUMMY_PRIVATE_KEY"

CASES = sorted(p.name for p in FUNCTIONAL_DIR.iterdir() if p.is_dir() and not p.name.startswith("_"))
if not CASES:
    raise RuntimeError(f"No test cases in {FUNCTIONAL_DIR}: add at least one folder, or the suite proves nothing")


@cache
def _throwaway_private_key() -> str:
    _, private_key = rsa.newkeys(1024)
    return private_key.save_pkcs1().decode()


class ServiceAccountTestDataDir(VCRTestDataDir):
    def setUp(self):
        super().setUp()
        config_path = Path(self.source_config_path)
        config = json.loads(config_path.read_text())
        service_account = config.get("parameters", {}).get("service_account") or {}
        if service_account.get("#private_key") == DUMMY_PRIVATE_KEY:
            service_account["#private_key"] = _throwaway_private_key()
            config_path.write_text(json.dumps(config))


@pytest.mark.parametrize("case", CASES)
def test_functional(case, monkeypatch):
    data_dir = str(FUNCTIONAL_DIR)
    script = str(COMPONENT_SCRIPT)
    if (FUNCTIONAL_DIR / case / "source" / "data" / "cassettes").is_dir():
        # The writer polls load jobs every 5 s; the replayed answers need no waiting.
        monkeypatch.setattr(time, "sleep", lambda _seconds: None)
        VCRDataDirTester(
            data_dir=data_dir,
            component_script=script,
            selected_tests=[case],
            vcr_mode="replay",
            test_data_dir_class=ServiceAccountTestDataDir,
        ).run()
    else:
        DataDirTester(data_dir=data_dir, component_script=script, selected_tests=[case]).run()
