"""Records the functional test cases of tests/setup/configs.json: the scaffolder of keboola.datadirtest.

Run it from the component folder, never by hand-editing a cassette:
    docker compose run --rm -e VCR_REAL_IDS='{"999990001": "<id of the test organization>"}' dev \\
        python tests/record.py --secrets secrets.json --regenerate

The test cases and the cassettes hold only made-up ids (src/vcr_sanitizers.py). VCR_REAL_IDS says which real
organization the made-up one in configs.json stands for; this wrapper translates made-up ids in outgoing requests
back to the real ones, so the API gets real ids and the component never sees them.

Why not `python -m keboola.datadirtest scaffold` directly: that translation, and the fixes in vcr_compat.py that
the tooling needs with the keboola.component version pinned here.
"""

import sys
from pathlib import Path

import requests.adapters

import vcr_compat  # noqa: F401  (patches the old keboola.component for the recorder)
from keboola.datadirtest.__main__ import main

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from vcr_sanitizers import real_ids  # noqa: E402

_send = requests.adapters.HTTPAdapter.send


def _send_with_real_ids(self, request, *args, **kwargs):
    request.url = real_ids(request.url)
    return _send(self, request, *args, **kwargs)


requests.adapters.HTTPAdapter.send = _send_with_real_ids

if __name__ == "__main__":
    sys.argv = ["datadirtest", "scaffold", *sys.argv[1:]]
    main()
