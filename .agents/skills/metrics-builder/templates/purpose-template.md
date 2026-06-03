---
metric: {METRIC_NAME}
version: v1
date: {YYMMDD}
---

# Purpose — {Metric Name}

## What this metric measures

One paragraph: the single concept being evaluated. Concrete, observable behavior.

Example (faithfulness):
> Faithfulness = claim-level grounding. Every factual claim in the response must be supported by retrieved context (RAG, tool output, widget data). Weakest-link: one hallucinated critical claim drops the score.

## What this metric does NOT measure

Bullet list of nearby concepts that are NOT in scope. Critical for keeping rubric tight and avoiding overlap with other metrics.

- Real-world truth (only context-grounding) — if context is wrong, faithful = high anyway
- Tone, register, language — that's `coherence`
- Coverage of user intent — that's `completeness`
- ...

## Scoring scale

- 0.0 — describe the worst case
- 0.25 — describe mostly-bad
- 0.5 — describe half/half
- 0.75 — describe mostly-good
- 1.0 — describe ideal

## Critical vs non-critical

If this metric uses weakest-link logic, define which signals count as critical (drop the score) vs non-critical (cosmetic, ignored).

## Edge cases

- Refusal-when-no-context: how is this scored?
- Empty response / error state: how is this scored?
- Brand boilerplate openers: tolerated up to what extent?
