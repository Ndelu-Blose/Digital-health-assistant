#!/usr/bin/env bash
# Run from repo root: bash apps/api/run_dev.sh
# Resolves "No module named 'app'" when uvicorn was started from the wrong directory.
cd "$(dirname "$0")"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
