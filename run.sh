#!/bin/sh
set -e
cd "$(dirname "$0")"
python3 -m pytest -q tests
python3 src/fetch.py 400   # resumable, cached in data/raw (gitignored)
python3 src/run.py
