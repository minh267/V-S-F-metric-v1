---
name: metrics-builder
description: >
  Builds, calibrates, and governs VSF metric-builder workflows.
  Use whenever the user mentions metric builder, rubric calibration, model agreement,
  WIP vs official metric versions, single-turn/multi-turn metric definitions, reference.json,
  promotion to official, or asks whether a metric is ready for dashboard scoring.

  Works with per-metric candidate files under rubrics/metrics-md/{metric}/ plus
  immutable official files. Outputs metric-builder HTML/JSON reports and promotion decisions.
  Does NOT score production traces or build PNL reports.
---

# Metrics Builder

Build and calibrate metric definitions via synthetic graded I/O and multi-model agreement. This is the single entrypoint for metric-builder work: WIP metric specs, reference anchors, intended-score cases, judge reports, official promotion, and final HTML inspection artifacts all live under this skill. Use per-metric isolation: vary one metric, keep other metric signals high, and validate single-turn/multi-turn variants independently.

## Pipeline position

```
[ rubric-designer ] → [ metrics-builder ] → eval-metrics-scoring → pnl-eval-report
                          ↑ this skill
                          (validates the prompt before it ships to scoring)
```

## What this skill handles

- Metric-builder lifecycle: WIP `metric.md` + `reference.json` → calibration → report → promotion decision → immutable official version
- Single-turn and multi-turn metric alignment: multi-turn reuses single-turn logic except turn/context-specific rules
- Per-metric independent iteration; do not couple unrelated metrics or rerun all metrics unless explicitly requested
- Generate behavior-anchored intended-score datasets: every intended score bucket must have at least 5 cases per metric before full 5-model validation
- Run mandatory sanity gate (1 case per level × metric, manual review ≥80% pass) before full gen
- Run candidate judge prompts in parallel (1 per prompt × metric)
- Compute per (prompt × metric): Spearman, exact-match, ±0.25 tolerance, MAE, 5×5 confusion matrix
- Render calibration HTML + per-metric markdown diagnostics (failure cases sorted by |delta|)
- Write decision report with winner per metric using documented criterion
- Promote candidate to official only after explicit user approval or an unambiguous user request

## Does NOT handle

- **Scoring production traces** → `eval-metrics-scoring`
- **Held-out prod-trace validation** — separate manual annotation step after this skill
- **Direct official edits** — official files are immutable snapshots; change WIP candidate then promote
- **Global metric rewrites by default** — fix one metric at a time unless user asks for a full run
- **A second workflow doc outside this skill** — metric-builder operating workflow belongs here. Runtime scorer mappings still live in `rubrics/workflow/*.md`.

## Repo paths (absolute, never guess)

```
REPO_ROOT=$(git rev-parse --show-toplevel)
WORK_ROOT=$REPO_ROOT/pnl-mcp-eval
SKILL_DIR=$REPO_ROOT/.claude/skills/metrics-builder

# Inputs (must exist before running)
PURPOSE_MD=$WORK_ROOT/rubrics/calibration/purpose-{metric}.md
RUBRIC_MD=$WORK_ROOT/rubrics/calibration/rubric-{metric}-v{N}.md
CANDIDATE_PROMPTS=$WORK_ROOT/rubrics/metrics-md/{metric}/{versions|drafts}/*.md   # 1 or more

# Current metric-builder candidate contract
CANDIDATE_MD=$WORK_ROOT/rubrics/metrics-md/{metric}/metric.md
REFERENCE_JSON=$WORK_ROOT/rubrics/metrics-md/{metric}/reference.json
STATUS_JSON=$WORK_ROOT/rubrics/metrics-md/{metric}/status.json
OFFICIAL_MD=$WORK_ROOT/rubrics/metrics-md/{metric}/versions/v{N}.md
WORKFLOW_SINGLE=$WORK_ROOT/rubrics/workflow/workflow.md

# Seed pool (golden CSVs, used by generator for query inspiration)
SEED_GLOB=$WORK_ROOT/datasets/golden/*-golden.csv

# Scripts (live inside the skill directory)
GEN=$SKILL_DIR/scripts/meta-eval-gen.sh             # case generator (Claude or Codex)
JUDGE=$SKILL_DIR/scripts/meta-eval-judge.py         # candidate judge runner
MATRIX=$SKILL_DIR/scripts/run-judge-matrix.sh       # parallel judge launcher
REPORT=$SKILL_DIR/scripts/meta-eval-report.py       # Spearman + heatmap builder

# Outputs (production traces of calibration runs stay under WORK_ROOT)
GOLD=$WORK_ROOT/meta-eval/gold-dataset/{tag}/cases.jsonl
JUDGE_RUNS=$WORK_ROOT/meta-eval/judge-runs/{tag}/
REPORTS=$WORK_ROOT/meta-eval/reports/{tag}/calibration-matrix.html
SANITY=$WORK_ROOT/meta-eval/sanity/
```

