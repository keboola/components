#!/bin/sh
# All tests (the steps of `make testall`), in the component image from /home.
# Through the recording proxy: `docker compose run --rm tests-vcr`. Without VCR_CONTROL_URL they run live.
set -eu

if [ -n "${VCR_CONTROL_URL:-}" ]; then
  # curl/Guzzle read the system store; httplib2 too, through HTTPLIB2_CA_CERTS (set by the compose service)
  php/vendor/bin/vcr-trust-ca
fi

python -m pytest -p no:cacheprovider tests
php/vendor/bin/phpunit -c php/phpunit.xml.dist

# An invalid date crashes the TDE library; run.sh turns the crash into exit code 1, before any upload.
rm -rf /data && cp -r testdata-seg-fault /data
rc=0
./src/run.sh || rc=$?
if [ "$rc" -ne 1 ]; then
  echo "seg-fault case: expected exit code 1, got $rc" >&2
  exit 1
fi

# The whole component: convert the test table to a TDE extract and upload it to Storage, in one cassette.
rm -rf /data && cp -r testdata /data
python tests/vcr_control.py /home/tests/cassettes/functest/run.json ./src/run.sh
