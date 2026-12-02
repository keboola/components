"""Records the functional test cases of tests/setup/configs.json: the scaffolder of keboola.datadirtest.

Run it from the component folder, never by hand-editing a cassette:
    docker compose run --rm -e VCR_REAL_IDS='{"999990001": "<id of the test organization>"}' dev \\
        python tests/record.py --secrets secrets.json --regenerate

The test cases and the cassettes hold only made-up ids (tests/vcr_sanitizers.py). VCR_REAL_IDS says which real
organization the made-up one in configs.json stands for; this wrapper translates made-up ids in outgoing requests
back to the real ones, so the API gets real ids and the component never sees them.

Why not `python -m keboola.datadirtest scaffold` directly: that translation, the fixes in vcr_compat.py that the
tooling needs with the keboola.component version pinned here, and the component script: tests/vcr_entry.py, which
holds the sanitizers so that src/component.py does not.
"""

import sys
from pathlib import Path

import requests.adapters

import vcr_compat  # noqa: F401  (patches the old keboola.component for the recorder)
from keboola.datadirtest.__main__ import main

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR))
from vcr_sanitizers import fake_ids, real_ids  # noqa: E402

_send = requests.adapters.HTTPAdapter.send


def _send_with_real_ids(self, request, *args, **kwargs):
    made_up_url = request.url
    request.url = real_ids(made_up_url)
    try:
        response = _send(self, request, *args, **kwargs)
    finally:
        request.url = made_up_url
    # An HTTP error message quotes the url of the response: it must not carry a real id into the recorded logs.
    response.url = fake_ids(response.url)
    return response


requests.adapters.HTTPAdapter.send = _send_with_real_ids

if __name__ == "__main__":
    sys.argv = ["datadirtest", "scaffold", "--component", str(TESTS_DIR / "vcr_entry.py"), *sys.argv[1:]]
    main()
