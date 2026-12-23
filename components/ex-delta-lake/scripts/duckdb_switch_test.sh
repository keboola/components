#!/bin/sh
# Runs the component in the image with the option "DuckDB Version" and checks which DuckDB answered.
# A sync action is used: it must print one JSON object and nothing else, also after the restart on 1.3.
# Usage: scripts/duckdb_switch_test.sh <component-image>
set -e

IMAGE="$1"
WORKDIR=$(mktemp -d)
trap 'rm -rf "$WORKDIR"' EXIT

run_preview() {
    # $1: the "duckdb_version" entry of the parameters, or empty for a configuration without the option
    printf '%s\n' "{\"action\": \"query_preview\", \"parameters\": {$1 \"access_method\": \"direct_storage\"," \
        "\"provider\": \"abs\", \"abs_account_name\": \"a\", \"#abs_sas_token\": \"s\", \"source\": {}," \
        "\"destination\": {}, \"data_selection\": {\"mode\": \"custom_query\", \"query\": \"SELECT version() AS v\"}}}" \
        > "$WORKDIR/config.json"
    chmod 644 "$WORKDIR/config.json"
    docker run --rm --network none -v "$WORKDIR:/tmp/data:ro" -e KBC_DATADIR=/tmp/data "$IMAGE"
}

expect() {
    # $1: description, $2: expected DuckDB version, $3: output of the component
    printf '%s' "$3" | docker run --rm -i --network none "$IMAGE" python -c \
        "import json, sys; out = sys.stdin.read(); json.loads(out); sys.exit(0 if 'v$2' in out else 1)" || {
        echo "FAILED: $1: expected one JSON object with DuckDB v$2, got: $3" >&2
        exit 1
    }
    echo "ok: $1 runs DuckDB $2"
}

expect "a configuration without the option" 1.2.0 "$(run_preview '')"
expect "DuckDB Version 1.2" 1.2.0 "$(run_preview '"duckdb_version": "1.2",')"
expect "DuckDB Version 1.3" 1.3.2 "$(run_preview '"duckdb_version": "1.3",')"
