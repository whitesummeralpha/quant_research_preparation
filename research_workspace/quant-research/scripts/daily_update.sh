#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Example cron (host timezone): 30 2 * * * /bin/bash /absolute/path/scripts/daily_update.sh
# Use a time after the vendor publishes each configured market's prior session.
exec "${PYTHON:-.venv/bin/python}" -m data_pipeline.ingest --mode incremental --config configs/universe.yaml --data-root data