## Current metric-builder lifecycle

Load `references/metric-builder-lifecycle.md` when the user asks to create, modify, validate, promote, or explain a metric.

Maintenance contract:

- If this session changes metric-builder workflow, rubric versioning, WIP/official promotion, reference anchors, model agreement policy, report manifest logic, or commands, update this skill in the same batch.
- Do not leave durable metric-builder process changes only in chat, generated HTML, scripts, or one-off plan reports.
- When finishing metric-builder work, explicitly say whether `.claude/skills/metrics-builder/` needed an update and whether it was updated.

Hard rules:

1. Edit only `rubrics/metrics-md/{metric}/metric.md` and `reference.json` during WIP.
2. Use `status.json` to know active official, candidate path, next version, rollback target, and promotion state.
3. Do not edit `metrics-md/{metric}/versions/*.md` directly. Promote the candidate after approval.
4. Keep each metric independent. Run the target metric only unless the user asks for all metrics.
5. For paired metrics, update single-turn and multi-turn together, but keep multi-turn as an extension of single-turn.
6. Use multi-model agreement target `>=85%` per metric as a calibration gate, then do overfit checks.
7. Final metric-builder HTML must come from `meta-eval/metric-builder-v2/final-metric-judges-manifest.json` to avoid stale artifact mixing.
8. If changing the scoring contract, regenerate or add targeted boundary cases only where needed; do not regenerate full baseline by default.
9. Targeted judge runs must aggregate only requested metrics, and per-metric result files must be invalidated when rubric/reference/cases fingerprint changes.

Metric definition completeness gate:

- `metric.md` must include: description, non-goals, unit of scoring, step-by-step evaluation, aggregation/cap rules, score rubric, required evidence, and a link to `reference.json`.
- `reference.json` must include general anchors or processed human annotation patterns. It must not memorize one-off generated answers just to force agreement.
- If a metric has single-turn and multi-turn variants, the multi-turn `metric.md` must declare `inherits` / `reference_source` and explicitly list only the additional multi-turn rules.
- Before running full judge validation, check that every intended score bucket has at least 5 cases for that metric. Sparse continuous multi-turn metrics may use 5 cases per intended boundary band instead.
- The validation target is per metric, not global: each metric needs `>=85%` agreement against intended score across the selected 5-model panel, plus an overfit/boundary probe.

## Generator backend

`meta-eval-gen.sh` dispatches on `GEN_MODEL`:

| GEN_MODEL value          | Backend  | Notes                                              |
|--------------------------|----------|----------------------------------------------------|
| `claude-sonnet-4-6` (default) | Claude CLI `-p` with `--json-schema` | Same family as judge → absolute Spearman inflated, deltas still valid |
| `claude-*`               | Claude CLI | Any Claude model name                              |
| `codex`                  | Codex CLI default model (`gpt-5.5` on ChatGPT plan) | Cross-family separation from Claude judge |
| `gpt-*`                  | Codex CLI with explicit `--model`                  | `gpt-5-codex` requires API key (rejected on ChatGPT) |

Codex backend uses `--output-last-message` (no `--output-schema`; schema requires `additionalProperties:false` everywhere which is too strict for nested objects in our case shape). Field-name compliance is enforced via the prompt's OUTPUT SHAPE block.

