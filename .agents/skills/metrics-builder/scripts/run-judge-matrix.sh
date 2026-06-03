#!/usr/bin/env bash
# run-judge-matrix.sh — Launch all candidate-judge runs in parallel.
#
# Matrix: 2 prompt versions x 1 metric = 2 parallel jobs.
# - v1.1 version: rubrics/metrics-md/{metric}/versions/v1.1.md
# - WIP candidate: rubrics/metrics-md/{metric}/drafts/WIP-v1.1-{metric}.md
#
# Usage: run-judge-matrix.sh <dataset_jsonl> <output_dir> [model]
set -euo pipefail

DATASET="${1:?dataset jsonl path required}"
OUT_DIR="${2:?output dir required}"
MODEL="${3:-claude-haiku-4-5}"

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
JUDGE="${SKILL_DIR}/meta-eval-judge.py"

mkdir -p "$OUT_DIR"

START=$(date +%s)
PIDS=()
LABELS=()

for METRIC in faithfulness; do
  for VARIANT in v1.1 WIP; do
    if [[ "$VARIANT" == "v1.1" ]]; then
      PROMPT="${REPO_ROOT}/pnl-mcp-eval/rubrics/metrics-md/${METRIC}/versions/v1.1.md"
      VERSION="v1.1"
    else
      PROMPT="${REPO_ROOT}/pnl-mcp-eval/rubrics/metrics-md/${METRIC}/drafts/WIP-v1.1-${METRIC}.md"
      VERSION="WIP"
    fi
    [[ -f "$PROMPT" ]] || { echo "ERROR: missing prompt: $PROMPT" >&2; exit 2; }

    OUT="${OUT_DIR}/${VERSION}-${METRIC}.jsonl"
    LOG="${OUT_DIR}/log-${VERSION}-${METRIC}.txt"

    python3 "$JUDGE" \
      --prompt-file "$PROMPT" \
      --dataset "$DATASET" \
      --metric "$METRIC" \
      --output "$OUT" \
      --prompt-version "$VERSION" \
      --model "$MODEL" \
      > "$LOG" 2>&1 &
    PIDS+=("$!")
    LABELS+=("${VERSION}-${METRIC}")
  done
done

echo "Launched ${#PIDS[@]} parallel judge jobs at $(date +%H:%M:%S)"
for i in "${!PIDS[@]}"; do
  echo "  pid ${PIDS[$i]}: ${LABELS[$i]}"
done

wait
echo "All judge jobs done at $(date +%H:%M:%S), elapsed $(( $(date +%s) - START ))s"

echo "---"
for f in "$OUT_DIR"/*.jsonl; do
  [[ -f $f ]] && echo "$(basename $f): $(wc -l < $f) lines"
done
