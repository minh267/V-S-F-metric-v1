#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${1:-/tmp/metrics-builder-smoke}"

python3 "$ROOT/tools/metric-builder-offline-smoke.py" \
  --gold-source "$ROOT/pnl-mcp-eval/meta-eval/metric-builder-v2/codex-faithfulness.json" \
  --judgments-source "$ROOT/pnl-mcp-eval/meta-eval/metric-builder-v2/smoke-single-faithfulness-band-v3-judgments.json" \
  --metric faithfulness \
  --model gpt-5.4 \
  --out-dir "$OUT_DIR"
