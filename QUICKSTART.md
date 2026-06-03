# Quickstart

## 1. Run Offline Smoke

```bash
cd /Users/haido/metrics-builder
bash scripts/smoke-generate-metric.sh
```

The smoke creates `/tmp/metrics-builder-smoke` and validates:

- archived intended cases can be transformed into report input
- archived judge outputs can be transformed into judge-run JSONL
- `meta-eval-report.py` can render HTML, JSON summary, and diagnostics

## 2. Inspect Output

```bash
open /tmp/metrics-builder-smoke/report-out/calibration-matrix.html
cat /tmp/metrics-builder-smoke/report-out/summary.json
```

## 3. Edit A Metric

For WIP edits, change only:

```text
pnl-mcp-eval/rubrics/metrics-md/{metric}/metric.md
pnl-mcp-eval/rubrics/metrics-md/{metric}/reference.json
```

If the change becomes official, update official snapshots through the promotion workflow in the full repo.
