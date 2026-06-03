# Metric Builder Lifecycle

Use this reference when editing or validating VSF metrics. This file is the metric-builder workflow reference inside the `metrics-builder` skill; do not maintain a second metric-builder workflow elsewhere. Keep changes surgical and per metric.

## Source Of Truth

Runtime scoring reads workflow mappings:

- Single-turn: `pnl-mcp-eval/rubrics/workflow/workflow.md`

Per-metric work area:

- Candidate spec: `pnl-mcp-eval/rubrics/metrics-md/{metric}/metric.md`
- Reference anchors: `pnl-mcp-eval/rubrics/metrics-md/{metric}/reference.json`
- Version state: `pnl-mcp-eval/rubrics/metrics-md/{metric}/status.json`
- Version snapshots: `pnl-mcp-eval/rubrics/metrics-md/{metric}/versions/*.md`

Metric-builder reports:

- Final manifest: `pnl-mcp-eval/meta-eval/metric-builder-v2/final-metric-judges-manifest.json`
- Combined HTML: `pnl-mcp-eval/meta-eval/metric-builder-v2/multi-model-final-all-metrics-judges.html`

## WIP Edit Rule

When improving a metric:

1. Read `status.json`.
2. Edit only candidate `metric.md` and `reference.json`.
3. Do not edit version snapshots directly.
4. Keep the metric independent; do not change unrelated metrics to make agreement look better.
5. If the metric has single-turn and multi-turn variants, update both as a pair but preserve the single-turn core logic.

`reference.json` should contain general anchors and processed human annotation patterns, not one-off answer memorization. Use it to reduce judge ambiguity, not to leak exact intended labels.

## Metric Contract Gate

Before generating or scoring cases, every WIP metric must pass this structural gate:

- `metric.md` has description: what the metric measures and what it does not measure.
- `metric.md` defines the scoring unit: turn, claim, risk event, friction event, routing event, scenario, or observability turn.
- `metric.md` includes step-by-step evaluation instructions.
- `metric.md` includes aggregation and cap rules.
- `metric.md` includes the score rubric or boundary bands.
- `metric.md` lists required evidence fields for judge output.
- `metric.md` links to `reference.json` through frontmatter or a Reference section.
- `reference.json` contains general anchors, policy mappings, thresholds, or processed human annotation patterns. It must not contain exact answer memorization created only to pass a smoke run.

If the metric is deterministic, `metric.md` must say so and name the runtime fields used. Do not force deterministic metrics through LLM-as-judge as the primary source of truth.

## Calibration Gate

Target per metric:

- Multi-model agreement >=85%.
- Strong baseline and weak models should agree on score bucket or within the allowed tolerance.
- Overfit check passes: held-out/boundary cases do not collapse.
- Intended-score coverage is sufficient: at least 5 examples per intended score bucket for stable metrics, or at least 5 examples per intended boundary band for sparse continuous multi-turn scores.

Case generation/scoring rules:

- The generated/evaluated dataset must include `intended_score` or equivalent intended boundary band.
- Judges must score blind; never include `intended_score` in the judge payload.
- Report agreement per metric and per model against intended score.
- If one metric fails, revise only that metric's candidate `metric.md` and `reference.json`, then rerun that metric.

Avoid perfect-score complacency. If all models are perfect, run held-out boundary probes before promoting.

## Multi-Turn Alignment

General metrics should reuse single-turn logic:

- `completeness_multi_turn` extends completeness with prior turns and target turn context.
- `relevance_multi_turn` extends relevance with topic drift, corrections, and cross-turn scope creep.
- `faithfulness_multi_turn` extends faithfulness with prior claims, RAG/tool evidence, and carry-over.
- `coherence_multi_turn` extends coherence with widget/text consistency across turns.

Multi-turn-only metrics:

- `goal_completion`: final goal state across the conversation.
- `goal_progression`: whether each assistant turn advances or regresses the user goal.
- `context_retention`: whether important facts/constraints are retained.
- `routing_accuracy_multi_turn`: routing/tool correctness across turns, goal switches, and stale tool reuse.

Alignment rule:

- Multi-turn paired metrics must inherit the single-turn unit/severity/rubric whenever possible.
- Multi-turn may add only turn-specific logic: prior context, carry-over state, corrections, repeated errors, stale tool reuse, final action weighting, or scenario aggregation.
- If a multi-turn metric needs a different scoring philosophy, treat it as a separate metric name instead of a `_multi_turn` variant.

## Promotion Flow

Dry-run:

```bash
python3 pnl-mcp-eval/rubrics/promote-metric-candidate.py --metric {metric} --bump patch
```

Apply only after user approval:

```bash
python3 pnl-mcp-eval/rubrics/promote-metric-candidate.py --metric {metric} --bump patch --yes
```

Promotion creates a new immutable version snapshot, updates workflow mapping, updates `status.json`, and runs rubric validation.

After promotion:

- `active_official` points to the new version snapshot.
- `rollback_target` points to the previous version snapshot.
- `next_version` is bumped.
- Future edits continue in the candidate files.

## Validation

Run the standalone workflow:

```bash
python3 pnl-mcp-eval/rubrics/validate-rubrics.py --workflow workflow
```

For report integrity, rebuild combined HTML from the final manifest, not by globbing old artifacts.

## Reporting

When reporting status, include:

- Active official version.
- Candidate status and next version.
- Latest agreement by model.
- Metrics still below 85%.
- Whether the result is WIP, official-ready, or promoted.

Keep unresolved questions at the end.
