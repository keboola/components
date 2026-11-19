"""Records the functional test cases of tests/setup/configs.json: the scaffolder of keboola.datadirtest.

Run it from the component folder, never by hand-editing a cassette:
    docker compose run --rm dev python tests/record.py --secrets secrets.json

Why not `python -m keboola.datadirtest scaffold` directly: the scaffolder switches off a replay hook that
keboola.component has only since a later version than the one pinned here. Without the hook it stops with an
error, so this wrapper adds an empty one. Remove the wrapper once keboola.component is upgraded.
"""
import sys

from keboola.component.base import ComponentBase
from keboola.datadirtest.__main__ import main

if not hasattr(ComponentBase, "_should_vcr_replay"):
    ComponentBase._should_vcr_replay = lambda self: False

if __name__ == "__main__":
    sys.argv = ["datadirtest", "scaffold", *sys.argv[1:]]
    main()
