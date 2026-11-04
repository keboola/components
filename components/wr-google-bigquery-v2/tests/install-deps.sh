#!/bin/sh
# Installs requirements-test.txt into the component image for a test run. Every package the image already has
# stays at its version (constraints from pip freeze), so the tests run the same code as production.
set -e
cd "$(dirname "$0")/.."
pip freeze | grep -iv '^keboola' > /tmp/image-constraints.txt
pip install --quiet --no-cache-dir --disable-pip-version-check --root-user-action=ignore --constraint /tmp/image-constraints.txt \
    -r requirements-test.txt
