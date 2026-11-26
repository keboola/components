"""Records the functional test cases of tests/setup/configs.json: the scaffolder of keboola.datadirtest.

Run it from the component folder, never by hand-editing a cassette:
    docker compose run --rm dev python tests/record.py --secrets secrets.json

Why not `python -m keboola.datadirtest scaffold` directly: the tooling needs the fixes in vcr_compat.py to work
with the keboola.component version pinned here. Remove the wrapper once keboola.component is upgraded.
"""

import sys

import vcr_compat  # noqa: F401  (patches the old keboola.component for the recorder)
from keboola.datadirtest.__main__ import main

if __name__ == "__main__":
    sys.argv = ["datadirtest", "scaffold", *sys.argv[1:]]
    main()
