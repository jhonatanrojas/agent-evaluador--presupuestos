#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

LOTE_DIR="${1:-.}"
OUT_FILE="${2:-salida.json}"

PYTHONPATH="$ROOT_DIR/backend" "$ROOT_DIR/.venv/bin/python" -m app.cli.run_batch \
  --lote "$LOTE_DIR" \
  --output "$OUT_FILE" \
  --live-web \
  --llm-rerank

PYTHONPATH="$ROOT_DIR/backend" "$ROOT_DIR/.venv/bin/python" -m app.cli.run_batch \
  --validate-only "$OUT_FILE"
