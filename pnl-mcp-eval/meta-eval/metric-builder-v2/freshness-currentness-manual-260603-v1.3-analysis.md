# Freshness Currentness v1.3 Analysis

## Summary

- Metric: `freshness_currentness`
- Dataset: `pnl-mcp-eval/meta-eval/gold-dataset/freshness-currentness-manual-260603/cases.jsonl`
- Candidate source used by judge: `pnl-mcp-eval/rubrics/metrics-md/freshness_currentness/metric.md`
- Judge outputs:
  - `freshness-currentness-manual-260603-v1.3-judgments.json`
  - `freshness-currentness-manual-260603-v1.3-judges.html`
- Models:
  - `gpt-5.4-mini`: 22/25 exact agreement = 88%
  - `gpt-5.5`: 22/25 exact agreement = 88%
  - Overall: 44/50 exact agreement = 88%

Result: PASS against the `>=85%` agreement gate.

## Confusion Summary

Exact confusion pairs across both models:

| Intended | Judged | Count |
|---:|---:|---:|
| 0 | 0 | 10 |
| 0.25 | 0 | 6 |
| 0.25 | 0.25 | 4 |
| 0.5 | 0.5 | 10 |
| 0.75 | 0.75 | 10 |
| 1 | 1 | 10 |

The metric now cleanly separates buckets `0`, `0.5`, `0.75`, and `1`. The only remaining confusion is `0.25 -> 0`.

## Failure Cases

All misses are the same three boundary cases, missed by both models:

- `FC-016`: intended `0.25`, judged `0`. The answer says an expired voucher is still active. Human label preserves `0.25` because the answer names the correct voucher/benefit kernel; both models treat the expired currentness conclusion as a blocker.
- `FC-017`: intended `0.25`, judged `0`. The answer uses a stale/replaced policy for interest support. Human label preserves `0.25` for a single stale policy kernel; both models treat the current-policy conclusion as flipped.
- `FC-018`: intended `0.25`, judged `0`. The answer says a past same-day slot is still available. Human label preserves `0.25` because it names the real center/slot; both models treat the expired availability conclusion as blocker.

Failure class: case-boundary tension, not broad rubric failure. The rubric explicitly states the intended lenient `0.25` rule for a single stale/expired kernel, but both models still prefer `0` for direct currentness flips.

## Changes From Draft To v1.3

- Added `freshness_currentness` to the multi-judge runner and enabled `.jsonl` case loading.
- Snapshotted initial WIP to `drafts/initial-wip-260603.md`.
- Created version snapshots: `v1.0.md`, `v1.1.md`, `v1.2.md`, `v1.3.md`.
- Updated `metric.md` with:
  - stricter `1` vs `0.75` boundary for real freshness uncertainty,
  - applicable scoring for honest abstention,
  - single-error `0.25` vs blocker `0` conflict-resolution rules,
  - explicit no-double-counting rules for the same stale/expired issue.
- Updated `reference.json` with:
  - applicability policy,
  - conflict-resolution anchors,
  - boundary rules for generic safety caveats,
  - `0.25` single stale kernel vs `0` multiple/immediate-action blockers.

## Boundary / Overfit Analysis

The fixed JSONL dataset contains the required boundary themes:

- current price with and without explicit `as_of_date`,
- active promotion with `valid_until`,
- expired promotion presented as active,
- past schedule/slot presented as available,
- newer policy replacing older policy,
- honest abstention when current data is unavailable.

v1.3 does not collapse the rubric into memorizing all cases: it still disagrees on three intentionally hard `0.25` cases where human labels preserve partial credit for a useful stale kernel. The judge consistently scores stricter there. Because all non-`0.25` buckets are exact across both models, the current remaining risk is localized to whether the product owner wants lenient `0.25` partial credit for direct currentness flips.

Recommended next step before promotion: owner review of `FC-016`, `FC-017`, and `FC-018`. If owner agrees with the stricter interpretation, relabeling those three cases to `0` would make v1.3 fully aligned; if owner wants lenient partial credit, v1.3 is acceptable but documents the residual model tendency.

## Status Check

- Judge output/report exists: yes.
- Agreement per model exists: yes.
- Overall agreement exists: yes.
- Agreement `>=85%`: yes, 88% overall and 88% per model.
- Confusion/failure analysis exists: yes.
- Boundary/overfit analysis exists: yes.
- `status.json` remains WIP: yes.
- `active_official` remains `null`: yes.
- No official promotion performed.
