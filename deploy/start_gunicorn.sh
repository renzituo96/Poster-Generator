#!/usr/bin/env bash
set -euo pipefail

# Single-worker deployment rule (-w 1):
# Multi-worker processes would each allocate ~4 GB VRAM for SD1.5 weights and split the in-memory asyncio.Queue.
exec gunicorn backend.main:app \
  -k uvicorn.workers.UvicornWorker \
  -w 1 \
  -b 127.0.0.1:8000 \
  --timeout 300 \
  --access-logfile - \
  --error-logfile -
