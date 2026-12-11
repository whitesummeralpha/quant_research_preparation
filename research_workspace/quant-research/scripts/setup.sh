#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/raw data/processed runs
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
