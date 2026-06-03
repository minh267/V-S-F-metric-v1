# Metrics Builder

Standalone workspace for building and calibrating VSF evaluation metrics.

This package contains the reusable metric-builder skill, a faithfulness-only `metrics-md` rubric workspace using the same folder shape as `vsf-eval-platform`, workflow docs, and a deterministic smoke test. It is meant for teammates who need to inspect or extend the faithfulness metric without cloning the full eval dashboard surface.

## What Is Included

- `.claude/skills/metrics-builder/` — metric-builder workflow and scripts.
- `pnl-mcp-eval/rubrics/metrics-md/faithfulness/` — faithfulness metric folder with `metric.md`, `reference.json`, `status.json`, `drafts/`, and `versions/`, matching the `eval-platform` rubric structure.
- `pnl-mcp-eval/rubrics/metrics-md/faithfulness/metric.md` — active faithfulness structure-test candidate.
- `pnl-mcp-eval/rubrics/metrics-md/faithfulness/drafts/faithfulness-wip-metric-builder-v6.md` — preserved old faithfulness WIP structure from `vsf-eval-platform`.
- `pnl-mcp-eval/rubrics/workflow/` — scoring workflow docs.
- `pnl-mcp-eval/meta-eval/metric-builder-v2/` — archived sample cases and judgments for smoke testing.
- `tools/metric-builder-offline-smoke.py` — builds a report from archived cases without LLM calls.

## Quick Start

```bash
cd /Users/haido/metrics-builder
bash scripts/smoke-generate-metric.sh
```

Open the generated report:

```bash
open /tmp/metrics-builder-smoke/report-out/calibration-matrix.html
```

## How To Add A Metric

1. Create `pnl-mcp-eval/rubrics/metrics-md/{metric}/metric.md`.
2. Create `pnl-mcp-eval/rubrics/metrics-md/{metric}/reference.json`.
3. Create `status.json` for version tracking.
4. Add intended-score cases with at least 5 cases per bucket or boundary band.
5. Run calibration and inspect agreement before promotion.

For production scoring, copy the final rubric files back into the full `vsf-eval-platform` repo and run the normal scoring pipeline there.

## Known Scope Boundary

This folder proves metric-builder workflow and report generation. It does not include the full VSF web app, dashboard UI, production trace scorer, or live LLM judge orchestration.
