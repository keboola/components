#!/bin/sh
# Records the VCR cassettes of tests/functional with the keboola.datadirtest scaffolder.
# Usage (in the component image, from any directory): sh tests/setup/record.sh <secrets.json>
# <secrets.json>: {"parameters": {"service_account": {"#private_key": "...", "client_email": "..."}}}
# The service-account e-mail from <secrets.json> is redacted in the recordings (tests/vcr_entry.py).
# A case that already has a cassette is skipped; delete its folder in tests/functional to record it again.
set -e
SECRETS="$(realpath "$1")"
cd "$(dirname "$0")/../.."
sh tests/install-deps.sh

# The service-account e-mail is not a `#` field, so the default sanitizer would keep it: redact it explicitly.
REDACT_FILE="$(mktemp)"
trap 'rm -f "$REDACT_FILE"' EXIT
python -c 'import json, sys; print(json.load(open(sys.argv[1]))["parameters"]["service_account"]["client_email"])' \
    "$SECRETS" > "$REDACT_FILE"
export VCR_REDACT_VALUES_FILE="$REDACT_FILE"

scaffold() {
    definitions="$1"
    shift
    # Absolute output path: the component reads KBC_DATADIR, which is always absolute on the platform.
    python -m keboola.datadirtest scaffold --definitions "$definitions" --output "$PWD/tests/functional" \
        --component tests/vcr_entry.py --input-files tests/setup/input_files --db-driver none "$@"
}

# The scaffolder copies input tables but not their manifests; the component reads the columns from the manifest.
copy_manifests() {
    for csv in tests/functional/*/source/data/in/tables/*.csv; do
        [ -e "$csv" ] || continue
        cp "tests/setup/input_files/$(basename "$csv").manifest" "$csv.manifest"
    done
}

# Cases that call BigQuery: recorded with the real service account.
scaffold tests/setup/configs.json --no-record
copy_manifests
scaffold tests/setup/configs.json --secrets "$SECRETS"

# Cases that fail before any HTTP call: recorded without credentials, so the secrets merge cannot undo the
# missing or broken value they test.
scaffold tests/setup/configs_offline.json --no-record
copy_manifests
scaffold tests/setup/configs_offline.json