`{tag}` convention: `{slug}-{YYMMDD}` — e.g., `v1-260508`, `coherence-260612`.

## Inputs — what must exist before invoking

1. **Purpose MD** at `rubrics/calibration/purpose-{metric}.md` — short prose: what does this metric measure, what does it NOT measure, scoring scale.
2. **Rubric MD** at `rubrics/calibration/rubric-{metric}-v1.md` — 5 levels (0/0.25/0.5/0.75/1.0), each with concrete behavior + 3 trigger paths (A/B/C) anchored in observable response patterns (NOT prompt language).
3. **Candidate prompt MD(s)** at `rubrics/metrics-md/{metric}/metric.md`, `drafts/*.md`, or `versions/*.md` — the actual judge prompts you want to calibrate. Can be 1 (standalone evaluation) or 2+ (A/B comparison).
4. **Seed CSVs** at `datasets/golden/*-golden.csv` — generator pulls user queries from here as starting points. Real golden datasets, not random text.

If purpose/rubric files are missing → STOP and ask user. This skill does not write them. Use `rubric-designer` skill or manual edit.

For the current metric-builder WIP flow, `purpose/rubric` may be embedded in `rubrics/metrics-md/{metric}/metric.md`. In that case, read the candidate `metric.md`, `reference.json`, and `status.json` first and continue without legacy calibration files.

## Workflow

### 0. Pre-flight

- For current metric-builder WIP flow, verify the candidate triplet exists: `metric.md`, `reference.json`, and `status.json`.
- Legacy `purpose-{metric}.md` / `rubric-{metric}.md` files are required only for the old calibration flow that explicitly names those files.
- Pick `{tag}` from user or default to `{metric}-{YYMMDD}` (or `v{N}-{YYMMDD}` if multiple metrics in same run)
- Confirm gen + judge model with user (default: Sonnet 4.6 generator, Haiku 4.5 judge — same family, family bias cancels in delta)
- For current runs, prefer Opus/GPT 5.5 as strong baselines and avoid Sonnet if the user says it is too slow
- Read `status.json` before editing; report active official and candidate state
- Validate current rubric config before and after edits:

```bash
python3 pnl-mcp-eval/rubrics/validate-rubrics.py --workflow workflow
```

### 1. Contract gate (mandatory)

- Read `metric.md`, `reference.json`, and `status.json`.
- Fail before generation if any required section is missing: description, non-goals, unit, step, aggregation/cap, rubric, evidence, reference link.
- For multi-turn paired metrics, compare against the single-turn metric and fail if it introduces a different scoring philosophy instead of extending the base logic.

### 2. Sanity gate (mandatory)

- Generate 1 case per score bucket (5 cases per metric) using `meta-eval-gen.sh`
- 15 parallel jobs if 3 metrics — wall ~2 min
- Manual review: read each case, decide if Codex's `intended_level` matches human grade
- **Gate: ≥80% (12/15) match → proceed.** Below 80% → STOP, fix rubric, re-run sanity.
- Write `meta-eval/sanity/sanity-review-{date}.md` with per-case verdict

### 3. Intended-score case set

- Generate or collect at least 5 cases per intended score bucket per metric.
- For score-bucket metrics, required buckets are `0`, `0.25`, `0.5`, `0.75`, `1`.
- For continuous multi-turn metrics, define intended boundary bands in `reference.json` and generate at least 5 cases per band.
- Verify the distribution mechanically before scoring. Do not accept a report where a metric/score bucket has 0 cases.

### 4. Full gen

- Generate N cases per (level × metric), N=5 default → 75 cases for 3 metrics
- 15 parallel jobs (metric × level), each does 5 cases sequentially with path A/B/C rotation
- Wall ~10 min
- Verify all 45 cells (3 metrics × 5 levels × 3 paths) have ≥1 case
- Merge per-cell files → `gold-dataset/{tag}/cases.jsonl` (frozen, version-controlled)

### 5. Run 5-model intended-score validation in parallel

