#!/bin/sh
# Lint, types, tests. Any failure stops the run.
set -e

ruff check
ruff format --check
ty check
python -m pytest tests/ --tb=short -q
