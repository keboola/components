#!/bin/sh
set -e

flake8 --config=flake8.cfg
python -m unittest discover
# the same tests on the second DuckDB version of the image (option "DuckDB Version")
/opt/duckdb-1.3/bin/python -m unittest discover