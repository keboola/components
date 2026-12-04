#!/bin/sh
set -e

ruff check --no-cache .
python -m unittest discover
