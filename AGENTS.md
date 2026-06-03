# AGENTS.md

## Purpose

This folder is a standalone Metrics Builder workspace. Use it to design, calibrate, smoke-test, and promote evaluation metrics before wiring them into a production eval dashboard.

It is intentionally smaller than `vsf-eval-platform`: it carries the metric-builder skill, rubric files, workflow docs, and sample calibration data needed to run an offline smoke flow.

## Operating Principles

- Keep changes surgical: metric behavior changes should live in `pnl-mcp-eval/rubrics/metrics-md/{metric}/metric.md` and `reference.json`.
- Keep WIP and official separate. Edit WIP files first; promote to official only after the calibration gate passes and the owner approves.
- Do not couple metrics. Run one metric independently unless the user explicitly asks for a full sweep.
- Multi-turn metrics must reuse the single-turn scoring logic and add only conversation-level rules.
- Do not regenerate all baseline cases by default. Add targeted boundary cases when the rubric changes.
- Treat `reference.json` as processed evaluation knowledge, not a place to memorize one-off generated answers.

## Required Metric Contract

Every metric must define:

- Description and non-goals
- Unit of scoring: answer, turn, conversation, route decision, telemetry event
- Step-by-step evaluation procedure
- Evidence required from input, output, widget, tool/RAG result, trace, or reference
- Score rubric and pass threshold
- Aggregation/cap rules for multi-turn metrics
- Link to `reference.json`

`reference.json` should contain durable anchors such as supported topics, brand/sub-topic routing rules, claim verification patterns, human-labeled anchors, threshold bands, and known edge cases.

## Recommended Workflow

1. Inspect active official version in `status.json`.
2. Edit only WIP `metric.md` and `reference.json`.
3. Generate or select intended-score cases with at least 5 cases per score bucket or boundary band.
4. Score with a multi-model panel when model access is available.
5. Check agreement per metric, not only globally. Target `>=85%`.
6. Run overfit probes: add new held-out boundary cases and verify intended vs judged score still aligns.
7. Promote WIP to official only after approval.

## Smoke Test

Run the offline smoke from this folder:

```bash
bash scripts/smoke-generate-metric.sh
```

Expected result:

- `SMOKE_OK` in stdout
- report files under `/tmp/metrics-builder-smoke/report-out/`
- `calibration-matrix.html`
- `summary.json`

This smoke does not call any LLM. It replays archived faithfulness cases and judge outputs through the real report builder to verify the package wiring.

## Git / Safety

- Do not commit API keys, tokens, raw private traces, or `.env` files.
- Keep generated reports out of source unless the owner explicitly wants fixtures checked in.
- If copying back into `vsf-eval-platform`, copy only reviewed rubric/workflow/skill changes.