- Use the selected 5-model panel for agreement checks. Default when available: Opus, Haiku, GPT 5.5, GPT 5.4, GPT 5.4 mini. Avoid Sonnet if the user says it is too slow.
- Score each case blind: the judge prompt must not include `intended_score`.
- Compute agreement per metric against intended score, not only aggregate agreement across all metrics.
- If any metric is below `85%`, revise only that metric's `metric.md` and `reference.json`, add targeted boundary cases if needed, then rerun that metric.
- Deterministic observability metrics such as latency should be checked with a deterministic scorer first. LLM judges may be used only as a secondary readability/sanity check, not the source of truth.

### 6. Run candidate judges in parallel

- Use `run-judge-matrix.sh` if comparing 2 prompts (WIP vs official) × 3 metrics = 6 jobs
- For 1 candidate per metric, spawn 3 jobs directly via `meta-eval-judge.py`
- Wall ~20 min for 150 judge calls (Haiku, parallel)

### 7. Build calibration report

- `meta-eval-report.py` outputs:
  - `calibration-matrix.html` — summary table + per-metric × prompt confusion heatmaps
  - `summary.json` — machine-readable
  - `diag-{prompt}-{metric}.md` — failure cases (|delta| > 0.25) sorted, with judge reasoning

### 8. Decision report

- Per-metric verdict using tie-breaker stack:
  1. Spearman delta ≥ 0.05 → winner by ranking quality
  2. Else exact-match delta ≥ 5pp → winner by absolute calibration
  3. Else tie → pick on confusion shape (consistent bias > erratic errors)
- Regression gate (next iterations must beat): Spearman ≥ 0.85, ±0.25 tolerance ≥ 0.80
- Write `plans/reports/p7-decision-{date}-metrics-builder.md`

### 9. Promote candidate when approved

Dry-run first:

```bash
python3 pnl-mcp-eval/rubrics/promote-metric-candidate.py --metric {metric} --bump patch
```

Apply only after explicit approval:

```bash
python3 pnl-mcp-eval/rubrics/promote-metric-candidate.py --metric {metric} --bump patch --yes
```

Promotion updates the immutable official copy and `status.json`. For metrics
that already have an active official version, it also replaces workflow mapping
and single/multi index doc links. For first official promotions, add the metric
to workflow/docs explicitly in the same batch. After promotion, future edits
continue in the candidate files and target the next version.

## Cost + time

- Gen: $5-8 per 75 cases (Sonnet 4.6)
- Judge: $1-2 per 150 calls (Haiku 4.5)
- Time wall: ~30 min for 3-metric × 2-prompt × 5-cases-per-cell run on parallelized harness
- Per metric (1 prompt): ~$2 + ~10 min

## Confounds + caveats (must surface in report)

- **Same-family gen + judge** (Sonnet → Haiku) inflates absolute Spearman; deltas across candidates still valid
- **Codex CLI quota:** if available, use Codex as generator for cross-family separation. Edit `GEN_MODEL` env in `meta-eval-gen.sh`. Falls back to Sonnet otherwise (current default)
- **Per-metric isolation:** each case targets ONE metric at level X with other metrics held HIGH (≥0.75). Means you cannot share queries across metric judges in this design. Trade-off: cleaner signal vs duplicate gen cost
- **Trigger path coverage:** 3 paths × 5 levels = 15 cells per metric. Need ≥1 case per cell. Enforced by `IDX % 3` rotation in gen.sh — verify after gen

## When NOT to use this skill

- One-off prompt tweak without behavior change → just re-run scoring + spot-check
- New PNL onboarding without metric changes → use existing scored rubric
- Production scoring/report building → use `eval-metrics-scoring` or `pnl-eval-report`

## References

- Original brainstorm + plan: `plans/260508-1418-metric-rubric-calibration-harness/`
- First-run report: `pnl-mcp-eval/meta-eval/reports/v1-260508/calibration-matrix.html`
- Decision criterion derivation: `plans/reports/p7-decision-260508-1521-metric-rubric-calibration.md`
- Current lifecycle: `references/metric-builder-lifecycle.md`
- Final combined report manifest: `pnl-mcp-eval/meta-eval/metric-builder-v2/final-metric-judges-manifest.json`
- Templates: `templates/purpose-template.md`, `templates/rubric-template.md`
