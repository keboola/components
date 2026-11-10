#!/bin/sh
# Offline tests: lint, then replay the recorded VCR cassettes in tests/functional. Needs no credentials.
# The live tests that call BigQuery are in tests.sh.
set -e
cd "$(dirname "$0")"

sh tests/install-deps.sh
flake8 ./ --exclude=venv --statistics --max-line-length 120
python -m pytest tests test/test_schema_mapper.py test/test_writer_descriptions.py -p no:cacheprovider -q
